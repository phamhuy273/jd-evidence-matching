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

from engine.application.interview.response_guard import safe_reply, fallback, binding, grounded, clarification_topic, name_method
from engine.application.interview import live_checks
from engine.config import DATABASE_URL
from engine.application.interview.native import verify, context, instruction, tool, phase, coaching, deep_skills, TOOLS, counts_as_answer, skip_request, ready_answer, normalized, join_transcript
from engine.infrastructure.live_transcribe import connect, ENDPOINT, send_audio

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
log = logging.getLogger("uvicorn.error")

# Lines every session shares. Their audio holds nothing about a student, so one reading serves all rooms.
FIXED_LINES = {fallback(cue,english) for english in (False,True)
               for cue in ("warm · chào","warm · hỏi tổng","warm · hỏi thêm","wrap · chào")}
SPOKEN_LINES = {}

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
        self.sources = {}
        self.buffers = {"student":"","evi":""}
        self._turn_cue = None
        self._turn_cue_sent = False
        self._wrap_dispatched = False
        self._reply_meta = self.last_question = None
        self.last_text = ""
        self.last_audio = None
        self.reply_started = None
        self._held_audio = bytearray()
        self._held_text = ""
        self._guard_cue = None
        self._suppress_reply = False
        self._voices = {}
        self._delivered = False

    def _session_refs(self):
        ordered = []
        for skill in deep_skills((self.info or {}).get("skills", [])):
            for key in (skill.get("anchors") or {}):
                if key in self.sources and key not in ordered:
                    ordered.append(key)
        for key in self.sources:
            if key not in ordered:
                ordered.append(key)
        return ordered

    def prepare(self):
        with self.db.cursor() as cur:
            scope = verify(cur,self.grant)
            self.info,self.sources = context(cur,scope)
            self.limit = min(900,scope.duration_minutes*60)
            cur.execute("""SELECT extract(epoch FROM now()-coalesce(native_started_at,
                        (SELECT min(created_at) FROM evi_dialogue WHERE session_id=s.id)))
                        FROM interview_sessions s WHERE id=%s""",(self.sid,))
            self.start = time.monotonic() - max(0,float(cur.fetchone()[0] or 0))
            self.language = scope.language
            cur.execute("""SELECT role,body,extract(epoch FROM created_at-min(created_at) OVER ()),turn_meta
                            FROM evi_dialogue WHERE session_id=%s ORDER BY id""",(self.sid,))
            self.history.clear()
            history=[]
            for role,body,elapsed,*extra in cur.fetchall():
                history.append((role,body))
                self._reply_meta = extra[0] if extra else None
                self.remember(role,body,float(elapsed))
                if role in ("student","interrupt"):
                    self.last_question = None
            self._reply_meta = None
            self.turns=sum(role=="student" and self.valid_answer(body) for role,body in self.history)
            self.prompt=instruction(self.info,history[-10:],self.language)

    def start_clock(self):
        # Only charge time after microphone consent and successful Live setup.
        row = self.db.execute("""UPDATE interview_sessions s SET native_started_at=coalesce(
                native_started_at,(SELECT min(created_at) FROM evi_dialogue WHERE session_id=s.id),now())
                WHERE id=%s AND deleted_at IS NULL AND status IN ('READY','ACTIVE','PARTIAL')
                RETURNING extract(epoch FROM now()-native_started_at)""",(self.sid,)).fetchone()
        if not row:
            raise PermissionError()
        elapsed = max(0,float(row[0]))
        self.start = time.monotonic()-elapsed
        return int(elapsed*1000)

    def check(self):
        with self.db.cursor() as cur:
            verify(cur,self.grant)

    def save(self,role,text):
        meta = self._reply_meta if role=="evi" else None
        if role=="student" and self.last_question:
            meta = dict(question_id=self.last_question["question_id"])
        self.db.execute("""INSERT INTO evi_dialogue(session_id,role,body,turn_meta)
            SELECT id,%s,%s,%s::jsonb FROM interview_sessions WHERE id=%s AND deleted_at IS NULL
            AND status IN ('READY','ACTIVE','PARTIAL')""",(role,text[:8000],json.dumps(meta) if meta else None,self.sid))

    def remember(self,role,body,elapsed):
        if role=="evi":
            self.last_question = self._reply_meta
            self.last_text = body
            for key in (self._reply_meta or {}).get("source_keys",[]):
                self.history.append(("source",key))
            stage=(self._reply_meta or {}).get("phase") or phase(elapsed,self.limit,0)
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
            if role=="evi":
                self._reply_meta = None
            elif role=="student":
                self.last_question = None

    @staticmethod
    def valid_answer(body):
        return counts_as_answer(body) and not skip_request(body) and not ready_answer(body)

    def stage(self):
        return self.control().split(" ")[0]

    def control(self):
        pending=self.buffers["student"].strip()
        elapsed=time.monotonic()-self.start
        turns=self.turns+int(self.valid_answer(pending))
        stage=phase(elapsed,self.limit,turns)
        time_expired=(elapsed/self.limit)>=.93 if self.limit else False
        history=self.history+[("student",pending)] if pending else self.history
        cue = coaching(stage,history,self.info["skills"],time_expired=time_expired)
        if skip_request(pending):
            cue += (" Sinh viên đã bỏ qua. Chỉ chào kết thúc." if cue.startswith("wrap") else
                    " Sinh viên đã bỏ qua. Nói duy nhất câu hỏi mới, không lời dẫn, không nhắc đáp án cũ.")
        return cue

    def guard_output(self):
        if not self._guard_cue:
            self._guard_cue = self._turn_cue or self.control()
        return True

    def _discard_reply(self):
        self._held_audio.clear()
        self._held_text = ""
        self._guard_cue = None
        self._suppress_reply = False

    def _scripted(self, meta):
        """The student's own prepared question for this code, unless it was already asked."""
        if meta["phase"] != "deep" or not meta["source_keys"]:
            return None
        asked = {normalized(body) for role, body in self.history if role == "evi"}
        skill = next((s for s in self.info["skills"] if s["name"] == meta["skill"]),{})
        return next((text for key, text in skill.get("script",[])
                     if key == meta["source_keys"][0] and normalized(text) not in asked),None)

    def _fallback_reply(self, cue, meta):
        """The verified question for this turn when the live reply cannot be used."""
        if meta["clarification"] and self.last_text and not clarification_topic(cue):
            return self.last_text, self.last_audio
        if scripted := self._scripted(meta):
            return scripted, None
        english = getattr(self,"language","vi").startswith("en")
        src = self.sources.get(meta["source_keys"][0]) if meta["phase"] == "deep" and meta["source_keys"] else None
        prior_evi = [body for role, body in self.history if role == "evi"]
        text = fallback(cue,english,src=src,used_questions=prior_evi)
        return (name_method(text,src,english=english) if meta["phase"] == "deep" and src else text), None

    def _voice(self, text):
        """One reading per question. It starts while the student is still talking about the previous one."""
        if text not in self._voices:
            job = self._voices[text] = asyncio.create_task(live_checks.steady_readback(text))

            def keep(done):
                if not done.cancelled() and not done.exception() and done.result() and text in FIXED_LINES:
                    SPOKEN_LINES[text] = done.result()
            job.add_done_callback(keep)
        return self._voices[text]

    def _drop_voices(self):
        for job in self._voices.values():
            job.cancel()
        self._voices.clear()

    def _can_read(self):
        return bool(getattr(self,"language",None) and os.getenv("EVI_LIVE_API_KEY"))

    def _record_reserve(self, cue):
        """Read the server's question aloud while the live reply is spoken, so that rejecting it costs no extra wait."""
        meta = binding(cue,self.info["skills"])
        if not self._can_read():
            return
        text, audio = self._fallback_reply(cue,meta)
        if not audio and text not in SPOKEN_LINES:
            self._voice(text)

    async def _reserved_audio(self, text, seconds):
        if text in SPOKEN_LINES:
            return SPOKEN_LINES[text]
        if text not in self._voices:
            return None
        try:
            return await asyncio.wait_for(asyncio.shield(self._voices[text]),seconds)
        except Exception as exc:
            log.warning("Reserved question unavailable: %s",type(exc).__name__)
            return None

    def _look_ahead(self):
        """Prepare the two most likely next questions: a long one takes longer to read than a short answer to give."""
        if not self.automatic or not self._can_read():
            return
        real, turns = self.history, self.turns
        try:
            self.history = list(real)
            for step in (1,2):
                started = any(role in ("student","phase") for role,_ in self.history)
                self.history.append(("student","em trả lời đầy đủ câu hỏi này rồi giải thích thêm lý do để chuyển sang câu tiếp theo"
                                     if started else "em sẵn sàng"))
                stage = phase(time.monotonic()-self.start,self.limit,turns+step)
                cue = coaching(stage,self.history,self.info["skills"])
                self._record_reserve(cue)
                meta = binding(cue,self.info["skills"])
                if meta["phase"] == "wrap":
                    break
                self.history += [("source",key) for key in meta["source_keys"]]
                if meta["phase"] in ("deep","gap"):
                    self.history.append(("phase",meta["phase"]))
                self.history.append(("evi",self._fallback_reply(cue,meta)[0]))
        finally:
            self.history = real

    async def _speak_ahead(self, cue, seconds=3.5):
        """Ask the prepared question at once instead of waiting for the live model to compose one."""
        meta = binding(cue,self.info["skills"])
        if not self.automatic or not self._can_read() or meta["clarification"]:
            return None
        text, _ = self._fallback_reply(cue,meta)
        audio = await self._reserved_audio(text,seconds)
        if not audio:
            return None
        self._delivered = True
        await self._send_question(text,audio,meta,"prepared")
        return text

    async def _send_question(self, text, audio, meta, playback):
        self.last_audio = audio
        self._reply_meta = dict(meta,question_id=str(uuid.uuid4()), playback=playback)
        self.buffers["evi"] = text
        await self.client.send_json({"type":"phase","value":meta["phase"],"refs":meta["source_keys"]})
        await self.client.send_json({"type":"caption","role":"evi","text":text})
        if audio:
            await self.client.send_bytes(audio)
        else:
            await self.client.send_json({"type":"captionOnly","text":text,
                                         "lang":getattr(self,"language","vi"),"closing":self._wrap_dispatched})

    async def _release_reply(self):
        if self._delivered:
            self._discard_reply()
            return
        if self._suppress_reply and not normalized(self.buffers["student"]):
            self._discard_reply()
            return
        if not self._guard_cue:
            return
        cue = self._turn_cue or self.control()
        meta = binding(cue,self.info["skills"])
        self._wrap_dispatched = meta["phase"] == "wrap"
        text = self._held_text.strip()
        prior_evi = [body for role, body in self.history if role == "evi"]
        prior_norm = {normalized(body) for body in prior_evi if body}
        repeated = (not meta["clarification"]) and (text == self.last_text or normalized(text) in prior_norm)
        speakable = safe_reply(text,cue) and 0 < len(self._held_audio) <= 960000 and not repeated
        approved = (not self._scripted(meta) and safe_reply(text,cue) and len(self._held_audio) <= 960000
                    and (not self.sources or grounded(text,meta,self.sources))
                    and not repeated)
        spare = (text,bytes(self._held_audio)) if speakable and not approved else None
        if not approved:
            log.warning("Live reply replaced: safe=%s repeated=%s words=%s phase=%s",
                        safe_reply(text,cue),repeated,len(text.split()),meta["phase"])
        audio = bytes(self._held_audio) if approved else None
        replay = False
        if not approved:
            text, audio = self._fallback_reply(cue,meta)
            replay = bool(audio)
        replacement_kind = "tts"
        if not audio and (audio := await self._reserved_audio(text,8)):
            replacement_kind = "readback"
        budget = 15
        if self.reply_started:
            # One reading takes about 12 seconds, so never leave less than that.
            budget = max(13, min(budget, 24 - (time.monotonic()-self.reply_started)))
        if not audio and budget > 1 and getattr(self,"language",None) and os.getenv("GEMINI_API_KEY"):
            try:
                audio,replacement_kind = await asyncio.wait_for(live_checks.replacement(text,self.language),budget)
            except Exception as exc:
                log.warning("Voice fallback unavailable: %s",type(exc).__name__)
        if not audio and spare and not meta["clarification"]:
            # A safe question on the right subject is better heard than read in silence.
            text,audio = spare
            replacement_kind = "live"
        playback = "browser"
        if audio:
            playback = "replay" if replay else "live" if approved and self._held_audio else replacement_kind
        await self._send_question(text,audio,meta,playback)
        self._discard_reply()

    def _reset_turn_cue(self):
        self._delivered = False
        self._discard_reply()
        self._turn_cue=None
        self._turn_cue_sent=False
        self.reply_started=None
        self._wrap_dispatched=False

    async def update_phase(self, *, latch=False, dispatch=False):
        if latch and self._turn_cue is not None:
            if dispatch and self._turn_cue.split(" ")[0]=="wrap":
                self._wrap_dispatched=True
            return self._turn_cue
        cue=self.control()
        if latch:
            self._turn_cue=cue
            if dispatch and cue.split(" ")[0]=="wrap":
                self._wrap_dispatched=True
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
                self._reset_turn_cue()
                self.talking=True
                await ws.send(json.dumps({"realtimeInput":{"activityStart":{}}}))
            elif cmd=="end" and self.talking:
                self.talking=False
                if normalized(self.buffers["student"]):
                    cue=await self.update_phase(latch=True,dispatch=True)
                    self._turn_cue_sent=True
                    await ws.send(json.dumps({"clientContent":{"turns":[{"role":"user","parts":[
                        {"text":"[Điều phối pha "+cue+"]"}]}],"turnComplete":False}}))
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
                    self._reset_turn_cue()
                    await self.client.send_json({"type":"speechStart"})
                    await self.flush("student")
                    await self.flush("evi")
                elif activity=="ACTIVITY_END" and self.talking:
                    self.talking=False
                    self.reply_started=time.monotonic()
                    await self.client.send_json({"type":"speechEnd"})
                    if normalized(self.buffers["student"]):
                        await self.update_phase(latch=True)
            for call in event.get("toolCall",{}).get("functionCalls",[]):
                self.calls+=1
                if self.calls>50: raise ValueError()
                started=time.monotonic()
                cue=""
                if self.automatic and call["name"]=="get_interview_phase":
                    if self._turn_cue_sent and self._turn_cue is not None:
                        cue=self._turn_cue
                        reminder=("Giữ nguyên lời chào kết thúc ngắn gọn, không hỏi thêm."
                                  if self._wrap_dispatched else
                                  "Giữ nguyên mục tiêu lượt này, chỉ nói tiếp đúng 1 câu hỏi rồi dừng chờ sinh viên, không chuyển pha hay kết thúc trong cùng lượt.")
                        result={"instruction":reminder}
                    elif normalized(self.buffers["student"]) or self._turn_cue is not None:
                        cue=await self.update_phase(latch=True,dispatch=True)
                        self._turn_cue_sent=True
                        if spoken := await self._speak_ahead(cue):
                            result={"instruction":"Máy chủ vừa hỏi sinh viên câu sau: «"+spoken+"» "
                                                  "Chỉ nói đúng một từ \"Vâng\" rồi dừng, không hỏi thêm."}
                        else:
                            self._record_reserve(cue)
                            result={"instruction":cue}
                    else:
                        if self.last_question is not None or any(r == "evi" for r, _ in self.history):
                            self._suppress_reply = True
                        result={"instruction":"Chờ sinh viên nói, không đặt câu hỏi."}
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
                self.reply_started=time.monotonic()
                await self.client.send_json({"type":"speechEnd"})
            if c.get("interrupted"):
                await self.client.send_json({"type":"interrupt"})
                await self.flush("evi")
                self._reset_turn_cue()
                self.last_question = None
                await asyncio.to_thread(self.save,"interrupt","barge-in")
            for role,field in (("student","inputTranscription"),("evi","outputTranscription")):
                text=c.get(field,{}).get("text")
                if text:
                    if role=="student" and not self._turn_cue_sent:
                        self._turn_cue=None
                    if role=="evi" and self.guard_output():
                        self._held_text = join_transcript(self._held_text,text)[:8000]
                        continue
                    prev=self.buffers[role]
                    merged=join_transcript(prev,text)[:8000]
                    delta=merged[len(prev):] if merged.startswith(prev) else text
                    self.buffers[role]=merged
                    if delta:
                        await self.client.send_json({"type":"caption","role":role,"text":delta})
            for part in c.get("modelTurn",{}).get("parts",[]):
                audio=part.get("inlineData",{})
                if audio.get("mimeType","").startswith("audio/pcm") and not self.talking:
                    pcm = base64.b64decode(audio["data"])
                    self.guard_output()
                    if len(self._held_audio) <= 960000:
                        self._held_audio.extend(pcm)
            if c.get("turnComplete") and not self.talking and not c.get("interrupted"):
                await self._release_reply()
                await self.flush("student")
                await self.flush("evi")
                self._look_ahead()
                should_exit=self._wrap_dispatched or (time.monotonic()-self.start>=self.limit)
                self._reset_turn_cue()
                await self.client.send_json({"type":"turn"})
                if should_exit and not c.get("interrupted"): return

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
                "Lời chào đầu tiên không gọi tool. Sau mỗi lượt sinh viên nói xong, chỉ gọi get_interview_phase ĐÚNG MỘT lần trước khi trả lời và chỉ phát đúng 1 câu hỏi theo chỉ dẫn đó. "
                "Nếu chỉ dẫn là wrap, chỉ chào kết thúc ngắn gọn và dừng, không nói chuyển phần rồi kết thúc. Không đọc tên pha hay tên công cụ."})
        for attempt in range(3):
            if attempt:
                if not self.handle: raise RuntimeError()
                setup["sessionResumption"]={"handle":self.handle}
                self.talking=False
                self._reset_turn_cue()
                await self.client.send_json({"type":"reconnect"})
            try:
                async with connect(ENDPOINT,additional_headers={"x-goog-api-key":os.environ["EVI_LIVE_API_KEY"]},
                                   open_timeout=12,close_timeout=2,max_size=2**21) as ws:
                    await ws.send(json.dumps({"setup":setup}))
                    if "setupComplete" not in json.loads(await asyncio.wait_for(ws.recv(),15)): raise RuntimeError()
                    await asyncio.to_thread(self.check)
                    elapsed_ms = await asyncio.to_thread(self.start_clock)
                    await self.client.send_json({"type":"ready","value":self.stage(),"elapsedMs":elapsed_ms,"refs":list((self.last_question or {}).get("source_keys") or []),"allRefs":self._session_refs()})
                    if not attempt:
                        initial_cue=self.control()
                        if initial_cue.split(" ")[0]=="wrap":
                            self._wrap_dispatched=True
                        if await self._speak_ahead(initial_cue,8):
                            await self.flush("evi")
                            self._reset_turn_cue()
                            self._look_ahead()
                            await self.client.send_json({"type":"turn"})
                            if initial_cue.split(" ")[0]=="wrap": return
                        else:
                            await ws.send(json.dumps({"clientContent":{"turns":[{"role":"user","parts":[
                                {"text":"Bắt đầu phỏng vấn. Pha "+initial_cue}]}],"turnComplete":True}}))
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
            if automatic: room._record_reserve(room.control())
            await room.stream()
        finally:
            room._drop_voices()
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

