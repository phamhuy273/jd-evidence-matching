"""Project proposed JD skills onto the technologies with direct source evidence."""

from engine.application.evidence.evidence_scope import (
    required_tags, retrievable_skill_name,
)
from engine.application.jd.jd_requirements import NOT_REQUIRED, alternative_id, exact_excerpt, in_excerpt, source_mentions
from engine.contracts import ExcludedSkill, ExtractSkillsData, SkillReviewWarning


def exclusion_reason(name):
    if required_tags(name) is None:
        return "Yêu cầu này cần đánh giá định tính, hệ thống chưa có bằng chứng trực tiếp."
    return "Hệ thống chưa có bộ nhận diện cho yêu cầu này."


def _select_grounded_mention(positive, priority):
    # Prefer the strongest sourced requirement, then an independent requirement
    # over a choice at the same priority. An unresolved group is never scored.
    return max((m for m in positive if not m.unresolved), default=None, key=lambda m: (
        (m.importance or priority) == "MANDATORY", not m.alternatives, m.importance is not None))


def approved_choices_need_review(rows, raw_jd_text):
    """Check stored group membership against the same source policy used for approval."""
    mentions = source_mentions(raw_jd_text or "")
    stored = {retrievable_skill_name(name): (priority, group) for name, _, priority, _, group in rows}
    for name, _, priority, quote, group in rows:
        occurrences = mentions.get(retrievable_skill_name(name), ())
        if not group and not any(m.alternatives or m.unresolved for m in occurrences):
            continue
        related = in_excerpt(occurrences, raw_jd_text or "", exact_excerpt(quote or "", raw_jd_text or ""))
        positive = [m for m in related if m.importance not in NOT_REQUIRED]
        selected = _select_grounded_mention(positive, priority)
        if selected is None:
            if group or positive:
                return True
            continue
        expected = alternative_id(selected.alternatives) if selected.alternatives else None
        if group != expected or any(stored.get(member) != (priority, group) for member in selected.alternatives):
            return True
    return False


def filter_jd_skills(proposals, raw_jd_text=None, *, reviewed=False):
    accepted, excluded = {}, {}
    warnings = {}
    groups = {}
    mentions = source_mentions(raw_jd_text or "")

    def warn(name, reason, mention):
        source = mention.source
        if len(source) > 1000:
            start = max(0, mention.start - 400)
            source = raw_jd_text[start:start + 1000]
        warnings[(name, reason)] = SkillReviewWarning(skill_name=name, reason=reason, original_context=source)

    # Persist one review item per incomplete choice. Approval requests can
    # contain just the surviving skills, so recover this information from the JD.
    for name, occurrences in mentions.items():
        for mention in occurrences:
            if not mention.unresolved or mention.importance in NOT_REQUIRED:
                continue
            options = mention.alternatives
            label = " hoặc ".join(options) if options else name + " hoặc công nghệ khác"
            key = label.casefold()
            if key in excluded:
                continue
            unsupported = [option for option in options if retrievable_skill_name(option) is None]
            reason = ("Nhóm lựa chọn cần xem xét thủ công, chưa tính vào độ phủ."
                      + (" Chưa hỗ trợ: " + ", ".join(unsupported) + "." if unsupported else ""))
            excluded[key] = ExcludedSkill(skill_name=label, reason=reason)
            display_name = next((option for option in options if retrievable_skill_name(option)), name)
            warn(display_name, reason + " Các lựa chọn: " + label, mention)

    for proposal in proposals:
        raw_name = proposal.skill_name.strip()
        name = retrievable_skill_name(raw_name)
        quote = proposal.original_context.strip()
        reason = None
        related = []
        priority = proposal.importance
        alternatives = ()
        if name is None:
            raw_mentions = next((rows for key, rows in mentions.items() if key.casefold() == raw_name.casefold()), ())
            if raw_mentions and all(m.unresolved for m in raw_mentions):
                continue
            reason = exclusion_reason(raw_name)
        elif raw_jd_text is not None:
            quote = exact_excerpt(quote, raw_jd_text)
            if quote is None:
                reason = "Trích dẫn phải xuất hiện nguyên văn trong JD."
            else:
                related = in_excerpt(mentions.get(name, []), raw_jd_text, quote)
                if not related:
                    reason = "Chưa tìm thấy tên công nghệ hoặc tên tương đương trong phần JD được trích."
                elif not any(m.importance not in NOT_REQUIRED for m in related):
                    if any(m.importance == "HISTORICAL" for m in related):
                        reason = "Câu trích mô tả công nghệ từng dùng. Cần trích yêu cầu hiện tại để đưa vào chấm."
                        warn(name, reason, next(m for m in related if m.importance == "HISTORICAL"))
                    elif any(m.importance == "OTHER_TEAM" for m in related):
                        reason = "Câu trong JD nói về công nghệ của nhóm khác mà vị trí này phối hợp cùng."
                    else:
                        reason = "Câu trong JD nói rõ vị trí không yêu cầu công nghệ này."

        if related and not reason:
            positive = [m for m in related if m.importance not in NOT_REQUIRED]
            selected = _select_grounded_mention(positive, priority)
            if selected is None:
                continue
            alternatives = selected.alternatives
            if selected.importance and priority != selected.importance:
                expected = "bắt buộc." if selected.importance == "MANDATORY" else "ưu tiên."
                if reviewed:
                    warn(name, "Đã giữ mức do người duyệt chọn. Mức gợi ý từ câu trong JD là " + expected, selected)
                else:
                    priority = selected.importance
                    warn(name, "Mức ưu tiên đã được đối chiếu lại theo câu trong JD: " + expected, selected)
            if (alternatives or selected.importance) and quote and len(quote) < len(selected.source) <= 1000:
                quote = selected.source
        if reason:
            excluded.setdefault(raw_name.casefold(), ExcludedSkill(skill_name=raw_name, reason=reason))
            continue

        # Different labels for the same detector must only receive one score.
        # Keep the original quote belonging to the strongest priority.
        previous = accepted.get(name)
        if (previous is None or (priority == "MANDATORY" and previous.importance == "PREFERRED")
                or (priority == previous.importance and groups[name] and not alternatives)):
            groups[name] = alternatives
            accepted[name] = proposal.model_copy(update={
                "skill_name": name, "original_context": quote, "importance": priority,
                "alternative_group": alternative_id(alternatives) if alternatives else None,
            })

    for name, found in mentions.items():
        positive = next((m for m in found if m.importance not in NOT_REQUIRED and not m.unresolved), None)
        if name not in accepted and positive and retrievable_skill_name(name):
            warn(name, "Công nghệ xuất hiện trong JD nhưng chưa có trong danh sách. Hãy kiểm tra câu nguồn trước khi duyệt.", positive)

    for group in set(groups.values()) - {()}:
        members = [name for name in group if groups.get(name) == group]
        if len(members) != len(group):
            for name in members:
                reason = "Thiếu thành viên của nhóm lựa chọn: " + " hoặc ".join(group) + ". Vui lòng xem lại."
                warn(name, reason, next(m for m in mentions[name] if m.alternatives == group))
                excluded[name.casefold()] = ExcludedSkill(skill_name=name, reason=reason)
                del accepted[name]
        elif len({accepted[name].importance for name in members}) > 1:
            for name in members:
                accepted[name].importance = "MANDATORY"
                warn(name, "Các công nghệ cùng nhóm lựa chọn cần chung mức ưu tiên. Hãy xác nhận mức bắt buộc của nhóm.",
                     next(m for m in mentions[name] if m.alternatives == group))

    return ExtractSkillsData(skills=list(accepted.values()), excluded_skills=list(excluded.values()),
                             review_warnings=list(warnings.values()))
