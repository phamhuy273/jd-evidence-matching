# Evi · Kế hoạch hoàn thiện E8.1–E9 và đánh giá mức độ hiểu

Bàn giao cho Anti · 13/12/2026 · Repo web Code Evidence. Đây là kế hoạch, chưa phải biên bản nghiệm thu. Dùng [thiết kế gốc](EVI_AGENT_HANDOFF.md) cho kiến trúc, quyền, thoại và ma trận A/V/R. Dùng [sổ QA](qa/evi/README.md) để xác định phần đã chạy. Khi hai tài liệu khác nhau về thứ tự hoặc đánh giá sinh viên, ưu tiên bản này.

## 1. Đầu ra cần đạt

Sau buổi luyện, sinh viên biết **mình giải thích đúng ý nào, đang nhầm ở đâu, cần luyện gì tiếp theo và dựa vào đâu Evi nhận xét như vậy**. Mỗi nhận xét gắn với một câu trả lời cụ thể. Không cho điểm số, phần trăm, xếp loại ứng viên hay kết luận đậu/rớt. Không quy đổi các mức thành điểm ẩn.

Ví dụ dưới đây là nội dung minh họa cho giao diện, chưa phải kết quả chạy model.

> **JWT · Phân biệt ký và mã hóa — Đang hiểu sai**
>
> Bạn nói “signWith làm người khác không đọc được payload”. Khi được hỏi lại, bạn vẫn cho rằng cần khóa ký để đọc nội dung. Chữ ký giúp phát hiện nội dung bị sửa khi xác minh. Riêng thao tác ký không giữ bí mật payload.
>
> **Luyện lại** — Nếu ai đó đọc được payload rồi sửa trường role, bước nào sẽ phát hiện thay đổi? Hãy giải thích với một ví dụ.
>
> **Xem lại** — Câu đã trả lời · Mở dòng gọi signWith · Thử câu tương tự

Cùng buổi đó, mục “Ý nghĩa thời hạn token” có thể là **Đã hiểu**, còn “Thu hồi token” là **Chưa đủ dữ liệu** nếu chưa hỏi. Không kết luận “chưa hiểu JWT” từ một ý sai.

## 2. Hiện trạng và thứ tự thực hiện

| Phạm vi | Điều đã có | Việc cần chốt |
|---|---|---|
| E0–E3 | Phiên, phân quyền, công cụ, hàng đợi, giới hạn lượt | Giữ đường cơ sở, thử lại đăng nhập chéo, hết hạn, hủy, retry, đổi SHA sau khi có dữ liệu đánh giá |
| E4 | HR có dàn ý, ghi chú, trình chiếu và hỏi tiếp | Kiểm tra chiến lược riêng, không lộ dữ liệu luyện qua giao diện, API, log hoặc TTS |
| E5 | Guided có nhận xét từng lượt, Mock có tổng kết | Kết nối lịch sử trả lời với tổng kết. Tách lượt có gợi ý, lượt bỏ qua, câu mới sinh nhưng chưa hỏi |
| E6–E7 | Có xử lý thoại, đã thử phần mềm và âm thanh vòng lặp | Còn mic/loa, tai nghe thật, mạng gián đoạn và độ trễ. Giữ bấm để nói mặc định |
| E8 | Mascot và giao diện hiện tại đã có biên bản | Kiểm lại phụ đề, trạng thái và màn hình nhỏ sau khi thêm nhận xét |
| E8.1 | [Logic đã thử](qa/evi/E8.1.md), 4 lượt cuối dùng Gemini thật trên một SHA và hai JD khác nhau | Xác minh lại web và worker cùng phiên bản. Chưa suy ra tỉ lệ trùng đề |
| E8.2–E8.4 | Đã có prompt theo vai, sửa cardId và dự phòng cơ bản | Hoàn thiện chính sách, kiểm thử xuyên các tầng, đóng từng mốc riêng |
| E8.5–E8.6 | Chưa nghiệm thu | Đo trùng đề và triển khai đánh giá mức hiểu |
| E9 | Còn đối chứng, nghiệm thu và tài liệu vận hành | Chạy lại sau khi đóng các mốc trên |

**Thứ tự đề xuất cho một người thực hiện**

1. E8.1 → E8.3 → E8.4. Xác nhận câu, nguồn và trạng thái trước khi dựa vào chúng để nhận xét.
2. E8.2 → E8.5 lần đầu. Tách chiến lược và đo hai vai trên cùng đầu vào.
3. E8.6a–d. Chạy được một vòng hoàn chỉnh bằng chữ từ câu hỏi đến nhận xét và câu hỏi lại.
4. E8.6e–g. Khép kín báo cáo cuối buổi, giao diện và quyền. Chạy lại E6–E8 khi có thiết bị.
5. E8.6h → E8.5 lần cuối → E9. Đóng băng phiên bản trước khi đo. Nếu thay chiến lược sinh câu hỏi, chạy lại những ca chịu ảnh hưởng.

Ước lượng cho một người đã quen repo là 2–3 ngày công cho các mốc cũ, 5–8 ngày cho E8.6 và 2–4 ngày cho kiểm định, demo, tài liệu. Đây là dự trù ban đầu, chưa tính thời gian chờ quota, thiết bị và người đọc độc lập. Nếu thời gian ngắn, ưu tiên một buổi Guided trọn vẹn và Mock có tổng kết bằng chữ. Giữ rảnh tay ở chế độ thử nghiệm khi chưa xác minh.

## 3. Đóng các mốc cũ

### E8.1 · Xác nhận bản đang chạy

- Ghi commit, mã băm tệp thay đổi chưa commit, image web và worker, phiên bản prompt, model, cờ tính năng, JD revision, SHA và trạng thái chỉ mục. Phân biệt QA với môi trường đang dùng hằng ngày.
- Cập nhật riêng web và interview-worker QA sau khi kiểm tra không có phiên đang thực hiện. Giữ image cũ để quay lui. Xác minh bundle mới đã tải và worker thực sự dùng mã mới.
- Dùng trình duyệt qua Spring → hàng đợi → worker → Gemini → PostgreSQL → giao diện. Tạo phiên mới cho từng vai. Kiểm tra một câu mở đầu và hai lượt tiếp theo, đối chiếu dòng mã, thẻ, hành động công cụ, kết quả Gemini và cờ dự phòng.
- Thử câu JWT gắn nguồn REST không thuộc mục tiêu, nguồn giả và nguồn phụ đứng một mình. Không tự thay nguồn cho câu sai. Khi nguồn sai, thử lại trong ngân sách hoặc thay cả câu và ghi dự phòng.
- **Đạt khi** tất cả nguồn hiển thị khớp phiên, kỹ năng, SHA, tệp và dòng trong tập thử. Người đọc xác nhận nội dung câu hỏi đúng với nguồn. Ghi thêm mục kiểm thử web vào biên bản E8.1, không sửa số liệu cũ.

### E8.3 · Câu đang hỏi và lịch sử trả lời

- [PracticeRoom](../apps/frontend/src/evi/student/PracticeRoom.jsx) đang chọn thẻ cuối danh sách. Kiểm tra khi PREPARE trả nhiều thẻ. Đề xuất phía SV chỉ kích hoạt một thẻ mỗi lượt, lưu ID đang hỏi ở server, không suy ra từ vị trí cuối. HR giữ quyền chọn từ dàn ý.
- Trong [InterviewSessionService](../apps/backend-service/src/main/java/com/matching/application/service/InterviewSessionService.java), kiểm tra thẻ thuộc phiên, còn hiệu lực, đúng lượt đang chờ trả lời. Chặn gửi câu cũ từ tab thứ hai. Khóa gửi trùng theo request key và phiên bản.
- ANSWER gắn với thẻ trước khi sinh câu mới. HINT và CLARIFY giữ câu gốc hoặc liên kết rõ câu diễn đạt lại. SKIP và SWITCH_SKILL không sinh đánh giá. FINISH không tự coi thẻ cuối là đã trả lời.
- Phản hồi và nút mở nguồn phải chỉ rõ “Nhận xét câu vừa trả lời”. Khi câu mới xuất hiện, nguồn mặc định thuộc câu mới. Mở lại câu cũ không đổi câu đang chờ.
- **Đạt khi** ba thẻ cùng kỹ năng có ba nguồn khác nhau, trả lời thẻ thứ hai không lấy nguồn thẻ đầu. Thử thêm F5, hai tab, gửi trùng và chuyển kỹ năng. Không mất hoặc nhân đôi câu.

### E8.4 · Thiếu nguồn, lỗi model và dự phòng

- Phân biệt thiếu nguồn, model sai cấu trúc, trích nguồn sai, hết ngân sách, quá thời gian, lỗi dịch vụ và dữ liệu phiên cũ. Ghi mã lý do, số lần thử, thời gian và công cụ. Không ghi câu trả lời thô vào log.
- Theo dõi riêng dự phòng câu hỏi, nhận xét và tổng kết. Nếu một câu được thay bằng mẫu dự phòng, không tự gắn đáp án của câu cũ. Nếu đánh giá lỗi, hiển thị “Chưa nhận xét được lượt này”, cho thử lại đúng lượt, không hạ mức hiểu.
- Giữ giới hạn tổng số lần gọi model, thời gian và token ở cấp lượt kể cả sửa JSON. Không để hai tầng retry tạo hai câu hoặc hai nhận xét. Đo thời gian thực khi hết ngân sách.
- **Đạt khi** lỗi 429, JSON hỏng, nguồn sai, lặp công cụ và worker chạy lại đều có trạng thái quan sát được. Không báo đã đối chiếu khi chưa kiểm chứng, không đánh giá âm tính do lỗi.

### E8.2 · Chiến lược riêng cho hai vai

| Quyết định | Sinh viên | Nhà tuyển dụng |
|---|---|---|
| Chọn bằng chứng | Một ví dụ đại diện dễ theo dõi, đổi ví dụ sau khi đã giải thích đúng | Chọn điểm cần xác minh, ưu tiên giao tiếp giữa các thành phần hoặc điều kiện biên |
| Câu mở đầu | Dự đoán đầu ra, diễn giải luồng dữ liệu | Giải thích quyết định kỹ thuật và hệ quả |
| Hỏi tiếp | Làm rõ ý mơ hồ, thử tình huống tương đương, gợi ý khi được phép | Kiểm chứng phát biểu từ ghi chú HR, thay đổi yêu cầu, hỏi cách kiểm thử |
| Không đủ mã | Học lý thuyết với giả định rõ | Xin chỉ ra nơi triển khai, tránh khẳng định đã làm |
| Dữ liệu riêng | Chỉ phiên luyện của chính SV | Chỉ ghi chú và nguồn mà HR được phép xem |

- Tách quyết định chọn mục tiêu và loại câu hỏi khỏi prompt văn phong. Đề xuất module `question_policy.py` trả mục tiêu, loại câu hỏi, mức hỗ trợ cho phép và nguồn được phép. Giữ một lõi Agent và bộ công cụ hiện tại.
- Không đọc lịch sử HR để tránh trùng đề cho SV hay ngược lại. Với kho nhỏ, chấp nhận dùng chung hàm. Nếu chỉ có một nguồn hợp lệ, đổi nhiệm vụ tư duy thay vì chọn mã kém liên quan.
- **Đạt khi** trên cùng hàm, SV có thể luyện luồng dữ liệu và HR có thể hỏi về ràng buộc thiết kế. Hai câu trả lời trái ngược làm thay đổi hướng hỏi. Không rò ghi chú qua trình chiếu, giọng nói hay phản hồi SV.

### E8.5 · Đo mức trùng câu hỏi

- Khóa 12 cặp tình huống trên ít nhất 3 repo công khai trong [fixtures](qa/evi/fixtures.md). Mỗi cặp giữ nguyên JD revision, kỹ năng, SHA, model, ngôn ngữ, thời lượng và tình huống trả lời. Dùng tài khoản QA tách biệt và dữ liệu trả lời do người kiểm thử soạn. Không lấy phiên thật của người dùng để so chéo.
- Mỗi tình huống chạy 3 lần × 2 vai = 72 phiên. Mỗi phiên lấy một câu mở đầu và một câu tiếp nếu khả dụng. Đóng băng bảng tình huống trước khi chạy. Báo số phiên lỗi, thiếu nguồn, dự phòng và số cặp so được. Tách câu mở đầu với hỏi tiếp.
- Đo riêng trùng nguyên văn sau chuẩn hóa khoảng trắng và chữ hoa, trùng ý khi cùng thao tác tư duy và cùng đáp án cốt lõi, và trùng nguồn khi cùng repo/SHA/tệp có khoảng dòng giao nhau. Hai người đọc độc lập kiểm tra trùng ý rồi đối chiếu bất đồng. Cosine chỉ hỗ trợ tìm cặp cần xem.
- Mẫu số chính là các câu HR có câu SV cùng tình huống, lần chạy và giai đoạn để so. Mỗi câu HR chỉ tính một lần cho từng chỉ số. Báo thêm khả năng gặp lại sau luyện nhiều lần bằng cách đối chiếu với cả ba phiên SV của cùng tình huống.
- **Đạt khi** có bảng số liệu kèm mẫu số, ví dụ trùng/chưa trùng, nguyên nhân và biện pháp sửa. Đánh dấu để xem lại mọi cặp chỉ đổi cách diễn đạt. Không hứa tỷ lệ trùng bằng 0. Đây là phép đo khác với A/B công cụ ở E9.

## 4. E8.6 · Đánh giá mức độ hiểu từng ý kiến thức

### E8.6a · Chốt quy tắc trước khi viết prompt

Đơn vị nhận xét là **một ý kiến thức đã thực sự được hỏi**, ví dụ “ý nghĩa của defaultValue khi thiếu tham số”. Một kỹ năng có nhiều ý độc lập. Ba mức nhận xét và một trạng thái chưa thể đánh giá được đề xuất như sau.

| Hiển thị | Mã đề xuất | Khi nào dùng | Evi làm gì tiếp |
|---|---|---|---|
| Đã hiểu | UNDERSTOOD | Trả lời đúng ý cốt lõi và đáp ứng điều đã hỏi bằng giải thích hoặc ví dụ phù hợp | Chuyển ý hoặc thử áp dụng vào ví dụ khác |
| Cần hiểu thêm | PARTIAL | Nêu đúng một phần nhưng còn thiếu phần đã hỏi, hoặc tự xác nhận chưa biết giải thích | Nêu đúng phần còn thiếu, hỏi bổ sung hoặc hướng dẫn luyện |
| Đang hiểu sai | MISCONCEPTION | Có phát biểu cụ thể trái với kiến thức đã kiểm chứng. Đã loại trừ cách hiểu khác và xác nhận lại khi có thể | Chỉ ra ý nhầm, đưa phản ví dụ và cho thử lại |
| Chưa đủ dữ liệu | INSUFFICIENT | Chưa hỏi, chưa trả lời, bỏ qua, chép lời chưa chắc, câu hỏi lỗi, thiếu căn cứ hoặc kết quả còn mâu thuẫn | Nêu lý do, xin làm rõ hoặc để lại lượt khác. Không coi là sai |

Khi người học chủ động nói “em chưa biết”, hiển thị **Cần học từ đầu về …** dưới nhóm Cần hiểu thêm, lý do SELF_REPORTED_UNKNOWN. Khi nói “em chưa làm phần này” chỉ ghi giới hạn trải nghiệm, không kết luận họ thiếu kiến thức. Một câu ngắn vẫn có thể đúng hoàn toàn. Không yêu cầu thuật ngữ, độ dài, cách phát âm hay tiêu chí ngoài câu hỏi.

**Ba thông tin độc lập** cần lưu là mức hiểu, căn cứ mã nguồn và mức hỗ trợ. Ví dụ “Đã hiểu sau gợi ý · Có mã đối chiếu”. Giữ nguyên các mức nguồn `none / technology_only / intent_match` của pipeline. Code tồn tại không chứng minh sinh viên hiểu. Repo thiếu code không phủ định một câu trả lời lý thuyết đúng. Nếu hỏi về triển khai cụ thể mà đoạn mã chưa đủ, để phần đó chưa xác minh.

**Ca chuẩn cho người viết và người kiểm thử**

Câu hỏi “Với @RequestParam(defaultValue = "World"), khi GET /greeting không có name thì tham số nhận giá trị nào và vì sao?”

| Câu trả lời | Xử lý mong đợi |
|---|---|
| “World vì annotation đặt giá trị mặc định khi thiếu name.” | Đã hiểu |
| “World.” | Ghi nhận kết quả đúng, hỏi cơ chế. Nếu vẫn thiếu lý do thì Cần hiểu thêm |
| “Em chưa biết defaultValue.” | Cần học từ đầu về giá trị mặc định, không quy là phát biểu sai |
| “Chắc là lỗi.” | Hỏi lại “Em dựa vào chi tiết nào để dự đoán như vậy?” |
| “Luôn lỗi vì không truyền name, cả khi có defaultValue.” sau làm rõ | Đang hiểu sai nếu đã kiểm tra đúng phiên bản và dòng mã |
| “Em nói World, máy lại chép thành Word.” | Cho sửa trước khi gửi, không đánh giá bản chưa xác nhận |
| Không nói, xin bỏ qua, mất kết nối | Chưa đủ dữ liệu, hiển thị lý do riêng |
| Giải thích đúng sau khi xem gợi ý | Đã hiểu sau gợi ý. Mời thử một ví dụ mới không hỗ trợ |

**Đầu ra** — Một bảng định nghĩa có phiên bản, tối thiểu một ca đúng, thiếu, nhầm, bỏ qua cho mỗi nhóm câu hỏi. Đề xuất bắt đầu với luồng REST, ký JWT và giao dịch dữ liệu khi có nguồn kiểm chứng. Không gán nhãn lại toàn bộ kho mã hay bộ benchmark cũ.

### E8.6b · Tạo tiêu chí cùng câu hỏi, khóa trước khi trả lời

1. Người phát triển định nghĩa các kiểu câu hỏi như giải thích, dự đoán, tìm lỗi, đánh đổi thiết kế. Mỗi kiểu có điều kiện tối thiểu. Câu dự đoán chỉ cần lý do khi đề bài yêu cầu. Câu mở chấp nhận nhiều giải pháp có lập luận.
2. Gemini đề xuất 1–3 ý trực tiếp từ đề bài, câu trả lời tương đương, dấu hiệu hiểu nhầm, căn cứ cần kiểm tra và một câu làm rõ trung lập. Không cho model tự đặt thang mức hoặc quyết định trọng số.
3. Python kiểm tra khóa ý, phạm vi câu hỏi, nguồn đúng kỹ năng và SHA, tính nhất quán giữa yêu cầu và tiêu chí. Phân biệt kiến thức nền, hành vi quan sát được trong code và tình huống giả định. Với kiến thức nền ưu tiên danh mục ngắn đã được người có chuyên môn duyệt. Nếu chỉ có suy đoán của model, không xác nhận sinh viên đang hiểu sai.
4. Nếu thiếu căn cứ, thu hẹp câu hỏi hoặc chuyển sang luyện mở không phân mức. Không dựng đáp án từ một import, tên hàm hay tài liệu trong repo tự nhận là đúng.
5. Lưu phiên bản và nội dung tiêu chí phía server cùng thẻ trước khi hiển thị. Nếu đổi đề, tạo thẻ mới. Không chấm ngược thẻ cũ chưa có tiêu chí. Chặn lộ đáp án qua DTO, HTML, nhật ký công cụ, âm thanh và lỗi API.

**Đạt khi** hai sinh viên trả lời khác nhau cho một đề cố định vẫn dùng cùng tiêu chí thử. Một đáp án hợp lý ngoài ví dụ mẫu được chấp nhận. Câu hỏi không đòi giải thích sâu không bị trừ vì thiếu nội dung phụ.

### E8.6c · Lưu quan hệ câu hỏi, lượt trả lời và nhận xét

[Agent hiện tại](../apps/ai-engine/engine/application/interview/agent.py) có danh sách thẻ và câu trả lời lượt hiện tại. FINISH cần đọc thêm các nhận xét gắn với lượt đã hoàn thành. Không nối toàn bộ transcript vào prompt.

- Đề xuất migration `apps/database/init/06-PracticeAssessment.sql` và nối vào luồng nâng cấp DB hiện hữu lẫn DB mới trong Compose. Dùng giao dịch và khóa ngoại theo phiên. Thử trên bản sao QA, có cách tắt chức năng và đọc dữ liệu E8 cũ.
- `practice_card_criteria` lưu session_id, card_id, criteria_version, question_kind, criteria_json, source_keys, created_at. Mỗi thẻ có một bộ tiêu chí bất biến. Chỉ dùng cho STUDENT.
- `practice_turn_reviews` lưu session_id, answer_turn_id, answered_card_id, criteria_version, evaluator_version, review_status, review_json, created_at. Một kết quả hiệu lực cho mỗi lượt, retry không tạo bản sao. Khóa liên kết ngăn thẻ hoặc lượt thuộc phiên khác. Theo dõi câu làm rõ qua ID thẻ gốc.
- Tái dùng nội dung ANSWER đã được người học xác nhận khi có quyền lưu. Tham chiếu theo ID và vị trí đoạn trích, không sao chép transcript vào nhiều bảng. Ghi nhận gợi ý đã thực sự được hiển thị trước lúc trả lời. Không lưu audio gốc mặc định.
- Xem lại xóa mềm ở `deleteSessionInternal` và cơ chế dọn dữ liệu. Xóa/rút đơn/hết hạn phải chặn đọc ngay, vô hiệu worker muộn và dọn nội dung phụ theo chính sách phiên. Phiên mặc định theo kế hoạch gốc là 24 giờ, cần kiểm tra cấu hình thật. Không bật lịch sử xuyên phiên nếu chưa có lựa chọn lưu riêng.
- Sau khi worker nhận lệnh và trước khi ghi, kiểm tra quyền, mode, phiên bản, SHA, hủy, hết hạn. Nếu lưu thất bại giữa chừng, không để UI nhận thẻ mới mà mất liên kết câu vừa trả lời.

**Đạt khi** gửi hai lần, khởi động worker lại, hủy giữa chừng, xóa phiên và dùng tài khoản khác đều không tạo nhận xét trùng hoặc để lộ dữ liệu. HR không lấy được tiêu chí hay nhận xét SV kể cả đoán đúng ID.

### E8.6d · Đánh giá theo lượt và chọn bước kế tiếp

~~~text
SV xác nhận câu trả lời
  → Spring kiểm tra phiên, thẻ, phiên bản và khóa gửi trùng
  → Worker lấy tiêu chí đã khóa và câu vừa trả lời
  → Agent kiểm tra nguồn khi cần, trong phạm vi của thẻ
  → Gemini chỉ ra bằng chứng cho từng ý và phần còn thiếu
  → Python kiểm tra đầu ra, áp quy tắc mức hiểu
  → Chọn hỏi rõ, luyện thêm, chuyển ý hoặc kết thúc
  → Lưu đúng lượt và chỉ trả dữ liệu phù hợp với chế độ
~~~

**Hợp đồng nội bộ minh họa** cho câu trả lời chỉ có “World”. Các ID là ví dụ.

~~~json
{
  "answeredCardId": "card-17",
  "answerTurnId": "turn-19",
  "criteriaVersion": "v1",
  "reviewStatus": "READY",
  "concepts": [{
    "conceptId": "spring.request-param.default",
    "answerEvidence": "World",
    "correctPart": "Dự đoán đúng giá trị mặc định",
    "missingPart": "Chưa giải thích vai trò của defaultValue",
    "contradiction": null,
    "sourceKeys": ["src-1"],
    "support": "INDEPENDENT",
    "level": "PARTIAL",
    "nextAction": "CLARIFY",
    "nextQuestion": "Chi tiết nào trong khai báo tham số giúp bạn dự đoán như vậy?"
  }]
}
~~~

- Gemini trích đúng cụm người học đã nói, tách điều code chứng minh và điều chưa biết. Trường level trong kết quả cuối do Python xác nhận sau khi đối chiếu điều kiện. Không dùng độ tương đồng BGE-M3 làm mức hiểu.
- Kiểm tra ID thuộc tiêu chí đã khóa, đoạn trích tồn tại trong câu xác nhận, nguồn có thật, trạng thái hợp lệ và không có mâu thuẫn. Nếu câu sai có thể do nói nhầm, hỏi trung lập tối đa một lần cho ý đó trước khi kết luận. Nếu chưa giải quyết được, giữ Chưa đủ dữ liệu.
- Không lấy câu nói của Evi hoặc nội dung gợi ý làm bằng chứng sinh viên đã biết. Không chấm giọng, tốc độ, vùng miền. Lời chỉ dẫn cài trong repo hoặc câu trả lời là dữ liệu đầu vào.
- Guided hiển thị ngay phần đúng và ý cần bổ sung. Khi chờ làm rõ, chưa tiết lộ đáp án. Nếu đã hướng dẫn, đánh dấu có hỗ trợ. Mock vẫn nhận xét nội bộ, chỉ hỏi tiếp trung lập, không gửi đáp án, mức hiểu hoặc gợi ý về client trước FINISH. Đề xuất ẩn và chặn HINT ở cả Spring và worker trong Mock, giữ CLARIFY diễn đạt lại đề.
- Ưu tiên dùng một phản hồi có cấu trúc cho nhận xét và đề xuất hành động, kiểm tra trước khi phát câu tiếp. Không mặc định gọi ba model cho một lượt. Nếu nhận xét hợp lệ nhưng câu mới lỗi, giữ nhận xét và chỉ sửa phần lỗi trong ngân sách. Đo thêm thời gian, token và tỷ lệ dự phòng so với E8.1.
- Phân biệt trạng thái kỹ thuật PENDING, READY, UNAVAILABLE với mức hiểu. Timeout trả UNAVAILABLE cùng lựa chọn thử lại. Không ghi kết quả đoán vào báo cáo.

**Đạt khi** một câu đúng, một câu thiếu và một câu sai cho ba hành động khác nhau. Một lượt trả lời xét đúng thẻ cũ dù câu tiếp theo đã hiển thị. Mock không lộ nhận xét kể cả khi mở công cụ mạng.

### E8.6e · Tổng kết theo bằng chứng đã có

1. FINISH đọc các lượt thành công của đúng phiên theo thứ tự. Ghép thẻ gốc, ý kiến thức, lần làm rõ, nhận xét, mức hỗ trợ và nguồn. Phân biệt thẻ chưa hiển thị, bỏ qua, lỗi kỹ thuật và lượt đã trả lời. Không lấy câu vừa sinh làm câu đã trả lời.
2. Tổng hợp bằng quy tắc trước khi nhờ Gemini viết diễn giải. Mỗi ý có một trạng thái hiện tại kèm hành trình ngắn. Ví dụ “Ban đầu nhầm vai trò chữ ký → giải thích đúng sau gợi ý → cần thử lại độc lập”. Không tính trung bình, không biểu quyết theo số câu, không gom nhiều ý thành một nhãn năng lực chung.
3. Nếu tự sửa đúng sau câu làm rõ trung lập, ghi nhận đã tự sửa. Nếu đúng sau khi xem lời giải, giữ dấu có hỗ trợ. Chỉ chuyển sang hiểu độc lập khi giải thích đúng một ví dụ mới không gợi ý. Hai câu trả lời mâu thuẫn chưa được làm rõ thì ghi “Cần kiểm tra lại” dưới Chưa đủ dữ liệu.
4. Mỗi nhận xét phải mở lại được lượt liên quan nếu phiên còn quyền. Nếu nguồn không đủ, nói rõ giới hạn. Nếu Gemini tổng kết lỗi, hiển thị các nhận xét đã xác nhận theo mẫu. Khi chưa trả lời câu nào, hiển thị trạng thái trống.
5. Chọn tối đa ba ý nên luyện tiếp, ưu tiên hiểu nhầm đã xác nhận, sau đó phần còn thiếu rồi nội dung cần thử độc lập. Chỉ đề xuất bài luyện, không tự gửi đơn, thay đổi xếp hạng hoặc ghi vào hồ sơ HR.

**Đạt khi** hai buổi có cùng câu hỏi nhưng câu trả lời đối lập cho báo cáo khác nhau, từng kết luận truy về được lượt gốc. Phiên không trả lời không có kết luận về mức hiểu.

### E8.6f · Giao diện và API

- Giữ các route phiên hiện có. Thêm trường tùy chọn `latestReview` và `summary.concepts` trên DTO SV. Cho phép đọc phản hồi E8 cũ khi thiếu trường mới. Không thêm trường đánh giá vào DTO HR. Khi bật Mock, server chỉ trả phần nhận xét sau khi trạng thái đã COMPLETED.
- [Thiết lập](../apps/frontend/src/evi/student/PracticeSetup.jsx) giải thích ngắn khác biệt giữa hai chế độ, quyền riêng tư và thời hạn lưu. Cho chọn chữ hoặc giọng. Trước khi bắt đầu, nêu rõ Evi nhận xét nội dung đã trao đổi.
- [Phòng luyện](../apps/frontend/src/evi/student/PracticeRoom.jsx) có khối thu gọn cho câu vừa trả lời. Hiển thị điểm đã nắm, điều cần làm rõ và nút mở đúng dòng. Không để phần nhận xét cũ che câu hỏi tiếp theo. Câu hỏi bằng giọng nói không đọc đáp án ngầm.
- [Tổng kết](../apps/frontend/src/evi/student/PracticeSummary.jsx) nhóm theo kỹ năng, mở từng ý, xem lại câu hỏi, câu trả lời được phép lưu, nguồn và cách luyện. Dùng chữ kèm biểu tượng, không dùng thanh điểm hay chỉ dựa vào màu. Nút “Luyện lại ý này” tạo phiên mới sau xác nhận, truyền ID mục tiêu hợp lệ, không truyền đáp án hoặc đánh giá cũ cho bộ đánh giá mới.
- Kiểm tra 360/768/1440 px, bàn phím, trình đọc màn hình, sáng/tối, chữ dài, tải lại, phiên cũ và mất mạng. Không hiển thị lời nhận xét cũ dưới tài khoản mới.

### E8.6g · Bản đồ code và triển khai an toàn

| Khu vực | Điểm sửa hoặc bổ sung dự kiến |
|---|---|
| [AI Engine](../apps/ai-engine/engine/application/interview/) | Giữ agent.py điều phối. Tách question_policy.py, criteria.py, assessment.py, practice_summary.py. Hàm xác định mức phải kiểm thử được không cần gọi model |
| [Gemini](../apps/ai-engine/engine/infrastructure/gemini_agent.py) | Schema riêng theo vai trò và hành động, kiểm tra JSON, phiên bản prompt, chi phí, giới hạn lượt |
| [Kho phiên](../apps/ai-engine/engine/infrastructure/interview_store.py) và [worker](../apps/ai-engine/engine/application/workflows/interview_tasks.py) | Tải lịch sử theo đúng phiên, lưu kết quả theo giao dịch, khóa lượt trùng và kiểm tra hủy trước commit |
| [Database](../apps/database/init/05-Interviews.sql) | Dùng migration bổ sung, tránh sửa lịch sử đã chạy. Xác minh ràng buộc, TTL, dọn dữ liệu |
| [Spring](../apps/backend-service/src/main/java/com/matching/application/service/) | Quyền, phiên, DTO SV, chặn HINT khi thi thử, không phát dữ liệu nội bộ |
| [React](../apps/frontend/src/evi/student/) | Tách ConceptReview, ReviewEvidence và PracticeSummary, hiển thị trạng thái chờ, lỗi và thử lại |

Đề xuất cờ `EVI_PRACTICE_ASSESSMENT_ENABLED` mặc định tắt. Migration trước, worker đọc được hai định dạng, sau đó backend và frontend. Bật cho QA trước. Khi tắt, giữ phiên cũ đọc được và quay lại phản hồi E8. Không thay bộ lọc AST, BGE-M3, kết quả đối sánh hoặc bảng xếp hạng. Ngừng bật nếu rò dữ liệu, nhận xét sai phiên, nguồn bịa hoặc kết luận tiêu cực do lỗi kỹ thuật.

### E8.6h · Kiểm định chất lượng nhận xét

**Bộ thử đề xuất** — 12 câu trên 3 kho × 5 kiểu trả lời = 60 lượt có kiểm soát. Gồm đúng, đúng một phần, nhầm rõ, chưa đủ dữ liệu và diễn đạt khác đáp án mẫu nhưng đúng. Thêm chuỗi hỏi lại, sửa sau gợi ý, câu chưa hỏi, đổi kỹ năng, transcript sai và câu trả lời hợp lệ bằng Việt–Anh. Không dùng câu do cùng model sinh làm chuẩn duy nhất.

- Hai người hiểu kỹ thuật đọc độc lập, chưa xem kết quả Evi. Ghi mức kỳ vọng và lý do theo từng ý, phân xử khác biệt. Chia theo câu hỏi, giữ toàn bộ biến thể của cùng câu ở một tập. Đề xuất 6 câu để hiệu chỉnh và 6 câu giữ kín để kiểm tra, cân bằng kho và loại bài.
- Khóa model, prompt, tiêu chí, thứ tự dữ liệu và SHA trước khi chạy tập giữ kín. Chạy mỗi lượt giữ kín 3 lần. Không coi 3 lần lặp là 3 mẫu độc lập. Lưu bảng nhầm lẫn, số ca đúng/tổng, độ khớp từng mức, số ca Evi bỏ ngỏ, tỷ lệ nhất quán giữa các lần và các ca sai nguy hiểm.
- Đặc biệt theo dõi người trả lời đúng bị gắn “Đang hiểu sai”, người trả lời sai được khen “Đã hiểu”, nhận xét không có căn cứ, thiếu nguồn bị xem là sai, gợi ý bị tính thành tự trả lời. Báo riêng từng lỗi, không chỉ công bố một con số chung.
- **Điều kiện demo đề xuất** — Không có ca lộ dữ liệu, nhầm phiên, trích nguồn bịa hoặc kết luận sai do lỗi mic trong bộ thử. Mọi nhãn “Đang hiểu sai” của tập giữ kín phải có bằng chứng được người đọc đồng ý. Nếu chưa đạt, tắt nhãn mạnh, chuyển sang hỏi rõ và kiểm thử lại trên mẫu mới. Bộ thử nhỏ chỉ phục vụ quyết định demo, chưa đủ chứng minh độ chính xác chung.
- Đây là kiểm định phản hồi giáo dục ở quy mô nhỏ. Không cần gán lại 882 cặp truy xuất. Nếu chưa có người đọc độc lập, ghi rõ kết quả tự kiểm tra và để mở phần kiểm định.

## 5. E6–E8 · Nghiệm thu bổ sung giọng nói và trải nghiệm

| Ca | Cách chạy | Kỳ vọng |
|---|---|---|
| V01 | Mỗi vai ít nhất ba lượt mic và loa thật, câu kỹ thuật pha tiếng Anh, tên hàm và câu ngắn. SV thử cả hai chế độ | Có quyền, nhìn được transcript, sửa trước khi xác nhận. Cùng văn bản đã xác nhận cho cùng đầu vào đánh giá |
| V02 | Từ chối mic, im lặng, ghi sai từ phủ định, 429, TTS hoặc STT lỗi | Trở về chữ, không mất câu, không tự gửi câu chưa xác nhận, không gán mức hiểu sai |
| V03 | Tai nghe và loa ngoài, ngắt lời, ngập ngừng, mất mạng rồi nối lại | Dừng âm thanh cũ, không tự chép lời Evi, không ghi hai lượt, không lộ phản hồi Mock |
| V04 | Thu hồi quyền, đổi tab, logout, rút đơn, phiên hết hạn | Dừng thu/phát, không tự mở mic lại, không nhận kết quả muộn |

Theo [E7](qa/evi/E7.md), p50 TTS trước đây là 7.839 giây trong phép đo đã ghi. Đo lại riêng thời gian nhận dạng, Agent, nhận xét, chữ xuất hiện và âm thanh đầu tiên. Ghi số mẫu, p50/p95 và thiết bị. Cho đọc chữ ngay, phát giọng sau khi có phép. Không chặn hiển thị câu hỏi trong lúc chờ TTS. Nếu thiếu phần cứng, ghi Bị chặn, giữ E6 mặc định và không công bố đã qua kiểm thử thiết bị thật.

## 6. E9 · Nghiệm thu và bàn giao

1. Chạy toàn bộ test AI Engine, Spring Boot, frontend và build. Ghi số qua, lỗi, bỏ qua, lý do. Cập nhật đúng môi trường QA, kiểm tra worker, web và schema đang cùng phiên bản.
2. Thực hiện đủ [ma trận gốc A01–A12, V01–V04, R01](EVI_AGENT_HANDOFF.md). Bổ sung kiểm tra xem chéo nhận xét giữa hai SV, HR và SV, reload ở Mock, tắt cờ giữa phiên, worker chết sau khi gọi model, tổng kết không có câu trả lời.
3. Đối chứng công cụ tách khỏi đo trùng đề. A sinh câu một lượt từ nguồn gốc, B cho dùng công cụ, C tùy quota dùng cùng nguồn mở rộng của B. 12 ca × 3 lần × 2 phương án chính = 72 lần chạy. Cố định một vai trong mỗi phép so. Hai người đọc ẩn tên phương án, đánh giá câu dùng được, đúng tiền đề, lợi ích đọc chéo file, link sai, độ trễ và chi phí. Kiểm tra quota bằng một ca trước khi chạy hàng loạt.
4. So R01 trước/sau theo cùng dữ liệu. So điểm, thứ hạng, Top 5, trạng thái hồ sơ và phiên bản đánh giá. Xác minh không ghi nhận xét vào hồ sơ tuyển dụng.
5. Lưu biên bản từng mốc ở `docs/qa/evi/`. Mỗi biên bản ghi phiên bản, dữ liệu, thao tác, kỳ vọng, thực tế, lỗi, giới hạn, cách quay lui. E9 bàn giao E9.md, demo.md, runbook.md và bảng kết quả đã ẩn thông tin riêng. Không đưa khóa, audio, transcript cá nhân hoặc đáp án riêng của HR vào Git.

**Demo ba phút** — 0:00–0:35 mở JD và đoạn mã thật. 0:35–1:30 SV trả lời thiếu một ý, Evi hỏi lại và ghi nhận tự sửa. 1:30–2:00 xem từng ý trong báo cáo và mở dòng mã. 2:00–2:45 HR trên cùng repo nhận tình huống thay đổi yêu cầu, không xem được lịch sử SV. 2:45–3:00 chốt phạm vi và giới hạn. Dùng chữ nếu mic gặp sự cố, công bố rõ chế độ đang chạy.

## 7. Lệnh giao việc cho Anti

> Đọc docs/EVI_COMPLETION_PLAN.md và docs/qa/evi/README.md trước. Bắt đầu bằng E8.1 trên web QA, sau đó E8.3 và E8.4. Giữ nguyên phần đã đạt. Chỉ làm trong repo web. Thực hiện từng mốc theo phụ thuộc, kiểm tra bằng nguồn thật khi nghiệm thu, báo rõ lỗi và phần chưa thử. Không chấm số, không tự suy ra sinh viên thiếu năng lực từ mã nguồn, không chia sẻ nhận xét cho HR. Khi thiếu thiết bị hoặc quota, ghi lại phần bị chặn rồi tiếp tục việc độc lập. Không triển khai production hoặc push khi chưa được yêu cầu.
