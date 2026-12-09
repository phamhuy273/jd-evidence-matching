"""Measure how closely the retrieved source evidence matches the approved JD skills."""

import os
from statistics import mean
from typing import NamedTuple

from engine.application.evidence.evidence_scope import retrievable_skill_name

MIN_SIMILARITY = float(os.getenv("MIN_EVIDENCE_SIMILARITY", "0.35"))
if not 0 <= MIN_SIMILARITY <= 1:
    raise ValueError("MIN_EVIDENCE_SIMILARITY phải nằm trong khoảng từ 0 đến 1.")


class ApprovedSkill(NamedTuple):
    name: str
    category: str
    priority: str
    context: str
    alternative_group: str | None = None


def scorable_skills(rows):
    """Apply today's retrieval scope even to previously approved JD rows."""
    selected = {}
    strengths = {"MANDATORY": 2, "PREFERRED": 1}
    for row in rows:
        name, _, priority = row[:3]
        canonical = retrievable_skill_name(name)
        if not canonical:
            continue
        strength = strengths.get(priority, priority)
        previous = selected.get(canonical)
        if previous is None or strength > strengths.get(previous[2], previous[2]):
            selected[canonical] = (canonical, *row[1:])
    if not selected:
        raise ValueError("JD chưa có kỹ năng có thể kiểm chứng bằng mã nguồn. Hãy xem lại danh sách kỹ năng của JD.")
    return list(selected.values())


def skill_score(evidence):
    """Report mean cosine of eligible hits on a 0–100 scale; an empty list scores zero."""
    similarities = [hit["similarity"] for hit in evidence]
    if any(not 0 <= similarity <= 1 for similarity in similarities):
        raise ValueError("Cosine của bằng chứng được chọn phải nằm trong khoảng từ 0 đến 1.")
    return round(100 * mean(similarities), 2) if similarities else 0


def requirement_groups(assessments, priority):
    """Each standalone skill or explicit set of alternatives represents one JD criterion."""
    groups = {}
    for index, item in enumerate(assessments):
        if item["importance"] == priority:
            key = item.get("alternative_group") or index
            groups.setdefault(key, []).append(item)
    return list(groups.values())


def overall_score(assessments):
    mandatory = [max(item["score"] for item in group) for group in requirement_groups(assessments, "MANDATORY")]
    preferred = [max(item["score"] for item in group) for group in requirement_groups(assessments, "PREFERRED")]
    mandatory_score = mean(mandatory) if mandatory else 0
    preferred_score = mean(preferred) if preferred else 0
    if mandatory and preferred:
        score = 0.7 * mandatory_score + 0.3 * preferred_score
    else:
        score = mandatory_score if mandatory else preferred_score
    all_mandatory_missing = bool(mandatory) and mandatory_score == 0
    return round(score * (0.5 if all_mandatory_missing else 1), 2), all_mandatory_missing
