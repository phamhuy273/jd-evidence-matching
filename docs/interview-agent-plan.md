# Code Evidence | Kế hoạch trợ lý phỏng vấn có khả năng tự tra cứu

Trạng thái đề xuất, chưa triển khai. Mục tiêu cho HUTECH IT GOT TALENT, Bảng D. Đầu ra là bộ câu hỏi có thể kiểm chứng, giúp người phỏng vấn chọn điều cần hỏi từ mã nguồn công khai. Người phỏng vấn kiểm soát phiên, tự đánh giá câu trả lời. Không suy luận tác giả commit, năng lực tổng thể hoặc quyết định tuyển dụng.

## Mascot Evi

Dùng [ảnh gốc do nhóm cung cấp](../apps/frontend/src/assets/evi/evi-original.png) làm mẫu cho trợ lý phỏng vấn của nhà tuyển dụng và trợ lý luyện phỏng vấn của sinh viên. Giữ hình dáng cú máy trắng xanh, mắt tròn và ăng-ten phân nhánh xanh tím. Tư thế vẫy cánh dùng cho lời chào. Khi hiển thị avatar nhỏ, ưu tiên khuôn mặt và ăng-ten.

## 1. Trải nghiệm cần đạt

Tại Kết quả → chi tiết ứng viên → Chuẩn bị phỏng vấn. Cho chọn 5/10/15 phút và kỹ năng muốn đào sâu, mặc định 10 phút, ưu tiên yêu cầu bắt buộc. Báo trước phạm vi dữ liệu gửi Gemini. Mở phiên độc lập, không thay đổi điểm, thứ hạng hay Top 5 hiện tại.

- Cột trái là chương trình phỏng vấn, thời lượng dự kiến, kỹ năng và trạng thái từng câu. Mục tiêu 3 câu cho 10 phút nếu đủ nguồn. Có thể bỏ qua, ghim hoặc đổi trọng tâm.
- Cột chính có câu hỏi, lý do hỏi trong một câu, phần mở rộng dành riêng cho người hỏi gồm điểm cần nghe, câu hỏi phụ và giới hạn điều đã xác minh.
- Cột phải hiển thị code thật, tên file, hàm, dòng, SHA và nút mở GitHub. Nếu có hai nguồn, chọn từng nguồn để chuyển vị trí. Màn hình nhỏ chuyển sang hai tab Câu hỏi và Mã nguồn.
- Bên dưới là nhật ký công cụ có thể thu gọn. Hiện sự kiện thật từ máy chủ, số kết quả, thời gian, nguồn mới, lý do dừng theo mã trạng thái. Không hiển thị suy luận nội bộ hay giả lập tiến độ.
- Người phỏng vấn nhập tóm tắt câu trả lời và nhấn Hỏi tiếp. Trợ lý có thể kiểm tra thêm code, hỏi làm rõ hoặc chuyển kỹ năng. Giữ lại câu cũ và cho biết nguồn nào vừa bổ sung. Có nút dừng và xóa phiên.

## 2. Nền tảng hiện có và thay đổi

- apps/frontend/src/matching/EvidenceResults.jsx có EvidenceInspectorView và FocusedCodeViewer. Tách viewer để dùng chung. Đặt thành phần mới trong matching/interview/ với InterviewPanel, QuestionCard, EvidenceTrail, useInterviewSession. Giao tiếp qua src/api/recruiting.js.
- Spring EnterpriseController chuyển yêu cầu và kiểm tra phạm vi phiên. FastAPI bổ sung api/interviews.py. Celery chạy mỗi lượt dưới dạng tác vụ ngắn, không giữ worker trong lúc đợi người trả lời. Tách hàng đợi nếu tác vụ lập chỉ mục gây chờ.
- engine/application/workflows/explanations.py hiện tạo giải thích từ hits qua generate_json. Giữ nguyên. Tạo engine/application/interview/ gồm contracts.py, agent.py, tools.py, grounding.py, budget.py. Thêm infrastructure/interview_store.py và gemini_agent.py để tách gọi model khỏi điều phối.
- recruiting_store.assessment kiểm tra phiên bản JD, APPROVED và assessment_version. Kiểm tra bổ sung repo, SHA, ứng viên và phiên bản chỉ mục trước khi đọc, trước khi lưu và khi tiếp tục. Nếu không liên kết chắc chắn được bản đánh giá với snapshot, yêu cầu đối sánh lại. Không lấy HEAD thay thế.
- postgres.py lưu code_chunks theo repo_id, gồm class_name, method_name, file_path, start_line, end_line, chunk_content, context_header, evidence_tags và embedding. Kiểm tra khóa repo có bất biến theo SHA không trước khi tận dụng. Header phục vụ tìm kiếm, không tính là dòng code gốc.

## 3. Vòng quyết định của một agent

Máy chủ cấp mục tiêu, thời gian, danh sách kỹ năng và tóm tắt bằng chứng theo phiên. Gemini chọn hành động có cấu trúc. Máy chủ kiểm tra quyền và tham số, chạy công cụ, trả quan sát mới cho Gemini. Lặp đến khi model chọn hoàn tất, cần người dùng, bị hủy hoặc hết ngân sách. Các lựa chọn sau phụ thuộc kết quả trước. Không buộc mọi phiên phải gọi đủ công cụ.

| Hành động | Khi cần | Kết quả thực |
|---|---|---|
| read_evidence(skill_id, evidence_ids) | Xem hit gốc | Đoạn mã, vai trò, mức bằng chứng và ID nguồn |
| find_symbol(source_id, name) | Thấy lời gọi cần kiểm tra | Các định nghĩa ứng viên cùng snapshot, kèm lớp và đường dẫn |
| search_code(skill_id, query) | Đoạn đầu thiếu thông tin hoặc tên hàm chưa rõ | Tối đa 3 đoạn mới qua truy xuất hiện có, giới hạn repo và kỹ năng, loại trùng |
| read_context(source_id) | Thiếu phần xử lý liền kề | Chunk cùng file gần vị trí đang xem, đánh dấu khoảng trống |
| finish(cards, gaps) | Đã đủ hoặc không thể xác minh thêm | Thẻ có nguồn và danh sách điều chưa xác minh |

Bản đầu dùng JSON schema cho hành động với generate_json hoặc adapter riêng dùng chung cấu hình Gemini. Model chọn tên công cụ và đối số, Python thực thi. Không cần thêm framework đa agent. Thử nghiệm tương thích schema trước. Mỗi lượt cho phép nhiều lệnh đọc độc lập trong một lần gọi. Giới hạn đề xuất 4 lượt model, 6 lệnh đọc, 12.000 token đầu vào cộng dồn, 30 giây cho chuẩn bị. Hỏi tiếp tối đa 3 lượt model, 3 lệnh đọc, 15 giây. Tính cả retry và lượt sửa lỗi. Client Gemini hiện có timeout đọc 35 giây và retry 3 lần nên cần giới hạn theo thời gian còn lại ở adapter mới. Từ chối lệnh trùng tham số không có dữ liệu mới. Khi hết hạn giữ thẻ đã xác minh, báo thiếu hoặc cho thử lại.

## 4. Quy tắc nguồn

- Đúng thao tác → hỏi cách triển khai, lựa chọn thiết kế và tình huống biên. Chỉ thấy công nghệ → hỏi làm rõ phạm vi sử dụng. Thiếu nguồn → đưa vào mục chưa xác minh, không dựng câu hỏi có tiền đề sai. JD chỉ nêu công nghệ thì thao tác quan sát được là ví dụ để hỏi, không biến thành yêu cầu bắt buộc.
- Mỗi thẻ có skill_id, question, purpose, listening_points, follow_up, source_ids, evidence_level, minutes, limitations. Phân biệt điều quan sát được với tình huống giả định. Điểm cần nghe là gợi ý thảo luận, không phải đáp án duy nhất.
- Model chỉ tham chiếu ID đã đọc. Máy chủ xác thực nguồn, tự tạo link blob theo SHA và dòng thực, đối chiếu đoạn trích với mã gốc. Nếu thiếu mã gốc để kiểm tra, dùng nguồn đã xác minh hoặc từ chối. Không coi hai hàm cùng tên là chứng minh có quan hệ gọi. Khi mơ hồ, yêu cầu làm rõ.
- Kiểm tra ID chỉ đảm bảo nguồn tồn tại. Kiểm tra riêng nội dung câu hỏi có được nguồn hỗ trợ qua đánh giá người đọc. Nếu sai cấu trúc hoặc thiếu nguồn, trả lý do cho agent sửa tối đa một lần trong ngân sách.
- Không chạy mã repo, không mở URL tùy ý, không cấp SQL hay shell cho model. JD, comment và ghi chú là dữ liệu không tin cậy. Loại khóa, token, email, CV và nội dung không cần thiết trước khi gửi model. Nhật ký không lưu prompt, bí mật hoặc toàn văn câu trả lời.
- Web chưa yêu cầu đăng nhập nên khóa phiên bằng cookie ngẫu nhiên phía máy chủ, giới hạn tần suất và kiểm tra quyền từng lần đọc. Chỉ demo cục bộ nếu chưa bảo vệ được API gốc. Ghi chú chỉ dùng trong lượt hiện tại theo mặc định. Hết hạn phiên sau 24 giờ, có xóa chủ động.

## 5. Hợp đồng dịch vụ dự kiến

- POST /evaluations/{id}/interviews nhận duration, skill_ids và khóa chống tạo trùng. Trả 202 và session_id.
- GET /interviews/{id}?after=seq trả trạng thái, thẻ và các sự kiện tăng dần. Poll mỗi giây khi chạy, dừng khi hoàn tất hoặc đóng màn hình.
- POST /interviews/{id}/follow-ups nhận card_id, note, version. POST /interviews/{id}/cancel và DELETE /interviews/{id} để dừng và xóa.
- Trạng thái QUEUED → RUNNING → READY hoặc PARTIAL, FAILED, STALE, CANCELLED. READY có thể nhận lượt mới. Chặn hai lượt ghi đồng thời, từ chối kết quả worker trả muộn sau hủy.
- Lưu phiên, phiên bản, liên kết snapshot, thẻ và sự kiện trong PostgreSQL. Dùng migration áp dụng được cả database đang chạy. Không giữ kết nối DB trong lúc gọi Gemini. Sự kiện có seq, turn_id, tool, status, source_ids, result_count, elapsed_ms và reason_code.

## 6. Mốc thực hiện và điều kiện qua mốc

| Mốc | Thời gian dự kiến | Bàn giao và kiểm thử |
|---|---|---|
| M0 | 0,5 ngày | Chốt 3 repo Java/NestJS thật tại SHA cố định, rà dữ liệu và quyền. Chạy Gemini một lượt với các hit gốc làm đối chứng. Ghi thời gian và câu hỏi. |
| M1 | 1 ngày | Viết công cụ chỉ đọc và bảng nguồn. Kiểm tra hàm trùng tên, thiếu thân hàm, sai SHA, khác ứng viên, dòng ảo do header. Mở đối chiếu từng link mẫu trên GitHub. |
| M2 | 1,5 ngày | Chạy vòng Gemini thật qua API, có giới hạn và nhật ký. Chứng minh 3 nhánh đủ nguồn, cần tìm thêm, không đủ nguồn. Kiểm tra chặn vòng lặp, lệnh lạ, comment chứa chỉ dẫn và sai ID. |
| M3 | 1 ngày | Nối Spring, FastAPI, Celery, DB. Kiểm tra gửi trùng, tải lại, đổi JD, hủy khi đang chạy, hết hạn, Gemini lỗi và phiên khác truy cập. |
| M4 | 1 ngày | Nút và giao diện chuẩn bị. Đi từ JD tiếng Việt đến câu hỏi trên trình duyệt, chuyển nguồn, mở đúng dòng, kiểm tra mobile và không đổi kết quả cũ. |
| M5 | 1 ngày | Hỏi tiếp theo ghi chú. Với cùng câu đầu, thử hai câu trả lời khác nhau và xác minh cách hỏi tiếp thực sự thay đổi. Thử câu trả lời không có cơ sở và chuyển chủ đề. |
| M6 | 1–2 ngày | Chạy đối chứng, rà thủ công, đo thời gian, chi phí và diễn tập bằng repo thật. Chốt phần nào đủ tin cậy để trình diễn. |

Ước tính 7–8 ngày công cho một người, phụ thuộc quota và hiện trạng dữ liệu. M0–M4 là phiên bản demo đầu. Ưu tiên M5 trước giọng nói, avatar, xuất PDF hoặc nhiều agent.

## 7. Kiểm chứng và demo

Thử 12 tình huống từ 3 repo, gồm đủ bằng chứng trong một hàm, cần đọc chéo file, chỉ thấy công nghệ và không đủ bằng chứng. Cố định JD, SHA, model, giới hạn số câu và ngôn ngữ. A sinh câu hỏi một lượt từ Top 5. B là agent. Nếu đủ quota thêm C dùng cùng ngữ cảnh mở rộng do B tìm được nhưng sinh một lượt để tách lợi ích của ngữ cảnh bổ sung. Chạy mỗi ca 3 lần, báo số ca và độ biến động. Đây là kiểm thử sản phẩm, chưa đủ để kết luận tổng quát.

Hai người đọc độc lập, ẩn tên phương án, kiểm tra tiền đề đúng mã, câu hỏi cụ thể, hữu ích và không trùng. Đếm số câu dùng được trên mỗi phiên, số nhận định vượt nguồn, tỷ lệ dừng đúng khi thiếu bằng chứng, số ca tìm thêm nguồn hữu ích ngoài Top 5. Đo chi phí token, số lượt, thời gian đầu tiên có thẻ hợp lệ, tổng p50/p95. Kiểm riêng liên kết, cách ly dữ liệu và hồi quy điểm. Mục tiêu không có trích dẫn sai, rò dữ liệu hoặc thay đổi điểm trong bộ thử. Chỉ tuyên bố lợi ích nếu kết quả hỗ trợ. Nếu B không cải thiện ở ca đơn giản, giữ đường xử lý ngắn cho ca đó.

Demo dự kiến 90 giây, tình huống minh họa phải kiểm tra trước trên repo thật. Mở JD Java chỉ yêu cầu JWT. Cho thấy hit ban đầu gọi hàm tạo token. Agent tra định nghĩa service và mở nguồn thứ hai nếu có. Hỏi về thời hạn token nếu mã chứng minh có cấu hình đó. Nhập ghi chú “Đổi mật khẩu thì token cũ hết hiệu lực ngay”. Agent tìm nơi kiểm tra token hoặc trạng thái tài khoản. Nếu thiếu nguồn, hỏi “Bạn có thể chỉ ra nơi hệ thống kiểm tra token cũ sau khi đổi mật khẩu không?”. Mở liên kết đúng SHA. Đối chiếu với một ca chỉ có khai báo thư viện. Nếu Gemini lỗi, hiển thị lỗi thật và giữ các nguồn đã đọc. Không dựng trước nhật ký.
