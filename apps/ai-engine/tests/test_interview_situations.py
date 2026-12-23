import asyncio

import pytest

from engine.application.interview import live_checks
from engine.application.interview.practice_quality import prepare_cards
from engine.application.interview.response_guard import grounded
from engine.application.interview.scenarios import (GAP_VI, gap_question, is_situational, lost_accents, names_unknown_file,
                                                    near_duplicate, pool_for,
                                                    strip_source_keys)


@pytest.mark.parametrize("skill", sorted(GAP_VI))
def test_every_gap_question_describes_a_situation(skill):
    question = gap_question(skill)
    assert is_situational(question) and question.rstrip().endswith("?")


def test_near_duplicate_catches_rephrasing_only():
    first = "Token hết hạn khi người dùng đang thao tác thì điều gì xảy ra?"
    assert near_duplicate("Token hết hạn khi người dùng đang thao tác thì điều gì sẽ xảy ra?", [first])
    assert not near_duplicate("Hai người cùng đặt món hàng cuối cùng thì đoạn này xử lý ra sao?", [first])


def test_source_keys_never_reach_a_person():
    text = strip_source_keys("Trong src-1, nhân viên nghỉ việc còn gọi được API không (src-29)?",
                             {"src-1": {"file_path": "a/JwtFilter.java"}})
    assert text == "Trong JwtFilter.java, nhân viên nghỉ việc còn gọi được API không?"


def test_first_verified_voice_wins(monkeypatch):
    async def slow(_):
        await asyncio.sleep(5)
    monkeypatch.setattr(live_checks, "voice", lambda *_: b"wav")
    monkeypatch.setattr(live_checks, "readback", slow)
    assert asyncio.run(live_checks.replacement("Câu hỏi?", "vi")) == (b"wav", "tts")


def test_no_voice_available_falls_back_to_the_browser(monkeypatch):
    async def none(_):
        return None
    def fail(*_):
        raise live_checks.VoiceProviderError(503, "DOWN", "down")
    monkeypatch.setattr(live_checks, "voice", fail)
    monkeypatch.setattr(live_checks, "readback", none)
    assert asyncio.run(live_checks.replacement("Câu hỏi?", "vi")) == (None, "browser")


METHOD = "public String refresh(String token) {\n  if (expired(token)) throw new Expired();\n  return issue(token);\n}"
SOURCES = {"src-1": dict(file_path="TokenService.java", snippet=METHOD),
           "src-2": dict(file_path="compose.yaml", snippet="services:\n  db:\n    image: postgres:15")}


def _prepared(question, keys, name="JWT", level="intent_match", **evidence):
    card = dict(skill_key="k", skill_name=name, source_keys=keys, question=question, evidence_level=level)
    prepare_cards([card], {"k": dict(source_keys=["src-1", "src-2"], evidence_level=level, **evidence)}, SOURCES, False)
    return card


def test_a_grounded_situation_from_the_model_is_kept_even_for_configuration():
    question = "Máy chủ cơ sở dữ liệu bị xóa rồi tạo lại. Với cấu hình trong compose.yaml, dữ liệu cũ có còn không?"
    card = _prepared(question, ["src-2"], "Docker")
    assert card["question"] == question and card["source_keys"] == ["src-2"]


def test_a_plain_lookup_about_configuration_is_replaced():
    question = "Trong compose.yaml, phiên bản của image là gì?"
    assert _prepared(question, ["src-2"], "Docker")["question"] != question


def test_context_code_supports_a_question_only_at_the_lower_level():
    question = "Token của khách vừa hết hạn. Với đoạn mã trong TokenService.java, khách sẽ nhận được gì?"
    assert _prepared(question, ["src-1"], level="technology_only", context_keys=["src-1"])["question"] == question
    assert _prepared(question, ["src-1"], context_keys=["src-1"])["question"] != question


def test_jwt_questions_stay_about_tokens():
    source = dict(file="session.ts", code="export async function decrypt(s) { return await jwtVerify(s, key); }")
    traits = dict(is_bean_config=False, has_params=True, is_http=False, has_downstream=True)
    assert not any("Cơ sở dữ liệu" in q for q in pool_for("JWT", source, traits))


def test_a_failed_reading_is_tried_once_more(monkeypatch):
    results = iter([None, b"pcm"])
    async def readback(_):
        return next(results)
    def fail(*_):
        raise live_checks.VoiceProviderError(429, "QUOTA", "quota")
    monkeypatch.setattr(live_checks, "voice", fail)
    monkeypatch.setattr(live_checks, "readback", readback)
    assert asyncio.run(live_checks.replacement("Câu hỏi?", "vi")) == (b"pcm", "readback")


def test_token_names_the_jwt_topic_in_speech():
    meta = dict(phase="gap", skill="JWT")
    assert grounded("Tài khoản đã khóa nhưng token còn hạn. Bạn chặn thế nào?", meta, {})
    assert not grounded("Bạn chia bảng dữ liệu thế nào?", meta, {})


def test_a_question_may_only_name_the_files_it_cites():
    cited = {"src-1": dict(file_path="src/auth/TokenService.java")}
    assert not names_unknown_file("Với TokenService.java, token hết hạn thì sao?", cited)
    assert names_unknown_file("Với đoạn mã giả định tại TokenFilter.java, token hết hạn thì sao?", {})
    assert not names_unknown_file("Máy chủ Node.js bị đứng, bạn xử lý thế nào?", {})


def test_vietnamese_without_diacritics_is_not_shown():
    assert lost_accents("Khi ung tuyen nhung candidate khong ton tai trong he thong. Mockito se tra ve gia tri gi?")
    assert not lost_accents("Khi ứng tuyển nhưng candidate không tồn tại trong hệ thống, Mockito sẽ trả về giá trị gì?")


def test_a_description_of_code_is_not_a_situation():
    assert not is_situational("Trong OrderProcessingService, phương thức processOrder lưu đơn hàng. Nếu lỗi thì sao?")
    assert not is_situational("LoginController sử dụng @Valid cho yêu cầu. Nếu thiếu trường thì sao?")
    assert not is_situational("Trong tệp retraced.ts, hàm sendAudit nhận request. Thiếu tên thì sao?")
    assert is_situational("Một khách bấm đặt hàng hai lần. Với đoạn mã trong OrderService.java, có mấy đơn được tạo?")


def test_fallback_situations_fit_settings_files_and_repositories():
    traits = dict(is_bean_config=False, has_params=True, is_http=False, has_downstream=False)
    for path in ("compose.yaml", "Dockerfile", "src/main/resources/application.properties"):
        pool = pool_for("Docker", dict(file=path, code="services:"), traits)
        assert "biến cấu hình" in pool[0] and not any("thiếu một trường" in q for q in pool)
    pool = pool_for("JPA/Hibernate", dict(file="ProductRepository.java", code="Product findById(Long id);"), traits)
    assert not any("thiếu một trường" in q for q in pool)


def test_trivia_and_code_reports_are_not_questions():
    from engine.application.interview.scenarios import asks_for_a_name, describes_the_code, quotes_code
    assert asks_for_a_name("Khách thấy dữ liệu cũ. Bạn sẽ thêm decorator nào vào controller?")
    assert asks_for_a_name("Khách gửi link lạ. Mã sẽ lấy giá trị từ những thuộc tính nào của payload?")
    assert describes_the_code("Khách tắt máy. Hàm này đang gọi dispatch(setMyStream()), màn hình ra sao?")
    assert describes_the_code("Hệ thống báo lỗi vì chưa có logic kiểm tra trùng. Bạn sửa ở đâu?")
    for good in ("Token vừa đổi hạn lên 24 giờ. Nếu một người đang dùng token cũ, JwtTokenService.java xử lý ra sao?",
                 "Khách bấm gửi hai lần. Đoạn mã trong OrderService.java sẽ xử lý lần thứ hai ra sao?",
                 "Một nhân viên vừa nghỉ việc nhưng token vẫn còn hạn. Với JwtFilter.java, họ còn gọi được API không?"):
        assert not asks_for_a_name(good) and not describes_the_code(good)
    assert quotes_code("if (user == null)", ["  if (user == null) {\n return; }"])
    assert not quotes_code("if (order == null)", ["if (user == null) {"]) and not quotes_code("", ["x"])

    from engine.application.interview.scenarios import hands_over_the_fix
    assert hands_over_the_fix("Nếu bạn thêm một danh sách đen vào Redis, bạn sẽ đổi phương thức nào?")
    assert not hands_over_the_fix("Token vẫn còn hạn. Người đó còn gọi được API không? Bạn sẽ sửa ở đâu?")
