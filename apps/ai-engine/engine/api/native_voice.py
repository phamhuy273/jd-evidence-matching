"""Dedicated audio-only ASGI service. No internal REST endpoints are mounted."""
import asyncio
import base64
import json
import logging
import os
import time
import uuid
import psycopg
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from websockets.exceptions import ConnectionClosed

from engine.config import DATABASE_URL
from engine.application.interview.native import verify, context, instruction, tool, phase, coaching, TOOLS, counts_as_answer, skip_request, ready_answer, normalized
from engine.infrastructure.live_transcribe import connect, ENDPOINT, send_audio

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
log = logging.getLogger("uvicorn.error")

class Room:
    def __init__(self, client, db, grant):
        self.client, self.db, self.grant = client, db, grant
        self.sid = grant[0]
        self.handle = None
        self.turns = 0
        self.history = []
        self.start = time.monotonic()
        self.talking = False
        self.automatic = False
        self.bytes = 0
        self.calls = 0
        self.buffers = {"student":"","evi":""}

    def prepare(self):
        with self.db.cursor() as cur:
            scope = verify(cur,self.grant)
            self.info,self.sources = context(cur,scope)
            self.limit = min(900,scope.duration_minutes*60)
            cur.execute("SELECT extract(epoch FROM now()-min(created_at)) FROM evi_dialogue WHERE session_id=%s",(self.sid,))
            self.start -= max(0,float(cur.fetchone()[0] or 0))
            self.language = scope.language
            cur.execute("""SELECT role,body,extract(epoch FROM created_at-min(created_at) OVER ())
                            FROM evi_dialogue WHERE session_id=%s ORDER BY id""",(self.sid,))
            self.history.clear()
            history=[]
            for role,body,elapsed in cur.fetchall():
                history.append((role,body))
                self.remember(role,body,float(elapsed))
            self.turns=sum(role=="student" and self.valid_answer(body) for role,body in self.history)
            self.prompt=instruction(self.info,history[-10:],self.language)

    def check(self):
        with self.db.cursor() as cur:
            verify(cur,self.grant)

    def save(self,role,text):
        self.db.execute("""INSERT INTO evi_dialogue(session_id,role,body)
            SELECT id,%s,%s FROM interview_sessions WHERE id=%s AND deleted_at IS NULL
            AND status IN ('READY','ACTIVE','PARTIAL')""",(role,text[:8000],self.sid))

    def remember(self,role,body,elapsed):
        if role=="evi":
            stage=phase(elapsed,self.limit,0)
            if stage in ("deep","gap"):
                self.history.append(("phase",stage))
        if role in ("student","evi"):
            self.history.append((role,body))

    async def flush(self,role):
        body=self.buffers[role].strip()
        self.buffers[role]=""
        if body:
            self.remember(role,body,time.monotonic()-self.start)
            if role=="student" and self.valid_answer(body): self.turns+=1
            await asyncio.to_thread(self.save,role,body)

    @staticmethod
    def valid_answer(body):
        return counts_as_answer(body) and not skip_request(body) and not ready_answer(body)

    def stage(self):
        return self.control().split(" ")[0]

    def control(self):
        pending=self.buffers["student"].strip()
        turns=self.turns+int(self.valid_answer(pending))
        stage=phase(time.monotonic()-self.start,self.limit,turns)
        history=self.history+[("student",pending)] if pending else self.history
        return coaching(stage,history,self.info["skills"])

    async def update_phase(self):
        cue=self.control()
        await self.client.send_json({"type":"phase","value":cue.split(" ")[0]})
        return cue

    async def accept_audio(self,ws):
        while True:
            msg=await self.client.receive()
            if msg["type"]=="websocket.disconnect": raise WebSocketDisconnect()
            data=msg.get("bytes")
            cmd=msg.get("text")
            if self.automatic and cmd in ("pauseAudio","finish"):
                await ws.send(json.dumps({"realtimeInput":{"audioStreamEnd":True}}))
                if cmd=="finish":
                    if self.talking: await asyncio.sleep(1)
                    return
                continue
            if self.automatic and cmd is not None:
                raise ValueError()
            if cmd=="finish":
                if self.talking:
                    await ws.send(json.dumps({"realtimeInput":{"activityEnd":{}}}))
                    self.talking=False
                    await asyncio.sleep(1)
                return
            if cmd=="start" and not self.talking:
                await self.flush("student")
                await self.flush("evi")
                self.talking=True
                await ws.send(json.dumps({"realtimeInput":{"activityStart":{}}}))
            elif cmd=="end" and self.talking:
                self.talking=False
                if normalized(self.buffers["student"]):
                    cue=await self.update_phase()
                    await ws.send(json.dumps({"realtimeInput":{"text":"[Điều phối pha "+cue+"]"}}))
                await ws.send(json.dumps({"realtimeInput":{"activityEnd":{}}}))
            elif data and (self.automatic or self.talking) and len(data)<=3200 and len(data)%2==0:
                self.bytes+=len(data)
                if self.bytes>(time.monotonic()-self.start+3)*32000: raise ValueError()
                await send_audio(ws,data)
            else: raise ValueError()

    async def receive(self,ws):
        while True:
            event=json.loads(await ws.recv())
            resume=event.get("sessionResumptionUpdate",{})
            if resume.get("resumable") and resume.get("newHandle"): self.handle=resume["newHandle"]
            if event.get("goAway"): return "reconnect"
            if "error" in event: raise RuntimeError()
            if self.automatic:
                activity=event.get("voiceActivity",{}).get("type")
                if activity=="ACTIVITY_START" and not self.talking:
                    self.talking=True
                    await self.client.send_json({"type":"speechStart"})
                    await self.flush("student")
                    await self.flush("evi")
                elif activity=="ACTIVITY_END" and self.talking:
                    self.talking=False
                    await self.client.send_json({"type":"speechEnd"})
                    if normalized(self.buffers["student"]):
                        await self.update_phase()
            for call in event.get("toolCall",{}).get("functionCalls",[]):
                self.calls+=1
                if self.calls>50: raise ValueError()
                started=time.monotonic()
                if self.automatic and call["name"]=="get_interview_phase":
                    cue=await self.update_phase() if normalized(self.buffers["student"]) else "Chờ sinh viên nói, không đặt câu hỏi."
                    result={"instruction":cue}
                else:
                    result=tool(call["name"],call.get("args") or {},self.info,self.sources)
                refs=[k for k in self.sources if k in result or k in result.get("hits",{})
                      or (call["name"]=="get_interview_phase" and f" {k} (" in cue)]
                response=dict(id=call["id"],name=call["name"],response=result)
                await ws.send(json.dumps({"toolResponse":{"functionResponses":[response]}}))
                ms=round((time.monotonic()-started)*1000)
                await self.client.send_json({"type":"tool","name":call["name"],"refs":refs,"ms":ms})
                await asyncio.to_thread(self.save,"tool",json.dumps([call["name"],refs,ms]))
            c=event.get("serverContent",{})
            if self.automatic and self.talking and (c.get("modelTurn") or c.get("outputTranscription")) and not c.get("interrupted"):
                self.talking=False
                await self.client.send_json({"type":"speechEnd"})
            if c.get("interrupted"):
                await self.client.send_json({"type":"interrupt"})
                await self.flush("evi")
                await asyncio.to_thread(self.save,"interrupt","barge-in")
            for role,field in (("student","inputTranscription"),("evi","outputTranscription")):
                text=c.get(field,{}).get("text")
                if text:
                    self.buffers[role]=(self.buffers[role]+text)[:8000]
                    await self.client.send_json({"type":"caption","role":role,"text":text})
            for part in c.get("modelTurn",{}).get("parts",[]):
                audio=part.get("inlineData",{})
                if audio.get("mimeType","").startswith("audio/pcm") and not self.talking:
                    await self.client.send_bytes(base64.b64decode(audio["data"]))
            if c.get("turnComplete") and not self.talking and not c.get("interrupted"):
                await self.flush("student")
                await self.flush("evi")
                await self.client.send_json({"type":"turn"})
                if self.stage()=="wrap" and not c.get("interrupted"): return

    async def guard(self):
        while True:
            await asyncio.sleep(2)
            await asyncio.to_thread(self.check)
            if time.monotonic()-self.start>=self.limit: return

    async def stream(self):
        if self.stage()=="wrap" and self.history: return
        setup=dict(model="models/gemini-4-live",generationConfig={"responseModalities":["AUDIO"]},
                   systemInstruction={"parts":[{"text":self.prompt}]},
                   tools=[{"functionDeclarations":[dict(t,behavior="BLOCKING") for t in TOOLS]}], inputAudioTranscription={},outputAudioTranscription={},
                   realtimeInputConfig={"automaticActivityDetection":{"disabled":True}},
                   contextWindowCompression={"slidingWindow":{}},sessionResumption={})
        if self.automatic:
            setup["realtimeInputConfig"]["automaticActivityDetection"]={
                "disabled":False,"silenceDurationMs":1500,"prefixPaddingMs":200}
            # A realtime text cue after automatic endpointing would interrupt the reply.
            setup["tools"][0]["functionDeclarations"].append(dict(
                name="get_interview_phase",behavior="BLOCKING",
                description="Get the server's current interview phase and next question objective."))
            setup["systemInstruction"]["parts"].append({"text":
                "Lời chào đầu tiên không gọi tool. Sau mỗi câu sinh viên nói, kể cả xác nhận hoặc bỏ qua, bắt buộc gọi get_interview_phase trước khi nói. "
                "Dùng pha và mục tiêu từ công cụ này, không đọc tên pha hay tên công cụ."})
        for attempt in range(3):
            if attempt:
                if not self.handle: raise RuntimeError()
                setup["sessionResumption"]={"handle":self.handle}
                self.talking=False
                await self.client.send_json({"type":"reconnect"})
            try:
                async with connect(ENDPOINT,additional_headers={"x-goog-api-key":os.environ["EVI_LIVE_API_KEY"]},
                                   open_timeout=12,close_timeout=2,max_size=2**21) as ws:
                    await ws.send(json.dumps({"setup":setup}))
                    if "setupComplete" not in json.loads(await asyncio.wait_for(ws.recv(),15)): raise RuntimeError()
                    await asyncio.to_thread(self.check)
                    await self.client.send_json({"type":"ready","value":self.stage()})
                    if not attempt:
                        await ws.send(json.dumps({"clientContent":{"turns":[{"role":"user","parts":[
                            {"text":"Bắt đầu phỏng vấn. Pha "+self.control()}]}],"turnComplete":True}}))
                    tasks=[asyncio.create_task(fn) for fn in (self.accept_audio(ws),self.receive(ws),self.guard())]
                    try:
                        done,_=await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
                        if "reconnect" not in [t.result() for t in done]: return
                    finally:
                        for t in tasks: t.cancel()
                        await asyncio.gather(*tasks,return_exceptions=True)
            except ConnectionClosed:
                if not self.handle: raise
        raise RuntimeError()

@app.websocket("/live")
async def conversation(client: WebSocket):
    if client.headers.get("origin") not in os.environ.get("EVI_LIVE_ORIGINS","").split(",") or not os.getenv("EVI_LIVE_API_KEY"):
        await client.close(1008)
        return
    await client.accept()
    db=room=None
    try:
        first=await asyncio.wait_for(client.receive_text(),5)
        automatic=first.startswith("auto:")
        token=uuid.UUID(first.removeprefix("auto:"))
        db=await asyncio.to_thread(psycopg.connect,DATABASE_URL,autocommit=True,connect_timeout=4)
        def claim():
            grant=db.execute("""DELETE FROM evi_native_tickets WHERE token=%s AND expires_at>now()
                RETURNING session_id,owner_id,card_id,version""",(token,)).fetchone()
            if not grant or not db.execute("SELECT pg_try_advisory_lock(hashtextextended(%s,7))",
                                          (str(grant[0]),)).fetchone()[0]: raise PermissionError()
            return grant
        room=Room(client,db,await asyncio.to_thread(claim))
        room.automatic=automatic
        await asyncio.to_thread(room.prepare)
        try:
            await room.stream()
        finally:
            await room.flush("student")
            await room.flush("evi")
        await client.send_json({"type":"finished"})
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        log.warning("Native audio stopped: %s at %s",type(exc).__name__,exc.__traceback__.tb_lineno)
        try: await client.send_json({"type":"error","reason":"access" if isinstance(exc,PermissionError) else "provider"})
        except Exception: pass
    finally:
        if db: await asyncio.to_thread(db.close)
        try: await client.close()
        except Exception: pass

