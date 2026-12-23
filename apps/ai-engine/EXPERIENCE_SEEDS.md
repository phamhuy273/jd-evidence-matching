# Khởi tạo Experience Bank cho Evi

Lệnh này chạy thủ công, không chạy trong quá trình phỏng vấn. Dùng môi trường AI Engine có cấu hình PostgreSQL, Ollama BGE-M3 và Gemini. Cần chạy migration đến 09-ExperienceSeeds.sql. Nếu container đang chạy được build trước khi thêm CLI, build lại image ai-engine trước lần chạy CLI trong container. Ứng dụng đang chạy có thể truy vấn ngay các mẫu đã lưu.

Từ thư mục apps/ai-engine, xem trước các mẫu mới bằng lệnh sau. Chế độ xem trước gọi GitHub và Gemini, có thể sử dụng hạn mức API.

```sh
python -m engine.application.interview.seed_experience
```

Để đánh giá và ghi các mẫu đạt yêu cầu trong cùng một lần chạy, dùng lệnh sau. Kết quả chấm có thể khác giữa các lần gọi Gemini.

```sh
python -m engine.application.interview.seed_experience --apply
```

Để thử truy xuất bằng 18 hàm công khai khác với các hàm tạo mẫu, chạy lệnh dưới đây. Chế độ này dùng bảng tạm, không tạo phiên sinh viên. Có thể trùng repo và tệp giữa hai nhóm. Kết quả đo có hay không có gợi ý, chưa đánh giá được chất lượng câu hỏi thực tế.

```sh
python -m engine.application.interview.seed_experience --probe
```

## Dữ liệu và kiểm định

- Danh sách CASES cố định repo, commit, tệp và hàm. Không thực thi mã tải về. Chỉ đưa đoạn mã công khai, câu hỏi tình huống và mẫu khái quát vào bộ chấm. Không lấy lời đáp hay mã của sinh viên để tạo mẫu.
- Gemini chấm 5 tiêu chí. Bắt buộc chính xác, bám mã và chỉ hỏi một ý. Cần thêm ít nhất một trong hai tiêu chí về độ sâu và khả năng phân biệt mức hiểu. Không gắn cờ Tech Lead. Không ghi đè bộ ba kỹ năng, stack và mẫu đã có, kể cả mẫu đã bị tắt.
- BGE-M3 nhúng header và mã công khai giống luồng lập chỉ mục. Evi chỉ nhận câu hỏi từ PATTERNS hoặc danh mục cố định experience_cases.json. Các mẫu không chứa transcript. Bảng evi_example_seed_audit lưu lịch sử nhập. Khi quy trình học sau phỏng vấn cập nhật vector cùng khóa, dấu vân tay vector có thể khác với lúc nhập.
- Để thêm mẫu mới, bổ sung Case có nguồn công khai đã kiểm tra và tình huống cụ thể. Không đưa dữ liệu cá nhân vào CASES. Kiểm tra lại tác dụng của mẫu trên hàm khác trước khi dùng cho demo.

## Kiểm tra nguồn gốc

```sql
SELECT e.id, e.skill, e.stack, e.pattern_id, e.approved,
       a.source_url, a.reviewer_model, a.criteria,
       md5(e.embedding::text) = a.vector_hash AS original_seed_vector
FROM evi_examples e JOIN evi_example_seed_audit a ON a.example_id=e.id
ORDER BY e.id;
```

## Mốc ban đầu ngày 16/12/2026

Kiểm định 25 tình huống, lưu 23 mẫu thuộc 9 repo. Hai đề xuất bị loại là phân trang getAllUsers và đo độ trễ getAllManagedUsers. Danh sách CASES chỉ giữ 23 mẫu đã qua vòng kiểm định đầu tiên. Chạy lại trên cùng DB không ghi trùng.

Bộ thử công khai lấy được mẫu cho 7/8 hàm. findOne của NestJS không có gợi ý. getUser và deleteUser cùng nhận validation từ createUser. Khi chạy lại bước truy xuất trên 10 phiên MOCK cũ có nguồn đủ điều kiện, không phiên nào đạt ngưỡng 0,70. Điểm cao nhất của Java là 0,6759 và của Spring Boot là 0,6704. Không hạ ngưỡng để tạo kết quả. Nên phân biệt thao tác đọc, tạo, cập nhật và xóa khi kiểm định các phiên tiếp theo.

## Bản mở rộng cho Java, Spring Boot và NestJS

Chạy migration 09 đã cập nhật trước khi triển khai AI Engine và Evi Live. Với kho mới, chạy lệnh nhập bộ ban đầu nếu cần rồi chạy hai lệnh dưới đây. Chế độ catalog dùng kết quả kiểm định đã lưu. Trước khi ghi dữ liệu mới, CLI tải mã công khai theo commit, kiểm tra lại hàm, dòng, SHA-256 của đầu vào AST, stack và thao tác. CLI không gọi lại Gemini cho các mẫu đã chốt. Chạy lại bỏ qua mẫu đã có, kể cả mẫu đã tắt.

```sh
python -m engine.application.interview.seed_experience --catalog
python -m engine.application.interview.seed_experience --catalog --apply
```

Trong 285 hàm công khai được đề xuất, 279 câu đạt vòng chấm riêng bằng Gemini. Sau khi lọc thêm định danh, nội dung quá đặc thù, trường hợp mơ hồ và trùng lặp, giữ 205 tình huống từ 11 repo. Có 77 mẫu Java, 44 Spring Boot và 84 NestJS. Kho sau nhập có 228 bản ghi, 226 vị trí nguồn, 212 nội dung câu hỏi khác nhau và 32 nhãn thao tác. Toàn bộ bản ghi được chấm tự động 5/5. Điểm này có độ phân hóa thấp và chưa được đối chiếu với đánh giá con người.

Mỗi đoạn mã được xét riêng theo kỹ năng, stack và thao tác trước khi tính cosine. Phân biệt danh sách, chi tiết, phân trang, HTTP client, thao tác ghi và các trường hợp POST dùng để xóa hoặc cập nhật. Khi không nhận diện được thao tác chỉ xét mẫu general. Evi nhận tối đa hai gợi ý đạt 0,70 cùng khóa nguồn của phiên hiện tại. Mẫu về tệp cần tín hiệu phù hợp trong mã. Ví dụ xóa metadata không đồng nghĩa xóa tệp. Mẫu chỉ gợi ý cách hỏi và không thay thế bằng chứng trong repo sinh viên.

## Đối chứng 10 phiên MOCK

Đo trên 14 nhóm kỹ năng Java hoặc Spring Boot. Các phiên có thể dùng lại cùng đoạn mã. Không phát lại giọng nói, không tạo câu trả lời mô phỏng, không gửi dữ liệu phiên cho Gemini. Chỉ chạy lại bước lấy gợi ý.

| Cấu hình | Phiên có gợi ý | Số gợi ý | Lệch nhãn thao tác |
| --- | ---: | ---: | ---: |
| 23 mẫu ban đầu | 0/10 | 0 | 0 |
| 228 mẫu, vector trung bình theo kỹ năng | 1/10 | 1 | 1 |
| 228 mẫu, từng đoạn riêng, chưa lọc thao tác | 5/10 | 7 | 7 |
| 228 mẫu, từng đoạn riêng, lọc thao tác | 0/10 | 0 | 0 |

Bảy gợi ý bị chặn gồm hai trường hợp lấy chi tiết cho danh sách, bốn trường hợp lấy phân trang cho POST và một trường hợp lấy tệp cho POST. Không có cơ sở kết luận chất lượng hội thoại tăng. Sau lần đo, cả 10 phiên hết hạn nên lần chạy lại trên Docker bị từ chối. Hai chốt bổ sung về xóa cache và xóa metadata được thử trên hàm công khai.

Có thể dùng `python -m engine.application.interview.replay_experience` kèm các tiền tố ID 8 ký tự cách nhau bằng khoảng trắng cho phiên còn hiệu lực. Lệnh chỉ đọc, từ chối phiên trùng hoặc không đủ điều kiện. Ba nhánh mean, anchor và filtered đều dùng kho hiện tại. Mốc 23 mẫu được đo riêng trước khi nhập.

## Bộ thử công khai

Bộ thử gồm 8 hàm ban đầu và 10 hàm NestJS bổ sung. Các hàm này không tạo mẫu nhưng có thể cùng repo, cùng tệp hoặc có mã tương tự. Chỉ số lệch nhãn so sánh với bộ nhận diện trong mã, chưa phải độ chính xác do người độc lập gán nhãn.

Trên bản Docker cuối, bỏ lọc cho kết quả 18/18 hàm có gợi ý, trong đó có 22 gợi ý lệch nhãn. Bật lọc còn 14/18 hàm có mẫu, gồm 9/10 hàm NestJS bổ sung. Bốn hàm chưa có gợi ý là getUser, deleteUser, clearUserCaches và downloadAsset. Trong các trường hợp này vẫn dùng mã của phiên để hỏi. Kiểm tra riêng deleteAssetMetadata cho thấy câu hỏi về xóa tệp đã bị loại sau khi thêm điều kiện ngữ cảnh.
