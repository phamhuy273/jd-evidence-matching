"""Deterministic review policy. Inputs contain only the current student's selected skills."""
from datetime import datetime, timedelta, timezone
import hashlib
import re

from .experience_operations import operation_for
from .response_guard import extract_methods
from .rubric import CURATED_CORE_KNOWLEDGE, HTTP_FAILURES

TOPICS = {key: item["title"] for key, item in CURATED_CORE_KNOWLEDGE.items()}
CATALOG_VERSION = "v1"
PATTERNS = {
    "db.transaction_boundary": r"transaction|rollback|commit|giao dịch",
    "spring.request_param_default": r"requestparam|defaultvalue|giá trị mặc định",
    "jwt.expiration_revocation": r"expir|revo|logout|hết hạn|thu hồi",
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


def due_in(row):
    if row["level"] == "MISCONCEPTION":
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
    return ({"MISCONCEPTION": 0, "PARTIAL": 1}.get(row["level"], 2 if row.get("needs_independent_retry") else 3),
            due_date(row))


def plan(names, history, today=None):
    today = today or datetime.now(timezone.utc).date()
    known = sorted((n for n in names if n in history), key=lambda n: priority(history[n]))
    new = [n for n in names if n not in history]
    gaps = [n for n in known if priority(history[n])[0] < 3]
    due = sorted((n for n in known if due_date(history[n]) <= today), key=lambda n: due_date(history[n]))
    first = gaps[:1]
    second = [n for n in due if n not in first][:1]
    ordered = dict.fromkeys(first + second + new[:1] + gaps + due + new + known)
    result = {}
    for name in ordered:
        row = history.get(name, {})
        kind = ("new" if not row else "retry" if row.get("needs_independent_retry")
                else "gap" if name in gaps else "due" if name in due else "extend")
        result[name] = dict(reason=REASONS[kind], topic=TOPICS.get(row.get("concept_id"), ""),
                            challenge="apply" if kind == "extend" else "explain")
    return result


def fingerprint(code):
    methods = extract_methods(code)
    identity = methods[0] if methods else " ".join(code.split())
    return hashlib.sha256(identity.encode()).hexdigest()


def review_question(review, source, english):
    name = source["file_path"].split("/")[-1]
    topic = review["topic"]
    if english:
        topic = {"http.failure_modes":"HTTP and connection failures","db.transaction_boundary":"transaction boundaries",
                 "spring.request_param_default":"RequestParam defaults","jwt.sign_vs_encrypt":"signing versus encryption",
                 "jwt.expiration_revocation":"expiration and revocation"}[review["concept_id"]]
        return f"How does {name} at line {source['line_start']} handle {topic} in an edge case?"
    where = f"{name} ở dòng {source['line_start']}"
    return {
        "db.transaction_boundary": f"Máy chủ mất điện khi một đơn hàng mới ghi được một nửa. Với đoạn mã trong {where}, giao dịch có được rollback trọn vẹn không?",
        "spring.request_param_default": f"Một ứng dụng bản cũ gọi API mà quên gửi tham số. Với đoạn mã trong {where}, @RequestParam sẽ nhận giá trị mặc định nào?",
        "jwt.expiration_revocation": f"Một nhân viên vừa nghỉ việc nhưng token vẫn còn hạn. Với đoạn mã trong {where}, token đó có bị thu hồi không?",
        "jwt.sign_vs_encrypt": f"Có người chép được một token và mở phần payload ra xem. Với cách ký token trong {where}, họ đọc được thông tin gì?",
        "http.failure_modes": f"Mạng của đối tác vừa đứt nên không có phản hồi. Đoạn mã trong {where} phân biệt mất kết nối với lỗi HTTP 500 như thế nào?",
    }.get(review["concept_id"], f"Trong {where}, bạn giải thích thế nào về {topic.lower()} khi gặp ca biên?")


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
