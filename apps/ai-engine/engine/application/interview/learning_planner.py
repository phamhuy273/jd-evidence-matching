"""Deterministic review policy. Inputs contain only the current student's selected skills."""
from datetime import datetime, timedelta, timezone
import hashlib
import re

from .experience_operations import operation_for
from .response_guard import extract_methods
from .scenarios import near_duplicate
from .rubric import CURATED_CORE_KNOWLEDGE, HTTP_FAILURES

TOPICS = {key: item["title"] for key, item in CURATED_CORE_KNOWLEDGE.items()}
CATALOG_VERSION = "v1"
FOCUS = "g-"
# One opening question and one deeper question, then the plan moves to the next skill.
QUESTIONS_PER_SKILL = 2
PATTERNS = {
    "db.transaction_boundary": r"transaction|rollback|commit|giao dịch",
    "spring.request_param_default": r"requestparam|defaultvalue|giá trị mặc định",
    "jwt.expiration_revocation": r"expir|revo|logout|hết hạn|còn hạn|thu hồi",
    "jwt.sign_vs_encrypt": r"signwith|signing|encrypt|chữ ký|mã hóa|ký token",
    "http.failure_modes": HTTP_FAILURES,
}
REASONS = {
    "gap": "Kiểm tra lại phần còn vướng",
    "retry": "Thử giải thích độc lập sau khi được hỗ trợ",
    "due": "Đến lượt ôn lại",
    "new": "Chủ đề mới trong yêu cầu đã chọn",
    "extend": "Thử vận dụng ở tình huống khác",
}


def concept_for(skill, proposed, question):
    if proposed not in PATTERNS:
        return ""
    hints = CURATED_CORE_KNOWLEDGE[proposed]["skill_hints"]
    if not any(h in skill.casefold() for h in hints):
        return ""
    return proposed if re.search(PATTERNS[proposed], question, re.I) else ""


def focus_id(skill, title):
    """A gap outside the catalog keeps its own identity until a later question retests it."""
    text = " ".join(f"{skill}|{title}".casefold().split())
    return FOCUS + hashlib.sha256(text.encode()).hexdigest()[:12]


def topic_of(row):
    return TOPICS.get(row.get("concept_id"), "") or row.get("focus_title", "")


def due_in(row):
    if row["level"] == "MISCONCEPTION" or row.get("conflict"):
        return 1
    if row["level"] == "PARTIAL" or row.get("needs_independent_retry"):
        return 3
    return 14 if row.get("transferred") else 7


def due_date(row):
    when = row["assessed_at"]
    if isinstance(when, datetime):
        when = when.astimezone(timezone.utc).date()
    return when + timedelta(days=due_in(row))


def priority(row):
    rank = {"MISCONCEPTION": 0, "PARTIAL": 1}.get(row["level"], 2 if row.get("needs_independent_retry") else 3)
    return (0 if row.get("conflict") else rank, due_date(row))


def plan(names, history, today=None):
    today = today or datetime.now(timezone.utc).date()
    # Equal urgency is settled by name, so the path a student sees is the path the next session follows.
    known = sorted((n for n in names if n in history), key=lambda n: (*priority(history[n]), n.casefold()))
    new = [n for n in names if n not in history]
    gaps = [n for n in known if priority(history[n])[0] < 3]
    due = sorted((n for n in known if due_date(history[n]) <= today), key=lambda n: (due_date(history[n]), n.casefold()))
    first = gaps[:1]
    second = [n for n in due if n not in first][:1]
    ordered = dict.fromkeys(first + second + new[:1] + gaps + due + new + known)
    result = {}
    for name in ordered:
        row = history.get(name, {})
        kind = ("new" if not row else "retry" if row.get("needs_independent_retry")
                else "gap" if name in gaps else "due" if name in due else "extend")
        result[name] = dict(reason=REASONS[kind], topic=topic_of(row),
                            challenge="apply" if kind == "extend" else "explain")
    return result


def next_card(cards, visited, active_id, *, skill=None, leaving=None):
    """The first prepared question nobody has opened yet, in the order the plan gave them."""
    for card in cards:
        if (card.get("origin_turn_kind") == "PREPARE" and card["id"] not in visited and card["id"] != active_id
                and (skill is None or card["skill_key"] == skill) and card["skill_key"] != leaving):
            return card
    return None


def focus_for(row, target):
    """What the next question should make the student use again. Never the student's own words."""
    if not row or not row.get("focus_title"):
        return None
    return dict(concept_id=row["concept_id"], title=row["focus_title"], note=row.get("focus_note", ""),
                reason=target["reason"], challenge=target["challenge"])


def fingerprint(code):
    methods = extract_methods(code)
    identity = methods[0] if methods else " ".join(code.split())
    return hashlib.sha256(identity.encode()).hexdigest()


def review_question(review, source, english, used=()):
    """Alternate between two events, so the same gap is not tested with the same words every time."""
    texts = _review_texts(review, source, english)
    return next((t for t in texts if not near_duplicate(t, used, 0.6)), texts[len(used) % len(texts)])


def _review_texts(review, source, english):
    name = source["file_path"].split("/")[-1]
    topic = review["topic"]
    if english:
        topic = {"http.failure_modes":"HTTP and connection failures","db.transaction_boundary":"transaction boundaries",
                 "spring.request_param_default":"RequestParam defaults","jwt.sign_vs_encrypt":"signing versus encryption",
                 "jwt.expiration_revocation":"expiration and revocation"}[review["concept_id"]]
        return [f"How does {name} at line {source['line_start']} handle {topic} in an edge case?"]
    methods = extract_methods(source.get("snippet") or source.get("code") or "")
    where = f"hàm {methods[0]} của {name}" if methods else name
    second = {
        "db.transaction_boundary": f"Khách vừa bị trừ tiền thì bước ghi hóa đơn báo lỗi. Với đoạn mã trong {where}, giao dịch có hoàn lại khoản tiền đó không?",
        "spring.request_param_default": f"Đối tác gọi thử API nhưng để trống một tham số. Với đoạn mã trong {where}, @RequestParam sẽ trả giá trị mặc định hay báo lỗi?",
        "jwt.expiration_revocation": f"Khách báo mất điện thoại và vừa đổi mật khẩu. Với đoạn mã trong {where}, token cũ trên máy đó còn dùng được tới khi hết hạn không?",
        "jwt.sign_vs_encrypt": f"Một người sửa vai trò của mình trong payload rồi gửi lại token. Với đoạn mã trong {where}, chữ ký giúp máy chủ nhận ra điều đó như thế nào?",
        "http.failure_modes": f"Đối tác trả lỗi HTTP 500 suốt buổi sáng, buổi chiều thì kết nối bị timeout. Đoạn mã trong {where} xử lý hai trường hợp đó khác nhau ra sao?",
    }
    first = {
        "db.transaction_boundary": f"Máy chủ mất điện khi một đơn hàng mới ghi được một nửa. Với đoạn mã trong {where}, giao dịch có được rollback trọn vẹn không?",
        "spring.request_param_default": f"Một ứng dụng bản cũ gọi API mà quên gửi tham số. Với đoạn mã trong {where}, @RequestParam sẽ nhận giá trị mặc định nào?",
        "jwt.expiration_revocation": f"Một nhân viên vừa nghỉ việc nhưng token vẫn còn hạn. Với đoạn mã trong {where}, token đó có bị thu hồi không?",
        "jwt.sign_vs_encrypt": f"Có người chép được một token và mở phần payload ra xem. Với cách ký token trong {where}, họ đọc được thông tin gì?",
        "http.failure_modes": f"Mạng của đối tác vừa đứt nên không có phản hồi. Đoạn mã trong {where} phân biệt mất kết nối với lỗi HTTP 500 như thế nào?",
    }
    return [first[review["concept_id"]], second[review["concept_id"]]]


def target_source(keys, sources, row):
    """Never attach old source references. Unknown operations cannot prove transfer."""
    if not row or row.get("concept_id") not in PATTERNS:
        return None
    op = row.get("operation", "unknown")
    matches = []
    for key in keys:
        src = sources[key]
        code = src.get("code") or src.get("snippet", "")
        if not re.search(PATTERNS[row["concept_id"]], code, re.I):
            continue
        if op != "unknown" and operation_for({"code":code}) != op:
            continue
        repeated = fingerprint(code) in row.get("source_fingerprints", [])
        matches.append((repeated, key))
    return min(matches, key=lambda pair: pair[0]) if matches else None
