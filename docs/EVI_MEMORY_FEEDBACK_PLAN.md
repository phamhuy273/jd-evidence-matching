# Evi • Bộ nhớ cá nhân, tiến bộ và phản hồi

Mục tiêu của phiên bản đầu là chứng minh được một chu trình hoàn chỉnh. Sinh viên gặp khó khăn ở buổi A, Evi chọn ví dụ phù hợp ở buổi B, rồi sinh viên thấy điều gì đã thay đổi và có thể sửa một nhận xét sai. Chỉ dùng dữ liệu tự luyện của chính chủ. Các mục 1–5 bên dưới lưu lại bối cảnh và thiết kế ban đầu.

## Bản triển khai PR1–3

- Migration `apps/database/init/10-LearningMemory.sql` được gắn vào bootstrap và service `database-migrations`. Chạy migration trước khi chuyển worker và Live sang image mới. Phiên chữ cần `EVI_PRACTICE_ASSESSMENT_ENABLED=true` để có đánh giá từng lượt. Tắt cờ này thì Evi bỏ qua nhận xét văn bản chưa có rubric xác thực.
- `EVI_LEARNING_WRITE` và `EVI_LEARNING_READ` mặc định bật. Để thử ghi mà chưa dùng lịch sử cho câu hỏi mới, đặt READ thành false. Tắt cả hai để vô hiệu hóa bộ nhớ học tập. `evi_learning_preferences.enabled=false` chặn đọc và ghi cá nhân theo chủ sở hữu. Giao diện cài đặt, phản hồi người dùng và trang tiến bộ riêng thuộc PR4–5.
- `learning_memory.py` dùng tên kỹ năng chuẩn hóa chữ thường, bỏ khoảng trắng đầu cuối vì skillKey phụ thuộc phiên bản JD và thứ tự. Không tự gộp các tên khác nghĩa. Danh mục v1 có 5 chủ đề về biên giao dịch, giá trị mặc định của RequestParam, lỗi HTTP và kết nối, chữ ký và mã hóa JWT, thời hạn và thu hồi JWT. Ngoài danh mục, dữ liệu được lưu ở cấp kỹ năng nếu đủ căn cứ. Mốc ôn 1/3/7/14 ngày là quy tắc thử nghiệm, không gửi thông báo.
- Chỉ xác nhận vận dụng khi lần này trả lời độc lập, không cần thử lại, có cùng chủ đề và thao tác đã nhận diện, trên ví dụ khác. Dấu vân tay dùng tên hàm đầu tiên nhận diện được, nếu không có thì dùng mã đã chuẩn hóa khoảng trắng. Đây là phép ước lượng có thể bỏ sót hai hàm trùng tên hoặc xem hàm đổi tên như ví dụ mới.
- Trong `apps/ai-engine`, lệnh `python -m engine.application.interview.backfill_learning` chạy thử và rollback. Chỉ thêm `--apply` khi muốn ghi lịch sử thẻ cũ đã chấm, không có memory và còn quyền lưu. Công cụ giữ ngày cũ, không gọi Gemini. Bộ nhớ cũ đã có được đọc trực tiếp.
- Kiểm thử trên PostgreSQL 16 và pgvector tách biệt với dữ liệu đang dùng. Đặt `DATABASE_URL` trỏ đến DB QA tên `evi_qa` đã nạp đủ migration và bật `EVI_LEARNING_QA=1`, `EVI_TEST_DB=1`. Chạy `python -m pytest -q tests/test_learning_memory.py tests/test_experience_bank.py tests/test_experience_operations.py tests/test_native_demo.py`. Các lượt Live dùng dữ liệu hội thoại giả lập và đầu ra mô hình xác định để kiểm chứng logic ứng dụng, không đo chất lượng giọng nói hay độ chính xác của Gemini.

## Bản triển khai PR4–5 (24/12/2026)

Đã có màn hình lộ trình, loại và khôi phục nhận xét, tắt bộ nhớ, ghi chú điểm vướng và câu hỏi bám điểm đó. Chưa làm: phản hồi “quá dễ/khó” và “câu hỏi hữu ích”, trang lịch sử đầy đủ, nút xóa toàn bộ bộ nhớ. Kết quả thử ở [E9](qa/evi/E9.md).

## 1. Kết quả đọc mã hiện tại

Đã tính cả thay đổi chưa commit và các tệp mới ở working tree. Đường dẫn ở bảng dưới tính từ apps/. AI là ai-engine/engine/application/interview/.

| Điểm kiểm tra | Hành vi thấy trong mã | Hệ quả |
|---|---|---|
| frontend/src/evi/student/PracticeSetup.jsx, PracticeRoom.jsx | Tạo MOCK. Có Native, dự phòng và nhập thủ công. GUIDED được lưu trữ | Phân nhánh kiểm thử theo đường đi dữ liệu, không chỉ theo micro hay bàn phím |
| ai-engine/engine/application/workflows/interview_tasks.py, AI/native_review.py | FINISH của STUDENT MOCK thử native trước. Có evi_dialogue thì ghép thêm ANSWER đã thành công, nếu không có thì chuyển agent | Buổi hỗn hợp có thể ghi memory. Chỉ có ANSWER thì không đi qua lệnh ghi đó. Cần thử riêng trường hợp Live chỉ chào rồi chuyển chữ |
| AI/native_review.py, database/init/07-NativeInterview.sql | Xác minh liên kết câu hỏi, câu trả lời và nguồn. Nhãn hiểu sai cần lượt xác nhận và hai lời đáp khác nhau. Bỏ nhãn thiếu dữ liệu khi ghi. Khóa là session_id và skill, topic lấy từ next_step | Có lịch sử từng phiên ở cấp kỹ năng. Topic là văn bản gợi ý, chưa phải định danh khái niệm |
| AI/assessment.py, practice_summary.py, agent.py, database/init/06-PracticeAssessment.sql | Khi bật đánh giá, có review từng lượt, phần đúng, thiếu, tự sửa, mức hỗ trợ, cần thử lại độc lập, tối đa ba gợi ý. Cờ trong .env gốc bật, mặc định Compose tắt | Tận dụng review đã có. Nhánh FINISH của agent chưa ghi interview_memory. Cấu hình tiến trình đang chạy chưa xác minh |
| AI/practice_pool.py, native.py, ai-engine/engine/api/native_voice.py | PREPARE lấy trạng thái mới nhất từng tên kỹ năng. Cơ chế đổi ví dụ xét 12 phiên gần đây. Native lấy 6 dòng mới nhất chung cho các kỹ năng rồi ưu tiên điểm yếu, tối đa 3 kỹ năng đào sâu. Prompt Live nhận thêm 10 mục lịch sử gần nhất | Sáu dòng cùng một kỹ năng có thể che kỹ năng thứ hai. Lịch sử hội thoại trong phiên khác với bộ nhớ qua phiên |
| backend-service/.../InterviewSessionService.java, frontend/src/evi/student/PracticeSummary.jsx | API trả summary khi hoàn tất. UI hiển thị previous_status nếu có | Buổi trước thực chất có thể là lần đánh giá hợp lệ gần nhất của kỹ năng, cách nhiều phiên |
| AI/experience.py, experience_operations.py, native_review.py, database/init/08 và 09 | Mỗi lần tổng kết native có thể đề xuất tối đa một mẫu trừu tượng. Kiểm tra điểm 4–5, kỹ năng, nguồn, câu hỏi và đáp án. Truy xuất theo stack, thao tác, kỹ năng và cosine từ 0,70, tối đa hai mẫu | Mẫu dùng chung là gợi ý. Chưa thấy dữ liệu xác nhận mẫu được dùng và có giúp người học hay không |
| AI/seed_experience.py, replay_experience.py, ai-engine/EXPERIENCE_SEEDS.md | Có công cụ nhập và phát lại. Tài liệu ghi nhận 14/18 hàm công khai có gợi ý khi bật lọc | Đây là độ phủ trong lần đo trước. Không thể suy ra hiệu quả học hoặc chất lượng câu hỏi |

Lưu ý kỹ thuật khác. publish() nhúng tên kỹ năng và câu hỏi mẫu, trong khi seed dùng mã và header. Upsert trùng khóa có thể thay vector gốc. Trước khi mở rộng kho, tách nguồn vector và đo lại trên cùng bộ thử. Không thay ngưỡng chỉ để có nhiều gợi ý hơn.

## 2. Luồng đề xuất

```mermaid
flowchart LR
 A[Live hoặc hỗn hợp] --> C[Chuẩn hóa đánh giá]
 B[Trả lời bằng thẻ] --> C
 C --> D{Hợp lệ và có quyền lưu}
 D -->|Có| E[(Quan sát theo phiên)]
 D -->|Không| F[Chỉ hiện tổng kết phù hợp]
 E --> G[Diễn biến theo chủ đề]
 G --> H[Chọn mục tiêu cho buổi sau]
 I[JD và mã nguồn hiện tại] --> H
 H --> J[Hỏi trên ví dụ mới]
 J --> K[Đánh giá độc lập]
 K --> C
 L[Phản hồi sinh viên] --> M[Điều chỉnh hoặc loại nhận xét]
 M --> G
 N[Kho mẫu chung] -. Gợi ý .-> J
```

Ba phạm vi cần giữ tách biệt gồm hội thoại của buổi hiện tại, quan sát học tập cá nhân và mẫu câu hỏi dùng chung. Dùng PostgreSQL hiện có. Chưa cần thêm dịch vụ, fine-tune hoặc vector hóa lời đáp cá nhân.

## 3. Kế hoạch triển khai theo PR

### PR1 • Đồng bộ việc đọc và ghi memory — P0

- Thêm test tái hiện trước khi sửa. Cùng một sinh viên kết thúc buổi nhập chữ, mở Live và làm ngược lại. Tạo thêm sáu bản ghi cùng kỹ năng sau một bản ghi kỹ năng khác để kiểm tra lỗi giới hạn.
- Tạo module learning_memory.py dùng chung cho practice_pool.review_order và native.context. Lấy mới nhất theo từng kỹ năng trước khi giới hạn prompt, sắp thứ tự ổn định theo thời điểm hoàn thành và ID. Lọc chủ sở hữu, STUDENT, COMPLETED, chưa xóa, loại phiên hiện tại. Chỉ đưa vào prompt mục tiêu trong phạm vi đã chọn.
- Tách ghi khỏi native_review.finish. Sau khi chọn outcome trong interview_tasks, chuẩn hóa rồi ghi một lần trong giao dịch FINISH hiện có. Giữ bảo vệ phiên bị hủy, xóa hoặc thay đổi JD. Dùng upsert, không đếm lại khi worker retry. Không gọi LLM thêm.
- Native giữ xác thực hiện có. Với thẻ chỉ nhận review READY đã liên kết đúng câu, kỹ năng và nguồn. Khi thiếu review hoặc tắt cờ, không suy ra năng lực từ headline. Buổi hỗn hợp dùng một kết quả cho mỗi mục tiêu, không đếm hai lần cùng lời đáp.
- Với bộ nhớ cũ chỉ ở cấp kỹ năng, nếu các khái niệm có kết quả trái chiều thì giữ riêng để ôn, không gán cả kỹ năng là hiểu sai. Đổi nhãn UI thành “Lần đánh giá gần nhất” kèm ngày nếu có.

**Đạt khi** cùng lịch sử cho cùng thứ tự ưu tiên ở PREPARE và Live. Phiên không có câu trả lời hợp lệ không làm mất trạng thái cũ. Tổng kết vẫn hiển thị nếu phần cá nhân hóa tùy chọn gặp lỗi, có log mã lỗi không chứa lời thoại.

### PR2 • Lịch sử tiến bộ có thể kiểm chứng — P0

- Thêm migration 10 theo thứ tự hiện tại, đồng bộ đường bootstrap và nâng cấp DB cũ. Tạo evi_learning_observations. Một dòng ứng với một phiên, một kỹ năng chuẩn và một khái niệm chuẩn. Dùng giá trị riêng cho mức skill-only, tránh khóa duy nhất có NULL.
- Trường đề xuất gồm session_id, skill_id, concept_id, scope_kind, level, support, needs_independent_retry, evidence_kind, source_keys, turn_ref, evaluator_version, assessed_at, excluded_at. Liên kết chủ sở hữu qua interview_sessions. Tham chiếu nguồn chỉ có nghĩa trong phiên gốc. Không sao chép transcript, code, tên riêng hoặc lời đáp vào hồ sơ.
- Tạo danh mục nhỏ có phiên bản cho các khái niệm hay gặp. Kiểm tra skillKey có ổn định qua các JD trước khi dùng. criteria.py có thể tạo conceptId từ tiêu đề hoặc tên tệp. Chỉ gộp những ID đã ánh xạ chắc chắn. Native bổ sung trường concept_id tùy chọn từ danh mục theo kỹ năng, xác minh với mục tiêu đã hỏi. Khi không chắc thì giữ ở cấp kỹ năng.
- Phân biệt lập luận lý thuyết với bằng chứng thực hành trong repo. Không lấy bài lý thuyết để xác nhận đã triển khai. Đánh dấu chưa rõ mức hỗ trợ nếu không có dữ liệu. Lượt bỏ qua, bị ngắt, lệch chủ đề hoặc mâu thuẫn chưa xác minh không được hạ mức.
- Trước mắt truy vấn trực tiếp lịch sử bằng SQL. Chưa lưu thêm bảng điểm tổng hợp. Đọc tương thích interview_memory cũ, không gán ngược chi tiết thiếu. Backfill tùy chọn có dry-run, kiểm tra trùng và quyền lưu. Không chạy lại Gemini trên hội thoại cũ.
- Mở rộng purge_evi_dialogue cho xóa mềm và FK cascade cho xóa cứng. Khi bỏ một quan sát, tính lại từ những phiên còn hợp lệ. Tùy chọn tắt cá nhân hóa phải chặn cả đọc, ghi và đưa lịch sử vào prompt, kể cả nhánh cũ.

**Đạt khi** cùng kỹ năng nhưng khác chủ đề không ghi đè nhau, xóa phiên mới nhất khôi phục đúng trạng thái trước, người dùng khác và nhà tuyển dụng không đọc được dữ liệu học.

### PR3 • Chọn bài ôn và đo khả năng vận dụng — P1

- Thêm learning_planner.py là hàm thuần dùng chung cho thẻ và Live. Đầu vào là chủ đề được chọn, nguồn đủ chất lượng, lịch sử đã lọc và thời lượng. Đầu ra gồm mục tiêu, lý do, mức hỗ trợ, mã nguồn hiện tại và phương án dự phòng.
- Khi có ba vị trí, thử dành một cho lỗi cần xác minh, một cho kiến thức đến hạn và một cho nội dung mới của JD. Gộp trùng, trả chỗ trống cho kỹ năng còn lại. Nếu người học chọn một kỹ năng, giữ nguyên lựa chọn đó. Không bắt buộc đủ ba.
- Ưu tiên ví dụ khác hàm nhưng cùng khái niệm và thao tác. Nếu chỉ còn ví dụ cũ, đổi tình huống và ghi rõ đây là luyện lại. Nếu không có mã phù hợp, hoãn xác minh thực hành. Mẫu từ Experience Bank chỉ giúp đặt câu hỏi sau khi đã chọn nguồn.
- Quy tắc ban đầu để thử nghiệm theo thời gian kể từ lần đánh giá gần nhất. Hiểu sai đã xác nhận ôn sau 1 ngày, thiếu ý hoặc cần tự làm lại sau 3 ngày, tự giải thích đúng sau 7 ngày, vận dụng đúng ở ví dụ mới sau 14 ngày. Chưa tự gửi thông báo. Các mốc này cần hiệu chỉnh bằng dữ liệu.
- Chỉ hiển thị “Đã vận dụng trên ví dụ khác” khi có lần trả lời độc lập được xác minh trên nguồn khác cùng chủ đề. Không có lần kiểm tra lại thì hiện “Chưa kiểm tra lại”. Không dùng điểm phần trăm năng lực.

**Đạt khi** sinh viên có thể thấy lý do được hỏi, thử lại độc lập, chuyển chủ đề hoặc bỏ qua. Không đưa mã từ repo cũ vào buổi mới.

### PR4 • Phản hồi hai chiều — P1

- Thêm evi_practice_feedback gắn phiên, định danh câu hỏi hoặc nhận xét ổn định, loại phản hồi, thời gian. Native dùng ID bền vững của evi_dialogue thuộc phiên, thẻ dùng card_id hoặc answer_turn_id. Xác minh đích thuộc phiên và phiên thuộc người gọi. Cho phép sửa và rút phản hồi, chống lặp khi gửi lại.
- Tách “Câu hỏi hữu ích”, “Quá dễ/khó”, “Không sát mã” và “Nhận xét chưa đúng”. Hai loại đầu điều chỉnh sở thích trong giới hạn. Không sát mã thì đánh dấu cần rà soát liên kết. Khi sinh viên loại nhận xét khỏi bộ nhớ, ngừng dùng cho cá nhân hóa và cho phép khôi phục. Không tự chuyển thành trả lời đúng.
- Ghi riêng mẫu đã được đề xuất và mẫu thực sự được dùng. Chỉ đánh dấu đã dùng khi có liên kết xác minh với lượt hỏi, nguồn và thao tác. Nếu không xác định được thì để unknown. Không quy công cho cả hai mẫu đã đưa vào prompt.
- Ở bản đầu chỉ dùng phản hồi cá nhân. Sau này có thể tổng hợp ẩn danh theo mẫu khi đủ dữ liệu và có cơ chế duyệt. Phản hồi nhà tuyển dụng thuộc luồng riêng. Không chuyển thông tin luyện tập sang xếp hạng tuyển dụng.

**Đạt khi** phản hồi thay đổi đề xuất có lý do, rút phản hồi khôi phục hành vi dự kiến, một đánh giá tiêu cực không làm thay đổi kho dùng chung.

### PR5 • Giao diện tiến bộ và quyền kiểm soát — P1

Mở rộng InterviewSessionService và controller sinh viên hiện hữu. Các route dưới đây là hậu tố đề xuất, xác định danh tính từ phiên xác thực, không nhận userId tùy ý.

| API | Kết quả |
|---|---|
| GET /learning/progress | Từng chủ đề, trạng thái, lần gần nhất, số phiên có căn cứ, thời điểm ôn |
| GET /learning/history?topic=… | Dòng thời gian phân trang và liên kết về bằng chứng được phép xem |
| GET /learning/next?jdId=… | Tối đa ba mục tiêu hợp lệ kèm lý do, kiểm lại quyền và snapshot lúc PREPARE |
| PUT hoặc DELETE /sessions/{id}/feedback/{target} | Ghi, sửa hoặc rút phản hồi của chính chủ |
| PATCH /learning/preferences và DELETE /learning/memory | Tắt cá nhân hóa hoặc quên dữ liệu học, có xác nhận và chặn tái tạo từ lịch sử cũ |

Giao diện đầu tiên tích hợp vào PracticeSummary và PracticeSetup. Ưu tiên ba khối “Đã tự làm được”, “Cần thử lại” và “Buổi tới”. Mỗi mục cho xem lần trước, lần này, lý do và nút luyện lại. Khi chỉ có một lần đánh giá, hiển thị mốc ban đầu. Khi đủ lịch sử mới thêm trang hành trình. Không hiển thị phần trăm tăng trưởng từ nhãn định tính.

## 4. Kiểm chứng và phát hành

| Tầng | Ca kiểm tra bắt buộc |
|---|---|
| Unit Python | Chuyển trạng thái, ID chưa chuẩn, người dùng mới, hạn ôn với đồng hồ giả, xung đột bằng chứng, không đếm lại |
| PostgreSQL QA | Migration mới và nâng cấp, đồng thời FINISH/xóa, retry, cách ly tài khoản, xóa mềm và cứng, lọc trước khi giới hạn |
| Backend | Đúng chủ sở hữu, chặn truy cập chéo, không lộ dữ liệu qua DTO nhà tuyển dụng, thu hồi đồng ý |
| UI | Lần đầu, chưa đủ dữ liệu, nhận xét bị loại, phản hồi và hoàn tác, mở nguồn khi còn quyền |
| Xuyên suốt | Chữ → Live, Live → chữ, hỗn hợp, Live chỉ chào, lỗi nhà cung cấp, đổi JD hoặc repo, không có ví dụ mới |

Chạy song song ở chế độ chỉ ghi kiểm thử trước khi dùng để đổi thứ tự. So sánh với cách chọn hiện tại trên cùng lịch sử. Bật từng phần bằng cờ riêng cho ghi quan sát, sử dụng bộ nhớ và phản hồi. Khi có lỗi tắt phần mới, giữ tổng kết và lịch sử cũ theo đúng lựa chọn riêng tư.

**Chỉ số chính** là số cặp sinh viên–chủ đề từng thiếu hoặc hiểu sai rồi tự trả lời đúng ở lần thử hợp lệ đầu tiên trên ví dụ khác trong 14 ngày, chia cho số cặp có lần thử như vậy. Báo cáo thêm tỷ lệ được kiểm tra lại trên toàn bộ cặp đủ thời gian theo dõi để tránh thiên lệch do chỉ người tích cực quay lại. Theo dõi cả số câu lặp, tỷ lệ sai nguồn do rà soát thủ công, tỷ lệ phản đối nhận xét, độ trễ P95 và số lần gọi mô hình. Chưa kết luận tác động nhân quả từ số liệu quan sát.

## 5. Kịch bản nghiệm thu đầu tiên

1. Buổi A, sinh viên gõ câu trả lời đúng về HTTP 500 nhưng thiếu trường hợp mất kết nối. Lưu “Cần hiểu thêm” cho chủ đề phân biệt lỗi HTTP và lỗi kết nối.
2. Buổi B, sinh viên mở Live với repo có một hàm khác xử lý hai loại lỗi. Evi chọn đúng chủ đề và chỉ sử dụng mã của phiên B. Nếu sinh viên cần trợ giúp, đánh dấu cần thử lại độc lập.
3. Buổi C, sinh viên tự giải thích đúng trên ví dụ mới. Tổng kết hiển thị cả ba mốc và căn cứ. Nếu loại nhận xét C khỏi bộ nhớ thì đề xuất được tính lại từ A và B.
4. Đăng nhập bằng tài khoản khác và mở màn hình nhà tuyển dụng. Cả hai đều không thấy lịch sử luyện tập này.

**Mốc kiểm tra trước nâng cấp** — 92 test Python đạt trong 9 tệp, 2 test yêu cầu PostgreSQL QA bị bỏ qua. 9 test evi-student.test.mjs đạt. Docker Desktop Linux Engine không kết nối được trong lần kiểm tra. Chưa đo trên cơ sở dữ liệu chạy thật hay phiên Gemini Live thật.
