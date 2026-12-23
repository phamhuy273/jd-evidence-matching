"""Rule-based cross-turn concept summary builder for Evi Student Practice (Milestone E8.6e).

Preserves every concept's chronological journey without averaging, voting across unrelated
questions, or converting levels into numeric scores.
"""

from typing import Any

from engine.application.interview.rubric import LEVEL_LABELS, SUPPORT_LABELS


def _headline(concepts: list[dict[str, Any]]) -> str:
    """Name what went well and what to look at first, straight from the verified reviews."""
    good = [c["title"] for c in concepts if c["level"] == "UNDERSTOOD"]
    weak = [c["title"] for c in concepts if c["possibleContradiction"] or c["level"] in ("MISCONCEPTION", "PARTIAL")]
    parts = []
    if good:
        parts.append("Bạn đã giải thích được " + ", ".join(good[:2]) + (f" và {len(good) - 2} ý khác" if len(good) > 2 else ""))
    if weak:
        parts.append("Nên xem lại trước tiên " + weak[0])
    return ". ".join(parts) + "." if parts else "Các câu trả lời chưa đủ chi tiết để kết luận mức độ hiểu."


def build_practice_summary(
    ordered_reviews: list[dict[str, Any]],
    cards: list[dict[str, Any]],
    sources_map: dict[str, dict[str, Any]],
    *,
    llm_headline: str | None = None,
) -> dict[str, Any]:
    """Aggregate ordered turn reviews into concept journeys, E8 items, and top-3 practice steps."""
    cards_by_id = {c["id"]: c for c in cards}
    valid_sources = set(sources_map.keys())

    # Group chronological observations per conceptId across READY ANSWER turns only.
    journeys: dict[tuple[str, str], list[dict[str, Any]]] = {}
    unavailable_count = 0

    for row in ordered_reviews:
        status = row.get("review_status") or row.get("reviewStatus")
        if status == "UNAVAILABLE":
            unavailable_count += 1
            continue
        if status != "READY":
            continue
        review_json = row.get("review_json") or row
        turn_id = str(row.get("answer_turn_id") or review_json.get("answerTurnId") or "")
        card_id = str(row.get("answered_card_id") or review_json.get("answeredCardId") or "")
        card = cards_by_id.get(card_id)
        if not card:
            continue
        card_sources = valid_sources.intersection(card.get("source_keys") or [])
        for concept in review_json.get("concepts") or []:
            if concept.get("skillName") and concept["skillName"] != card.get("skill_name"):
                continue
            cid = str(concept.get("conceptId") or "").strip()
            if not cid:
                continue
            journeys.setdefault((card.get("skill_key", ""), cid), []).append(
                {
                    "conceptId": cid,
                    "title": concept.get("title") or card.get("skill_name") or cid,
                    "skillKey": card.get("skill_key") or "",
                    "skillName": concept.get("skillName") or card.get("skill_name") or "Kỹ năng",
                    "question": card.get("question") or "",
                    "answerExcerpt": concept.get("answerEvidence") or "",
                    "correctPart": concept.get("correctPart") or "",
                    "missingPart": concept.get("missingPart") or "",
                    "contradiction": concept.get("contradiction"),
                    "possibleContradiction": concept.get("possibleContradiction"),
                    "sourceKeys": [k for k in (concept.get("sourceKeys") or []) if k in card_sources],
                    "support": concept.get("support") or "UNKNOWN",
                    "evidenceLevel": concept.get("evidenceLevel") or card.get("evidence_level") or "none",
                    "level": concept.get("level") or "INSUFFICIENT",
                    "reasonCode": concept.get("reasonCode"),
                    "nextQuestion": concept.get("nextQuestion") or "",
                    "answerTurnId": turn_id,
                    "answeredCardId": card_id,
                    "clarified": card.get("origin_turn_kind") == "CLARIFY",
                }
            )

    if not journeys:
        unverified = ["Bạn chưa gửi câu trả lời nào được đánh giá trước khi kết thúc phiên."]
        if unavailable_count > 0:
            unverified.append(f"Có {unavailable_count} lượt chưa nhận xét được do gián đoạn kỹ thuật.")
        return {
            "headline": llm_headline or "Chưa có dữ liệu trả lời để tổng kết mức độ hiểu.",
            "items": [],
            "concepts": [],
            "next_practice": [],
            "unverified_notes": unverified,
        }

    concepts_out: list[dict[str, Any]] = []
    for (_, cid), steps in journeys.items():
        first = steps[0]
        latest = steps[-1]
        levels_seq = [s["level"] for s in steps]

        # Conflicting unresolved signals on the same concept -> hold in INSUFFICIENT ("Cần kiểm tra lại")
        has_understood = "UNDERSTOOD" in levels_seq
        has_misconception = "MISCONCEPTION" in levels_seq
        self_corrected = (
            len(steps) >= 2
            and steps[0]["level"] in ("INSUFFICIENT", "PARTIAL", "MISCONCEPTION")
            and latest["level"] == "UNDERSTOOD"
            and latest["support"] == "INDEPENDENT"
        )
        conflicting = has_understood and has_misconception and latest["level"] == "MISCONCEPTION" and len(steps) >= 2

        final_level = latest["level"]
        reason_code = latest.get("reasonCode")
        support = latest["support"]
        display_label = LEVEL_LABELS.get(final_level, LEVEL_LABELS["INSUFFICIENT"])

        if conflicting:
            final_level = "INSUFFICIENT"
            reason_code = "CONFLICTING_SIGNALS"
            display_label = "Cần kiểm tra lại"
        elif self_corrected:
            support = "SELF_CORRECTED"
            # A mock interview never asks for clarification: the later answer was to a different question.
            display_label = "Đã hiểu (tự sửa sau làm rõ)" if latest["clarified"] else "Đã hiểu ở câu sau"
        elif final_level == "UNDERSTOOD" and support == "GUIDED_HINT":
            display_label = "Đã hiểu sau gợi ý"
        elif reason_code == "SELF_REPORTED_UNKNOWN":
            display_label = f"Cần học từ đầu về {latest['title']}"

        # An answer that conflicts with the code stays visible unless a later answer corrected it.
        possible = None
        if final_level != "UNDERSTOOD" and not latest["contradiction"]:
            possible = next((s["possibleContradiction"] for s in reversed(steps) if s["possibleContradiction"]), None)
        if possible:
            display_label = "Có điểm cần xem lại"

        # The final report is the only place a mistake is mentioned, even when a later answer was right.
        earlier = None if possible or latest["contradiction"] else next(
            (s["possibleContradiction"] or s["contradiction"] for s in reversed(steps[:-1])
             if s["possibleContradiction"] or s["contradiction"]), None)

        journey_labels = [LEVEL_LABELS.get(s["level"], s["level"]) for s in steps]
        journey_labels = [x for i, x in enumerate(journey_labels) if i == 0 or x != journey_labels[i - 1]]
        journey_text = " → ".join(journey_labels)
        if self_corrected:
            journey_text += " (tự sửa sau câu làm rõ)" if latest["clarified"] else " (ở một câu hỏi khác)"
        elif final_level == "UNDERSTOOD" and support == "GUIDED_HINT":
            journey_text += " (có gợi ý — nên thử lại không gợi ý)"

        concepts_out.append(
            {
                "conceptId": cid,
                "title": latest["title"],
                "skillKey": latest["skillKey"] or first["skillKey"],
                "skillName": latest["skillName"] or first["skillName"],
                "level": final_level,
                "displayLabel": display_label,
                "support": support,
                "supportLabel": SUPPORT_LABELS.get(support, "Chưa rõ mức hỗ trợ"),
                "evidenceLevel": latest["evidenceLevel"],
                "reasonCode": reason_code,
                "selfCorrected": self_corrected,
                "needsIndependentRetry": (final_level == "UNDERSTOOD" and support == "GUIDED_HINT") or self_corrected,
                "journey": journey_text,
                "answerTurnId": latest["answerTurnId"],
                "answeredCardId": latest["answeredCardId"],
                "question": latest["question"],
                "answerExcerpt": latest["answerExcerpt"],
                "correctPart": latest["correctPart"],
                "missingPart": "" if possible and reason_code == "NEEDS_CLARIFICATION" else latest["missingPart"],
                "contradiction": latest["contradiction"],
                "possibleContradiction": possible,
                "earlierContradiction": earlier,
                "sourceKeys": latest["sourceKeys"],
                "nextQuestion": latest["nextQuestion"],
            }
        )

    # Next practice recommendation: up to 3 prioritized MISCONCEPTION -> PARTIAL/CONF -> UNDERSTOOD(GUIDED_HINT)
    priority_rank = {"MISCONCEPTION": 0, "PARTIAL": 1, "INSUFFICIENT": 2, "UNDERSTOOD": 3}
    candidates = [
        c
        for c in concepts_out
        if c["level"] in ("MISCONCEPTION", "PARTIAL")
        or (c["level"] == "INSUFFICIENT" and c.get("reasonCode") == "CONFLICTING_SIGNALS")
        or c.get("possibleContradiction")
        or c.get("needsIndependentRetry")
    ]
    candidates.sort(key=lambda c: (not c.get("possibleContradiction"), priority_rank.get(c["level"], 4), c["skillName"], c["conceptId"]))
    next_practice = [
        {
            "conceptId": c["conceptId"],
            "skillKey": c["skillKey"],
            "skillName": c["skillName"],
            "title": c["title"],
            "level": c["level"],
            "displayLabel": c["displayLabel"],
            "prompt": c["nextQuestion"] or c["missingPart"] or f"Thử giải thích độc lập lại ý {c['title']} với ví dụ mới.",
            "sourceKeys": c["sourceKeys"],
        }
        for c in candidates[:3]
    ]

    # Backward-compatible items list for E8 consumers (grouped by concept without numeric grade)
    items = [
        {
            "skill_name": c["skillName"],
            "status_label": c["displayLabel"],
            "takeaway": c["contradiction"] or c["possibleContradiction"] or c["correctPart"]
                        or "Câu trả lời chưa đủ chi tiết để nhận xét.",
            "next_step": c["missingPart"] or c["nextQuestion"] or f"Thử trả lời lại ý {c['title']} bằng một ví dụ cụ thể.",
            "source_keys": c["sourceKeys"],
        }
        for c in concepts_out
    ]

    unverified_notes = []
    for c in concepts_out:
        if c["possibleContradiction"]:
            continue  # Already shown in full on its own card.
        if c["evidenceLevel"] == "none" or c["level"] == "INSUFFICIENT":
            note = f"{c['title']}: {c['missingPart'] or c['displayLabel']}"
            if note not in unverified_notes:
                unverified_notes.append(note)
    if unavailable_count > 0:
        unverified_notes.append(f"Có {unavailable_count} lượt chưa nhận xét được do gián đoạn kỹ thuật.")

    return {
        "headline": llm_headline or _headline(concepts_out),
        "items": items[:12],
        "concepts": concepts_out,
        "next_practice": next_practice,
        "unverified_notes": unverified_notes[:6],
    }
