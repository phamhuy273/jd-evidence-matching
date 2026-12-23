"""Regression coverage of complete ANSWER -> review -> next card transitions."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from engine.application.interview import agent, assessment, criteria, practice_summary

SKILL = dict(skillKey="rest", skillName="REST API")
CARD = dict(id="initial", skill_key="rest", skill_name="REST API",
            question="Thiếu name thì @RequestParam(defaultValue='World') đặt giá trị nào và vì sao?",
            source_keys=["src"], evidence_level="intent_match", limitations="")
SRC = dict(src=dict(file_path="Controller.java", line_start=15, line_end=18,
                    snippet='@RequestParam(defaultValue="World")', origin="INITIAL_HIT"))


@pytest.fixture
def session(monkeypatch):
    monkeypatch.setenv("EVI_PRACTICE_ASSESSMENT_ENABLED", "true")
    scope = SimpleNamespace(session_id="s", mode="STUDENT", practice_mode="GUIDED",
                            duration_minutes=5, selected_skill_keys=["rest"], skills_snapshot=[SKILL],
                            language="vi", skill_by_key=lambda key: SKILL if key == "rest" else None)
    cards = [dict(CARD)]
    frozen = {"initial": criteria.build_and_validate_criteria(CARD, SKILL, SRC)}
    reviews = []
    hints = set()
    monkeypatch.setattr(agent, "_load_session_cards_summary", lambda *_: cards)
    monkeypatch.setattr(agent, "_load_session_sources_map", lambda *_: deepcopy(SRC))
    monkeypatch.setattr(agent, "_hint_used_on_card", lambda cur,sid,cid: cid in hints)
    monkeypatch.setattr(criteria, "load_card_criteria", lambda cur,sid,cid: deepcopy(frozen.get(cid)))
    monkeypatch.setattr(criteria, "save_card_criteria", lambda cur,sid,cid,data: frozen.update({cid:data}))
    monkeypatch.setattr(assessment, "save_turn_review", lambda *args: reviews.append(args[-1]))

    class Cursor:
        def execute(self, sql, params):
            if "INSERT INTO interview_cards" in sql:
                cards.append(dict(CARD, id=str(len(cards)), question=params[4],
                                  parent_card_id=params[11], origin_turn_kind=params[12]))

        def fetchone(self):
            return (len(cards)-1,)

    def answer(level, text, same=False, missing=""):
        cid = cards[-1]["id"]
        def model(prompt, *_):
            obs = dict(concept_id=frozen[cid]["concepts"][0]["conceptId"], proposed_level=level,
                       answer_evidence=text, correct_part="Giá trị đúng" if level=="UNDERSTOOD" else "",
                       missing_part=missing, same_contradiction=same, source_keys=["src"],
                       contradiction="Sai cơ chế" if level=="MISCONCEPTION" else "")
            return dict(action="finish", cards=[dict(CARD, question="New topic?")],
                        concept_observations=[obs]), {}
        return agent.run_turn(Cursor(), scope, "turn-"+cid, "ANSWER",
                              dict(cardId=cid, answer=text), llm_fn=model)
    return SimpleNamespace(cards=cards, scope=scope, answer=answer, frozen=frozen, reviews=reviews, hints=hints)


@pytest.mark.parametrize("same,expected", [(True,"MISCONCEPTION"), (False,"INSUFFICIENT")])
def test_only_same_confirmed_mistake_can_trigger_retest(session, same, expected):
    first = session.answer("MISCONCEPTION", "Luôn lỗi 400")
    assert first["approved_question"] != "New topic?"
    assert session.cards[1]["parent_card_id"] == "initial"
    assert session.cards[1]["origin_turn_kind"] == "CLARIFY"
    assert session.frozen["1"]["concepts"] == session.frozen["initial"]["concepts"]
    assert session.reviews[0]["concepts"][0]["contradiction"] is None
    session.answer("MISCONCEPTION", "Vẫn lỗi 400" if same else "Lỗi 500", same)
    assert session.reviews[1]["concepts"][0]["level"] == expected
    assert session.cards[-1]["origin_turn_kind"] != "CLARIFY"
    if same:
        assert session.frozen["2"]["followup"]["action"] == "RETEST_CONCEPT"


def test_partial_cannot_loop_or_be_mistaken_for_confirmed_error(session):
    session.answer("UNDERSTOOD", "World", missing="Còn thiếu lý do")
    assert session.reviews[0]["concepts"][0]["level"] == "PARTIAL"
    session.answer("MISCONCEPTION", "Lỗi 400", True)
    assert session.reviews[-1]["concepts"][0]["level"] == "INSUFFICIENT"
    assert session.cards[-1]["question"] == "New topic?"


def test_mock_moves_on_without_revealing_a_wrong_answer(session):
    session.scope.practice_mode = "MOCK"
    out = session.answer("MISCONCEPTION", "Lỗi 400")
    # The mistake is kept for the final report while the student only sees the next question.
    assert session.reviews[0]["concepts"][0]["possibleContradiction"] == "Sai cơ chế"
    assert "review" not in out["payload_json"]["result"]
    assert out["approved_question"] == "New topic?"
    assert session.cards[-1]["parent_card_id"] is None
    assert session.cards[-1]["origin_turn_kind"] == "ANSWER"


def test_hint_is_preserved_on_clarification(session):
    session.hints.add("initial")
    session.answer("PARTIAL", "World")
    session.answer("UNDERSTOOD", "World vì defaultValue")
    assert session.reviews[-1]["concepts"][0]["support"] == "GUIDED_HINT"
    assert session.frozen["2"]["followup"]["action"] == "ADVANCE_EXAMPLE"


def test_empty_notes_are_not_contradictions(session):
    frozen = session.frozen["initial"]
    obs = dict(concept_id=frozen["concepts"][0]["conceptId"], proposed_level="UNDERSTOOD",
               answer_evidence="World", correct_part="Đúng", missing_part="Không có.",
               contradiction="Không có.", source_keys=["src"])
    review = assessment.evaluate_turn_answer("World vì defaultValue", frozen, [obs], valid_sources={"src"})
    assert review["concepts"][0]["level"] == "UNDERSTOOD"


@pytest.mark.parametrize("question, expected", [
    ("Giá trị nào và vì sao?", "PARTIAL"),
    ("Giá trị nào và nhờ đâu?", "PARTIAL"),
    ("Giá trị nào?", "UNDERSTOOD"),
])
def test_short_value_only_when_explanation_requested(question, expected):
    frozen = criteria.build_and_validate_criteria(dict(CARD, question=question), SKILL, SRC)
    obs = dict(concept_id=frozen["concepts"][0]["conceptId"], proposed_level="UNDERSTOOD",
               answer_evidence="World", correct_part="Đúng giá trị", source_keys=["src"])
    review = assessment.evaluate_turn_answer("World.", frozen, [obs], valid_sources={"src"})
    assert review["concepts"][0]["level"] == expected


@pytest.mark.parametrize("change", [dict(answer_evidence="World lỗi 400"), dict(concept_id="other"),
                                     dict(source_keys=["foreign"])])
def test_malformed_model_evidence_is_not_graded(session, change):
    frozen = session.frozen["initial"]
    obs = dict(concept_id=frozen["concepts"][0]["conceptId"], proposed_level="UNDERSTOOD",
               answer_evidence="World", correct_part="Đúng", source_keys=["src"])
    result = assessment.evaluate_turn_answer("World vì defaultValue", frozen, [obs | change], valid_sources={"src"})
    assert result["reviewStatus"] == "UNAVAILABLE"


def test_criteria_reject_duplicate_and_empty_items():
    concept = dict(title="RequestParam", concept_id="param", expected_core_points=["World"])
    raw = {"concepts":[concept,dict(concept,title="Other"),dict(concept,concept_id="bad",expected_core_points="text")]}
    frozen = criteria.build_and_validate_criteria(CARD, SKILL, SRC, raw)
    assert [c["conceptId"] for c in frozen["concepts"]] == ["param"]
    assert not frozen["concepts"][0]["canConfirmMisconception"]


def test_summary_does_not_merge_identical_ids_from_different_skills():
    cards = [CARD, dict(CARD, id="other", skill_key="jwt", skill_name="JWT", source_keys=["jwt"])]
    reviews = [dict(answeredCardId=card["id"], reviewStatus="READY", concepts=[
        dict(conceptId="core", level=level, sourceKeys=["src","jwt"])])
        for card,level in zip(cards, ["INSUFFICIENT", "UNDERSTOOD"])]
    result = practice_summary.build_practice_summary(reviews, cards, {"src":{}, "jwt":{}})
    assert [c["sourceKeys"] for c in result["concepts"]] == [["src"], ["jwt"]]
    assert not any(c["selfCorrected"] for c in result["concepts"])


def test_no_curated_rubric_from_incidental_keyword():
    card = dict(CARD, skill_name="JWT", question="Thời hạn được tính từ mốc nào?")
    sources = dict(src=dict(SRC["src"], snippet="setExpiration(expiration).signWith(key)"))
    frozen = criteria.build_and_validate_criteria(card, {}, sources)
    assert frozen["concepts"][0]["conceptId"] != "jwt.sign_vs_encrypt"
    assert not frozen["concepts"][0]["canConfirmMisconception"]
