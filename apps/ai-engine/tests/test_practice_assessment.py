"""Unit tests for E8.6a–e concept assessment rubric, criteria validation, rules & summary."""

import pytest
from engine.application.interview.assessment import evaluate_turn_answer, to_legacy_feedback
from engine.application.interview.criteria import build_and_validate_criteria
from engine.application.interview.practice_summary import build_practice_summary
from engine.application.interview.rubric import find_forbidden_score_fields


def _spring_card():
    card = {
        "skill_key": "rev-3-0",
        "skill_name": "REST API",
        "question": "Với @RequestParam(defaultValue = \"World\"), khi GET /greeting không có name thì tham số nhận giá trị nào và vì sao?",
        "evidence_level": "intent_match",
        "source_keys": ["src-1"],
    }
    sources = {
        "src-1": {
            "source_key": "src-1",
            "file_path": "complete/src/main/java/com/example/restservice/GreetingController.java",
            "line_start": 15,
            "line_end": 18,
            "snippet": '@GetMapping("/greeting")\npublic Greeting greeting(@RequestParam(defaultValue = "World") String name)',
        }
    }
    skill = {"skillKey": "rev-3-0", "skillName": "REST API", "importance": "MANDATORY", "originalContext": "REST endpoint"}
    criteria = build_and_validate_criteria(card, skill, sources)
    criteria["cardId"] = "card-1"
    return criteria, sources


def test_e86a_golden_cases_cover_understood_partial_unknown_clarify_and_misconception():
    criteria, _ = _spring_card()
    cid = criteria["concepts"][0]["conceptId"]

    # Case 1: Correct core explanation -> UNDERSTOOD
    r1 = evaluate_turn_answer(
        "World vì annotation defaultValue đặt giá trị mặc định khi thiếu tham số name.",
        criteria,
        [{"concept_id": cid, "proposed_level": "UNDERSTOOD", "answer_evidence": "World vì annotation defaultValue", "correct_part": "Nêu đúng giá trị World và vai trò defaultValue", "source_keys": ["src-1"]}],
        valid_sources={"src-1"},
    )
    assert r1["concepts"][0]["level"] == "UNDERSTOOD"
    assert find_forbidden_score_fields(r1) == []

    # Case 2: Only value "World." without mechanism -> PARTIAL
    r2 = evaluate_turn_answer(
        "World.",
        criteria,
        [{"concept_id": cid, "proposed_level": "PARTIAL", "answer_evidence": "World.", "correct_part": "Dự đoán đúng giá trị World", "missing_part": "Chưa giải thích vai trò defaultValue"}],
        valid_sources={"src-1"},
    )
    assert r2["concepts"][0]["level"] == "PARTIAL"

    # Case 3: Self-reported unknown -> SELF_REPORTED_UNKNOWN (never MISCONCEPTION)
    r3 = evaluate_turn_answer("Em chưa biết defaultValue.", criteria, valid_sources={"src-1"})
    assert r3["concepts"][0]["reasonCode"] == "SELF_REPORTED_UNKNOWN"
    assert r3["concepts"][0]["level"] == "PARTIAL"
    assert "Cần học từ đầu" in r3["concepts"][0]["displayLabel"]

    # Case 4: Contradiction on first attempt -> neutral clarify, NOT MISCONCEPTION yet
    r4 = evaluate_turn_answer(
        "Chắc là lỗi 400 vì thiếu name.",
        criteria,
        [{"concept_id": cid, "proposed_level": "MISCONCEPTION", "answer_evidence": "lỗi 400", "contradiction": "Cho rằng luôn báo lỗi"}],
        valid_sources={"src-1"},
        prior_clarify_count=0,
    )
    assert r4["concepts"][0]["level"] == "INSUFFICIENT"
    assert r4["concepts"][0]["nextAction"] == "CLARIFY"

    # Case 5: Confirmed contradiction AFTER neutral clarify -> MISCONCEPTION
    r5 = evaluate_turn_answer(
        "Luôn lỗi 400 khi thiếu name dù có defaultValue.",
        criteria,
        [{"concept_id": cid, "proposed_level": "MISCONCEPTION", "answer_evidence": "Luôn lỗi 400", "contradiction": "Khẳng định sai tác dụng defaultValue"}],
        valid_sources={"src-1"},
        prior_clarify_count=1,
    )
    assert r5["concepts"][0]["level"] == "MISCONCEPTION"


def test_e86a_experience_gap_transcript_uncertain_hint_and_technical_unavailable():
    criteria, _ = _spring_card()
    cid = criteria["concepts"][0]["conceptId"]

    exp_gap = evaluate_turn_answer("Em chưa làm phần này ở dự án trước.", criteria, valid_sources={"src-1"})
    assert exp_gap["concepts"][0]["level"] == "INSUFFICIENT"
    assert exp_gap["concepts"][0]["reasonCode"] == "EXPERIENCE_GAP_ONLY"

    uncertain = evaluate_turn_answer("World nhưng máy chép thành Word.", criteria, valid_sources={"src-1"}, transcript_uncertain=True)
    assert uncertain["concepts"][0]["level"] == "INSUFFICIENT"
    assert uncertain["concepts"][0]["reasonCode"] == "TRANSCRIPT_UNCERTAIN"

    guided_ok = evaluate_turn_answer(
        "World nhờ defaultValue.",
        criteria,
        [{"concept_id": cid, "proposed_level": "UNDERSTOOD", "answer_evidence": "World nhờ defaultValue", "correct_part": "Giải thích đúng sau gợi ý", "source_keys": ["src-1"]}],
        valid_sources={"src-1"},
        support_level="GUIDED_HINT",
    )
    assert guided_ok["concepts"][0]["level"] == "UNDERSTOOD"
    assert guided_ok["concepts"][0]["support"] == "GUIDED_HINT"
    assert "sau gợi ý" in guided_ok["concepts"][0]["displayLabel"]

    unavail = evaluate_turn_answer("World.", criteria, technical_error=True)
    assert unavail["reviewStatus"] == "UNAVAILABLE"
    assert to_legacy_feedback(unavail)["status"] == "UNAVAILABLE"


def test_e86b_hypothetical_or_missing_evidence_cannot_confirm_misconception():
    card = {
        "skill_key": "rev-3-9",
        "skill_name": "Redis",
        "question": "Giả sử dùng Redis cache, chiến lược eviction nào phù hợp?",
        "evidence_level": "none",
        "source_keys": [],
    }
    criteria = build_and_validate_criteria(
        card,
        {"skillKey": "rev-3-9", "skillName": "Redis"},
        {},
        raw_criteria={"concepts": [{"title": "Redis eviction", "knowledge_basis": "HYPOTHETICAL"}]},
    )
    assert criteria["concepts"][0]["canConfirmMisconception"] is False
    cid = criteria["concepts"][0]["conceptId"]

    res = evaluate_turn_answer(
        "LRU",
        criteria,
        [{"concept_id": cid, "proposed_level": "MISCONCEPTION", "contradiction": "Model đoán sai"}],
        prior_clarify_count=1,
    )
    assert res["concepts"][0]["level"] == "INSUFFICIENT"
    assert res["concepts"][0]["contradiction"] is None


def test_e86e_summary_preserves_self_correction_conflicts_and_zero_scores():
    criteria, sources = _spring_card()
    cid = criteria["concepts"][0]["conceptId"]
    cards = [
        {"id": "c1", "skill_key": "rev-3-0", "skill_name": "REST API", "question": "Q1", "evidence_level": "intent_match", "source_keys": ["src-1"]},
        {"id": "c2", "origin_turn_kind": "CLARIFY", "skill_key": "rev-3-0", "skill_name": "REST API", "question": "Q2", "evidence_level": "intent_match", "source_keys": ["src-1"]},
    ]
    reviews = [
        {
            "answer_turn_id": "t1",
            "answered_card_id": "c1",
            "review_status": "READY",
            "review_json": {
                "concepts": [
                    {
                        "conceptId": cid, "title": "Default @RequestParam", "skillName": "REST API",
                        "level": "INSUFFICIENT", "support": "INDEPENDENT", "evidenceLevel": "intent_match",
                        "answerEvidence": "Chắc lỗi", "correctPart": "", "missingPart": "Cần làm rõ",
                        "sourceKeys": ["src-1"],
                    }
                ]
            },
        },
        {
            "answer_turn_id": "t2",
            "answered_card_id": "c2",
            "review_status": "READY",
            "review_json": {
                "concepts": [
                    {
                        "conceptId": cid, "title": "Default @RequestParam", "skillName": "REST API",
                        "level": "UNDERSTOOD", "support": "INDEPENDENT", "evidenceLevel": "intent_match",
                        "answerEvidence": "Nhận World nhờ defaultValue", "correctPart": "Tự sửa đúng cơ chế",
                        "missingPart": "", "sourceKeys": ["src-1"],
                    }
                ]
            },
        },
    ]
    summary = build_practice_summary(reviews, cards, sources)
    assert summary["concepts"][0]["selfCorrected"] is True
    assert summary["concepts"][0]["support"] == "SELF_CORRECTED"
    assert "tự sửa" in summary["concepts"][0]["journey"]
    assert find_forbidden_score_fields(summary) == []

    empty = build_practice_summary([{"review_status": "UNAVAILABLE"}], cards, sources)
    assert empty["concepts"] == []
    assert empty["items"] == []


@pytest.mark.parametrize("quote,proposal",[("Em sẽ gán đường dẫn mặc định là trang chủ.",True),("Nên thêm kiểm tra null.",True),
    ("Theo em khi khóa tài khoản thì token bị hủy ngay.",False),("Token sẽ tự hết hiệu lực khi đóng trình duyệt.",False)])
def test_a_proposed_fix_is_not_a_wrong_claim_about_the_code(quote,proposal):
    from engine.application.interview.assessment import is_proposal
    assert is_proposal(quote) == proposal


def test_titles_without_accents_are_replaced_and_english_ones_kept():
    from engine.application.interview.criteria import _bare_vietnamese
    assert _bare_vietnamese("Xu ly loi xac thuc du lieu")
    assert not _bare_vietnamese("Spring Argument Resolver") and not _bare_vietnamese("Xử lý lỗi xác thực")
