"""Deterministic rule verification & per-turn concept assessment (Milestone E8.6d).

Never computes numeric scores, percentages, or BGE-M3 similarity judgments.
Applies rules over grounded model observations bound to frozen per-card criteria.
"""

import json
import re
from typing import Any

from engine.application.interview.rubric import (
    LEVEL_LABELS,
    LEVELS,
    RUBRIC_VERSION,
    SUPPORT_LABELS,
    is_experience_gap_only,
    is_self_reported_unknown,
)

ASSESSMENT_VERSION = "e8.6-v2"


_PROPOSAL = re.compile(
    r"^(?:dạ,?\s+)?(?:(?:theo|nếu là)\s+(?:em|mình|tôi),?\s+(?:thì\s+)?)?(?:em|mình|tôi|nhóm em|chúng em)?\s*"
    r"(?:sẽ|nên|đề xuất|muốn|cần)\s+\w+|^i(?:\s+would|\s+will|'d)\b", re.I)


def is_proposal(quote: str) -> bool:
    """A plan to change the code says nothing about what the student thinks the code does today."""
    return bool(_PROPOSAL.search((quote or "").strip()))


def _optional_note(value: Any) -> str:
    text = str(value or "").strip()[:320]
    if text.casefold().rstrip(".! ") in {"không có", "khong co", "none", "null", "n/a", "-"}:
        return ""
    return text


def _ground_excerpt(excerpt: str, answer_text: str) -> str:
    """Ensure answer_evidence actually appears in the student's confirmed answer."""
    ans = (answer_text or "").strip()
    ex = (excerpt or "").strip()
    if not ans:
        return ""
    match = re.search(re.escape(ex), ans, re.IGNORECASE) if ex else None
    return match.group()[:240] if match else ""


def evaluate_turn_answer(
    answer_text: str,
    criteria: dict[str, Any],
    raw_observations: Any = None,
    *,
    valid_sources: set[str] | None = None,
    support_level: str = "INDEPENDENT",
    prior_clarify_count: int = 0,
    technical_error: bool = False,
    transcript_uncertain: bool = False,
) -> dict[str, Any]:
    """Evaluate a student's confirmed answer against frozen card criteria."""
    answered_card_id = criteria.get("cardId")
    answer_turn_id = criteria.get("answerTurnId")
    concepts_spec = list(criteria.get("concepts") or [])
    evidence_level = str(criteria.get("evidenceLevel") or "none")
    allowed_sources = set(valid_sources or set())

    if technical_error:
        return {
            "answeredCardId": answered_card_id,
            "answerTurnId": answer_turn_id,
            "criteriaVersion": criteria.get("criteriaVersion", "e8.6-v1"),
            "evaluatorVersion": ASSESSMENT_VERSION,
            "rubricVersion": RUBRIC_VERSION,
            "reviewStatus": "UNAVAILABLE",
            "reasonCode": "TECHNICAL_UNAVAILABLE",
            "message": "Chưa nhận xét được lượt này do hệ thống tạm gián đoạn.",
            "concepts": [],
        }

    clean_ans = (answer_text or "").strip()
    primary = concepts_spec[0] if concepts_spec else {
        "conceptId": f"{criteria.get('skillKey', 'skill')}.core",
        "title": criteria.get("skillName", "Kỹ năng"),
        "clarifyPrompt": "Bạn có thể giải thích chi tiết hơn lý do hoặc luồng thực thi không?",
        "canConfirmMisconception": False,
        "sourceKeys": [],
    }

    if not clean_ans or transcript_uncertain:
        reason = "TRANSCRIPT_UNCERTAIN" if transcript_uncertain else "UNANSWERED"
        return {
            "answeredCardId": answered_card_id,
            "answerTurnId": answer_turn_id,
            "criteriaVersion": criteria.get("criteriaVersion", "e8.6-v1"),
            "evaluatorVersion": ASSESSMENT_VERSION,
            "rubricVersion": RUBRIC_VERSION,
            "reviewStatus": "READY",
            "reasonCode": reason,
            "concepts": [
                {
                    "conceptId": primary["conceptId"],
                    "title": primary["title"],
                    "skillName": criteria.get("skillName"),
                    "answerEvidence": clean_ans[:180],
                    "correctPart": "",
                    "missingPart": "Chưa có câu trả lời xác nhận rõ ràng cho ý này.",
                    "contradiction": None,
                    "sourceKeys": [k for k in (primary.get("sourceKeys") or []) if k in allowed_sources],
                    "support": "UNSUPPORTED",
                    "supportLabel": SUPPORT_LABELS["UNSUPPORTED"],
                    "evidenceLevel": evidence_level,
                    "level": "INSUFFICIENT",
                    "displayLabel": LEVEL_LABELS["INSUFFICIENT"],
                    "reasonCode": reason,
                    "nextAction": "CLARIFY",
                    "nextQuestion": primary.get("clarifyPrompt") or "Bạn hãy diễn đạt lại câu trả lời cho ý này nhé?",
                }
            ],
        }

    if is_self_reported_unknown(clean_ans):
        return {
            "answeredCardId": answered_card_id,
            "answerTurnId": answer_turn_id,
            "criteriaVersion": criteria.get("criteriaVersion", "e8.6-v1"),
            "evaluatorVersion": ASSESSMENT_VERSION,
            "rubricVersion": RUBRIC_VERSION,
            "reviewStatus": "READY",
            "reasonCode": "SELF_REPORTED_UNKNOWN",
            "concepts": [
                {
                    "conceptId": primary["conceptId"],
                    "title": primary["title"],
                    "skillName": criteria.get("skillName"),
                    "answerEvidence": clean_ans[:180],
                    "correctPart": "",
                    "missingPart": f"Chưa nắm phần kiến thức về {primary['title']}.",
                    "contradiction": None,
                    "sourceKeys": [k for k in (primary.get("sourceKeys") or []) if k in allowed_sources],
                    "support": support_level,
                    "supportLabel": SUPPORT_LABELS.get(support_level, SUPPORT_LABELS["INDEPENDENT"]),
                    "evidenceLevel": evidence_level,
                    "level": "PARTIAL",
                    "displayLabel": f"Cần học từ đầu về {primary['title']}",
                    "reasonCode": "SELF_REPORTED_UNKNOWN",
                    "nextAction": "PRACTICE_CONCEPT",
                    "nextQuestion": "",
                }
            ],
        }

    if is_experience_gap_only(clean_ans):
        return {
            "answeredCardId": answered_card_id,
            "answerTurnId": answer_turn_id,
            "criteriaVersion": criteria.get("criteriaVersion", "e8.6-v1"),
            "evaluatorVersion": ASSESSMENT_VERSION,
            "rubricVersion": RUBRIC_VERSION,
            "reviewStatus": "READY",
            "reasonCode": "EXPERIENCE_GAP_ONLY",
            "concepts": [
                {
                    "conceptId": primary["conceptId"],
                    "title": primary["title"],
                    "skillName": criteria.get("skillName"),
                    "answerEvidence": clean_ans[:180],
                    "correctPart": "",
                    "missingPart": "Ứng viên ghi nhận chưa có trải nghiệm thực tế ở phần này (không kết luận sai kiến thức).",
                    "contradiction": None,
                    "sourceKeys": [],
                    "support": support_level,
                    "supportLabel": SUPPORT_LABELS.get(support_level, SUPPORT_LABELS["INDEPENDENT"]),
                    "evidenceLevel": evidence_level,
                    "level": "INSUFFICIENT",
                    "displayLabel": LEVEL_LABELS["INSUFFICIENT"],
                    "reasonCode": "EXPERIENCE_GAP_ONLY",
                    "nextAction": "SHIFT_CONCEPTUAL",
                    "nextQuestion": "",
                }
            ],
        }

    obs_by_id: dict[str, dict[str, Any]] = {}
    ambiguous = set()
    if isinstance(raw_observations, list):
        for obs in raw_observations:
            if isinstance(obs, dict) and obs.get("concept_id"):
                key = str(obs["concept_id"]).strip()
                if key in obs_by_id:
                    ambiguous.add(key)
                obs_by_id[key] = obs

    evaluated: list[dict[str, Any]] = []
    for spec in concepts_spec:
        cid = spec["conceptId"]
        obs = obs_by_id.get(cid)
        if obs is None or cid in ambiguous:
            continue

        proposed_level = str(obs.get("proposed_level") or "INSUFFICIENT").strip().upper()
        if proposed_level not in LEVELS:
            proposed_level = "INSUFFICIENT"

        answer_ev = _ground_excerpt(str(obs.get("answer_evidence") or ""), clean_ans)
        correct_part = _optional_note(obs.get("correct_part"))
        missing_part = _optional_note(obs.get("missing_part"))
        contradiction = _optional_note(obs.get("contradiction")) or None
        if contradiction and is_proposal(answer_ev):
            contradiction = None
            if proposed_level == "MISCONCEPTION":
                proposed_level = "PARTIAL"
                missing_part = missing_part or "Cần nói rõ đoạn mã hiện tại phản ứng ra sao trước khi đề xuất cách sửa."
        bound = allowed_sources.intersection(spec.get("sourceKeys") or [])
        cited = obs.get("source_keys") or []
        raw_skeys = [k for k in cited if isinstance(k, str) and k in bound]
        if not cited and len(bound) == 1:
            raw_skeys = sorted(bound)
        if cited and not raw_skeys:
            continue
        if not answer_ev and not spec.get("canConfirmMisconception") and proposed_level == "MISCONCEPTION":
            correct_part = missing_part = ""
        elif not answer_ev:
            continue

        reason_code: str | None = None
        # An unconfirmed conflict is reported as a point to review, never as a verdict.
        possible = contradiction if answer_ev else None
        next_action = "NEXT_TOPIC"
        next_question = ""

        if proposed_level == "MISCONCEPTION" or contradiction:
            if (not contradiction or not spec.get("canConfirmMisconception")
                    or (spec.get("knowledgeBasis") == "OBSERVED_CODE" and not raw_skeys)):
                # Never mark MISCONCEPTION without verified code/curated grounding.
                level = "INSUFFICIENT"
                reason_code = "MISSING_EVIDENCE"
                contradiction = None
                next_action = "CLARIFY"
                next_question = str(obs.get("clarify_question") or "").strip()[:260] or spec.get("clarifyPrompt") or ""
            elif int(prior_clarify_count) < 1:
                # Neutral clarify-once rule before concluding misconception.
                level = "INSUFFICIENT"
                reason_code = "NEEDS_CLARIFICATION"
                contradiction = None
                missing_part = "Cần làm rõ cách bạn đi đến kết luận này."
                next_action = "CLARIFY"
                next_question = str(obs.get("clarify_question") or "").strip()[:260] or spec.get("clarifyPrompt", "")
            elif criteria.get("followup") and obs.get("same_contradiction") is not True:
                level = "INSUFFICIENT"
                reason_code = "CONFLICTING_SIGNALS"
                contradiction = None
                next_action = "NEXT_TOPIC"
            else:
                level = "MISCONCEPTION"
                next_action = "RETEST_CONCEPT"
                next_question = spec.get("clarifyPrompt") or ""
        elif proposed_level == "UNDERSTOOD":
            # A lone predicted value does not explain why it occurs. Do not
            # impose a minimum length on direct factual questions.
            if (criteria.get("requiresExplanation") and len(concepts_spec) == 1
                    and re.fullmatch(r"[\w.-]+[.!?]?", clean_ans.strip(" '\"‘’“”`"))):
                missing_part = missing_part or "Câu hỏi còn yêu cầu giải thích lý do."
            if missing_part or not correct_part:
                # A judged-correct answer with a verified quote is not "no data" when only the note is absent.
                level = "PARTIAL" if correct_part or not missing_part else "INSUFFICIENT"
                missing_part = missing_part or "Cần giải thích rõ thêm cơ chế liên quan đến mã nguồn."
                next_action = "CLARIFY"
            else:
                level = "UNDERSTOOD"
                next_action = "ADVANCE_EXAMPLE" if support_level == "GUIDED_HINT" else "NEXT_TOPIC"
        elif proposed_level == "PARTIAL":
            level = "PARTIAL"
            missing_part = missing_part or "Chưa nêu đủ cơ chế giải thích cho câu hỏi."
            next_action = "CLARIFY"
        else:
            level = "INSUFFICIENT"
            next_action = "CLARIFY"

        display_label = LEVEL_LABELS[level]
        if level == "UNDERSTOOD" and support_level == "GUIDED_HINT":
            display_label = "Đã hiểu sau gợi ý"

        evaluated.append(
            {
                "conceptId": cid,
                "title": spec["title"],
                "skillName": criteria.get("skillName"),
                "answerEvidence": answer_ev,
                "correctPart": correct_part,
                "missingPart": missing_part,
                "contradiction": contradiction,
                "possibleContradiction": possible if level != "MISCONCEPTION" else None,
                "sourceKeys": raw_skeys,
                "support": support_level,
                "supportLabel": SUPPORT_LABELS.get(support_level, SUPPORT_LABELS["INDEPENDENT"]),
                "evidenceLevel": evidence_level,
                "level": level,
                "displayLabel": display_label,
                "reasonCode": reason_code,
                "nextAction": next_action,
                "nextQuestion": next_question,
            }
        )

    if not evaluated:
        return evaluate_turn_answer(answer_text, criteria, technical_error=True)

    return {
        "answeredCardId": answered_card_id,
        "answerTurnId": answer_turn_id,
        "criteriaVersion": criteria.get("criteriaVersion", "e8.6-v1"),
        "evaluatorVersion": ASSESSMENT_VERSION,
        "rubricVersion": RUBRIC_VERSION,
        "reviewStatus": "READY",
        "reasonCode": None,
        "concepts": evaluated,
    }


def to_legacy_feedback(review: dict[str, Any]) -> dict[str, Any]:
    """Derive E8-compatible feedback dict from a concept review without numeric scoring."""
    if review.get("reviewStatus") == "UNAVAILABLE":
        return {
            "status": "UNAVAILABLE",
            "reason_code": review.get("reasonCode") or "TECHNICAL_UNAVAILABLE",
            "clear_points": [],
            "code_verified": [],
            "gaps": [],
            "practice_tip": review.get("message") or "Chưa nhận xét được lượt này do hệ thống tạm gián đoạn.",
            "source_keys": [],
            "answered_card_id": review.get("answeredCardId"),
        }
    concepts = list(review.get("concepts") or [])
    clear_points = [c["correctPart"] for c in concepts if c.get("correctPart")][:4]
    gaps = [c["contradiction"] or c["missingPart"] for c in concepts if (c.get("contradiction") or c.get("missingPart"))][:4]
    skeys = list(dict.fromkeys(k for c in concepts for k in (c.get("sourceKeys") or [])))
    code_verified = (
        [f"Đã đối chiếu {c['title']} với mã nguồn." for c in concepts if c.get("sourceKeys") and c.get("level") == "UNDERSTOOD"]
        if skeys
        else []
    )
    next_q = next((c.get("nextQuestion") for c in concepts if c.get("nextQuestion")), "")
    return {
        "status": "READY",
        "clear_points": clear_points,
        "code_verified": code_verified[:4],
        "gaps": gaps,
        "practice_tip": next_q,
        "source_keys": skeys,
        "answered_card_id": review.get("answeredCardId"),
    }


def save_turn_review(
    cur,
    session_id: str,
    answer_turn_id: str,
    answered_card_id: str | None,
    review: dict[str, Any],
) -> None:
    """Store one concept review per confirmed ANSWER turn. A finished review is never overwritten."""
    if not hasattr(cur, "execute"):
        return
    cur.execute(
        """
        INSERT INTO practice_turn_reviews
            (session_id, answer_turn_id, answered_card_id, criteria_version, evaluator_version, review_status, review_json)
        VALUES (%s::uuid, %s::uuid, %s::uuid, %s, %s, %s, %s::jsonb)
        ON CONFLICT (answer_turn_id) DO UPDATE
        SET criteria_version = EXCLUDED.criteria_version, evaluator_version = EXCLUDED.evaluator_version,
            review_status = EXCLUDED.review_status, review_json = EXCLUDED.review_json
        WHERE practice_turn_reviews.review_status <> 'READY'
        """,
        (
            session_id,
            answer_turn_id,
            answered_card_id,
            review.get("criteriaVersion", "e8.6-v1"),
            review.get("evaluatorVersion", ASSESSMENT_VERSION),
            review.get("reviewStatus", "READY"),
            json.dumps(review, ensure_ascii=False),
        ),
    )
