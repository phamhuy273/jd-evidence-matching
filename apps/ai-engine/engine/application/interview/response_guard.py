"""Keep risky spoken turns private until the complete caption is checked."""
import re
from .practice_probe import TOPICS, topics

_KEYWORDS = {
    "if", "for", "while", "catch", "switch", "try", "else", "return",
    "synchronized", "with", "match", "case", "super", "this", "new",
    "constructor", "typeof", "sizeof", "assert", "elif", "except",
    "lambda", "function", "async", "await", "class", "interface",
    "record", "enum", "do", "var", "let", "const", "def", "fun",
}

_GAP_VI = {
    "java": "Khi lưu lượng tăng đột biến, bạn sẽ giới hạn số tác vụ chạy đồng thời trong Java như thế nào?",
    "spring boot": "Trong Spring Boot, bạn sẽ xử lý thế nào khi dịch vụ bên ngoài phản hồi quá chậm?",
    "spring security": "Trong Spring Security, bạn sẽ thiết kế bộ lọc phân quyền cho các endpoint nhạy cảm như thế nào?",
    "jwt": "Nếu dùng JWT cho hệ thống này, bạn sẽ xử lý việc thu hồi token khi người dùng đăng xuất như thế nào?",
    "oauth2": "Khi tích hợp OAuth2, bạn sẽ kiểm soát việc làm mới access token và bảo vệ callback như thế nào?",
    "postgresql": "Khi bảng dữ liệu trên PostgreSQL lớn dần, bạn sẽ kiểm tra và tối ưu truy vấn chậm như thế nào?",
    "sql": "Khi truy vấn SQL bắt đầu chậm do bảng phình to, bạn sẽ chẩn đoán và tối ưu chỉ mục như thế nào?",
    "mysql": "Trong MySQL, bạn sẽ thiết kế giao dịch và chỉ mục thế nào để tránh khóa bảng khi ghi nhiều?",
    "jpa": "Khi dùng JPA tải danh sách có quan hệ lồng nhau, bạn tránh lỗi truy vấn N+1 như thế nào?",
    "hibernate": "Khi dùng Hibernate, bạn kiểm soát vấn đề truy vấn N+1 và trạng thái lazy loading như thế nào?",
    "hibernate/jpa": "Khi dùng Hibernate/JPA, bạn kiểm soát vấn đề truy vấn N+1 và giao dịch như thế nào?",
    "redis": "Nếu bổ sung Redis làm bộ nhớ đệm cho dự án, bạn sẽ xử lý đồng bộ cache khi dữ liệu gốc thay đổi như thế nào?",
    "mongodb": "Khi mô hình hóa dữ liệu bằng MongoDB cho dự án này, bạn chọn nhúng tài liệu hay tham chiếu dựa trên tiêu chí nào?",
    "docker": "Khi đóng gói dự án bằng Docker cho môi trường triển khai, bạn tối ưu kích thước image và biến cấu hình như thế nào?",
    "rest api": "Khi thiết kế REST API cho luồng ghi quan trọng, bạn đảm bảo tính idempotent khi client gửi lại yêu cầu như thế nào?",
    "react": "Trên giao diện React của dự án, bạn tránh render dư thừa và xử lý trạng thái lỗi mạng như thế nào?",
    "typescript": "Khi dùng TypeScript kết nối với backend, bạn đảm bảo kiểu dữ liệu phản hồi luôn khớp hợp đồng API như thế nào?",
    "javascript": "Trong JavaScript bất đồng bộ, bạn xử lý lỗi và hủy yêu cầu cũ khi người dùng thao tác liên tiếp như thế nào?",
    "node.js": "Trên Node.js, bạn ngăn một tác vụ nặng làm nghẽn event loop ảnh hưởng các yêu cầu khác như thế nào?",
    "nestjs": "Trong NestJS, bạn tách trách nhiệm giữa Guard, Pipe và Service cho một luồng nghiệp vụ như thế nào?",
    "express": "Trong Express, bạn tổ chức middleware xác thực và gom lỗi tập trung cho các route bất đồng bộ như thế nào?",
    "python": "Trong Python, bạn cô lập lỗi và giới hạn thời gian chờ khi gọi dịch vụ bên ngoài như thế nào?",
    "fastapi": "Trong FastAPI, bạn tách tác vụ nặng khỏi vòng lặp bất đồng bộ để không làm chậm các request khác như thế nào?",
    "junit": "Khi viết kiểm thử bằng JUnit cho tầng service, bạn dựa vào tiêu chí nào để quyết định phần cần mock?",
    "jest": "Khi viết kiểm thử bằng Jest cho luồng bất đồng bộ, bạn kiểm chứng các ca lỗi và biên như thế nào?",
    "kafka": "Nếu dùng Kafka cho tác vụ nền, bạn xử lý việc tiêu thụ trùng thông điệp hoặc lỗi giữa chừng như thế nào?",
    "rabbitmq": "Nếu dùng RabbitMQ cho hàng đợi công việc, bạn thiết kế cơ chế thử lại và dead-letter queue như thế nào?",
    "graphql": "Nếu triển khai GraphQL cho dự án này, bạn hạn chế truy vấn quá sâu và lỗi N+1 như thế nào?",
}

_GAP_EN = {
    "java": "How would you limit concurrent Java tasks during a traffic spike?",
    "spring boot": "How would you handle external service timeouts in Spring Boot?",
    "spring security": "How would you structure role-based access rules in Spring Security?",
    "jwt": "How would you handle JWT revocation when a user signs out early?",
    "oauth2": "How would you secure token refresh and callback validation in OAuth2?",
    "postgresql": "How would you diagnose and optimize a slow query in PostgreSQL?",
    "sql": "How would you design indexes and inspect query plans for a slow SQL query?",
    "mysql": "How would you prevent lock contention on busy tables in MySQL?",
    "jpa": "How would you avoid N+1 query issues when loading relations with JPA?",
    "hibernate": "How would you manage lazy loading and N+1 queries in Hibernate?",
    "redis": "How would you keep a Redis cache consistent when underlying data changes?",
    "docker": "How would you optimize your Docker image size and runtime secrets for deployment?",
    "rest api": "How would you make a mutating REST API endpoint safe against duplicate retries?",
    "react": "How would you handle request failures and avoid redundant renders in React?",
    "typescript": "How would you validate runtime API payloads against TypeScript types?",
    "nestjs": "How would you separate Guards, Pipes, and Services in a NestJS request flow?",
    "python": "How would you enforce timeouts and error isolation for external calls in Python?",
    "fastapi": "How would you avoid blocking the event loop with heavy work in FastAPI?",
    "junit": "When writing JUnit tests for a service layer, which dependencies would you mock?",
    "jest": "How would you test error paths and async edge cases with Jest?",
}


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


def safe_reply(text, cue):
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
    if re.search(
        r"\bsrc-\d+\b|\bpha\s+(?:warm|deep|gap|wrap)\b|"
        r"\b(?:get_interview_phase|read_code_context|search_evidence|get_skill_gaps)\b|\[điều phối",
        cleaned, re.I,
    ):
        return False
    # Never give answers, verdicts, praise, or lecturer wrap-ups mid-interview.
    if re.search(
        r"đáp án|trả lời đúng|đúng rồi|hoàn toàn đúng|chính xác rồi|rất chính xác|"
        r"bạn nói đúng|trả lời rất tốt|bạn sai rồi|câu trả lời sai|xuất sắc|tuyệt vời|"
        r"thực ra|bởi vì|the answer|correct answer|that'?s correct|you'?re right|"
        r"you are wrong|great answer|bạn hiểu chưa|bạn đã rõ chưa",
        cleaned, re.I,
    ):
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
        r"hay không|\bcó\b.+\bkhông\b|\b(gì|nào|đâu|how|why|what|where|which|when)\b|"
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
        traits = _code_traits(src)
        if "luồng xử lý nghiệp vụ" in cue:
            if english:
                if not traits["has_params"]:
                    pool = [
                        f"How does {name} coordinate with the underlying service and shape its response?",
                        f"What happens in {name} if the downstream call fails or returns empty data?",
                    ]
                elif traits["is_bean_config"]:
                    pool = [
                        f"What conditions control the startup execution path in {name}?",
                        f"How does {name} wire its dependencies and trigger the main action?",
                    ]
                else:
                    pool = [
                        f"How does {name} process input and pass data to the next layer?",
                        f"What happens step by step inside {name} before returning a result?",
                        f"How does {name} coordinate with downstream dependencies?",
                    ]
            else:
                if not traits["has_params"]:
                    pool = [
                        f"Trong {name}, luồng gọi sang tầng dịch vụ và đóng gói kết quả trả về diễn ra như thế nào?",
                        f"Nếu lời gọi bên trong {name} trả về rỗng hoặc gặp lỗi, hệ thống xử lý ra sao?",
                        f"Khi dữ liệu danh sách trong {name} tăng lớn, bạn sẽ tối ưu luồng truy xuất ra sao?",
                    ]
                elif traits["is_bean_config"]:
                    pool = [
                        f"Trong {name}, điều kiện nào quyết định việc kích hoạt luồng khởi tạo chính?",
                        f"Luồng phụ thuộc và trình tự thực thi trong {name} khi ứng dụng khởi động diễn ra ra sao?",
                        f"Nếu biến cấu hình dùng trong {name} bị thiếu hoặc sai định dạng, hành vi hệ thống ra sao?",
                    ]
                else:
                    pool = [
                        f"Trong {name}, dữ liệu đầu vào được xử lý và chuyển sang tầng tiếp theo như thế nào?",
                        f"Luồng phối hợp giữa {name} với các thành phần phụ thuộc bên dưới diễn ra ra sao?",
                        f"Trong {name}, điều kiện rẽ nhánh chính ảnh hưởng đến kết quả trả về như thế nào?",
                        f"Nếu lời gọi phụ thuộc bên trong {name} gặp sự cố, hệ thống phản hồi ra sao?",
                    ]
            return _pick_diverse(pool, used_questions)
        if "quyết định thiết kế và cách" in cue:
            if english:
                pool = (
                    [
                        f"What edge cases could break the main flow in {name}?",
                        f"How would {name} behave if its downstream dependency timed out?",
                    ]
                    if not traits["has_params"]
                    else [
                        f"How does {name} handle invalid input or unexpected edge cases?",
                        f"How does {name} handle failures from downstream calls?",
                        f"Why did you structure the control flow in {name} this way?",
                    ]
                )
            else:
                pool = (
                    [
                        f"Trong {name}, tình huống biên nào có thể làm thay đổi kết quả trả về?",
                        f"Nếu dịch vụ mà {name} gọi tới bị chậm hoặc lỗi, bạn xử lý ca biên này ra sao?",
                        f"Vì sao bạn tách trách nhiệm của {name} theo cấu trúc hiện tại?",
                    ]
                    if not traits["has_params"]
                    else [
                        f"Trong {name}, bạn xử lý thế nào khi dữ liệu đầu vào không hợp lệ?",
                        f"Nếu thao tác phụ thuộc bên trong {name} thất bại giữa chừng, hệ thống xử lý ra sao?",
                        f"Trường hợp biên nào trong {name} dễ gây lỗi nhất nếu yêu cầu thay đổi?",
                    ]
                )
            return _pick_diverse(pool, used_questions)
        pool = (
            [
                f"How would you test the main behavior and edge cases in {name}?",
                f"What would you change in {name} if concurrent load increased sharply?",
                f"Which failure mode in {name} would you monitor first in production?",
            ]
            if english
            else [
                f"Bạn sẽ kiểm thử luồng xử lý chính trong {name} như thế nào?",
                f"Nếu có nhiều yêu cầu gọi đồng thời vào {name}, rủi ro nào cần kiểm soát trước tiên?",
                f"Nếu yêu cầu nghiệp vụ thay đổi ở {name}, bạn điều chỉnh thiết kế ra sao để ít ảnh hưởng nhất?",
            ]
        )
        return _pick_diverse(pool, used_questions)
    if cue.startswith("gap "):
        name = cue.split(" ·")[0][4:]
        key = " ".join(name.casefold().split())
        table = _GAP_EN if english else _GAP_VI
        if key in table:
            return table[key]
        return (
            f"How would you integrate {name} into this project to handle a real production requirement?"
            if english
            else f"Nếu áp dụng {name} vào dự án hiện tại, bạn sẽ thiết kế luồng tích hợp và xử lý lỗi như thế nào?"
        )
    return "Which feature did you implement?" if english else "Bạn trực tiếp phụ trách tính năng nào?"


def binding(cue, skills):
    phase, _, name = cue.partition(" ·")[0].partition(" ")
    skill = next((s for s in skills if s["name"] == name), {})
    keys = [k for k in skill.get("anchors", {}) if f" {k} (" in cue] if phase == "deep" else []
    return dict(phase=phase, skill=skill.get("name"), source_keys=keys[:1],
                clarification="hỏi lại trung lập" in cue)


def grounded(text, meta, sources):
    def compact(value):
        return "".join(c for c in value.lower() if c.isalnum())
    if meta["phase"] == "gap":
        return bool(meta["skill"] and compact(meta["skill"]) in compact(text))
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