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
        from engine.application.interview.native import coaching, instruction, join_transcript, select_anchors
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
        # Req 1: After readiness confirmation -> 1-2 project warm-up questions before deep
        h=[("student","Tôi sẵn sàng.")]
        warm1=coaching("warm",h,skills)
        self.assertTrue(warm1.startswith("warm "))
        self.assertIn("bài toán",warm1)
        # Brief answer -> max 1 clarifying warm-up follow-up
        h_brief=h+[("evi","Dự án giải quyết bài toán gì?"),("student","Em làm hệ thống bán hàng bằng Java.")]
        warm2=coaching("warm",h_brief,skills)
        self.assertTrue(warm2.startswith("warm "))
        self.assertIn("làm rõ",warm2)
        # Second warm-up answer -> transitions straight to deep (max 2 warm-up Qs)
        h_deep=h_brief+[("evi","Bạn trực tiếp phụ trách luồng nào?"),("student","Em làm phần tạo đơn hàng và tồn kho.")]
        deep_cue=coaching("deep",h_deep,skills)
        self.assertIn("Catalog.java",deep_cue)
        self.assertIn("biến cục bộ",deep_cue)
        # Detailed answer on warm-up 1 (>=14 words) -> straight to deep in 1 warm-up question
        h_det=h+[("evi","Dự án giải quyết bài toán gì?"),
                 ("student","Dự án giải quyết bài toán đặt lịch khám bệnh trực tuyến và em phụ trách toàn bộ phần backend quản lý lịch hẹn và xác thực người dùng.")]
        self.assertIn("Catalog.java",coaching("deep",h_det,skills))
        # Req 2: instruction emphasizes flow/design and forbids local var trivia
        sys_prompt=instruction({"position":"BE","skills":skills},[],"vi")
        self.assertIn("Controller/Service/Repository",sys_prompt)
        self.assertIn("tên biến cục bộ",sys_prompt)
        # Deep progression & skip into gap
        self.assertIn("Orders.java",coaching("deep",h_det+[("evi","Giải thích hàm này"),("student","Ừm")]*3,skills))
        self.assertTrue(coaching("gap",h_det+[("phase","gap"),("evi","Redis?"),("student","Không")],skills).startswith("wrap"))
        for cmd in ["Bỏ qua","Không","Không biết.","Tại sao?","Tiếp tục đi","Chuyển phần khác"]:
            self.assertIn("Orders.java",coaching("deep",h_det+[("student",cmd)],skills))
        h_after_java=h_det + [("evi","Bạn xử lý thế nào?"),("student","Đây là câu trả lời")] * 3
        self.assertIn("Orders.java",coaching("deep",h_after_java,skills))
        # Req 4: Skipping all deep skills goes to gap before wrap (even if turn count reached wrap, unless time_expired)
        h_skip_all=h_after_java+[("student","Không biết")]
        self.assertTrue(coaching("deep",h_skip_all,skills).startswith("gap Redis"))
        self.assertTrue(coaching("wrap",h_skip_all,skills,time_expired=False).startswith("gap Redis"))
        self.assertTrue(coaching("wrap",h_skip_all,skills,time_expired=True).startswith("wrap"))
        self.assertTrue(coaching("gap",h_skip_all+[("student","Không biết")],skills).startswith("wrap"))
        # Req 4 fallback when all JD skills are already in deep: still asks 1 gap open-design question before wrap
        only_deep_skills=[skills[0]]
        h_only_deep=h_det+[("student","Không biết")]
        self.assertTrue(coaching("deep",h_only_deep,only_deep_skills).startswith("gap Java"))
        self.assertTrue(coaching("gap",h_only_deep+[("student","Không biết")],only_deep_skills).startswith("wrap"))
        # Req 3: caption joining avoids glued words while preserving filenames/decimals
        self.assertEqual(join_transcript("Bạn xử lý như thế nào?","Trong phần tiếp theo"),
                         "Bạn xử lý như thế nào? Trong phần tiếp theo")
        self.assertEqual(join_transcript("Cảm ơn câu trả lời của bạn.","Buổi phỏng vấn kết thúc."),
                         "Cảm ơn câu trả lời của bạn. Buổi phỏng vấn kết thúc.")
        self.assertEqual(join_transcript("AuthController.","java"),"AuthController.java")
        self.assertEqual(join_transcript("Em dùng ","JWT"),"Em dùng JWT")
        self.assertFalse(Room.valid_answer("ừm ừm ừm ừm"))
        self.assertFalse(Room.valid_answer("bỏ qua phần khác đi"))

    async def test_single_cue_per_turn_and_glued_caption_fix(self):
        client, ws = AsyncMock(), AsyncMock()
        room = Room(client, MagicMock(), ("s",))
        room.automatic = True
        room.limit = 600
        room.info={"skills":[
            {"name":"Java","evidence":"intent_match","refs":["s"],"anchors":{"s":{"file":"A.java"}}},
            {"name":"Redis","evidence":"none","refs":[]},
        ]}
        # Pre-seed history right at the final gap question
        room.history=[
            ("student","Tôi sẵn sàng."),
            ("phase","gap"),
            ("evi","Thiết kế cache Redis thế nào?"),
        ]
        ws.recv.side_effect=[json.dumps(msg) for msg in [
            {"voiceActivity":{"type":"ACTIVITY_START"}},
            {"serverContent":{"inputTranscription":{"text":"Em chưa làm phần này, không biết ạ."}}},
            {"voiceActivity":{"type":"ACTIVITY_END"}},
            {"toolCall":{"functionCalls":[{"id":"c1","name":"get_interview_phase","args":{}}]}},
            {"toolCall":{"functionCalls":[{"id":"c2","name":"get_interview_phase","args":{}}]}},
            {"serverContent":{"outputTranscription":{"text":"Cảm ơn câu trả lời của bạn."}}},
            {"serverContent":{"outputTranscription":{"text":"Buổi phỏng vấn kết thúc."},"turnComplete":True}},
        ]]
        await room.receive(ws)
        tool_resps=[json.loads(c.args[0])["toolResponse"]["functionResponses"][0]["response"]["instruction"]
                    for c in ws.send.await_args_list]
        self.assertTrue(tool_resps[0].startswith("wrap"))
        self.assertIn("Giữ nguyên",tool_resps[1])
        captions=[c.args[0]["text"] for c in client.send_json.await_args_list
                  if c.args[0]["type"]=="caption" and c.args[0]["role"]=="evi"]
        self.assertEqual("".join(captions),"Cảm ơn câu trả lời của bạn. Buổi phỏng vấn kết thúc.")

    async def test_manual_end_sends_single_turn_trigger(self):
        client, ws = AsyncMock(), AsyncMock()
        room = Room(client, MagicMock(), ("s",))
        room.limit = 600
        room.info={"skills":[{"name":"Java","evidence":"intent_match","refs":["s"],"anchors":{"s":{"file":"A.java"}}}]}
        room.buffers["student"] = "Tôi sẵn sàng"
        room.talking = True
        client.receive.side_effect=[{"type":"websocket.receive","text":"end"},
                                    {"type":"websocket.receive","text":"finish"}]
        await room.accept_audio(ws)
        payloads=[json.loads(c.args[0]) for c in ws.send.await_args_list]
        self.assertEqual(len(payloads),2)
        self.assertIn("clientContent",payloads[0])
        self.assertFalse(payloads[0]["clientContent"]["turnComplete"])
        self.assertIn("activityEnd",payloads[1]["realtimeInput"])

    async def test_empty_manual_end(self):
        client,ws=AsyncMock(),AsyncMock()
        room=Room(client,MagicMock(),("s",))
        room.talking=True
        client.receive.side_effect=[{"type":"websocket.receive","text":x} for x in ("end","finish")]
        await room.accept_audio(ws)
        self.assertEqual(ws.send.await_count,1)
        self.assertIn("activityEnd",ws.send.call_args.args[0])
        client.send_json.assert_not_awaited()
