# Code Evidence | Kế hoạch kết nối nhà tuyển dụng và sinh viên

Ngày 12/12/2026 · Đề xuất triển khai · Phạm vi trước AI Interview Agent

**Đích nghiệm thu** — Mở hai trình duyệt với hai tài khoản. Doanh nghiệp đăng JD, sinh viên thấy tin và nộp hồ sơ. Sau khi nhận xác nhận, sinh viên đóng trình duyệt. Doanh nghiệp thấy đơn tự xuất hiện, theo dõi từng repo, bấm Đối sánh đúng một lần và mở được mã tại commit đã nộp. Không nhập lại hồ sơ, không chạy script dữ liệu demo, không tự động tính điểm khi nộp.

## 1. Quyết định sản phẩm đề xuất

- Một ứng dụng React, hai khu vực có điều hướng riêng. Một API công khai qua Spring Boot. FastAPI, worker, Redis và PostgreSQL ở mạng nội bộ. Không tạo hai bản sao pipeline.
- Sinh viên chỉ duyệt tin do doanh nghiệp công khai. Không có chức năng tạo JD, xem ứng viên khác, kết quả nội bộ hay xếp hạng. Đơn cũ vẫn có bản tin tại thời điểm nộp sau khi tin đóng.
- Bản đầu mỗi nhà tuyển dụng quản lý tin của chính tài khoản đó. Để mở rộng cho nhiều nhân viên sau, tin thuộc doanh nghiệp và quyền thông qua thành viên đã xác minh. Chưa tự động cho phép đăng ký làm đại diện công ty bất kỳ.
- Giữ thêm hồ sơ thủ công trong menu phụ của doanh nghiệp, chung luồng xử lý với hồ sơ tự nộp. Nguồn MANUAL và STUDENT tách rõ. Không suy ra tài khoản sở hữu hồ sơ cũ dựa vào email.
- Tối thiểu họ tên, email liên hệ và 1–10 URL repo GitHub công khai theo giới hạn API đang có. CV PDF tùy chọn. Chỉ gửi repo sinh viên tích chọn. Liên kết GitHub là tài liệu do sinh viên cung cấp, chưa chứng minh tác giả.
- Một đơn cho một sinh viên trên một tin. Bản đầu cho rút đơn trước khi có kết quả tuyển dụng cuối cùng. Chưa hỗ trợ nộp lại cùng tin hoặc tự động đổi repo sau khi nộp. Cho sửa lỗi liên kết trước khi xác nhận.
- Không chấm tự động, không tự động loại ứng viên. Kết quả đo bằng chứng trong repo. Trạng thái tuyển dụng do người có quyền cập nhật.
- Chưa triển khai Agent, voice, luyện tập riêng, reranker, chat, gửi email, gợi ý việc làm hay ứng dụng di động. Không thay đổi công thức tính điểm trong đợt này.

## 2. Điểm xuất phát đã rà trong repo

| Đường dẫn tương đối | Hiện tại | Việc cần làm |
|---|---|---|
| apps/backend-service/src/main/java/com/matching/application/service/JobCatalogService.java | list lấy tất cả tin, kiểm tra trùng tiêu đề toàn cục, sửa tiêu đề hoặc nội dung xóa kỹ năng | Phạm vi theo chủ sở hữu, tách API tin công khai, khóa tiêu chí tin đã đăng |
| apps/backend-service/src/main/java/com/matching/api/controller/CvController.java | Nhận PDF để trích xuất | Tách trích xuất khỏi lưu hồ sơ và tải CV riêng tư |
| apps/ai-engine/engine/api/enterprise.py | create_candidate thêm ứng viên và dispatch_index, submit_evaluation chạy riêng | Dùng lại chức năng, không mở thẳng API này cho sinh viên. Tránh khoảng trống giữa lưu đơn và gửi hàng đợi |
| apps/ai-engine/engine/application/workflows/tasks.py | Worker mới phân giải HEAD, kết quả task Redis hết hạn sau 86.400 giây | Chốt SHA lúc xác nhận, lưu trạng thái lâu dài ở DB |
| apps/ai-engine/engine/application/workflows/indexing.py | Cache snapshot theo phiên bản, dùng lại vector theo fingerprint và nội dung. Không tái dùng thiếu fingerprint | Giữ nguyên bảo vệ phiên bản, kiểm tra cache bằng số lần tải và nhúng thực |
| apps/ai-engine/engine/infrastructure/recruiting_store.py | ready_repositories cho phép một repo thành công khi repo khác lỗi nếu hết pending. add_assessment kiểm tra revision và snapshot | Gắn cờ thiếu dữ liệu, chặn xếp chung vô tình, thêm kiểm tra đơn đã rút |
| apps/ai-engine/engine/application/workflows/recruiting.py | evaluate có thể lập lại chỉ mục cũ ngay lúc HR bấm và nhúng truy vấn mỗi lần | Đưa làm mới chỉ mục sang nền, tối ưu vector JD sau đo đạc |
| apps/frontend/src/api/recruiting.js | Theo dõi tác vụ mỗi 1,5 giây trong trang đang mở | Phục hồi từ đơn và lượt đối sánh khi mở lại, đồng bộ hai trình duyệt |
| apps/database/init/02-Enterprise.sql và docker-compose.yml | Đã có candidates gắn với JD, candidate_repositories, evaluation_results. Worker concurrency 1 | Migration cho DB cũ và mới, tránh đối sánh xếp hàng sau nhiều repo lớn |

## 3. Luồng đầu cuối

~~~mermaid
sequenceDiagram
    participant HR as Nhà tuyển dụng
    participant SV as Sinh viên
    participant API as Spring Boot
    participant DB as PostgreSQL
    participant AI as FastAPI và Celery
    HR->>API: Tạo JD, trích kỹ năng, duyệt, đăng
    API->>DB: Lưu chủ tin, phiên bản, hạn và trạng thái
    SV->>API: Xem tin công khai, chọn hồ sơ và repo
    API->>AI: Xác minh repo công khai, phân giải SHA
    AI-->>API: Danh sách SHA và lỗi nếu có
    SV->>API: Xác nhận nộp phiên bản đã xem
    API->>DB: Lưu đơn, hồ sơ, SHA và sự kiện trong một giao dịch
    API-->>SV: Đã nhận đơn, trả mã đơn
    HR->>API: Xem danh sách hồ sơ của tin
    API-->>HR: Hồ sơ mới, đang chờ xử lý
    AI->>DB: Nhận sự kiện, lập chỉ mục hoặc dùng cache, lưu trạng thái
    HR->>API: Bấm Đối sánh khi sẵn sàng
    API->>DB: Kiểm tra quyền, tạo lượt và sự kiện đối sánh
    AI->>DB: Truy xuất, kiểm tra phiên bản, lưu kết quả
    API-->>HR: Hai mức bằng chứng và link GitHub đúng dòng
    HR->>API: Cập nhật trạng thái tuyển dụng
    SV->>API: Xem trạng thái đơn của mình
~~~

### 3.1 Doanh nghiệp đăng tin

1. Đăng nhập → Tin tuyển dụng → Tạo tin. Nhập chức danh, nội dung, cấp độ, hạn nhận, nơi làm việc và hình thức làm việc. Hỗ trợ tải tài liệu JD như hiện tại.
2. Lưu nháp. Trích xuất kỹ năng bằng pipeline hiện tại. Lỗi model phải hiển thị trạng thái thật, giữ nội dung để thử lại. Ghi rõ nguồn nếu có phương án dự phòng.
3. HR kiểm tra kỹ năng bắt buộc, ưu tiên, nhóm lựa chọn và mục không thể truy xuất. Chỉ đăng khi đã duyệt, có tiêu chí chấm hợp lệ và tin còn hạn. Không công khai cảnh báo nội bộ.
4. Xem trước bản sinh viên thấy. Đăng tin là hành động riêng. Duyệt kỹ năng không mặc nhiên đăng.
5. Trong bản đầu, sau lần đăng đầu tiên đóng băng nội dung, tiêu chí, revision và hạn. Muốn đổi yêu cầu thì sao chép thành tin mới, duyệt lại. Chặn cả API chỉnh sửa, trích lại, duyệt lại trên bản đã đăng. Cho tạm dừng, mở lại trước hạn hoặc đóng vĩnh viễn. Đóng tin không xóa đơn, không ngăn HR xử lý đơn đã nhận.
6. Tính hạn theo ngày tại Asia/Ho_Chi_Minh, còn nhận đến trước 00:00 ngày tiếp theo. Máy chủ kiểm tra khi xem, chuẩn bị và gửi đơn, kể cả khi tác vụ dọn tin hết hạn chưa chạy.

### 3.2 Sinh viên ứng tuyển

1. Việc làm → lọc theo từ khóa, cấp độ, kỹ năng, địa điểm → chi tiết. API danh sách và chi tiết cùng lọc theo trạng thái, không dựa trên ẩn nút React.
2. Hồ sơ của tôi → nhập thông tin hoặc tải PDF. Trích tên và GitHub, cho sửa và chọn repo. Nếu trích thất bại vẫn cho nhập tay. PDF được kiểm tra dung lượng, loại thực, khả năng đọc và lưu riêng ngoài vùng tĩnh với khóa ngẫu nhiên. Không lưu CV nếu chỉ chọn trích xuất.
3. Nhấn Ứng tuyển → xem trước dữ liệu sẽ gửi và mục đích phân tích GitHub. Chỉ hiển thị repo đã chọn. Chuẩn hóa URL, bỏ trùng, từ chối URL không thuộc GitHub và repo không công khai. Phân giải HEAD ở bước chuẩn bị với timeout và song song có giới hạn. Trả mã chuẩn bị ngắn hạn ràng buộc người dùng, tin, revision, hash hồ sơ, repo, SHA. Không nhận SHA tùy ý từ trình duyệt.
4. Hiển thị commit ngắn và thời điểm chốt cho từng repo. Đây là phiên bản tại bước xác nhận trước nộp. Khi mã chuẩn bị hết hạn, đổi repo hoặc đổi CV, yêu cầu xem lại. Nếu GitHub lỗi trước bước này, giữ bản nháp và cho thử lại, chưa thông báo đã nộp.
5. Khi xác nhận, Spring kiểm tra lại quyền, hạn, phiên bản tin và tính hợp lệ hồ sơ. Khóa bản ghi tin tránh đóng tin đồng thời. Trong cùng giao dịch lưu đơn, thông tin liên hệ, bản CV đã chọn, từng SHA, lịch sử và lệnh lập chỉ mục. Trả 201 sau commit. Không chờ tải mã hoặc embedding.
6. Điều hướng Đơn của tôi. Cho đóng tab. Cập nhật hồ sơ cá nhân sau đó không thay đổi bản đã nộp. Rút đơn có xác nhận, dừng các lệnh chưa chạy, chặn ghi kết quả muộn và ngừng chia sẻ CV. Không xóa chỉ mục dùng chung.
7. Mỗi màn hình có trạng thái tải, không có dữ liệu, lỗi có thể thử lại và khôi phục sau tải lại. Không xóa form khi mạng lỗi. Nếu mất phản hồi khi nộp, tra đơn hoặc gửi lại cùng khóa.

### 3.3 Xử lý nền và đối sánh

1. Dịch vụ chuyển lệnh đọc bảng outbox theo lô. Giành quyền bằng khóa có hạn, gửi việc vào Celery qua cơ chế publish_task hiện tại rồi ghi nhận đã gửi. Nếu bị gián đoạn giữa hai bước có thể phát lại, do đó worker phải xử lý lặp an toàn.
2. Worker chỉ nhận ID. Đọc trạng thái, kiểm tra đơn chưa rút và phiên bản công việc. Xác nhận repo vẫn công khai, dùng đúng SHA 40 ký tự. Không tự chuyển sang HEAD khi commit không truy cập được.
3. Kiểm tra snapshot theo URL chuẩn, SHA, phiên bản pipeline và fingerprint model. Nếu tương thích thì liên kết sẵn. Nếu chưa có thì tải snapshot, lọc, chunk, tạo header, embedding theo batch, lưu vector và nhãn. Tái dùng code hiện tại. Không coi snapshot đang xây là sẵn sàng.
4. Theo dõi hàng đợi, tải, xử lý, hoàn tất và lỗi bằng sự kiện thật, không giả lập phần trăm. Chỉ giữ trạng thái có thể đo được. Khóa snapshot chống hai đơn dựng cùng chỉ mục. Không ghi trạng thái tiến độ vào giao dịch dài chưa commit mà mong FE đọc được.
5. HR thấy hồ sơ trong tab Ứng tuyển ngay sau khi đơn được lưu. Tự cập nhật mỗi 3–5 giây khi tab hoạt động, tải lại khi quay lại. Chỉ truy vấn trang đang xem, dừng poll chi tiết khi tác vụ kết thúc.
6. HR bấm Đối sánh. Kiểm tra chủ tin, trạng thái đơn, phiên bản JD, toàn bộ snapshot và phiên bản pipeline. Nếu cũ, chuyển sang làm mới nền và nối tiếp yêu cầu sau khi sẵn sàng, không yêu cầu bấm lần hai. Nếu không xác nhận được model, báo chưa sẵn sàng, giới hạn thử lại, không tái lập vô hạn.
7. Sử dụng evaluate hiện tại với bộ lọc, cosine, chọn bằng chứng và tính điểm hiện hành. Trước khi ghi, kiểm tra lại đơn chưa rút, snapshot chưa đổi, revision và mã lượt còn hiệu lực. Lưu kết quả và trạng thái thành công nguyên tử. Nếu dữ liệu thay đổi, đánh dấu STALE thay vì trả kết quả sai.
8. HR mở kết quả, xem số tiêu chí có bằng chứng công nghệ và đúng thao tác, từng đoạn code và liên kết blob/SHA#Lx-Ly. Không biến thiếu bằng chứng thành khẳng định thiếu năng lực. SV chỉ xem trạng thái nghiệp vụ và vấn đề hồ sơ cần sửa.
9. Đối sánh hàng loạt sau khi luồng đơn ổn định. Máy chủ xác định tập đủ điều kiện tại thời điểm bấm, trả số nhận, bỏ qua, đang chạy và lý do. Mỗi đơn một lượt độc lập, lỗi một đơn không hủy cả lô. Không đánh giá hồ sơ mới xuất hiện sau khi bấm.

## 4. Trạng thái và quyền thao tác

Không dùng một trường status cho mọi thứ. DB là nguồn chính khi tải lại, kể cả sau khi Redis hết hạn.

| Đối tượng | Chuyển trạng thái và điều kiện |
|---|---|
| Duyệt kỹ năng | Giữ status và revision hiện tại. APPROVED là điều kiện cần để đăng |
| Tin | DRAFT → PUBLISHED ↔ PAUSED → CLOSED. PUBLISHED có thể đóng trực tiếp. Hết hạn luôn chặn nhận đơn |
| Đơn tuyển dụng | SUBMITTED → REVIEWING → SHORTLISTED → INTERVIEW → ACCEPTED. HR có thể REJECTED từ bất kỳ bước đang xét. SV có thể WITHDRAWN trước trạng thái cuối. Không tự chuyển vì điểm |
| Từng repo | PENDING → PROCESSING → COMPLETED hoặc FAILED. Retry chuyển FAILED → PENDING cho cùng SHA với mã lần chạy mới |
| Lượt đánh giá | QUEUED → RUNNING → SUCCEEDED, FAILED, STALE hoặc CANCELLED. Một yêu cầu lặp đang chạy trả cùng runId |

### Quy tắc tổng hợp trên giao diện HR

| Điều kiện | Hiển thị | Thao tác |
|---|---|---|
| Đã rút | Đã rút | Ẩn CV, bằng chứng, khóa đánh giá và retry |
| Còn chờ hoặc đang chạy | Đang xử lý x/y | Xem từng repo, không chấm sớm |
| Tất cả lỗi | Không thể lập chỉ mục | Chi tiết lỗi và thử lại khi có thể |
| Một phần thành công, phần khác lỗi, không còn chờ | Thiếu dữ liệu x/y | Thử lại hoặc HR xác nhận chấm phần có sẵn. Hiển thị cảnh báo, không trộn vào bảng so sánh đủ dữ liệu |
| Tất cả hoàn tất và tương thích | Sẵn sàng | Đối sánh |
| Đang chạy đối sánh | Đang đối sánh | Xem tiến độ. Không cho tạo lượt trùng |
| Kết quả còn hợp lệ | Đã có kết quả | Mở kết quả |
| Thay đổi snapshot hoặc pipeline | Đang cập nhật hoặc kết quả cũ | Không xếp hạng bằng số cũ. Làm mới cùng SHA trước khi chạy |

Khi retry repo thất bại trước đó thành công, đánh dấu kết quả chấm thiếu không còn hiện hành. Thứ tự ưu tiên là quyền và trạng thái đơn, tác vụ đang chạy, độ mới kết quả, điều kiện repo. Không để badge thành công che lỗi thiếu dữ liệu.

## 5. Cấu trúc dữ liệu và chuyển đổi

**Quyết định giảm rủi ro** — dùng candidates làm đơn ứng tuyển vì mỗi dòng hiện gắn đúng một JD và được evaluation_results tham chiếu. Trong API dùng applicationId bằng candidates.id. Không tạo thêm bảng applications sao chép cùng dữ liệu. Sinh viên có hồ sơ riêng dùng lại cho nhiều đơn.

| Bảng | Trường hoặc ràng buộc đề xuất |
|---|---|
| users, student_profiles | user_id, role, email chuẩn hóa duy nhất, password_hash, active, tên hiển thị, thông tin liên hệ |
| organizations, organization_members | organization_id, user_id, quyền quản lý, unique cặp. Bản đầu mỗi doanh nghiệp một tài khoản quản lý |
| profile_repositories, cv_documents | student_id, URL chuẩn hóa hoặc khóa file riêng, hash, kích thước, phiên bản, thời điểm. CV đã nộp không ghi đè |
| job_descriptions | organization_id, created_by, publication_status mặc định DRAFT, published_at, location, work_mode, giữ deadline, revision, version |
| candidates | student_id nullable cho hồ sơ thủ công, source, applied_revision, cv_document_id, status, version, updated_at. name/email là bản sao khi nộp. Unique (jd_id,student_id) với student_id khác null |
| candidate_repositories | Giữ url, requested_ref, repo_id, status, task_id. Đơn mới dùng SHA đầy đủ, thêm attempt, heartbeat_at, error_code, resolved_at |
| application_events | candidate_id, actor_id, trạng thái trước/sau, created_at. Tách thông tin nội bộ khỏi DTO cho SV |
| task_outbox | id, type, aggregate_id, dedupe_key duy nhất, attempt, available_at, lease_until, sent_at, last_error. Payload chỉ chứa ID, không CV |
| evaluation_runs | candidate_id, job_revision, snapshot_ids, assessment_version, partial, request_key, status, task_id, evaluation_id, timestamps, error_code. Unique lượt đang hoạt động cho cùng bộ đầu vào |
| repositories, code_chunks, evaluation_results | Tận dụng bảng hiện có. Truy cập bằng chứng qua đơn được cấp quyền, không công khai kho chỉ mục |

- Tạo migration mới trong apps/database, nối vào bước migrate trong docker-compose.yml đang chạy 02-Enterprise.sql. Kiểm tra khởi tạo từ DB trắng và nâng cấp DB có dữ liệu. Ràng buộc theo giai đoạn, thêm cột nullable trước khi gán dữ liệu.
- Mọi tin cũ mặc định không công khai. Đơn cũ MANUAL, giữ id, kết quả, repo, reference lịch sử. Không tự nhận vơ chủ tin. Dùng bảng ánh xạ do quản trị viên xác nhận khi chuyển đổi, không hiển thị dữ liệu chưa gán.
- Chặn xóa cứng tin có đơn tại tầng dữ liệu vì khóa ngoại cũ ON DELETE CASCADE. Thay bằng đóng/lưu trữ. Lập chỉ mục DB cho tin công khai theo hạn, đơn theo tin/ngày tạo, đơn theo sinh viên, lệnh chờ, lượt theo đơn. Phân trang theo created_at và id.
- Chuẩn bị bản sao lưu và diễn tập khôi phục trước migration. Giai đoạn chuyển đổi giữ API cũ có kiểm tra quyền. Nếu cần quay lại thì tắt tính năng nộp mới và dừng nhận lệnh, giữ đơn và outbox đã nhận, không xóa volume.
- Trước khi dùng hồ sơ thật ngoài demo, chốt thời hạn giữ CV, chính sách xóa, ai quản lý doanh nghiệp và việc nộp lại. Thử nghiệm dùng tài khoản nhóm và CV được phép sử dụng.

## 6. Phân lớp triển khai và API dự kiến

### Phạm vi từng phần

- React dưới apps/frontend/src. Thêm auth/, student/jobs/, student/profile/, student/applications/, employer/applications/, shared/ và api/. Tái dùng jobs/, matching/, EvidenceResults, form CV và trạng thái repo hiện có. Tách component dùng chung khỏi nút chỉ HR được thấy. Xóa cache dữ liệu theo tài khoản khi đăng xuất.
- Spring Boot dưới apps/backend-service/src/main/java/com/matching. Giữ api/controller, application/service, application/port, contract, infrastructure/persistence và configuration. Thêm Auth, Publication, StudentProfile, Application, EmployerInbox, EvaluationRequest theo nghiệp vụ. Spring quản lý danh tính, quyền, giao dịch nộp và lệnh yêu cầu. Controller chỉ tiếp nhận DTO, không chứa SQL hoặc logic pipeline.
- AI Engine dưới apps/ai-engine/engine. Tách API nội bộ xác minh snapshot, dispatcher đọc outbox và xử lý vòng đời task khỏi thuật toán. Giữ workflows/indexing.py và recruiting.py làm lõi xử lý. Worker chỉ cập nhật trạng thái kỹ thuật, không tự sửa trạng thái tuyển dụng. Cả luồng thủ công và tự nộp đi qua cùng quy tắc tạo đơn.
- Compose bổ sung dispatcher, worker index và worker evaluate với queue riêng. Đặt giới hạn song song theo máy vì hai queue vẫn có thể tranh tài nguyên Ollama. Theo dõi RAM/VRAM, độ dài queue, tuổi công việc và thời gian chờ. Nếu máy yếu, ưu tiên task ngắn và giảm số tác vụ index đồng thời.

### API qua Spring, tiền tố /api/v1

| Phương thức và đường dẫn | Hợp đồng chính |
|---|---|
| POST /auth/register, /auth/login, /auth/logout · GET /auth/me | SV tự đăng ký. HR dùng tài khoản được cấp. Phiên máy chủ, cookie HttpOnly, Secure khi dùng HTTPS, SameSite và CSRF |
| GET, POST, PUT /jobs… | Giữ API quản lý tin, giới hạn doanh nghiệp sở hữu. Bảo vệ cả upload, extract, approve và kiểm tra trùng |
| POST /jobs/{id}/publish, /pause, /resume, /close | Nhận version mong đợi, kiểm tra chuyển trạng thái |
| GET /openings và /openings/{id} | Dữ liệu công khai có phân trang, không trả trường nội bộ, ứng viên hay điểm |
| GET, PUT /student/profile · POST /student/cvs | Sửa hồ sơ của chính mình, lưu PDF khi chọn. Dùng lại /cv/extract cho trích xuất |
| POST /openings/{id}/application-preview | Nhận cvId tùy chọn, repo đã chọn và revision. Trả previewId, expiresAt, SHA từng repo, cảnh báo |
| POST /openings/{id}/applications | Nhận previewId và Idempotency-Key. Trả applicationId, submittedAt, trạng thái từng repo. Không nhận studentId, companyId, điểm hoặc trạng thái từ client |
| GET /student/applications và /student/applications/{id} | Chỉ đơn chính chủ. Không trả nhận xét HR, bảng so sánh, task nội bộ |
| POST /student/applications/{id}/withdraw | Điều kiện phiên bản, đóng quyền đọc kết quả và hủy tác vụ logic |
| GET /enterprise/jobs/{id}/candidates | Mở rộng API hiện có với trạng thái, nguồn, bộ lọc, thống kê, phân trang và lần chạy gần nhất |
| GET /enterprise/applications/{id}/cv · PATCH /enterprise/applications/{id}/status | Đọc file riêng tư và đổi trạng thái có nhật ký, chỉ cho đơn của tổ chức |
| POST /enterprise/repositories/{id}/retry | Chỉ repo lỗi được phép thử lại, kiểm tra đơn chưa rút |
| POST /enterprise/jobs/{id}/candidates/{cid}/evaluate | 202 kèm runId, 200 nếu đã có kết quả hợp lệ. Chấm thiếu cần xác nhận rõ allowPartial |
| POST /enterprise/jobs/{id}/evaluations/batch | Chọn danh sách hoặc toàn bộ đủ điều kiện, trả batchId, accepted, skipped và lý do |
| GET /enterprise/runs/{id} · GET /enterprise/jobs/{id}/results | Kiểm tra sở hữu trước khi trả tiến độ và kết quả. Giữ tương thích giải thích bằng chứng |

Mã lỗi thống nhất gồm code, message, retryable, correlationId. 401 chưa đăng nhập, 403 sai chức năng, 404 tài nguyên ngoài phạm vi, 409 phiên bản cũ, trùng hoặc chuyển trạng thái sai, 422 dữ liệu không hợp lệ, 429 vượt giới hạn, 503 dịch vụ tạm lỗi. Cùng khóa và cùng nội dung trả lại đơn cũ, cùng khóa khác nội dung trả 409. Hai tab khác khóa vẫn bị ràng buộc duy nhất chặn.

### Kiểm soát thông tin và lỗi nền

- Kiểm quyền ở Spring cho từng đối tượng kể cả API cũ, task status, review, explanation và file tải xuống. Không nhận vai trò từ trình duyệt. FastAPI nội bộ chỉ nhận yêu cầu từ dịch vụ được cấp quyền. Không log CV, email, cookie, token, mã nguồn nhạy cảm hoặc stack trace ra giao diện.
- Redis ngắt sau lưu đơn → outbox giữ lệnh, giao diện báo đang chờ. Dispatcher khởi động lại và gửi bù. Phát trùng cùng task_id vẫn phải có thao tác nhận việc nguyên tử với lease và mã attempt, không dựa vào ID Celery để tự loại trùng.
- Worker bị dừng → phát hiện heartbeat hết hạn, thu hồi lease, thử lại có giới hạn. Ghi thành công chỉ khi attempt còn hợp lệ. Lỗi mạng tạm thời thử lại tối đa 3 lần, giãn cách có nhiễu và tuân theo thời gian chờ dịch vụ. Repo không hỗ trợ, đã riêng tư hoặc mất commit thì báo lỗi cụ thể, không đổi SHA.
- Tách trạng thái kỹ thuật khỏi kết quả tuyển dụng. Không lưu hay trả kết quả nếu đơn bị rút trong lúc chạy. Tránh xóa cache còn tham chiếu từ đơn khác. Có chức năng rà soát đơn treo, lệnh gửi nhưng chưa bắt đầu và lượt chạy quá hạn.

## 7. Kế hoạch thực hiện và điều kiện qua từng mốc

Ước tính cho một người đã quen repo, hạ tầng local chạy được, ưu tiên hoàn thiện luồng dọc trước khi làm hàng loạt. Mỗi mốc có một lần demo thật, một nhóm kiểm thử tự động và một bản ghi kết quả. Chưa có số đo thực nghiệm mới.

| Mốc | Ngày công | Đầu việc theo thứ tự | Điều kiện qua mốc |
|---|---:|---|---|
| M0 · Đường cơ sở | 1 | Chạy Compose, kiểm tra DB, ghi phiên bản model và SHA. Chạy luồng thủ công với JD tiếng Việt, repo Java thực và NestJS thực. Đo hàng đợi, lập chỉ mục mới, cache, đối sánh. Lưu tập nguồn đối chiếu | Có một kết quả mở được GitHub và số đo ban đầu. Có phương án sao lưu, khôi phục |
| M1 · Danh tính và quyền | 2–3 | Migration bổ sung, đăng nhập/đăng xuất, tài khoản SV, HR được cấp, tổ chức, bảo vệ API cũ, trang theo vai trò. Gán dữ liệu cũ theo ánh xạ | Hai HR không đọc được tin, hồ sơ, task và kết quả của nhau. SV không gọi được API HR. Dữ liệu cũ còn nguyên |
| M2 · Đăng và xem tin | 2 | Tách vòng đời công khai, API danh sách và chi tiết, lọc, màn hình HR xem trước/đăng/đóng và màn hình SV | HR duyệt nhưng chưa đăng thì SV chưa thấy. Đăng thì thấy. Dừng, hết hạn hoặc đóng thì không nộp được cả từ tab cũ |
| M3 · Hồ sơ và GitHub | 1–2 | Hồ sơ SV, PDF riêng tư, trích xuất, chọn repo, chuẩn hóa, preview chốt SHA | Tải lại giữ hồ sơ. CV lỗi vẫn nhập tay. Repo không hợp lệ bị chặn. Chỉ chủ hồ sơ đọc được PDF trước khi nộp |
| M4 · Nộp đơn và hộp hồ sơ | 2 | Transaction tạo đơn và outbox, chống trùng, danh sách hai phía, xem chi tiết, rút đơn. Nối worker bằng dispatcher, kiểm thử một repo | Nhấn nộp một lần, đóng tab, HR nhận đúng một đơn, worker tự chạy. Không xuất hiện evaluation trước khi HR yêu cầu |
| M5 · Một lần bấm đến bằng chứng | 2 | Nối đánh giá cá nhân, lưu run, khôi phục sau refresh, bảo vệ kết quả, mở đúng dòng và cập nhật trạng thái tuyển dụng | Demo trọn luồng bằng hai trình duyệt, không công cụ ngoài web. HR mở nguồn thật. SV chỉ thấy trạng thái được phép |
| M6 · Khả năng phục hồi | 2–3 | Nhiều repo, thiếu một phần, retry, hủy, lease, heartbeat, xử lý cache cũ, queue riêng, truy vết lỗi | Dừng worker hoặc Redis rồi bật lại không mất đơn, không trùng kết quả. Retry giữ nguyên SHA. Chặn kết quả muộn sau rút đơn |
| M7 · Đối sánh hàng loạt | 1–2 | Chọn nhiều, chọn tất cả đủ điều kiện, bộ lọc trạng thái, phân trang, đo nghẽn. Chỉ cache vector JD khi cần, khóa theo văn bản truy vấn và fingerprint | Lô có đơn lỗi vẫn xử lý đơn khác, không chấm thiếu ngầm, thống kê đúng, không tạo lượt trùng |
| M8 · Nghiệm thu | 2 | Chạy lại bộ test, kiểm tra giao diện desktop/mobile, nâng cấp từ DB cũ, cách ly, hiệu năng, tài liệu vận hành và demo | Đạt tiêu chí mục 9, ghi rõ giới hạn còn lại, mới chuyển sang Agent |

**Mốc demo đầu cuối đầu tiên** sau M5, khoảng 10–12 ngày công. **Toàn bộ đợt** 15–19 ngày công. Nếu thiếu thời gian, hoãn hàng loạt và phần lọc nâng cao, giữ phân quyền, chống trùng, phục hồi và quyền rút hồ sơ. Các nhánh chức năng chưa nghiệm thu chỉ mở trong môi trường phát triển.

## 8. Bộ nghiệm thu bắt buộc

Dùng hai cửa sổ trình duyệt độc lập cho luồng chính, thêm một SV và một HR thuộc tổ chức khác cho kiểm tra cách ly. Chọn repo công khai thực có quyền sử dụng. Ghi URL, SHA và phiên bản thay vì lưu thông tin cá nhân. Dùng công cụ tự động để kiểm thử, không nạp kết quả mẫu thay cho model. Lỗi hạ tầng được chủ động tái hiện trong môi trường test riêng.

| ID | Thao tác | Kết quả phải quan sát |
|---|---|---|
| T01 | HR tạo nháp, duyệt, đăng, tạm dừng, mở lại, đóng | Danh sách SV và API chi tiết đồng bộ với từng trạng thái |
| T02 | Nộp đúng lúc tin hết hạn hoặc HR đóng từ tab khác | Một thứ tự giao dịch hợp lệ, không nhận sau hạn, không tạo đơn dở dang |
| T03 | HR khác thử mở bằng ID biết trước, SV khác thử tải CV và xem đơn | Không trả dữ liệu qua cả route cũ, route mới, task và link tải |
| T04 | Nộp CV có hai repo, chỉ chọn một | Chỉ repo được chọn có tác vụ. Đổi CV cá nhân không đổi hồ sơ đã nộp |
| T05 | Nhấp hai lần, hai tab, mất phản hồi rồi gửi lại | Một đơn, một liên kết mỗi repo, một lệnh logic cho mỗi lần xử lý |
| T06 | SV đóng tab ngay sau xác nhận, HR đang mở hộp hồ sơ | Hồ sơ tự hiện, trạng thái cập nhật đến sẵn sàng. Không tự sinh kết quả |
| T07 | Thay HEAD sau bước preview trước khi worker chạy trên repo thử nghiệm của nhóm | SHA lưu, snapshot lập chỉ mục và link mã nguồn trùng với SHA đã xác nhận |
| T08 | Dùng cùng snapshot và fingerprint cho hai JD | Không tải hoặc nhúng lại code đã có, hai kết quả riêng, không rò dữ liệu |
| T09 | Một repo đúng, một repo không có mã được hỗ trợ | Hiện thiếu dữ liệu, không tính như hồ sơ đầy đủ. Thử lại hoặc chấm phần đã xác nhận |
| T10 | Redis dừng sau lưu đơn, dispatcher dừng sau gửi, worker mất giữa chừng | Không mất hồ sơ. Khôi phục có giới hạn, không ghi lặp, không chờ vô hạn |
| T11 | Bấm đối sánh hai lần và tải lại trang, để hết TTL task | Một lượt hiệu lực, UI đọc lại tiến độ hoặc kết quả từ DB |
| T12 | Đổi phiên bản pipeline hoặc model trong môi trường test | Không trộn vector khác model. Làm mới đúng SHA, tự tiếp tục một yêu cầu nếu hợp lệ |
| T13 | Rút đơn khi đang lập chỉ mục hoặc tính điểm | Không tiếp nhận kết quả trễ, không mở được CV và bằng chứng của đơn rút |
| T14 | HR mở kết quả có cả công nghệ và thao tác | Đếm đúng hai nhóm, mở file và dòng thật. So hồi quy với M0 trên cùng SHA, JD và model |
| T15 | Nộp nhiều đơn, trong đó có hồ sơ lỗi, đã rút, đã chấm, chưa sẵn sàng | Chỉ xử lý tập phù hợp. Tổng nhận và bỏ qua khớp tập đã chọn |
| T16 | Dừng Ollama, GitHub giới hạn yêu cầu, PDF hỏng, repo chuyển riêng tư | Thông báo đúng giai đoạn, không bịa điểm hoặc chuyển commit. Không lộ chi tiết nhạy cảm |
| T17 | Đăng xuất, đổi tài khoản trên cùng trình duyệt, dùng nút quay lại | Không lộ màn hình và dữ liệu phiên cũ |
| T18 | DB trắng, DB có lịch sử và chạy lại migration | Giữ đúng số đơn, kết quả cũ, chủ sở hữu và trạng thái không công khai |
| T19 | HR cập nhật vòng tuyển dụng và SV tải lại đơn | SV thấy trạng thái mới, không thấy nhận xét nội bộ, không tự nhận điểm thành quyết định |
| T20 | Luồng thêm thủ công sau khi nâng cấp | HR vẫn thêm được riêng cho tin của mình. Không tự gán hồ sơ cho SV trùng email |

### Cách xác minh

- Tầng dữ liệu kiểm tra FK, unique, idempotency, rollback và giao dịch đồng thời trên PostgreSQL thật. Spring chạy integration test theo quyền. AI Engine chạy pytest cho cache, lease, phiên bản và hồi quy lựa chọn bằng chứng.
- Frontend build bằng npm run build. Mở rộng kiểm thử luồng hiện có ở apps/tests/smoke.mjs hoặc thêm bộ trình duyệt hai phiên riêng. Chạy UI thật qua Spring, FastAPI, Redis, Celery, PostgreSQL, GitHub, Gemini khi trích JD và Ollama BGE-M3 khi nhúng. Không chấp nhận kết quả fallback thay cho lần kiểm thử model thật.
- Mỗi lần chạy lưu trong docs/qa/recruitment/ theo mốc, gồm commit ứng dụng, model thực, JD đã làm sạch, SHA, test ID, expected/actual, thời gian, ảnh hai màn hình và lỗi còn lại. Không đưa PDF, token hoặc PII vào Git.
- Đo riêng thời gian preview GitHub, lưu đơn, đợi hàng đợi, index mới, dùng cache, đợi đánh giá, truy xuất và hiển thị. Báo số mẫu, phần cứng, số file/chunk, median và p95. Đo 20 lượt có dữ liệu thật sau khởi động, tách lượt lấy lại kết quả đã lưu khỏi lượt tính thực. Đo thêm khi một repo lớn đang được xử lý.

## 9. Điều kiện kết thúc trước khi triển khai Agent

- T01–T20 có biên bản. Không còn lỗi chặn luồng, lộ dữ liệu, sai commit, mất đơn, chấm trùng hoặc chấm khi chưa được yêu cầu. Không coi bài kiểm thử chưa chạy là đạt.
- HR không phải nạp lại dữ liệu ở bất kỳ bước nào trong luồng tự nộp. Sau khi hồ sơ đủ điều kiện, một lần nhấn tạo hoặc mở đúng lượt đối sánh.
- Đích hiệu năng đề xuất trên máy demo sau khi đo M0 là lưu đơn p95 dưới 2 giây sau preview, hồ sơ xuất hiện trong 5 giây khi HR đang mở trang và đối sánh một hồ sơ đã có chỉ mục p95 dưới 3 giây khi máy rảnh. Nếu không đạt phải nêu nút thắt và số đo thực, không thay bằng kết quả cache. Không hứa thời gian cố định cho tải repo lần đầu.
- Bàn giao sơ đồ trạng thái, danh mục API, migration, cách khởi động và phục hồi worker, báo cáo kiểm thử, hướng dẫn demo hai tài khoản. Điểm nối cho Agent sau này chỉ gồm ID tin, phiên bản JD, ID đơn, snapshot và bằng chứng có kiểm tra quyền. Chưa cấp cho SV quyền đọc kết quả nội bộ của HR.
