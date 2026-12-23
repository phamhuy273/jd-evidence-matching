"""Keep risky spoken turns private until the complete caption is checked."""
import re
from .practice_probe import TOPICS, topics
from .scenarios import GAP_EN, GAP_VI, gap_question, pool_for

_KEYWORDS = {
    "if", "for", "while", "catch", "switch", "try", "else", "return",
    "synchronized", "with", "match", "case", "super", "this", "new",
    "constructor", "typeof", "sizeof", "assert", "elif", "except",
    "lambda", "function", "async", "await", "class", "interface",
    "record", "enum", "do", "var", "let", "const", "def", "fun",
}

_GAP_VI, _GAP_EN = GAP_VI, GAP_EN


def _strip_annotations(code):
    cleaned = re.sub(r"/\*.*?\*/", "", code or "", flags=re.S)
    cleaned = re.sub(r"(?m)^\s*(?://|#).*$", "", cleaned)
    for _ in range(3):
        next_cleaned = re.sub(r"@\w+(?:\([^()]*\))?", "", cleaned)
        if next_cleaned == cleaned:
            break
        cleaned = next_cleaned
    return cleaned


def extract_methods(code):
    """Extract declared function/method names in source order across Java/Kotlin/TS/JS/Python."""
    cleaned = _strip_annotations(code)
    found = []
    patterns = (
        r"\b(?:async\s+)?def\s+([a-zA-Z_]\w*)\s*\([^)]*\)\s*(?:->[^:]+)?:",
        r"\b(?:const|let|var)\s+([a-zA-Z_]\w*)\s*=\s*(?:async\s+)?(?:\([^)]*\)|[a-zA-Z_]\w*)\s*(?::[^=]+)?=>",
        r"\b(?:async\s+)?function\s+([a-zA-Z_]\w*)\s*\(",
        r"\bfun\s+(?:<[^>]+>\s*)?([a-zA-Z_]\w*)\s*\(",
        r"\b([a-zA-Z_]\w*)\s*\([^()]*\)\s*(?:(?::\s*[^{;=]+)|(?:throws\s+[^{]+))?\s*\{",
    )
    matches = []
    for pat in patterns:
        for m in re.finditer(pat, cleaned, flags=re.S):
            name = m.group(1)
            if len(name) >= 3 and name.casefold() not in _KEYWORDS:
                matches.append((m.start(1), name))
    matches.sort(key=lambda item: item[0])
    for _, name in matches:
        if name not in found:
            found.append(name)
    return found


def _method_has_params(code):
    cleaned = _strip_annotations(code)
    for name in extract_methods(code):
        m = re.search(rf"\b{re.escape(name)}\s*\(([^()]*)\)", cleaned, flags=re.S)
        if not m:
            m = re.search(rf"\b{re.escape(name)}\s*=\s*(?:async\s+)?\(([^()]*)\)\s*(?::[^=]+)?=>", cleaned, flags=re.S)
        if m:
            params = [p.strip() for p in m.group(1).split(",") if p.strip()]
            params = [p for p in params if p.split(":")[0].strip() not in ("self", "cls")]
            return bool(params)
    return True


def _code_traits(src):
    code = (src or {}).get("code", "")
    return {
        "has_params": _method_has_params(code) if code else True,
        "is_bean_config": bool(re.search(r"@(?:Bean|Configuration|Value)\b|ApplicationRunner|SecurityFilterChain", code)),
        "is_http": bool(re.search(r"@(?:Get|Post|Put|Patch|Delete|Request)Mapping\b|@(?:Controller|RestController)\b|\brouter\.|\bapp\.(?:get|post|put|delete|patch)\b", code)),
        "has_branch": bool(re.search(r"\b(?:if|try|catch|throw|raise|except|switch)\b", code)),
        "has_downstream": bool(re.search(r"\b\w+\.(?:save|find|list|create|update|delete|enqueue\w*|provision\w*|retrieve|execute|query|send|call|run)\s*\(|\bawait\b", code)),
    }


def clarification_topic(cue):
    if "hỏi lại trung lập" not in cue:
        return None
    return next((name for name in TOPICS if name in cue), None)


_LEAK = re.compile(
    r"\bsrc-\d+\b|\bpha\s+(?:warm|deep|gap|wrap)\b|"
    r"\b(?:get_interview_phase|read_code_context|search_evidence|get_skill_gaps)\b|\[điều phối",
    re.I)
_VERDICT = re.compile(
    r"đáp án|trả lời đúng|đúng rồi|hoàn toàn đúng|chính xác rồi|rất chính xác|"
    r"bạn nói đúng|trả lời rất tốt|bạn sai rồi|câu trả lời sai|xuất sắc|tuyệt vời|"
    r"thực ra|bởi vì|the answer|correct answer|that'?s correct|you'?re right|"
    r"you are wrong|great answer|bạn hiểu chưa|bạn đã rõ chưa",
    re.I)


def reveals_verdict(text):
    """Praise, a correction or an internal key would tell the student how the last answer went."""
    return bool(_LEAK.search(text or "") or _VERDICT.search(text or ""))


_FIX_QUESTION = re.compile(r"\b(?:sửa|xử lý|khắc phục|chặn|bổ sung|thay đổi|fix|change|handle|repair)\b", re.I)


def _situation_parts(cleaned):
    """Split 'event sentences + question + optional fix question'. None when the shape differs."""
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", cleaned) if p.strip()]
    setup = []
    while parts and parts[0].endswith("."):
        setup.append(parts.pop(0))
    if not 1 <= len(setup) <= 3 or not 1 <= len(parts) <= 2 or not all(p.endswith("?") for p in parts):
        return None
    if any(re.search(r"[;:](?:\s|$)", p) for p in setup) or len(cleaned.split()) > 65:
        return None
    if len(parts) == 2 and not (_FIX_QUESTION.search(parts[1]) and len(parts[1].split()) <= 16):
        return None
    return setup, parts


def safe_reply(text, cue):
    if _safe_question(text, cue):
        return True
    if not cue.startswith(("deep", "gap")) or "hỏi lại trung lập" in cue:
        return False
    parts = _situation_parts(text.strip().replace(chr(96), ""))
    if not parts:
        return False
    setup, questions = parts
    # Leaks and verdicts are checked on the event sentences as well as on each question.
    return (all(not _LEAK.search(p) and not _VERDICT.search(p) for p in setup)
            and all(_safe_question(q, "deep") for q in questions))


def _safe_question(text, cue):
    cleaned = text.strip().replace(chr(96), "")
    if not cleaned:
        return False
    if cue.startswith("wrap"):
        parts = [p for p in re.split(r"[.!]\s*", cleaned) if p]
        return bool(parts) and all(re.fullmatch(
            r"cảm ơn bạn(?: đã (?:tham gia|trả lời))?|cảm ơn câu trả lời của bạn|"
            r"buổi phỏng vấn (?:đến đây là |đã )?kết thúc(?: tại đây)?|"
            r"bạn sẽ nhận được (?:bảng )?(?:đánh giá )?tổng kết(?: sau)?|"
            r"thank you|the interview is over|you will receive a summary",
            part, re.I) for part in parts)
    if cue.startswith("warm · chào"):
        return bool(re.fullmatch(r"(?:[^?!.]{1,60}[.!]\s*)?[^?!.]{0,55}(?:sẵn sàng|ready)[^?!.]{0,30}\?", cleaned, re.I))
    # Never leak internal keys, tool names, or phase names into spoken dialogue.
    if _LEAK.search(cleaned):
        return False
    # Never give answers, verdicts, praise, or lecturer wrap-ups mid-interview.
    if _VERDICT.search(cleaned):
        return False
    if re.search(
        r"\b(?:và|rồi|hay|and|also|còn)\s+(?:bạn sẽ |em sẽ |bạn |em )?"
        r"(?:vì sao|tại sao|làm sao|như thế nào|ra sao|how|why|what|where|which)\b",
        cleaned, re.I,
    ):
        return False
    question = re.sub(
        r"^(?:(?:tôi|mình|evi)\s+(?:ghi nhận|hiểu rồi|đã rõ|đã nắm được)|"
        r"ghi nhận|cảm ơn(?: bạn| chia sẻ của bạn)?|không sao(?: cả| đâu)?|"
        r"được rồi|rõ rồi|vâng|dạ|ok(?:ay)?|noted|got it|thank you|thanks|alright|no problem)[.,! ]+",
        "", cleaned, flags=re.I,
    )
    # Mask Vietnamese indefinite phrases ("nào đó", "gì đó", "bất kỳ ... nào") before counting question words.
    probe_text = re.sub(
        r"\b(?:(?:nào|gì|đâu)\s+đó|bất kỳ\s+\S+(?:\s+\S+)?\s+nào|không(?:\s+có)?\s+\S+(?:\s+\S+)?\s+nào)\b",
        "", question, flags=re.I,
    )
    if len(re.findall(r"\b(?:gì|nào|đâu|sao|how|why|what|where|which)\b", probe_text, re.I)) > 1:
        return False
    target = clarification_topic(cue)
    if target and target not in topics(question):
        return False
    if not question.endswith("?") or question.count("?") != 1 or len(question.split()) > 44:
        return False
    if re.search(r"[.!;:](?:\s|$)", question):
        return False
    return bool(re.search(
        r"thế nào|làm sao|ra sao|tại sao|vì sao|vì đâu|khi nào|bao nhiêu|ở đâu|"
        r"hay không|\b(?:có|còn|được|bị|đã)\b.+\bkhông\b|\b(gì|nào|đâu|how|why|what|where|which|when)\b|"
        r"^(?:does|do|did|is|are|was|were|can|could|would|should|will|has|have)\b",
        question, re.I,
    ))


def _template_stem(text):
    cleaned = re.sub(r"\bhàm\s+[a-zA-Z_]\w*\b", "<SYM>", text)
    cleaned = re.sub(r"\b[a-zA-Z_]\w*\.(?:java|kt|ts|tsx|js|jsx|py|go|cs|rb|rs|php)\b", "<SYM>", cleaned)
    cleaned = re.sub(r"\b[a-z][a-zA-Z0-9_]{2,}\b", "<ID>", cleaned)
    return " ".join(cleaned.casefold().split())


def _pick_diverse(candidates, used_questions=None):
    used_stems = {_template_stem(q) for q in (used_questions or [])}
    for cand in candidates:
        if _template_stem(cand) not in used_stems:
            return cand
    return candidates[len(used_stems) % len(candidates)]


def fallback(cue, english=False, *, src=None, used_questions=None):
    if cue.startswith("wrap"):
        return "Thank you. The interview is over." if english else "Cảm ơn bạn. Buổi phỏng vấn kết thúc."
    if cue.startswith("warm · chào"):
        return "Are you ready to begin?" if english else "Chào bạn. Bạn đã sẵn sàng bắt đầu chưa?"
    if cue.startswith("warm · hỏi tổng"):
        return "What problem does your project solve?" if english else "Dự án của bạn giải quyết bài toán gì?"
    if cue.startswith("deep "):
        filename = re.search(r"\(([^()/\n]{1,120})\)\.", cue)
        name = filename.group(1) if filename else cue.split(" ·")[0][5:]
        target = clarification_topic(cue)
        if target:
            return (
                f"Which part of {name} supports your previous explanation?"
                if english
                else f"Trong {name}, bạn dựa vào đoạn nào để giải thích về {target}?"
            )
        skill = cue.split(" ·")[0][5:]
        pool = [q.format(name=name) for q in pool_for(skill, src, _code_traits(src), english)]
        # Start at a different event on each rung, then use any event not asked yet.
        step = 0 if "luồng xử lý nghiệp vụ" in cue else 1 if "quyết định thiết kế và cách" in cue else 2
        return _pick_diverse(pool[step:] + pool[:step], used_questions)
    if cue.startswith("gap "):
        return gap_question(cue.split(" ·")[0][4:], english)
    return "Which feature did you implement?" if english else "Bạn trực tiếp phụ trách tính năng nào?"


def binding(cue, skills):
    phase, _, name = cue.partition(" ·")[0].partition(" ")
    skill = next((s for s in skills if s["name"] == name), {})
    keys = [k for k in skill.get("anchors", {}) if f" {k} (" in cue] if phase == "deep" else []
    return dict(phase=phase, skill=skill.get("name"), source_keys=keys[:1],
                clarification="hỏi lại trung lập" in cue)


# Everyday words that name the topic as clearly as the technology does.
_SPOKEN_NAMES = {"jwt": ("token",), "restapi": ("api",), "docker": ("container",), "springsecurity": ("phânquyền",)}


def grounded(text, meta, sources):
    def compact(value):
        return "".join(c for c in value.lower() if c.isalnum())
    if meta["phase"] == "gap":
        skill = compact(meta["skill"] or "")
        return bool(skill) and any(name in compact(text) for name in (skill, *_SPOKEN_NAMES.get(skill, ())))
    if meta["phase"] != "deep":
        return True
    for key in meta["source_keys"]:
        src = sources.get(key)
        if not src:
            continue
        stem = src["file"].split("/")[-1].rsplit(".", 1)[0]
        ambiguous = sum(v["file"] == src["file"] for v in sources.values()) > 1
        if not ambiguous and compact(stem) in compact(text):
            return True
        names = extract_methods(src["code"])
        # A spoken question may name a type or call from the snippet instead of the file.
        siblings = " ".join(v["code"] for k, v in sources.items() if k != key and v["file"] == src["file"])
        names += [n for n in re.findall(r"\b[A-Za-z]+[a-z][A-Z]\w{2,}\b", _strip_annotations(src["code"]))
                  if len(n) >= 6 and n not in siblings]
        if any(compact(n) in compact(text) for n in names):
            return True
    return False


def name_method(text, src, english=False):
    file = src["file"].split("/")[-1]
    methods = extract_methods(src["code"])
    if not methods:
        return text
    method = methods[0]
    label = f"hàm {method}" if (not english and "trong " in text.casefold()) else method
    return text.replace(file, label, 1)