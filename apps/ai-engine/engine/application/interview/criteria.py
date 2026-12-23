"""Concept criteria builder, validation, and immutable per-card storage (Milestone E8.6b)."""

import json
import re
from typing import Any

from engine.application.interview.rubric import match_curated_core

CRITERIA_VERSION = "e8.6-v2"

QUESTION_KINDS = ("EXPLAIN", "PREDICT", "DEBUG", "TRADEOFF", "CONCEPTUAL")
KNOWLEDGE_BASES = ("OBSERVED_CODE", "CURATED_CORE", "HYPOTHETICAL")


def _slug(text: str, fallback: str = "concept") -> str:
    clean = re.sub(r"[^a-z0-9.]+", "-", (text or "").lower()).strip("-")
    return (clean or fallback)[:48]


_BARE_SYLLABLES = set("xu ly loi du lieu kiem tra quyen truy cap khoi tao cach nguoi dung giao dich thoi han thu hoi"
                      " tham so gia tri mac dinh dieu kien ket noi bao mat luong phan hoi yeu cau trang thai".split())


def _bare_vietnamese(title: str) -> bool:
    """A Vietnamese title that lost its accents, as opposed to an English one."""
    words = title.casefold().split()
    return title.isascii() and sum(w in _BARE_SYLLABLES for w in words) >= max(2, len(words) // 2)


def _default_question_kind(question: str, evidence_level: str) -> str:
    q = (question or "").lower()
    if evidence_level == "none":
        return "CONCEPTUAL"
    if any(k in q for k in ("trả về", "giá trị nào", "kết quả gì", "đầu ra", "xảy ra gì")):
        return "PREDICT"
    if any(k in q for k in ("lỗi", "sai", "ngoại lệ", "bug", "phát hiện")):
        return "DEBUG"
    if any(k in q for k in ("thay đổi", "so sánh", "đánh đổi", "thay vì")):
        return "TRADEOFF"
    return "EXPLAIN"


def build_and_validate_criteria(
    card: dict[str, Any],
    skill_entry: dict[str, Any],
    visible_sources: dict[str, dict[str, Any]],
    raw_criteria: Any = None,
) -> dict[str, Any]:
    """Produce immutable, validated concept criteria bound to card SHA/sources before reply."""
    skill_key = str(card.get("skill_key") or skill_entry.get("skillKey") or "skill")
    skill_name = str(card.get("skill_name") or skill_entry.get("skillName") or skill_key)
    question = str(card.get("question") or "").strip()
    evidence_level = str(card.get("evidence_level") or "none").strip()
    card_sources = [k for k in (card.get("source_keys") or []) if k in visible_sources]
    snippets = " ".join(visible_sources[k].get("snippet", "")[:400] for k in card_sources)

    curated = match_curated_core(skill_name, question, snippets)
    default_kind = _default_question_kind(question, evidence_level)

    qkind = default_kind
    if isinstance(raw_criteria, dict) and str(raw_criteria.get("question_kind") or "").upper() in QUESTION_KINDS:
        qkind = str(raw_criteria["question_kind"]).upper()

    seen = set()

    def strings(item, field, length):
        values = item.get(field)
        if not isinstance(values, list):
            return []
        return [x.strip()[:length] for x in values if isinstance(x, str) and x.strip()][:4]

    concepts: list[dict[str, Any]] = []
    raw_concepts = raw_criteria.get("concepts") if isinstance(raw_criteria, dict) else None
    if isinstance(raw_concepts, list):
        for idx, item in enumerate(raw_concepts[:3]):
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or "").strip()[:160]
            if not title or not isinstance(item.get("title"), str):
                continue
            if _bare_vietnamese(title):
                where = visible_sources[card_sources[0]]["file_path"].split("/")[-1] if card_sources else ""
                title = f"{skill_name} tại {where}" if where else f"Nguyên lý thực thi {skill_name}"
            basis = str(item.get("knowledge_basis") or "").strip().upper()
            if basis not in KNOWLEDGE_BASES:
                basis = "HYPOTHETICAL"
            if basis == "OBSERVED_CODE" and (not card_sources or evidence_level == "none"):
                basis = "CURATED_CORE" if curated else "HYPOTHETICAL"

            expected = strings(item, "expected_core_points", 260)
            equivalents = strings(item, "accepted_equivalents", 200)
            mis_signals = strings(item, "misconception_signals", 220)
            clarify = str(item.get("clarify_prompt") or "").strip()[:260]

            if not expected or (basis == "CURATED_CORE" and not curated):
                continue
            if not clarify:
                clarify = (
                    curated["clarify_prompt"]
                    if curated
                    else f"Bạn dựa vào chi tiết nào để giải thích cho phần {title}?"
                )

            can_confirm_mis = (
                basis == "OBSERVED_CODE" and bool(card_sources) and bool(mis_signals)
                and evidence_level == "intent_match" and "TRADEOFF" not in (default_kind, qkind)
            )

            cid = str(item.get("concept_id") or "").strip()[:64] or (
                curated["concept_id"] if (curated and idx == 0) else f"{_slug(skill_name)}.{_slug(title, f'c{idx+1}')}"
            )
            if cid in seen or any(c["title"].casefold() == title.casefold() for c in concepts):
                continue
            seen.add(cid)
            concepts.append(
                {
                    "conceptId": cid,
                    "title": title,
                    "expectedCorePoints": expected,
                    "acceptedEquivalents": equivalents,
                    "misconceptionSignals": mis_signals if can_confirm_mis else [],
                    "clarifyPrompt": clarify,
                    "knowledgeBasis": basis,
                    "canConfirmMisconception": can_confirm_mis,
                    "sourceKeys": card_sources if basis == "OBSERVED_CODE" else [],
                }
            )

    generated = bool(concepts)
    if not concepts:
        if curated is not None:
            basis = "OBSERVED_CODE" if (card_sources and evidence_level != "none") else "CURATED_CORE"
            concepts.append(
                {
                    "conceptId": curated["concept_id"],
                    "title": curated["title"],
                    "expectedCorePoints": list(curated["expected_core_points"]),
                    "acceptedEquivalents": [],
                    "misconceptionSignals": list(curated["misconception_signals"]),
                    "clarifyPrompt": curated["clarify_prompt"],
                    "knowledgeBasis": basis,
                    "canConfirmMisconception": evidence_level == "intent_match" and default_kind != "TRADEOFF",
                    "sourceKeys": card_sources if basis == "OBSERVED_CODE" else [],
                }
            )
        elif card_sources and evidence_level != "none":
            first = visible_sources[card_sources[0]]
            loc = f"{first['file_path']} dòng {first['line_start']}–{first['line_end']}"
            concepts.append(
                {
                    "conceptId": f"{_slug(skill_name)}.{_slug(first['file_path'].split('/')[-1])}",
                    "title": f"{skill_name} tại {first['file_path'].split('/')[-1]}",
                    "expectedCorePoints": [
                        f"Mô tả đúng thao tác hoặc kết quả thực thi quan sát được tại {loc}.",
                    ],
                    "acceptedEquivalents": ["Diễn đạt đúng bản chất bằng lời của sinh viên không bắt buộc tên thuật ngữ."],
                    "misconceptionSignals": [
                        f"Phát biểu trái ngược trực tiếp với hành vi đoạn mã tại {loc}.",
                    ],
                    "clarifyPrompt": f"Bạn dựa vào dòng nào trong {loc} để đưa ra nhận định trên?",
                    "knowledgeBasis": "OBSERVED_CODE",
                    "canConfirmMisconception": False,
                    "sourceKeys": card_sources,
                }
            )
        else:
            concepts.append(
                {
                    "conceptId": f"{_slug(skill_name)}.conceptual",
                    "title": f"Nguyên lý thực thi {skill_name}",
                    "expectedCorePoints": [
                        f"Trình bày lập luận hợp lý trong phạm vi giả định đã nêu cho {skill_name}.",
                    ],
                    "acceptedEquivalents": ["Giải pháp thay thế hợp lý có giải thích cơ chế."],
                    "misconceptionSignals": [],
                    "clarifyPrompt": f"Bạn hãy nêu rõ giả định đầu vào khi áp dụng {skill_name} trong tình huống này?",
                    "knowledgeBasis": "HYPOTHETICAL",
                    "canConfirmMisconception": False,
                    "sourceKeys": [],
                }
            )

    return {
        # A checked second question on the same code. Server-only, for the spoken interview.
        **({"deeper": card["deeper"]} if card.get("deeper") else {}),
        "criteriaVersion": CRITERIA_VERSION,
        "origin": "MODEL" if generated else "LOCAL",
        "requiresExplanation": bool(re.search(
            r"\b(vì sao|tại sao|nhờ đâu|lý do|lí do|giải thích|why|explain)\b",
            question, re.IGNORECASE,
        )),
        "questionKind": qkind,
        "skillKey": skill_key,
        "skillName": skill_name,
        "evidenceLevel": evidence_level,
        "concepts": concepts,
        "sourceKeys": card_sources,
    }


def save_card_criteria(cur, session_id: str, card_id: str, criteria: dict[str, Any]) -> None:
    """Persist immutable per-card criteria for STUDENT sessions (server-only, never sent to client)."""
    if not hasattr(cur, "execute"):
        return
    cur.execute(
        """
        INSERT INTO practice_card_criteria
            (session_id, card_id, criteria_version, question_kind, criteria_json, source_keys)
        VALUES (%s::uuid, %s::uuid, %s, %s, %s::jsonb, %s::text[])
        ON CONFLICT (card_id) DO NOTHING
        """,
        (
            session_id,
            card_id,
            criteria["criteriaVersion"],
            criteria["questionKind"],
            json.dumps(criteria, ensure_ascii=False),
            criteria.get("sourceKeys") or [],
        ),
    )


def load_card_criteria(cur, session_id: str, card_id: str) -> dict[str, Any] | None:
    if not hasattr(cur, "fetchone"):
        return None
    cur.execute(
        """
        SELECT criteria_json
        FROM practice_card_criteria
        WHERE session_id = %s::uuid AND card_id = %s::uuid
        LIMIT 1
        """,
        (session_id, card_id),
    )
    row = cur.fetchone()
    if not row or not row[0]:
        return None
    raw = row[0]
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return None
        return parsed if isinstance(parsed, dict) else None
    return dict(raw) if isinstance(raw, dict) else None
