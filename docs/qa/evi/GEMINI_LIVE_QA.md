# Evi · Kết quả triển khai Gemini Live

14/12/2026. Bản chạy thử tại http://localhost:8084. Đăng nhập sinh viên, mở phiên luyện tập, vào Giọng nói và chọn Chép lời trực tiếp khi đang nói. Tự đọc câu hỏi là lựa chọn riêng cạnh Evi 3D.

| Mốc | Kết quả |
|---|---|
| L0 | Cả gemini-transcribe-live-1 và gemini-4-live xác nhận setupComplete với project được cấp. Phép thử dùng audio tổng hợp. Hạn mức còn lại của project chưa được xác minh từ AI Studio. |
| L1 | 45 ca hồi quy Python qua, gồm biến thể TEXT và VOICE trên cùng ca ANSWER. Chạy lại 60 phản hồi Gemini đã lưu được 59/60 khớp kỳ vọng nội bộ như trước. |
| L2 | Spring Boot cấp ticket một lần, gắn tài khoản, phiên, thẻ và phiên bản. WebSocket xác thực qua phiên đăng nhập và relay qua FastAPI. Test từ chối khi thiếu quyền thu âm, phiên bản sai, Origin khác và phát lại ticket. Thu hồi đồng ý đóng kết nối đang mở. |
| L3 | Chrome nhận phụ đề qua Gemini thật với micro mô phỏng. Phụ đề được đưa vào ô nháp có thể sửa. Chế độ rảnh tay có đếm ngược, dừng tự gửi khi sửa nháp hoặc xảy ra lỗi chép lời. Test mặc định có 0 lượt chấm tự gửi. |
| L4 | Có công tắc tự đọc thẻ mới, nghe lại thẻ đã tải, nút dừng và đo mức âm thanh phát cho Evi 3D. TTS gắn theo thẻ đã lưu. Cần thử thêm chuỗi nhiều thẻ và ngắt lời qua thiết bị vật lý. |
| L5 | Thử cô lập Gemini 4 Live, nhận được khung âm thanh với một lời chào tiếng Việt tổng hợp. Cần kiểm định khả năng đọc đúng câu đã duyệt trước khi bật hội thoại hai chiều. |
| L6 | Docker build thành công, 43 test frontend qua. Đã thử nối tầng với audio tổng hợp và kiểm tra thao tác trình duyệt. Chưa nghiệm thu trên tập audio đánh giá độc lập hay người dùng thật. |

## Phép thử qua Docker

Cùng một đoạn tiếng Anh tổng hợp nói Spring Boot, JWT, PostgreSQL và path variable. Live cấu hình vi-VN, dùng WAV qua socket QA. Bản cũ nhận cùng WAV qua API tải lên.

| Chỉ số | Live | Bản cũ |
|---|---:|---:|
| Từ lúc gửi audio tới phụ đề đầu tiên | 1,06 giây ở lần chạy cuối | Hiển thị khi hoàn tất |
| Từ lúc dừng gửi tới bản chép lời | 0,91 giây | 2,67 giây |

Đây là một mẫu kỹ thuật, không dùng làm p95 hay kết luận về tiếng Việt, tốc độ phản hồi từ Agent hoặc độ chính xác chấm. Nhà cung cấp chốt thành hai đoạn, trong đó có một đoạn bắt đầu bằng dấu chấm. Ghép đoạn của UI giữ nguyên từ kỹ thuật.

## So sánh thêm trên 10 mẫu tiếng Anh tổng hợp

Live trả transcript cho 10/10 mẫu. Luồng tải tệp trả transcript cho 6/10, bốn mẫu còn lại gặp 429. Trung vị phụ đề đầu của Live là 0,77 giây. Trên đúng 6 mẫu mà cả hai trả kết quả, thời gian trung vị từ lúc dừng đến bản chốt là 0,945 giây đối với luồng tải tệp và 0,914 giây đối với Live. Phép đo này không gồm thời gian Agent phân tích hoặc loa đọc câu tiếp theo.

Live giữ được phủ định trong hai câu thử và giữ cả vế tự sửa từ Request Param sang Path Variable. Một mẫu có lỗi dính chữ aJWT. Bản tải tệp nhận Request Param thành request perm ở mẫu tự sửa. Chưa có đánh giá độc lập trên giọng tiếng Việt pha tiếng Anh.

## Cấu hình

- AI Engine đọc EVI_LIVE_API_KEY từ .env bị Git bỏ qua. Dùng GEMINI_API_KEY hiện tại cho Agent, STT theo lượt và TTS.
- EVI_LIVE_TRANSCRIBE_ENABLED mặc định false. Đã bật trong container QA tại 8084. Khi cần quay lại luồng cũ, tắt cờ ở backend và AI Engine rồi tái tạo hai container. Tính năng tự đọc vẫn thuộc luồng phát câu hỏi có sẵn.
- Tài liệu giao thức và trạng thái sự kiện tại [Live Transcription](https://ai.google.dev/gemini-api/docs/live-api/live-transcribe). [Hạn mức theo project](https://ai.google.dev/gemini-api/docs/rate-limits).

