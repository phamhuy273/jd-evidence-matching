"""Conservative prompts for clarification, never verdicts or extra turns."""
import re

TOPICS = {
    "dữ liệu đầu vào": (
        r"\b(dữ liệu không hợp lệ|kiểm tra dữ liệu|xác thực dữ liệu|kiểm tra hợp lệ|hợp lệ|"
        r"validation|validate|invalid data|invalid input|dto|requestbody|request body|"
        r"body|request|tham số|đầu vào|payload|parameters?|input|\w+request|"
        r"trường rỗng|không trống|rỗng|null|blank|định dạng|valid|bad request)\b"
    ),
    "phương thức HTTP": (
        r"(?:@(?:get|post|put|delete|patch)mapping\b|"
        r"\b(?:phương thức http|http\s*(?:method|verb)|http|verb)\b|"
        r"\b(?:dùng|là|sử dụng|uses?|is|via)\s+(?:get|post|put|delete|patch)\b)"
    ),
    "vị trí lưu dữ liệu": r"\b(?:concurrenthashmap|hashmap|in-memory|in memory|bộ nhớ tạm|trong bộ nhớ|lưu tạm|storage|store)\b",
    "giao dịch": r"\b(transaction(?:s|al)?|giao dịch|rollback|roll back|commit)\b",
    "bộ nhớ đệm": r"\b(cache|redis|bộ nhớ đệm|ttl)\b",
    "xác thực": r"\b(jwt|token|xác thực|authentication|authorization|phân quyền)\b",
    "phân trang": r"\b(offset|pagination|phân trang|cursor)\b",
    "đồng thời": (
        r"\b(race condition|xử lý đồng thời|chạy đồng thời|truy cập đồng thời|cập nhật đồng thời|"
        r"nhiều\s+(?:luồng|request|yêu cầu|người dùng)\s+đồng thời|"
        r"concurrency|concurrent|locking|khóa lạc quan|synchronized|mutex|deadlock)\b"
    ),
}


def topics(text):
    return {name for name, pattern in TOPICS.items() if re.search(pattern, text, re.I)}


def probe(question, answer, code):
    if not question or not answer:
        return ""
    # An assertion about current code is different from a hypothetical improvement.
    claim = answer.casefold()
    if not re.search(r"\b(nếu|sẽ|có thể|đề xuất|không|chưa|thay vì|would|could|not|instead)\b", claim):
        for method in ("get","post","put","delete","patch"):
            if re.search(rf"\b(dùng|là|sử dụng|uses?|is) {method}\b", claim):
                verbs = set(re.findall(r"@(get|post|put|delete|patch)(?:mapping)?\b", code.casefold()))
                if len(verbs)==1 and method not in verbs:
                    return "hỏi lại trung lập để sinh viên chỉ ra căn cứ cho phương thức HTTP vừa nêu"
        if re.search(r"\b(dùng|sử dụng|uses?|using) redis\b", claim) and re.search(
                r"\b(?:Concurrent)?HashMap\b", code) and "redis" not in code.casefold():
            return "hỏi lại trung lập về vị trí lưu dữ liệu mà sinh viên vừa mô tả trong hàm"
    asked, replied = topics(question), topics(answer)
    if len(asked)==1 and replied and asked.isdisjoint(replied):
        return "hỏi lại trung lập về " + next(iter(asked)) + " vì câu trả lời có thể lệch trọng tâm"
    return ""