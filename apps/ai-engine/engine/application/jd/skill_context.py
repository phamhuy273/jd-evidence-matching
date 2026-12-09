import re


def resolve_skill_context(name, approved_excerpt, jd):
    """For older JDs, recover a verbatim sentence only when exactly one sentence matches."""
    if approved_excerpt and approved_excerpt.strip():
        return approved_excerpt
    term = r"\s+".join(re.escape(word) for word in name.split())
    if not term or not jd:
        return ""
    if name.casefold().endswith("api"):
        term += "s?"
    pattern = re.compile(r"(?<!\w)" + term + r"(?!\w)", re.IGNORECASE)
    sentences = [s.strip() for s in re.split(r"[\r\n]+|(?<=[.!?])\s+", jd)]
    matches = [s for s in sentences if len(s) <= 1000 and pattern.search(s)]
    return matches[0] if len(matches) == 1 else ""
