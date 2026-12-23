from types import SimpleNamespace
from engine.application.interview.native import skip_request, coaching
from engine.application.interview.practice_pool import diversify
from engine.application.evidence.evidence_selection import select_evidence


def test_rotation():
    hits = [dict(file_path=str(i//2),source_url=str(i),evidence_role="implementation") for i in range(20)]
    first = diversify(hits,{})
    assert [x["source_url"] for x in first] == ["0","2","4","6"]
    second = diversify(hits,{x["source_url"]:(1,1) for x in first})
    assert len(second)==4 and not any(x in first for x in second)


def test_limits():
    rows=[SimpleNamespace(path="A.java",start=i,end=i+1,repo_id="r",kind="AST_METHOD",
        code=f"return {i};",similarity=.9,anchor=("B.java",1,2),preferred_stack=True,signals=[]) for i in range(25)]
    args=("Spring Boot","implementation",rows,{"r":("url","sha")},.35)
    assert len(select_evidence(*args)[0])==5
    assert len(select_evidence(*args,direct_limit=20)[0])==20
    for r in rows:
        r.similarity=.1
    assert len(select_evidence(*args,direct_limit=20)[0])==1


def test_skip():
    for text in ["Em không biết câu này ạ", "Em không biết cách trả lời", "Em chưa rõ",
                 "Cho em bỏ qua câu này nhé", "Dạ em chưa biết phần này", "Qua câu khác đi",
                 "I do not know", "Em chưa làm phần này, không biết ạ."]:
        assert skip_request(text), text
    for text in ["Em không bỏ qua câu này", "Nếu bỏ qua cache thì phải đọc DB",
                 "Em không biết Redis nhưng em dùng HashMap", "Không, em dùng JPA", "Không cần bỏ qua"]:
        assert not skip_request(text), text


def test_gap_and_short_answers():
    skills=[dict(name="Java",evidence="intent_match",refs=["a"],anchors={"a":{"file":"A.java"}})]
    h=[("student","sẵn sàng"),("evi","Dự án gì?"),("student","Em làm API")]
    assert "làm rõ" in coaching("warm",h,skills)
    assert "đã có bằng chứng" in coaching("gap",h,skills)
    h.extend([("phase","gap"),("evi","Làm thế nào?"),("student","Dùng TTL")])
    assert coaching("gap",h,skills).startswith("wrap")


def test_neutral_probe():
    from engine.application.interview.practice_probe import probe
    assert probe("Vì sao dùng DTO?", "Em dùng transaction để rollback", "")
    assert probe("Luồng xử lý?", "Em dùng Redis", "HashMap<String, User> data;")
    assert not probe("Luồng xử lý?", "Em sẽ dùng Redis", "HashMap data;")
    assert probe("Route nào?", "Em dùng GET", "@PostMapping")
    assert not probe("Route nào?", "Em dùng GET", "@GetMapping")
    assert not probe("Vì sao dùng DTO?", "DTO giúp validate dữ liệu", "")
    skills=[dict(name="Java",evidence="intent_match",refs=["a"],anchors={"a":{"file":"A.java"}})]
    h=[("phase","deep"),("evi","Luồng xử lý?"),("student","Em gọi sang service"),
       ("evi","Tại sao dùng OrderRequest?"),("student","Em dùng transaction để rollback")]
    assert "hỏi lại trung lập" not in coaching("deep",h,skills)
    assert "hỏi lại trung lập" in coaching("deep",h,skills,allow_probe=True)
    h.extend([("evi","Vì sao dùng DTO?"),("student","Em dùng transaction để rollback")])
    assert coaching("deep",h,skills).startswith("gap")


def test_audio_and_caption_guard():
    import asyncio, base64, json
    from unittest.mock import AsyncMock
    from engine.api.native_voice import Room
    async def run(reply):
        client, ws = AsyncMock(), AsyncMock()
        r = Room(client,None,("s",))
        r.limit=600
        r.automatic=True
        r.history=[("phase","deep"),("evi","Cách tạo đơn?")]
        r.info={"skills":[dict(name=n,evidence="intent_match",refs=["k"],anchors={"k":{"file":n+".java"}})
                          for n in ("Orders","Inventory")]}
        saved=[]
        r.save=lambda role,text:saved.append((role,text))
        ws.recv.side_effect=[json.dumps({"serverContent":c}) for c in [
            {"inputTranscription":{"text":"Em không biết câu này ạ"}},
            {"modelTurn":{"parts":[{"inlineData":{"mimeType":"audio/pcm","data":base64.b64encode(b"test").decode()}}]}},
            {"outputTranscription":{"text":reply},"turnComplete":True}]]
        try:
            await r.receive(ws)
        except StopAsyncIteration:
            pass
        return saved,client
    bad="Tôi ghi nhận. Đáp án là rollback. Bạn kiểm thử như thế nào?"
    saved,client=asyncio.run(run(bad))
    assert "Inventory.java" in saved[-1][1]
    assert "rollback" not in str(client.send_json.await_args_list)
    client.send_bytes.assert_not_awaited()
    good="Trong Inventory.java bạn kiểm thử như thế nào?"
    saved,client=asyncio.run(run(good))
    client.send_bytes.assert_awaited_once_with(b"test")
    assert saved[-1]==("evi",good)


def test_request_body_probe_keeps_original_topic():
    from engine.application.interview.response_guard import fallback, safe_reply
    from engine.application.interview.practice_probe import probe
    step = probe("Tại sao dùng @RequestBody?", "I would use a transaction to roll back.", "")
    cue = f"deep Spring Boot · {step} dựa trên s1 (OrderController.java)."
    assert "dữ liệu đầu vào" in step
    assert not safe_reply("Bạn xử lý transaction như thế nào?",cue)
    assert safe_reply("Bạn chọn @RequestBody vì sao?",cue)
    assert "dữ liệu đầu vào" in fallback(cue)


def test_invalid_input_is_not_transaction_handling():
    from engine.application.interview.practice_probe import probe
    assert "dữ liệu đầu vào" in probe(
        "Khi OrderController nhận dữ liệu không hợp lệ, phương thức create xử lý các ca biên đó như thế nào?",
        "I would use a database transaction to roll back the stock update if order creation fails.", "")


def test_memory_order():
    from unittest.mock import MagicMock
    from engine.application.interview.practice_pool import review_order
    cur=MagicMock()
    cur.fetchall.return_value=[("Java","Đã hiểu"),("JPA","Cần hiểu thêm")]
    scope=SimpleNamespace(owner_user_id="u",skills_snapshot=[
        dict(skillKey="1",skillName="Java"),dict(skillKey="2",skillName="JPA")])
    assert review_order(cur,scope,["1","2"])==["2","1"]
    assert cur.execute.call_args.args[1][0]=="u"
