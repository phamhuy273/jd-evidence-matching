"""Concept-level qualitative assessment rubric for Evi Student Practice (Milestone E8.6a).

Zero numeric scores, percentages, rankings, or pass/fail labels.
Every judgment maps to one of 4 qualitative levels paired with independent
support level and source-grounding level.
"""

import re
from typing import Any

RUBRIC_VERSION = "e8.6-v1"

LEVELS = ("UNDERSTOOD", "PARTIAL", "MISCONCEPTION", "INSUFFICIENT")

LEVEL_LABELS: dict[str, str] = {
    "UNDERSTOOD": "Đã hiểu",
    "PARTIAL": "Cần hiểu thêm",
    "MISCONCEPTION": "Đang hiểu sai",
    "INSUFFICIENT": "Chưa đủ dữ liệu",
}

SUPPORT_LEVELS = ("INDEPENDENT", "GUIDED_HINT", "SELF_CORRECTED", "UNSUPPORTED")

SUPPORT_LABELS: dict[str, str] = {
    "INDEPENDENT": "Độc lập",
    "GUIDED_HINT": "Có hỗ trợ gợi ý",
    "SELF_CORRECTED": "Tự sửa sau câu làm rõ",
    "UNSUPPORTED": "Chưa có câu trả lời xác nhận",
}

REASON_CODES: dict[str, str] = {
    "SELF_REPORTED_UNKNOWN": "Cần học từ đầu",
    "EXPERIENCE_GAP_ONLY": "Chưa có trải nghiệm trực tiếp ở phần này",
    "TRANSCRIPT_UNCERTAIN": "Chưa chắc chắn nội dung chép lời giọng nói",
    "SKIPPED": "Đã bỏ qua câu hỏi",
    "UNANSWERED": "Chưa trả lời",
    "MISSING_EVIDENCE": "Kho mã chưa đủ căn cứ để kết luận thao tác",
    "CONFLICTING_SIGNALS": "Cần kiểm tra lại do hai lượt trả lời chưa nhất quán",
    "TECHNICAL_UNAVAILABLE": "Chưa nhận xét được lượt này do lỗi kỹ thuật",
}

# Approved curated core knowledge entries for canonical misconceptions & conceptual checks.
# Never inferred from unverified repo comments or raw imports.
CURATED_CORE_KNOWLEDGE: dict[str, dict[str, Any]] = {
    "jwt.sign_vs_encrypt": {
        "concept_id": "jwt.sign_vs_encrypt",
        "title": "Phân biệt ký (JWS) và mã hóa JWT",
        "skill_hints": ("jwt", "security"),
        "keywords": ("signwith", "hmac", "hs256", "jws", "payload", "mã hóa", "encrypt", "base64"),
        "expected_core_points": [
            "Chữ ký (signWith / JWS) đảm bảo tính toàn vẹn và phát hiện payload bị chỉnh sửa khi xác minh.",
            "Payload JWT chuẩn chỉ mã hóa Base64Url chứ không giữ bí mật nội dung trừ khi dùng JWE.",
        ],
        "misconception_signals": [
            "cho rằng signWith mã hóa/giấu payload",
            "cho rằng người khác không đọc được payload khi chưa có secret key",
            "nhầm lẫn chữ ký số với mã hóa bí mật",
        ],
        "clarify_prompt": "Theo bạn, một người nhận được chuỗi JWT có giải mã được phần payload mà không cần khóa bí mật không, và bước ký giúp bảo vệ điều gì?",
    },
    "spring.request_param_default": {
        "concept_id": "spring.request_param_default",
        "title": "Ý nghĩa defaultValue trên @RequestParam",
        "skill_hints": ("rest", "spring", "java"),
        "keywords": ("requestparam", "defaultvalue", "world", "query", "tham số", "name"),
        "expected_core_points": [
            "Khi client không gửi query parameter, Spring tự động gán giá trị từ defaultValue thay vì ném lỗi thiếu tham số.",
        ],
        "misconception_signals": [
            "khẳng định luôn báo lỗi 400 dù đã khai báo defaultValue",
        ],
        "clarify_prompt": "Chi tiết nào trong khai báo @RequestParam(defaultValue = ...) giúp bạn dự đoán kết quả như vậy?",
    },
    "jwt.expiration_revocation": {
        "concept_id": "jwt.expiration_revocation",
        "title": "Thời hạn JWT và cơ chế thu hồi token",
        "skill_hints": ("jwt", "spring security", "security"),
        "keywords": ("expiration", "exp", "revoke", "revoked", "logout", "tokenrepository", "filter"),
        "expected_core_points": [
            "JWT tự mang mốc hết hạn (exp) trong payload nhưng nếu không kiểm tra danh sách thu hồi/TokenRepository ở filter thì token cũ chưa hết hạn vẫn có thể hợp lệ.",
        ],
        "misconception_signals": [
            "cho rằng JWT stateless tự hết hiệu lực ngay khi client xóa token ở trình duyệt hoặc đổi mật khẩu mà không cần store/filter",
        ],
        "clarify_prompt": "Nếu chưa kiểm tra trạng thái thu hồi ở phía server khi xác minh token, JWT còn hạn nhưng người dùng đã logout sẽ được xử lý ra sao?",
    },
    "http.failure_modes": {
        "concept_id": "http.failure_modes",
        "title": "Phân biệt lỗi HTTP và lỗi kết nối",
        "skill_hints": ("api", "http", "rest", "spring", "java", "webclient", "node", "python"),
        "keywords": ("http", "onstatus", "connection", "timeout"),
        "expected_core_points": [
            "HTTP 500 là phản hồi từ máy chủ. Khi không kết nối được có thể chưa có phản hồi HTTP.",
            "Đối chiếu đường xử lý từng trường hợp với mã nguồn được cung cấp.",
        ],
        "misconception_signals": ["cho rằng mất kết nối luôn trả về HTTP 500"],
        "clarify_prompt": "Trong từng trường hợp, phía gọi đã nhận được phản hồi HTTP hay chưa?",
    },
    "db.transaction_boundary": {
        "concept_id": "db.transaction_boundary",
        "title": "Biên giao dịch và tính toàn vẹn dữ liệu",
        "skill_hints": ("postgresql", "sql", "spring", "database"),
        "keywords": ("transaction", "transactional", "rollback", "commit", "lock", "atomic"),
        "expected_core_points": [
            "Giao dịch giúp toàn bộ thao tác ghi cùng thành công hoặc cùng rollback khi có lỗi giữa chừng.",
        ],
        "misconception_signals": [
            "cho rằng các lệnh SQL rời rạc tự động rollback cùng nhau mà không cần transaction",
        ],
        "clarify_prompt": "Nếu bước ghi thứ hai gặp ngoại lệ khi không bọc chung transaction thì dữ liệu ở bước một sẽ ra sao?",
    },
}

_UNKNOWN_PATTERNS = (
    re.compile(r"\bem\s+(chưa|không|kh)\s+biết\b", re.IGNORECASE),
    re.compile(r"\b(chưa|không)\s+(rõ|nắm|nhớ)\b", re.IGNORECASE),
    re.compile(r"\bchưa\s+từng\s+học\b", re.IGNORECASE),
    re.compile(r"\bdo\s+not\s+know\b|\bdon't\s+know\b", re.IGNORECASE),
)

_EXPERIENCE_ONLY_PATTERNS = (
    re.compile(r"\b(em|tôi|mình)\s+chưa\s+(làm|triển\s*khai|dùng)\s+(phần|module|công\s*nghệ)\s+này\b", re.IGNORECASE),
    re.compile(r"\bchưa\s+từng\s+làm\s+thực\s+tế\b", re.IGNORECASE),
)


def is_self_reported_unknown(answer_text: str) -> bool:
    txt = (answer_text or "").strip()
    return bool(txt) and any(p.search(txt) for p in _UNKNOWN_PATTERNS)


def is_experience_gap_only(answer_text: str) -> bool:
    txt = (answer_text or "").strip()
    return bool(txt) and any(p.search(txt) for p in _EXPERIENCE_ONLY_PATTERNS)


HTTP_FAILURES = r"(?is)(?=.*(?:http|onstatus|statuscode|response\.status))(?=.*(?:connection|timeout|kết nối|requestexception|networkerror))"


def match_curated_core(skill_name: str, question_text: str, snippet_text: str = "") -> dict[str, Any] | None:
    # A nearby symbol (e.g. signWith in an expiration question) is not a learning objective.
    question = question_text.casefold()
    anchors = {
        "http.failure_modes": HTTP_FAILURES,
        "jwt.sign_vs_encrypt": r"\b(signwith|jws|chữ ký|ký token|mã hóa|encrypt|signature)\b",
        "spring.request_param_default": r"\b(defaultvalue|mặc định|thiếu name|không có name)\b",
        "jwt.expiration_revocation": r"\b(revoke|revoked|logout|thu hồi|đăng xuất|revocation)\b",
        "db.transaction_boundary": r"\b(transaction|transactional|rollback|giao dịch)\b",
    }
    context = f"{skill_name} {snippet_text}".casefold()
    for key, pattern in anchors.items():
        entry = CURATED_CORE_KNOWLEDGE[key]
        if not re.search(pattern, question):
            continue
        if not any(hint in context for hint in entry["skill_hints"]):
            continue
        if key == "http.failure_modes" and snippet_text and not re.search(HTTP_FAILURES, snippet_text):
            continue
        if key == "spring.request_param_default" and "defaultvalue" not in context + question:
            continue
        return entry
    return None


def find_forbidden_score_fields(data: Any) -> list[str]:
    """Return any numeric-score/pass-fail key paths if accidentally introduced."""
    forbidden = {"score", "total_score", "totalscore", "percent", "percentage", "grade", "rank", "pass_fail", "passed"}
    bad: list[str] = []
    if isinstance(data, dict):
        for k, v in data.items():
            if str(k).lower() in forbidden:
                bad.append(str(k))
            bad.extend(find_forbidden_score_fields(v))
    elif isinstance(data, list):
        for item in data:
            bad.extend(find_forbidden_score_fields(item))
    return bad
