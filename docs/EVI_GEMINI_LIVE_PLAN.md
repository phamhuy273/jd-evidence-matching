# Evi · Tích hợp Gemini Live API cho phòng luyện phỏng vấn

> Cập nhật bản QA ngày 14/12/2026. [Native Audio trong Thi thử](qa/evi/NATIVE_AUDIO.md) mô tả kiến trúc và cách chạy hiện hành khi bật profile native. Kế hoạch L0–L6 dưới đây áp dụng cho nhánh chép lời và đọc từng thẻ.

Ngày lập 14/12/2026. Đây là kế hoạch triển khai và nghiệm thu. Các ngưỡng bên dưới là mục tiêu đề xuất, chưa phải số đo.

## 1. Quyết định kỹ thuật và chi phí

Ưu tiên phụ đề trực tiếp bằng gemini-transcribe-live-1. Tiếp tục dùng chức năng đọc thẻ của Evi và tự phát khi người dùng chọn. Chạy thử gemini-4-live riêng để đánh giá thoại hai chiều. Chỉ mở rộng sau khi chứng minh Evi kiểm soát được câu nói ra. Không đổi thuật toán truy xuất, model đánh giá, trọng số hay tiêu chí trong đợt này.

- [Giá của Google](https://ai.google.dev/gemini-api/docs/pricing) liệt kê miễn phí đầu vào và đầu ra của cả hai model trong hạn mức. Giá quy đổi trả phí cho Transcribe Live khoảng 0,0038 USD/phút audio vào và 0,0026 USD/phút transcript ra. Gemini 4 Live khoảng 0,005 USD/phút audio vào và 0,018 USD/phút audio ra. Ghi riêng token văn bản, ngữ cảnh, TTS và model chấm theo usage thực tế. Ví dụ 6 phút được chép lời tương ứng khoảng 0,0384 USD riêng phần Transcribe Live. Không dùng con số này làm giá toàn phiên.
- Xác minh đúng project ở [AI Studio](https://aistudio.google.com/rate-limit). [Hạn mức](https://ai.google.dev/gemini-api/docs/rate-limits) áp theo project. Không tự bật billing. Lỗi 429 của TTS cũ chưa nói lên quota của Live. Cần thử từng model độc lập.
- [Điều khoản Google](https://ai.google.dev/gemini-api/terms) và [khu vực](https://ai.google.dev/gemini-api/docs/available-regions). Việt Nam có hỗ trợ. Giới hạn pilot cho người đủ 18 tuổi, rà soát phạm vi sử dụng chuyên nghiệp và đối tượng truy cập trước khi phát hành. Không gửi dữ liệu cá nhân, nhạy cảm, bí mật lên gói miễn phí. Thử bằng audio tổng hợp phi cá nhân và mã mẫu. Trước khi dùng giọng, hồ sơ hay mã thật, xác minh điều kiện dịch vụ, xử lý dữ liệu và đồng ý phù hợp cho cả Live lẫn các dịch vụ Gemini khác.

## 2. Biên giới trách nhiệm

React AudioWorklet → WebSocket cùng origin qua Spring Boot → kết nối nội bộ FastAPI → Gemini Live Transcribe → phụ đề về React. Dùng kết nối bất đồng bộ riêng, không chuyển từng gói âm thanh qua hàng đợi Celery. Khoá Google chỉ ở AI Engine. Phương án relay này thêm một chặng nên cần đo độ trễ.

Câu đã xác nhận → submitStudentTurn với ANSWER, inputMode VOICE, cardId, version và khóa chống gửi trùng → StudentPracticeController → InterviewSessionService → worker hiện tại → agent.run_turn → assessment.evaluate_turn_answer → practice_followup.choose_question → lưu nhận xét với thẻ tiếp theo → UI đọc thẻ đã lưu. Giữ công cụ truy xuất, kho mã, nguồn, lịch sử, tiêu chí đã khóa và bộ tổng kết ở phía server. Live chỉ nhận âm thanh và thuật ngữ công khai được chọn. Không gửi rubric, điểm nội bộ, câu hỏi HR, ghi chú, CV hay toàn repo cho dịch vụ chép lời.

- Phiên và thẻ đang hoạt động do server quyết định. Mỗi lượt gắn sessionId, cardId, version, utteranceId, sequence. Từ chối dữ liệu cũ, sai chủ sở hữu hoặc phiên đã đóng. Tách số thứ tự gói mạng khỏi khóa chống trùng thao tác gửi.
- Bản tạm thay thế phần chữ đang nói. Nối các đoạn đã chốt đúng một lần. Một khoảng nghỉ có thể chỉ kết thúc một đoạn. Chỉ gửi khi người dùng xác nhận hoặc đã chọn rảnh tay và đếm ngược xong. Tiếp tục nói, sửa chữ, mất mạng, chuyển tab, đổi thẻ hoặc hủy đều dừng đếm ngược. Không chấm bản tạm.
- Giữ bản ghi sai lần đầu ở mức cần làm rõ. Chỉ xác nhận hiểu sai khi lặp cùng mâu thuẫn có căn cứ trên đúng thẻ gốc và tiêu chí sau khi hỏi lại. Giữ phân biệt thiếu trải nghiệm, thiếu giải thích, tự sửa, có gợi ý và không đủ nguồn. Không suy luận năng lực từ ngữ điệu, tốc độ nói, phát âm hay khoảng im lặng. Thi thử ẩn đánh giá đến cuối.
- Nếu API lỗi sau khi bấm gửi, truy vấn trạng thái lượt và dùng lại khóa của lượt đó. Không tạo thêm ANSWER khi nối lại hoặc bấm nghe lại. Không tự phát lại bản ghi mic sau ngắt mạng.

## 3. Các mốc và điều kiện qua mốc

### L0 · Đo bản hiện tại và xác thực quyền dùng (0,5–1 ngày)

1. Xác nhận project, model, quota, phiên đồng thời, điều kiện dữ liệu. Ghi lỗi 429, mã lỗi và số lần thử riêng cho TTS, STT, Live và model đánh giá. Dừng thử khi hết quota.
2. Dùng 10 đoạn âm thanh kiểm soát có Java, Spring Boot, NestJS, JWT, @PathVariable, @RequestParam, repoId, phủ định và tự sửa. Chạy bản đang dùng trước, ghi thời gian từ dừng nói tới có bản nháp, gửi tới có câu tiếp theo và tới nghe âm đầu tiên.
3. Thử một kết nối từng model, xác nhận trả tiếng Việt và usage. Đầu ra gồm bảng số liệu gốc và lựa chọn tiếp tục hoặc giữ luồng cũ nếu không đủ quyền. Không hứa miễn phí cho ngày thi khi chưa đo.

### L1 · Cố định hợp đồng đánh giá (1 ngày)

- Rà soát apps/ai-engine/engine/application/interview/{agent,assessment,practice_followup,criteria,practice_summary}.py. Lưu phiên bản prompt, model, câu hỏi, rubric, thẻ gốc và quan sát đã chuẩn hoá cho phép thử tái hiện.
- Mở rộng tests/test_practice_followup.py và test Spring. Cùng văn bản cuối, thẻ, lịch sử, tiêu chí và quan sát Gemini thì TEXT và VOICE phải trả cùng mức, lý do, hành động và liên kết thẻ. Mock quan sát chỉ cho test logic xác định. Chạy Gemini thật riêng để đo dao động.
- Chạy lại [60 ca E8.6h](qa/evi/E8.6h.md) cùng các chuỗi hỏi rõ, tự sửa, giữ nguyên lỗi, gợi ý, đổi kỹ năng. Đạt khi không có chênh lệch do kênh nhập. Không dùng 59/60 cũ làm chất lượng nhận dạng tiếng nói.

### L2 · Đường truyền và quyền truy cập (1–2 ngày)

- Thêm EVI_LIVE_TRANSCRIBE_ENABLED và EVI_LIVE_DIALOG_ENABLED mặc định tắt trong Compose, Spring và AI Engine. Tách khỏi EVI_REALTIME_ENABLED hiện dùng cho rảnh tay. Bổ sung capabilities theo vai trò, chỉ bật QA sinh viên.
- Thêm POST /api/v1/student/practice-sessions/{id}/live-ticket có CSRF, ticket một lần TTL đề xuất 30 giây, ràng buộc người dùng, phiên và thẻ. Xác minh Origin, cookie, quyền qua InterviewAccessService, trạng thái và đồng ý truyền audio ngay khi bắt tay. Không đặt khóa hay ticket trong URL. Dùng WSS ngoài localhost. Thu hồi khi đóng, hết hạn, đăng xuất hay rút đồng ý.
- FastAPI thêm live_transcribe.py và tuyến WebSocket nội bộ có xác thực. Giới hạn hàng đợi, tốc độ, kích thước frame, thời lượng, một mic mỗi phiên. Dừng luồng khi nghẽn thay vì âm thầm mất từ. Không ghi audio, ticket hay nội dung ứng viên vào log. Chỉ lưu chỉ số ẩn danh.
- Test ticket phát lại, sai phiên, sai vai trò, hai tab, ngắt giữa lượt, thu hồi quyền và giới hạn tài nguyên. Không chấp nhận gói trái quyền hay tạo lượt chấm từ WebSocket.

### L3 · Phụ đề và đối thoại rảnh tay (1–2 ngày)

- Thêm useLiveTranscription.js và audioWorklet.js trong apps/frontend/src/evi/shared. Dùng PCM mono 16-bit 16 kHz, xử lý khi thiết bị chạy 44,1/48 kHz. Giữ useVoiceTurn.js cho thu âm từng lượt. Chỉ một luồng sở hữu mic.
- Theo [Live Transcription](https://ai.google.dev/gemini-api/docs/live-api/live-transcribe), dùng vi-VN, VERBATIM, interim_input_transcription và input_transcription. Thử từ vựng kỹ thuật có và không có custom_vocabulary. Không gợi sẵn đáp án qua từ vựng. So riêng cặp annotation dễ lẫn.
- Trong PracticeAnswer.jsx, VoiceControls.jsx và PracticeRoom.jsx giữ hai tab, thêm lựa chọn trực tiếp trong Giọng nói. Nêu rõ mic đang truyền dữ liệu, có nút tắt ngay. Đổi câu xóa nháp cũ. Mất mạng giữ phần đã nhận để sửa, không chấm khi thiếu đoạn.
- Điều chỉnh useHandsFreeVoice.js để bộ đếm không reset theo mỗi lần React render. Mặc định xác nhận thủ công. Rảnh tay chủ động bật, đếm ngược 3 giây sau điểm kết thúc, hủy được. Không đồng thời chạy hai bộ phát hiện im lặng.
- Test người nói ngập ngừng, âm thanh trống, nói xen, sửa chữ, từ phủ định, chép lời muộn, chuyển tab khi đang xin mic. Không được gửi trùng hay gửi khi đã hủy.

### L4 · Loa và Evi 3D (1 ngày)

- Tự đọc một lần khi có thẻ mới đã lưu, sau khi người dùng bật tự đọc bằng thao tác rõ ràng. Khóa theo sessionId và cardId. Không tự đọc lại khi polling hoặc mở lại tab. Phát lại từ bộ nhớ của thẻ. Khi bị 429, hiện lý do và cho chọn giọng Việt cục bộ nếu có. Giữ nhập chữ.
- Trạng thái chờ âm thanh tách khỏi đang phát. Dùng mức âm thanh khi phát để điều khiển mỏ Evi. Khi ngắt lời dừng phát, loại bỏ audio cũ, bật mic sau đồng ý. Kiểm tra loa ngoài không tự thu câu hỏi của Evi.
- Đạt khi 10 lượt liên tiếp đúng thẻ, không phát hai lần, dừng được giữa câu, mất loa vẫn tiếp tục phỏng vấn. Kiểm tra cả Chrome máy tính và điện thoại.

### L5 · Thử nghiệm Gemini 4 Live hai chiều riêng (1–2 ngày, tùy kết quả)

- Theo [Live API](https://ai.google.dev/gemini-api/docs/live-api) và [function calling](https://ai.google.dev/gemini-api/docs/live-api/tools), thử MINIMAL, công cụ đồng bộ chỉ đọc get_approved_prompt. Server tự lấy thẻ theo phiên. Không cấp tool ghi kết quả, tự gửi ANSWER, truy cập kho tùy ý hoặc xem đáp án.
- Việc yêu cầu model gọi tool chưa bảo đảm model đọc nguyên văn. Chặn audio tự phát trước khi server duyệt. Với câu hỏi cần chính xác, tiếp tục đọc từ thẻ qua TTS. Chỉ thử giọng Live cho phần chào và chuyển lượt tách biệt. Dừng thử nếu model tiết lộ đáp án, nhận xét trong thi thử, tự hỏi hoặc hứa điểm. Nếu không kiểm soát được lời phát trước khi phát, giữ L4 cho demo.
- Xử lý sự kiện ngắt, hủy tool muộn, đóng socket và GoAway. Theo [quản lý phiên](https://ai.google.dev/gemini-api/docs/live-api/session-management), kết nối hội thoại khoảng 10 phút và phiên audio chưa nén 15 phút. Thử phiên 20 phút có nối lại, giữ trạng thái Evi từ DB. Xác minh riêng giới hạn của model Transcribe.

### L6 · Kiểm định và triển khai (1–2 ngày)

- So A hiện tại với B Live Transcribe + logic cũ bằng cùng tập 60 câu, cùng đầu vào âm thanh được phép xử lý. Tách C Gemini 4 Live nếu qua L5. Đo lỗi từ, tỷ lệ đúng thuật ngữ và phủ định, tỷ lệ thay đổi quyết định do chép sai, thời gian p50/p95 từng chặng, lỗi 429, số lượt rớt, chi phí/phút. Tách kết quả trước và sau khi sửa phụ đề.
- Hai người đọc độc lập rà các nhãn hiểu sai. Có thêm tập chưa dùng để hiệu chỉnh. Chạy ba phiên thật mỗi chế độ với người đủ điều kiện, có đồng ý, môi trường dữ liệu phù hợp. Kiểm tra tiếng Việt pha tiếng Anh, loa ngoài, tai nghe, mic bị từ chối, mạng yếu, chuyển tab và rút quyền.
- Mục tiêu thử nghiệm đề xuất gồm p95 phụ đề đầu dưới 1 giây tính từ lúc bắt đầu nói, p95 bản chốt dưới 2 giây sau khi dừng nói, thời gian trung vị tới âm đầu câu kế giảm ít nhất 20% khi rảnh tay so với A cùng chế độ. Ghi cả độ trễ riêng của worker, không tính thời gian người dùng tự sửa.
- Chặn phát hành khi có lộ dữ liệu, hỏi sai thẻ, gửi đúp, nhầm người, kết luận hiểu sai do lỗi mic hoặc thay đổi quyết định logic khi replay cố định. Nếu chất lượng thuật ngữ kém hơn A, giữ A. Tắt cờ Live để quay lại thoại từng lượt, giữ nhập chữ và phiên hiện tại.
- Nghiệm thu HR riêng sau pilot. Chỉ phát thẻ approvedForSpeech, cần đồng ý thu âm của ứng viên và người phỏng vấn, transcript thành nháp để HR duyệt. Không tự gửi, không chuyển kết quả luyện tập sang hồ sơ tuyển dụng.

