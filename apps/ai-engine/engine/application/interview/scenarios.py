"""Everyday situations used when the model has no usable question for a turn."""
import re

# One event per skill. Each entry names its skill, so it can also open a skill that has no code evidence.
GAP_VI = {
    "java": "Đúng giờ mở bán, hàng nghìn người cùng bấm mua một lúc. Nếu phần xử lý viết bằng Java, bạn sẽ giới hạn số tác vụ chạy cùng lúc như thế nào?",
    "spring boot": "Dịch vụ của đối tác bỗng mất 30 giây mới trả lời. Trong ứng dụng Spring Boot, bạn sẽ làm gì để người dùng không phải chờ theo?",
    "spring security": "Một nhân viên bán hàng thử mở đường dẫn của trang quản trị. Với Spring Security, bạn sẽ chặn yêu cầu đó ở đâu?",
    "jwt": "Một nhân viên vừa nghỉ việc và tài khoản đã khóa, nhưng JWT của họ vẫn còn hạn. Bạn sẽ làm gì để token đó không gọi được API nữa?",
    "oauth2": "Người dùng gỡ quyền của ứng dụng trong tài khoản Google. Với luồng OAuth2 của bạn, hệ thống sẽ xử lý access token cũ như thế nào?",
    "postgresql": "Trang danh sách đơn hàng chạy nhanh lúc mới ra mắt, sau một năm mất 10 giây. Trên PostgreSQL, bạn sẽ tìm nguyên nhân như thế nào?",
    "sql": "Báo cáo cuối tháng bỗng chạy mất nửa tiếng dù câu SQL không đổi. Bạn sẽ kiểm tra điều gì đầu tiên?",
    "mysql": "Hai người cùng mua món hàng cuối cùng trong kho. Với MySQL, bạn sẽ làm gì để chỉ một đơn được ghi nhận?",
    "jpa": "Trang có 50 đơn hàng nhưng nhật ký cho thấy hơn 50 câu truy vấn. Nếu dùng JPA, bạn sẽ sửa ở đâu?",
    "hibernate": "Trang có 50 đơn hàng nhưng nhật ký cho thấy hơn 50 câu truy vấn. Nếu dùng Hibernate, bạn sẽ sửa ở đâu?",
    "jpa/hibernate": "Trang có 50 đơn hàng nhưng nhật ký cho thấy hơn 50 câu truy vấn. Nếu dùng JPA/Hibernate, bạn sẽ sửa ở đâu?",
    "hibernate/jpa": "Trang có 50 đơn hàng nhưng nhật ký cho thấy hơn 50 câu truy vấn. Nếu dùng Hibernate/JPA, bạn sẽ sửa ở đâu?",
    "redis": "Quản lý vừa đổi giá sản phẩm nhưng khách vẫn thấy giá cũ. Nếu giá được lưu tạm trong Redis, bạn sẽ xử lý như thế nào?",
    "mongodb": "Một bài viết nổi tiếng nhận hàng trăm nghìn bình luận. Với MongoDB, bạn sẽ lưu bình luận ở đâu để trang vẫn mở nhanh?",
    "docker": "Ứng dụng chạy tốt trên máy bạn nhưng dừng ngay khi lên máy chủ. Nếu đóng gói bằng Docker, bạn sẽ kiểm tra điều gì đầu tiên?",
    "rest api": "Mạng chậm nên khách bấm thanh toán hai lần. Bạn sẽ thiết kế REST API như thế nào để khách không bị trừ tiền hai lần?",
    "react": "Người dùng gõ nhanh vào ô tìm kiếm và kết quả cũ hiện đè lên kết quả mới. Trong React, bạn sẽ sửa lỗi này như thế nào?",
    "typescript": "Backend vừa đổi tên một trường mà không báo trước. Dự án TypeScript của bạn sẽ phát hiện việc đó ở đâu?",
    "javascript": "Người dùng bấm nút gửi ba lần liên tiếp vì chưa thấy phản hồi. Với JavaScript, bạn sẽ ngăn việc gửi trùng như thế nào?",
    "node.js": "Một người tải lên tệp rất lớn và mọi người khác thấy trang bị đứng. Trên Node.js, bạn sẽ xử lý việc này như thế nào?",
    "nestjs": "Một khách hàng gọi vào đường dẫn dành riêng cho quản trị viên. Trong NestJS, bạn sẽ chặn yêu cầu đó ở đâu?",
    "express": "Một route bất đồng bộ gặp lỗi và trình duyệt chờ mãi không có phản hồi. Trong Express, bạn sẽ sửa ở đâu?",
    "python": "Dịch vụ bên ngoài đứng im và tác vụ của bạn chờ mãi không xong. Trong Python, bạn sẽ xử lý như thế nào?",
    "fastapi": "Một người yêu cầu xuất báo cáo lớn và các yêu cầu khác bỗng chậm hẳn. Trong FastAPI, bạn sẽ xử lý như thế nào?",
    "junit": "Một lỗi tính sai tiền vừa lọt lên bản chạy thật dù kiểm thử đều xanh. Bạn sẽ viết thêm kiểm thử JUnit nào?",
    "mockito": "Kiểm thử chạy tốt cho tới ngày cổng thanh toán bảo trì. Bạn sẽ dùng Mockito như thế nào để kiểm thử không còn phụ thuộc cổng thật?",
    "jest": "Một lỗi mạng làm trang trắng dù kiểm thử đều xanh. Bạn sẽ viết thêm kiểm thử Jest nào?",
    "kafka": "Một thông điệp đặt hàng bị gửi lại hai lần. Nếu dùng Kafka, bạn sẽ làm gì để đơn hàng không bị tạo trùng?",
    "rabbitmq": "Một công việc trong hàng đợi lỗi đi lỗi lại và chặn các công việc phía sau. Với RabbitMQ, bạn sẽ xử lý như thế nào?",
    "graphql": "Một người gửi truy vấn lồng rất sâu làm máy chủ chậm hẳn. Với GraphQL, bạn sẽ hạn chế việc đó như thế nào?",
}

GAP_EN = {
    "java": "A sale opens and thousands of people click buy at once. How would you limit concurrent Java tasks?",
    "spring boot": "A partner service suddenly takes 30 seconds to answer. How would your Spring Boot application protect its users?",
    "spring security": "A sales employee opens an admin page address. Where would you block that request with Spring Security?",
    "jwt": "An employee has left and the account is locked, but their JWT has not expired. How would you stop that token from calling the API?",
    "oauth2": "A user removes your app from their Google account. How would your OAuth2 flow treat the old access token?",
    "postgresql": "An order list was fast at launch and takes 10 seconds a year later. How would you find the cause in PostgreSQL?",
    "sql": "A monthly report now takes half an hour although its SQL did not change. What would you check first?",
    "mysql": "Two people buy the last item in stock at the same moment. How would you use MySQL to accept only one order?",
    "jpa": "A page shows 50 orders but the log has more than 50 queries. Where would you fix this with JPA?",
    "hibernate": "A page shows 50 orders but the log has more than 50 queries. Where would you fix this with Hibernate?",
    "redis": "A manager changed a price but customers still see the old one. How would you fix this if prices are cached in Redis?",
    "docker": "The application runs on your laptop but stops at once on the server. What would you check first in its Docker setup?",
    "rest api": "A slow network makes a customer press pay twice. How would you design the REST API to avoid charging twice?",
    "react": "A user types quickly and old search results replace the new ones. How would you fix this in React?",
    "typescript": "The backend renamed a field without notice. Where would your TypeScript project catch that?",
    "nestjs": "A customer calls a route meant for administrators. Where would you block that request in NestJS?",
    "python": "An external service hangs and your task never finishes. How would you handle this in Python?",
    "fastapi": "One user exports a large report and every other request slows down. How would you handle this in FastAPI?",
    "junit": "A wrong total reached production although every test passed. Which JUnit test would you add?",
    "jest": "A network error left a blank page although every test passed. Which Jest test would you add?",
}

_AUTH_VI = [
    "Một nhân viên vừa nghỉ việc và tài khoản đã khóa, nhưng token vẫn còn hạn. Với đoạn mã trong {name}, người đó còn gọi được API không? Bạn sẽ sửa ở đâu?",
    "Có người gửi lên một token đã bị sửa nội dung. Đoạn mã trong {name} sẽ xử lý yêu cầu đó như thế nào?",
    "Một người dùng mở lại ứng dụng sau kỳ nghỉ dài và token đã hết hạn. Đoạn mã trong {name} sẽ phản ứng ra sao?",
]
_AUTH_EN = [
    "An employee has left and the account is locked, but the token has not expired. How does {name} treat their next API call?",
    "Someone sends a token whose content was changed. How does {name} handle that request?",
    "A user returns after a long holiday and the token has expired. How does {name} react?",
]
_ACCESS_VI = [
    "Một nhân viên bán hàng thử mở đường dẫn của trang quản trị. Với đoạn mã trong {name}, yêu cầu đó có đi qua được không? Bạn sẽ sửa ở đâu?",
    "Một người chưa đăng nhập gọi thẳng vào API. Đoạn mã trong {name} sẽ xử lý yêu cầu đó như thế nào?",
    "Nhóm vừa thêm một đường dẫn mới mà quên khai báo quyền. Với đoạn mã trong {name}, ai gọi được đường dẫn đó và vì đâu?",
]
_ACCESS_EN = [
    "A sales employee opens an admin page address. How does {name} treat that request?",
    "Someone who is not signed in calls the API directly. How does {name} handle that request?",
    "The team adds a route and forgets its access rule. What does {name} do with calls to it?",
]
_TEST_VI = [
    "Một đồng nghiệp vô tình sửa sai phần tính toán. Kiểm thử trong {name} có phát hiện ra không? Bạn sẽ bổ sung ở đâu?",
    "Kiểm thử trên máy bạn xanh nhưng trên máy chủ lại đỏ. Trong {name}, bạn sẽ kiểm tra điều gì đầu tiên?",
    "Khách hàng vừa báo một lỗi mà kiểm thử chưa bắt được. Bạn sẽ thêm trường hợp nào trong {name}?",
]
_TEST_EN = [
    "A colleague breaks the calculation by mistake. How would the tests in {name} reveal it?",
    "The tests pass on your laptop but fail on the server. What would you check first in {name}?",
    "A customer reports a bug the tests missed. Which case would you add to {name}?",
]
_UI_VI = [
    "Mạng của người dùng bị ngắt giữa chừng. Với đoạn mã trong {name}, họ sẽ nhìn thấy gì trên màn hình? Bạn sẽ sửa ở đâu?",
    "Người dùng bấm liên tiếp ba lần vì chưa thấy phản hồi. Đoạn mã trong {name} sẽ xử lý các lần bấm đó ra sao?",
    "Người dùng chuyển sang trang khác khi dữ liệu còn đang tải. Đoạn mã trong {name} sẽ phản ứng như thế nào?",
]
_UI_EN = [
    "A user loses the network halfway. What would they see with the code in {name}?",
    "A user clicks three times because nothing seems to happen. How does {name} handle those clicks?",
    "A user leaves the page while data is still loading. How does {name} react?",
]
_CONFIG_VI = [
    "Ứng dụng được chuyển sang máy chủ mới và một biến cấu hình bị bỏ quên. Với đoạn mã trong {name}, chuyện gì xảy ra khi khởi động?",
    "Một dịch vụ mà ứng dụng cần chưa kịp chạy. Đoạn mã trong {name} sẽ phản ứng ra sao khi ứng dụng khởi động?",
    "Một đồng nghiệp điền sai định dạng của một giá trị cấu hình. Với đoạn mã trong {name}, bạn sẽ nhận ra lỗi đó ở đâu?",
]
_CONFIG_EN = [
    "The application moves to a new server and one setting is forgotten. What happens in {name} at startup?",
    "A service the application needs is not up yet. How does {name} react at startup?",
    "A colleague enters a setting in the wrong format. Where would {name} reveal the mistake?",
]
_DOWNSTREAM_VI = [
    "Cơ sở dữ liệu vừa mất kết nối đúng lúc khách đang thao tác. Với đoạn mã trong {name}, khách sẽ nhận được gì? Bạn sẽ sửa ở đâu?",
    "Hai người cùng thao tác trên một bản ghi vào cùng một lúc. Đoạn mã trong {name} sẽ cho ra kết quả như thế nào?",
    "Sau một năm, dữ liệu tăng gấp trăm lần. Phần nào trong {name} sẽ chậm đi trước tiên?",
]
_DOWNSTREAM_EN = [
    "The database connection drops while a customer is working. What does the customer receive from {name}?",
    "Two people change the same record at the same moment. What result does {name} produce?",
    "After a year the data has grown a hundredfold. Which part of {name} slows down first?",
]
_INPUT_VI = [
    "Một ứng dụng bản cũ gửi lên dữ liệu thiếu một trường. Với đoạn mã trong {name}, yêu cầu đó sẽ được xử lý như thế nào? Bạn sẽ sửa ở đâu?",
    "Mạng chậm nên khách bấm gửi hai lần liên tiếp. Đoạn mã trong {name} sẽ xử lý lần gửi thứ hai ra sao?",
    "Một người cố tình gửi lên giá trị rất lớn và sai định dạng. Đoạn mã trong {name} sẽ phản ứng như thế nào?",
]
_INPUT_EN = [
    "An old app version sends data with one field missing. How does {name} handle that request?",
    "A slow network makes a customer submit twice. How does {name} treat the second request?",
    "Someone sends a huge value in the wrong format. How does {name} react?",
]
_EMPTY_VI = [
    "Hệ thống vừa ra mắt và chưa có dữ liệu nào. Với đoạn mã trong {name}, người dùng đầu tiên sẽ nhận được gì? Bạn sẽ sửa ở đâu?",
    "Phần mà đoạn mã này gọi tới bỗng ngừng hoạt động. Khi đó đoạn mã trong {name} sẽ phản ứng ra sao?",
    "Sau một năm, danh sách đã dài gấp trăm lần. Phần nào trong {name} sẽ chậm đi trước tiên?",
]
_EMPTY_EN = [
    "The system has just launched and holds no data. What does the first user receive from {name}?",
    "The part this code calls suddenly stops working. How does {name} react?",
    "After a year the list is a hundred times longer. Which part of {name} slows down first?",
]


_SETTINGS_FILE = re.compile(r"\.(?:ya?ml|properties|toml|env|json|xml|gradle)$|(?:^|/)[\w.-]*Dockerfile[\w.-]*$", re.I)


def _pool(skill, code, path, traits, english):
    key = " ".join((skill or "").casefold().split())
    if re.search(r"(?:^|/)(?:tests?|__tests__|spec)/|(?:Test|Tests|IT)\.\w+$|\.(?:test|spec)\.\w+$", path or "") \
            or key in ("junit", "mockito", "mockmvc", "jest", "pytest"):
        return _TEST_EN if english else _TEST_VI
    if _SETTINGS_FILE.search(path or ""):
        return _CONFIG_EN if english else _CONFIG_VI
    if key in ("jpa", "hibernate", "jpa/hibernate", "hibernate/jpa", "prisma", "typeorm") or re.search(r"Repository\.\w+$", path or ""):
        return _DOWNSTREAM_EN if english else _DOWNSTREAM_VI
    if re.search(r"SecurityFilterChain|HttpSecurity|@PreAuthorize|\bUseGuards\b|canActivate", code):
        return _ACCESS_EN if english else _ACCESS_VI
    if key in ("jwt", "oauth2") or re.search(r"\bjwt\b|token", code, re.I) and re.search(
            r"jwt|token|decode|verify|sign|claims", key + " " + code[:4000], re.I) and key in (
            "jwt", "spring security", "oauth2", "nestjs", "node.js", "express"):
        return _AUTH_EN if english else _AUTH_VI
    if (path or "").endswith((".jsx", ".tsx")) or key == "react":
        return _UI_EN if english else _UI_VI
    if traits["is_bean_config"]:
        return _CONFIG_EN if english else _CONFIG_VI
    if not traits["has_params"]:
        return _EMPTY_EN if english else _EMPTY_VI
    if traits["is_http"]:
        return _INPUT_EN if english else _INPUT_VI
    if traits["has_downstream"]:
        return _DOWNSTREAM_EN if english else _DOWNSTREAM_VI
    return _INPUT_EN if english else _INPUT_VI


def pool_for(skill, src, traits, english=False):
    """Situations that fit the cited code. The caller supplies traits and picks an unused entry."""
    code = (src or {}).get("code") or (src or {}).get("snippet") or ""
    path = (src or {}).get("file") or (src or {}).get("file_path") or ""
    return _pool(skill, code, path, traits, english)


def gap_question(skill, english=False):
    key = " ".join((skill or "").casefold().split())
    table = GAP_EN if english else GAP_VI
    if key in table:
        return table[key]
    return (f"A customer reports that a feature stopped working last night. If that part uses {skill}, what would you check first?"
            if english else
            f"Khách báo một tính năng ngừng chạy từ tối qua. Nếu phần đó dùng {skill}, bạn sẽ kiểm tra điều gì đầu tiên?")


_EVENT_OPENING = re.compile(
    r"^(?:nếu|khi|giả sử|trong lúc|sau khi|lúc|if|when|suppose|imagine|after|while)\b", re.I)


# "Trong OrderService.java, ..." or "LoginController sử dụng ..." describes code before anything has happened.
_CODE_OPENING = re.compile(
    r"^(?:(?:[Tt]rong|[Tt]ại|[Ởở]|[Vv]ới|[Dd]ựa (?:trên|vào)|[Ii]n|[Aa]t)\s+)?"
    r"(?:(?:đoạn mã|tệp|lớp|hàm|phương thức|file|class|trong)\s+)*[`'\"]?"
    r"(?:[A-Za-z]\w*[a-z0-9][A-Z]\w*|[\w-]+\.(?:java|kt|tsx?|jsx?|py|ya?ml|properties)\b)")


def is_situational(question):
    """An event comes first, either as its own sentence or as an opening condition."""
    if _CODE_OPENING.match((question or "").strip()):
        return False
    parts = [p for p in re.split(r"(?<=[.!?])\s+", (question or "").strip()) if p]
    if len(parts) > 1 and not parts[0].endswith("?") and len(parts[0].split()) >= 5:
        return True
    return bool(_EVENT_OPENING.match((question or "").strip()))


_NAME_TRIVIA = re.compile(
    r"\b(?:annotation|decorator|chú thích|từ khóa|cú pháp|thư viện|thuộc tính|tham số cấu hình)\b[^.?!]{0,24}\bnào\b|"
    r"\b(?:những|các) (?:thuộc tính|annotation|decorator|trường) nào\b|\bwhich (?:annotation|decorator|keyword|library|property)\b", re.I)
# "đang gọi dispatch(...)" reports the code. "người dùng đang dùng token cũ" is an ordinary event.
_CALL_REPORT = re.compile(
    r"\bđang (?:gọi|sử dụng|dùng|cấu hình|khai báo)\s+(?:hàm\s+|lớp\s+|phương thức\s+)?[`'\"@]?"
    r"(?:[a-z]+[A-Z]\w*|[A-Z][a-z]+[A-Z]\w*|\w+\()")
_ABSENCE_REPORT = re.compile(
    r"\b(?:chưa|không) có (?:logic|cơ chế|đoạn|bước|phần) (?:kiểm tra|xử lý|xác thực)|\bthiếu (?:logic|cơ chế|bước) ", re.I)


def asks_for_a_name(question):
    """Recalling the name of an annotation or a property shows memory, not understanding."""
    return bool(_NAME_TRIVIA.search(question or ""))


def describes_the_code(question):
    """The student should read the code. A question that already reports it gives the answer away or misstates it."""
    return bool(_CALL_REPORT.search(question or "") or _ABSENCE_REPORT.search(question or ""))


_FIX_GIVEN = re.compile(
    r"\bnếu bạn (?:thêm|dùng|sử dụng|đổi|thay|lưu|áp dụng)\b|\bsửa ở đâu để\b|\bbằng cách (?:thêm|dùng|sử dụng|kiểm tra)\b|"
    r"\bif you (?:add|use|store|replace)\b", re.I)


def hands_over_the_fix(question):
    """Naming the remedy inside the question answers it for the student."""
    return bool(_FIX_GIVEN.search(question or ""))


def quotes_code(anchor, snippets):
    """The line that decides the answer must really be in the cited code."""
    wanted = "".join((anchor or "").split())
    return len(wanted) >= 6 and any(wanted in "".join(text.split()) for text in snippets)


def _words(text):
    return set(re.findall(r"\w+", (text or "").casefold()))


def near_duplicate(question, others, threshold=0.72):
    words = _words(question)
    for other in others:
        seen = _words(other)
        if words and seen and len(words & seen) / len(words | seen) >= threshold:
            return True
    return False


_CODE_FILE = re.compile(r"\b([\w-]+(?:\.[\w-]+)*\.(?:java|kt|tsx?|jsx?|py|ya?ml|properties))\b", re.I)
_FRAMEWORK_JS = {"node.js", "next.js", "vue.js", "react.js", "express.js", "nuxt.js", "nest.js", "three.js"}


def names_unknown_file(text, sources):
    """A question must not point at a file that is absent from the cited code."""
    known = {str(row.get("file_path") or row.get("file") or "").split("/")[-1].casefold() for row in sources.values()}
    named = {name.casefold() for name in _CODE_FILE.findall(text or "")}
    return bool(named - known - _FRAMEWORK_JS)


def lost_accents(text):
    """Vietnamese typed without diacritics is hard to read and is misread aloud."""
    words = re.findall(r"(?<![\w.])[^\W\d_]+(?![\w.])", text or "")
    words = [w for w in words if w.islower()]
    return len(words) >= 8 and sum(not w.isascii() for w in words) < 0.2 * len(words)


_KEY = r"src-\d+"


def strip_source_keys(text, sources):
    """Internal source keys never reach a person. A bare key becomes its file name."""
    text = re.sub(rf"\s*[(\[]\s*(?:nguồn\s*:?\s*)?{_KEY}(?:\s*(?:,|và|and)\s*{_KEY})*\s*[)\]]", "", str(text or ""))

    def name(match):
        row = sources.get(match[0]) or {}
        path = row.get("file_path") or row.get("file")
        return path.split("/")[-1] if path else "đoạn mã được trích"

    return re.sub(rf"\b{_KEY}\b", name, text).strip()
