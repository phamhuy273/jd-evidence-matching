import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest

from engine.api.native_voice import Room
from engine.application.interview import live_checks
from engine.application.interview.practice_quality import prepare_cards, quality
from engine.application.interview.response_guard import safe_reply, binding, grounded
from engine.application.interview.native_review import pair_dialogue, validate

CODE = "public Order create(Data input) { return service.save(input); }"
CUE = "deep Java · luồng xử lý nghiệp vụ dựa trên s (Order.java)."
SKILLS = [dict(name="Java", anchors={"s":{"file":"Order.java"}})]
SOURCES = {"s":dict(file="Order.java",code=CODE)}


def test_reselect_within_skill():
    sources = {"s":dict(file_path="Order.java",snippet=CODE,line_start=23),
               "weak":dict(file_path="Constants.java",snippet="static final int A = 1;")}
    card=dict(skill_key="java",skill_name="Java",source_keys=["weak"],question="Constants.java là gì?")
    evidence=dict(source_keys=["weak","s"],evidence_level="intent_match")
    prepare_cards([card],{"java":evidence},sources,False)
    assert card["source_keys"] == ["s"] and "Order.java" in card["question"]
    evidence["context_keys"]=["s"]
    prepare_cards([card],{"java":evidence},sources,False)
    assert not card["source_keys"] and card["evidence_level"]=="none"
    assert not quality("config.properties",CODE)


@pytest.mark.parametrize("bad",["Bạn làm gì? Vì sao?", "Bạn làm gì và tại sao?",
                                "Bạn kiểm thử thế nào và xử lý lỗi ra sao?", "Đáp án là A. Bạn hiểu chưa?"])
def test_one_question(bad):
    assert not safe_reply(bad,CUE)


def test_binding_and_review():
    meta = dict(binding(CUE,SKILLS),question_id="q")
    assert grounded("Trong Order.java, bạn làm gì?",meta,SOURCES)
    assert not grounded("Trong Inventory.java, bạn làm gì?",meta,SOURCES)
    rows=[("evi","Q",meta),("tool","ignored",None),("student","Em lưu đơn",meta),
          ("evi","New",meta),("interrupt","...",None),("student","...",meta),
          ("evi","Q",meta),("student","...",dict(meta,question_id="other")),
          ("evi","Q",meta),("student","...",dict(meta,semantic="OFF_TOPIC"))]
    _,bindings=pair_dialogue(rows)
    assert list(bindings)==[1]
    valid=dict(skill_name="Java",status_label="Đã hiểu",answer_ids=[1],
               source_keys=["s"],takeaway="ok",next_step="...")
    for item in [dict(valid,skill_name="JWT"),dict(valid,source_keys=["other"]),dict(valid,answer_ids=[2])]:
        result=validate({"items":[item]},["Em lưu đơn","..."],["Java","JWT"],{"s","other"},bindings)
        assert all(i["status_label"]=="Chưa đủ dữ liệu" for i in result["items"])
    assert validate({"items":[valid]},["Em lưu đơn"],["Java"],SOURCES,bindings)["items"][0]["quotes"]==["Em lưu đơn"]


def room():
    r=Room(AsyncMock(),MagicMock(),["sid"])
    r.language="vi"
    r.info={"skills":SKILLS}
    r.sources=SOURCES
    r._turn_cue=CUE
    r._guard_cue=CUE
    return r


def test_semantic_probe_once(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY","unit")
    classify=MagicMock(return_value="OFF_TOPIC")
    monkeypatch.setattr(live_checks,"classify", classify)
    r=room()
    r.last_question=binding(CUE,SKILLS)
    r.last_text="Trong Order.java, bạn tạo đơn thế nào?"
    r.buffers["student"]="Em sẽ đổi màu giao diện"
    assert "hỏi lại trung lập" in asyncio.run(r.check_answer(CUE))
    r.last_question["clarification"]=True
    assert asyncio.run(r.check_answer(CUE))==CUE
    classify.assert_called_once_with(r.last_text,r.buffers["student"],"Java",CODE)


@pytest.mark.parametrize("available",[True,False])
def test_bad_audio_never_sent(monkeypatch,available):
    monkeypatch.setenv("GEMINI_API_KEY","unit")
    voice=MagicMock(return_value=b"safe",side_effect=None if available else TimeoutError)
    monkeypatch.setattr(live_checks,"voice",voice)
    r=room()
    r._held_audio.extend(b"private")
    r._held_text="Bạn làm gì? Tại sao?"
    asyncio.run(r._release_reply())
    assert "Tại sao" not in r.buffers["evi"] and safe_reply(r.buffers["evi"],CUE)
    voice.assert_called_once_with(r.buffers["evi"],"vi")
    if available:
        r.client.send_bytes.assert_awaited_once_with(b"safe")
    else:
        r.client.send_bytes.assert_not_awaited()
        assert r.client.send_json.await_args.args[0]["type"]=="captionOnly"


def test_semantic_and_keyword_share_one_clarification(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY","unit")
    monkeypatch.setattr(live_checks,"classify",lambda *args:"OFF_TOPIC")
    r=room()
    r.last_question=dict(binding(CUE,SKILLS),clarification=True)
    r.buffers["student"]="Em sẽ xử lý giao dịch"
    keyword="deep Java · hỏi lại trung lập về dữ liệu đầu vào dựa trên s (Order.java)."
    assert "hỏi lại trung lập" not in asyncio.run(r.check_answer(keyword))


def test_reuse_only_latest_approved_question(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY","unit")
    voice=MagicMock()
    monkeypatch.setattr(live_checks,"voice",voice)
    r=room()
    r._turn_cue="deep Java · hỏi lại trung lập đúng trọng tâm dựa trên s (Order.java)."
    r.last_text="Trong Order.java bạn tạo đơn thế nào?"
    r.last_audio=b"approved"
    r._held_text="Đáp án là gì? Bạn hiểu chưa?"
    r._held_audio.extend(b"bad")
    asyncio.run(r._release_reply())
    assert r.buffers["evi"]==r.last_text
    r.client.send_bytes.assert_awaited_once_with(b"approved")
    voice.assert_not_called()


def test_readback_rejects_changed_words_and_extra_questions():
    assert live_checks.matches_readback("Order.java làm gì?", "Order Java làm gì?")
    assert not live_checks.matches_readback("Order.java làm gì?", "Order.java làm gì? Vì sao?")
    assert not live_checks.matches_readback("Order.java làm gì?", "Order.java? Làm gì?")


def test_tts_quota_falls_through_to_live(monkeypatch):
    error = live_checks.VoiceProviderError(429,"quota","quota",retryable=True)
    monkeypatch.setattr(live_checks,"voice",MagicMock(side_effect=error))
    read = AsyncMock(return_value=b"pcm")
    monkeypatch.setattr(live_checks,"readback",read)
    assert asyncio.run(live_checks.replacement("Câu hỏi?","vi"))==(b"pcm","readback")
    read.assert_awaited_once_with("Câu hỏi?")


def test_short_spoken_method_name():
    from engine.application.interview.response_guard import name_method
    assert name_method("Trong Order.java, bạn làm gì?",SOURCES["s"])=="Trong hàm create, bạn làm gì?"


def test_rotates_verified_sources_but_keeps_one_typed_citation():
    from engine.application.interview.native import coaching, select_anchors
    sources = {k:dict(file_path=k+".java",snippet=CODE.replace("create",k),line_start=1)
               for k in ("create","update","cancel","extra")}
    sources["duplicate"]=dict(sources["create"])
    card = dict(skill_key="j",skill_name="Java",source_keys=["create"],
                question="Trong create.java, bạn làm gì?")
    prepare_cards([card],{"j":dict(source_keys=list(sources),context_keys=["extra"],
                                   evidence_level="intent_match")},sources,False)
    assert card["source_keys"]==["create"]
    assert "extra" not in card["practice_keys"]
    skill = dict(name="Java",refs=card["practice_keys"],evidence="intent_match")
    native = {k:dict(file=v["file_path"],code=v["snippet"],line=1,sha="sha")
              for k,v in sources.items()}
    skill["anchors"]=select_anchors(skill,native)
    assert len(skill["anchors"])==3
    history=[("phase","deep")]
    used=[]
    for _ in range(3):
        cue=coaching("deep",history,[skill])
        key,=binding(cue,[skill])["source_keys"]
        assert key not in used
        used.append(key)
        history.extend([("source",key),("evi","Bạn xử lý đơn thế nào?"),
                        ("student","Em gọi service để lưu đơn hàng")])
    assert set(used)=={"create","update","cancel"}


def test_probe_retains_prior_source_then_rotates(monkeypatch):
    from engine.application.interview.native import coaching
    r=room()
    r.info={"skills":[dict(name="Java",evidence="intent_match",refs=["s","b"],
                            anchors={"s":{"file":"Order.java"},"b":{"file":"Other.java"}})]}
    r._reply_meta = binding(CUE,r.info["skills"])
    r.limit=600
    r.remember("evi","Trong Order.java, bạn kiểm tra đầu vào thế nào?",0)
    r.buffers["student"]="Em thêm một giao dịch để rollback"
    assert "Order.java" in r.control()
    r.buffers["student"]="Em muốn thay đổi màu giao diện"
    next_cue=r.control()
    assert "Other.java" in next_cue
    monkeypatch.setenv("GEMINI_API_KEY","unit")
    monkeypatch.setattr(live_checks,"classify",lambda *args:"OFF_TOPIC")
    probe=asyncio.run(r.check_answer(next_cue))
    assert binding(probe,r.info["skills"])["source_keys"]==["s"]
    r.history.append(("student",r.buffers["student"]))
    r._reply_meta=binding(probe,r.info["skills"])
    r.remember("evi","Bạn kiểm tra đầu vào thế nào?",1)
    assert "Other.java" in r.control()


def test_bootstrap_and_same_file_are_not_interchangeable():
    assert quality("App.java","public static void main(String[] args) { SpringApplication.run(App.class, args); }")==0
    meta=binding(CUE,SKILLS)
    sources={**SOURCES,"second":dict(file="Order.java",code=CODE.replace("create","cancel"))}
    assert not grounded("Trong Order.java, hàm cancel làm gì?",meta,sources)
    assert grounded("Trong Order.java, hàm create làm gì?",meta,sources)


def test_single_source_moves_on_after_two_questions():
    from engine.application.interview.native import coaching
    skills=[dict(name=n,evidence="intent_match",refs=[n],anchors={n:{"file":n+".java"}})
            for n in ("Java","Spring")]
    history=[("phase","deep")]+[("source","Java"),("evi","Bạn làm gì?"),("student","Em gọi hàm lưu đơn hàng")]*2
    assert coaching("deep",history,skills).startswith("deep Spring ")


def test_rejected_reply_uses_the_question_already_read_aloud(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY","unit")
    monkeypatch.setenv("EVI_LIVE_API_KEY","unit")
    replacement=MagicMock()
    monkeypatch.setattr(live_checks,"replacement",replacement)
    async def read(_):
        return b"ready"
    monkeypatch.setattr(live_checks,"steady_readback",read)
    r=room()
    r._held_text="Bạn làm gì? Tại sao?"
    r._held_audio.extend(b"bad")
    async def turn():
        r._record_reserve(CUE)
        await r._release_reply()
    asyncio.run(turn())
    r.client.send_bytes.assert_awaited_once_with(b"ready")
    assert safe_reply(r.buffers["evi"],CUE)
    replacement.assert_not_called()
