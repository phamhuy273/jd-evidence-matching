import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import psycopg
from engine.api.native_voice import Room
from engine.application.interview.native import context, snapshot_sources, tool


class DemoTests(unittest.IsolatedAsyncioTestCase):
    async def test_auto_vad_forwards_silence_and_only_flushes_on_pause(self):
        client, ws = AsyncMock(), AsyncMock()
        room = Room(client, MagicMock(), ("s",))
        room.automatic = True
        client.receive.side_effect = [
            {"type":"websocket.receive", "bytes":bytes(1280)},
            {"type":"websocket.receive", "text":"pauseAudio"},
            {"type":"websocket.receive", "bytes":bytes(1280)},
            {"type":"websocket.receive", "text":"finish"},
        ]
        await room.accept_audio(ws)
        messages = [json.loads(c.args[0])["realtimeInput"] for c in ws.send.await_args_list]
        self.assertEqual([list(m) for m in messages],
                         [["audio"], ["audioStreamEnd"], ["audio"], ["audioStreamEnd"]])

    async def test_auto_vad_uses_provider_boundaries(self):
        client, ws = AsyncMock(), AsyncMock()
        room = Room(client, MagicMock(), ("s",))
        room.automatic = True
        room.limit = 600
        room.info={"skills":[{"name":"Java","evidence":"intent_match","refs":["s"],"anchors":{"s":{"file":"A.java"}}}]}
        ws.recv.side_effect = [json.dumps(msg) for msg in [
            {"voiceActivity":{"type":"ACTIVITY_START"}},
            {"serverContent":{"inputTranscription":{"text":"Em dùng Java để tạo API"}}},
            {"voiceActivity":{"type":"ACTIVITY_END"}},
            {"serverContent":{"turnComplete":True}},
        ]]
        with self.assertRaises(StopAsyncIteration):
            await room.receive(ws)
        self.assertEqual([c.args[0]["type"] for c in client.send_json.await_args_list],
                         ["speechStart","caption","speechEnd","phase","turn"])
        self.assertEqual(room.turns,1)
        self.assertFalse(room.talking)
        ws.send.assert_not_awaited()

    def test_strongest_card(self):
        cur = MagicMock()
        cur.fetchone.return_value = ("Backend", "Intern")
        rows = [("j", "Java", level, [level]) for level in
                ("none", "technology_only", "intent_match", "technology_only", "none")]
        scope = SimpleNamespace(session_id="s", jd_id="j", owner_user_id="u", snapshot_repos={},
            skills_snapshot=[dict(skillKey="j", skillName="Java")], selected_skill_keys=[])
        cur.fetchall.side_effect = [[("intent_match","A",1,"code","a")], rows, [], []]
        info, sources = context(cur, scope)
        self.assertEqual(info["skills"][0]["refs"], ["intent_match"])
        self.assertEqual(tool("get_skill_gaps", {}, info, sources)["skills"], [])

    @unittest.skipUnless(os.getenv("EVI_TEST_DB"), "explicit QA database only")
    def test_sql_filters_pairs_before_limit(self):
        with psycopg.connect(os.environ["DATABASE_URL"]) as db:
            cur = db.cursor()
            cur.execute("""CREATE TEMP TABLE interview_sources(
                session_id text,repo_id uuid,commit_sha varchar(40),source_key text,
                file_path text,line_start int,snippet text,created_at int) ON COMMIT DROP""")
            a,b = "1"*32, "2"*32
            cur.execute("""INSERT INTO pg_temp.interview_sources
                SELECT 's',%s::uuid,'old',i::text,'a',1,'x',i FROM generate_series(1,100) i""",(a,))
            cur.executemany("""INSERT INTO pg_temp.interview_sources VALUES
                ('s',%s::uuid,%s,%s,'b',1,'y',101)""",[(a,"b","wrong"),(a,"a","ok"),(b,"b","second")])
            scope = SimpleNamespace(snapshot_repos={a:("", "a"),b:("", "b")},session_id="s")
            self.assertEqual(set(snapshot_sources(cur,scope)), {"ok","second"})
            scope.snapshot_repos={}
            self.assertFalse(snapshot_sources(cur,scope))

    async def test_short_answers_and_split_transcription(self):
        db = MagicMock()
        client = AsyncMock()
        room = Room(client,db,("s",))
        room.info={"skills":[{"name":"Java","evidence":"intent_match","refs":["s"],"anchors":{"s":{"file":"A.java"}}}]}
        room.limit=600
        ws=AsyncMock()
        room.buffers["student"]="Dạ"
        room.talking=True
        client.receive.side_effect=[{"type":"websocket.receive","text":"end"},
                                    {"type":"websocket.receive","text":"finish"}]
        await room.accept_audio(ws)
        self.assertEqual(client.send_json.call_args.args[0]["value"],"warm")
        await room.flush("student")
        self.assertEqual(room.turns,0)
        ws.recv.side_effect=[json.dumps({"serverContent":c}) for c in [
            {"inputTranscription":{"text":"Em dùng "}},
            {"outputTranscription":{"text":"Vâng"}},
            {"inputTranscription":{"text":"JWT để xác thực"},"turnComplete":True}]]
        with self.assertRaises(StopAsyncIteration):
            await room.receive(ws)
        self.assertEqual(room.turns,1)
        self.assertEqual(db.execute.call_args_list[1].args[1][1],"Em dùng JWT để xác thực")
        cur=db.cursor.return_value.__enter__.return_value
        cur.fetchone.return_value=(0,)
        cur.fetchall.return_value=[("student","Dạ",1),("student","Ừm ...",2),
            ("student","Em dùng JWT để xác thực",3),("evi","Đây là một câu hỏi",4)]
        with patch("engine.api.native_voice.verify",return_value=SimpleNamespace(duration_minutes=10,language="vi")), \
             patch("engine.api.native_voice.context",return_value=(room.info,{})):
            room.prepare()
        self.assertEqual(room.turns,1)

    def test_grounded_path(self):
        from engine.application.interview.native import coaching, select_anchors
        sources={k:dict(file=k+".java",line=1,sha="a",code=code) for k,code in [
            ("Boot","@SpringBootApplication"),("Orders","@GetMapping\nreturn orders;"),
            ("Catalog","return a < b;\n"*50)]}
        skills=[dict(name=name, evidence=level, refs=keys) for name,level,keys in [
            ("Java","intent_match",["Catalog"]),("Spring Boot","technology_only",["Boot"]),
            ("Redis","none",[])]]
        for skill in skills[:2]:
            skill["anchors"]=select_anchors(skill,sources)
        code=skills[0]["anchors"]["Catalog"]["code"]
        self.assertIn("&lt;",code)
        self.assertLessEqual(len(code.splitlines()),25)
        self.assertTrue(code.startswith("<source_code>"))
        h=[("student","Tôi sẵn sàng.")]
        self.assertIn("Orders.java",coaching("warm",h+[("evi","Giải thích hàm này"),("student","Ừm")]*3,skills))
        self.assertEqual(coaching("gap",h+[("phase","gap"),("evi","Redis?"),("student","Không")],skills),"wrap")
        self.assertIn("Catalog.java",coaching("warm",h,skills))
        for cmd in ["Bỏ qua","Không","Không biết.","Tại sao?","Tiếp tục đi","Chuyển phần khác"]:
            self.assertIn("Orders.java",coaching("warm",h+[("student",cmd)],skills))
        h += [("evi","Bạn xử lý thế nào?"),("student","Đây là câu trả lời")] * 3
        self.assertIn("Orders.java",coaching("deep",h,skills))
        h.append(("student","Bỏ qua"))
        self.assertTrue(coaching("deep",h,skills).startswith("gap Redis"))
        self.assertEqual(coaching("gap",h+[("student","Không biết")],skills),"wrap")
        self.assertFalse(Room.valid_answer("ừm ừm ừm ừm"))
        self.assertFalse(Room.valid_answer("bỏ qua phần khác đi"))

    async def test_empty_manual_end(self):
        client,ws=AsyncMock(),AsyncMock()
        room=Room(client,MagicMock(),("s",))
        room.talking=True
        client.receive.side_effect=[{"type":"websocket.receive","text":x} for x in ("end","finish")]
        await room.accept_audio(ws)
        self.assertEqual(ws.send.await_count,1)
        self.assertIn("activityEnd",ws.send.call_args.args[0])
        client.send_json.assert_not_awaited()
