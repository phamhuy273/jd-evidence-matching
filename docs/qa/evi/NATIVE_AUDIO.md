# Evi Native Audio · bản QA ngày 14/12/2026

## Chạy tại máy phát triển

Dùng Docker Compose với tệp cấu hình QA hiện tại, EVI_LIVE_API_KEY và GEMINI_API_KEY lấy từ môi trường riêng của máy. Không đưa key vào biến Vite hoặc source control.

```powershell
$env:EVI_NATIVE_URL = "ws://127.0.0.1:8012/live"
$env:EVI_LIVE_TRANSCRIBE_ENABLED = "true"
docker compose -p recruitment-qa -f docker-compose.yml -f tmp/recruitment-qa.compose.yml --profile native up -d --build evi-live backend-service interview-worker
```

Trên bản QA, vào http://localhost:8084 bằng tài khoản sinh viên. Chọn đơn đã có snapshot, chọn Thi thử, xác nhận đồng ý, bấm bắt đầu rồi cấp quyền micro. Giữ chế độ hướng dẫn để luyện theo từng thẻ. Khi cần quay về chế độ cũ, bỏ EVI_NATIVE_URL và tạo lại dịch vụ web. Máy khác hoặc HTTPS cần URL wss công khai của riêng gateway cùng danh sách EVI_LIVE_ORIGINS chính xác. Cổng mặc định chỉ bind loopback.

## Phân tách trách nhiệm

- Spring xác thực và cấp vé trong 30 giây. PostgreSQL DELETE RETURNING tiêu thụ vé đúng một lần. Khóa advisory giới hạn một kết nối trên mỗi phiên. FastAPI đối chiếu quyền, snapshot, phiên bản, sự đồng ý và trạng thái hai giây một lần.
- React dùng AudioWorklet tạo PCM mono 16 kHz, 40 ms mỗi gói. Web Audio phát PCM 24 kHz, đo RMS tại đầu ra. Sau khoảng 120 ms có tiếng nói, ngắt các nguồn âm thanh đang phát, chuyển sang gửi tiếng nói, dừng sau 1,8 giây im lặng. Nhấn giữ để nói dùng cùng giao thức.
- Gemini Live sinh câu thoại, gọi tool và trả phụ đề hai chiều. Máy chủ gợi ý pha dựa trên số lượt và thời gian. Mô hình có thể không tuân thủ hoàn toàn yêu cầu một câu mỗi lượt. Nối lại tự động chỉ áp dụng cho kết nối tới Google khi có handle hợp lệ. Mở lại phòng dùng lịch sử gần nhất.
- Tool chỉ đọc tối đa 80 nguồn đã gắn với phiên, kiểm tra repo và SHA. Tìm ký hiệu trong tập nguồn nạp sẵn. BGE-M3 và pgvector được dùng ở bước lập chỉ mục và truy xuất trước phỏng vấn. Thời gian tool tính từ lúc nhận yêu cầu tới khi gửi kết quả, không tính thời gian sinh thoại.
- Khi kết thúc, Celery xử lý FINISH, ghép hội thoại và câu nhập chữ. Báo cáo loại bỏ trích dẫn không khớp. Đánh giá hiểu sai đòi hỏi tối thiểu hai lượt có trích dẫn khác nhau và một nguồn hợp lệ. Người dùng có thể đọc transcript nếu model đánh giá gặp lỗi. Không lưu PCM vào DB.
- Bộ nhớ riêng lưu theo phiên và kỹ năng, chỉ đọc dữ liệu cùng sinh viên. Xóa mềm phiên dọn bảng hội thoại, vé và bộ nhớ. Bản tổng kết có transcript trong payload của lệnh FINISH theo chính sách lưu lịch sử hiện có.

## Kiểm thử

- Chạy `node --test tests/*.test.mjs` trong apps/frontend, sau đó `node tests/mock-interview.browser.mjs --native` và bản không có --native. Chrome cùng playwright-core là phụ thuộc kiểm thử. Test trình duyệt mô phỏng socket và âm thanh.
- Chạy `python -m unittest discover -s tests -p test_native_interview.py` trong apps/ai-engine.
- Thử thực tế với Gemini bằng tài khoản QA tạm và giọng tổng hợp tiếng Việt. Đã có lượt gọi read_code_context trên mã Java mẫu, báo cáo trích câu trả lời và src-1. Ghi nhận hai lần không có nhận xét xác minh được. Không dùng kết quả đó làm chỉ số đo độ chính xác.
- Trước khi demo cần đo phiên dài với micro vật lý, tiếng ồn và tai nghe, gián đoạn mạng, phục hồi handle, độ trễ p95 và chi phí. Kiểm tra từng nguồn trong báo cáo, chất lượng nhận diện thuật ngữ, đồng ý và thu hồi quyền. Không tự động chuyển sang billing trả phí.

## Experience Bank cho Native Audio

Chạy migration 08-ExperienceBank.sql sau 07-NativeInterview.sql. Các dòng cũ thiếu metadata được giữ lại nhưng không dùng. Kho chung chỉ lưu mẫu chuẩn từ PATTERNS trong experience.py. Không truyền nguyên văn câu hỏi, mã hoặc tên dự án vào kho hay dịch vụ nhúng mẫu.

Khi FINISH, Evaluator có thể chọn một pattern_id với điểm chất lượng câu hỏi từ 4/5, tên kỹ năng, khóa nguồn và số thứ tự câu hỏi. Chỉ ghi khi đối chiếu được tệp, lời Evi, câu trả lời và nhận xét. Lỗi Ollama hoặc lỗi ghi mẫu được bỏ qua để giữ báo cáo. Điểm này không chấm sinh viên.

Người duyệt có quyền vận hành worker có thể chạy trong container interview-worker sau khi kiểm tra mẫu và phạm vi áp dụng. CLI không xác minh chức danh người dùng. Không mở CLI ra web.

```sh
python -m engine.application.interview.approve_example --reviewed-anonymous --skill JWT --stack agnostic --pattern revocation
```

Thu hồi mẫu bằng UPDATE evi_examples SET approved=false WHERE skill_tag='jwt' AND stack='agnostic' AND pattern_id='revocation'. Chỉ người duyệt mới có thể mở lại mẫu bị thu hồi.

Mỗi kỹ năng deep truy vấn theo khóa nguồn đã kiểm tra của phiên. Chỉ xét stack tương ứng và agnostic. Khi không xác định được framework hoặc có nhiều stack, chỉ dùng agnostic. Ngưỡng cosine 0,70, tối đa hai mẫu khác nhau toàn phiên. Nếu không đủ điều kiện, bỏ qua mẫu. Theo dõi tỷ lệ tìm được mẫu trên dữ liệu thực trước khi thay đổi ngưỡng.
