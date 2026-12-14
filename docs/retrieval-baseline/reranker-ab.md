# Thử nghiệm reranker trên repo thật

## Thiết kế

Thử 11 tiêu chí REST API trên ba repo đã ghim commit. Bốn câu truy vấn thuộc bộ Smart Travel Planner ban đầu. Bảy câu bổ sung dùng hai repo Spring Boot và gồm cả yêu cầu cần hai endpoint. Dùng toàn bộ mã nguồn tại commit để đối chiếu đoạn tham chiếu. Mỗi ca giữ chung JD, model embedding BGE-M3, truy vấn pgvector, ngưỡng cosine 0,35 và danh sách đoạn đủ điều kiện theo vai trò.

- **A** dùng bộ chọn đang chạy trên web, trả tối đa năm đoạn.
- **B1** xếp lại các đoạn ngang mức ưu tiên bằng cross-encoder, giữ số đoạn của A.
- **B2** dùng thứ tự B1 và chỉ giữ các đoạn có điểm thô thấp hơn điểm đầu tối đa 2 đơn vị. Khoảng cách 2 là cấu hình thử trước khi xem kết quả, chưa phải ngưỡng triển khai.
- **A cùng số đoạn với B2** giữ thứ tự cosine hiện tại nhưng cắt mỗi ca tới đúng số đoạn B2 trả. Phép so sánh này đo tác động của việc thay thứ tự ở cùng ngân sách hiển thị.

Đo tỷ lệ đoạn thể hiện đúng hành vi được hỏi, số câu có bằng chứng đúng ở hạng 1, số câu có ít nhất một bằng chứng đúng và số endpoint tham chiếu tìm được. Tiêu chí cần hai endpoint chỉ hoàn thành khi thấy cả hai.

Sử dụng bản [ONNX INT8 của BGE Reranker v2 M3](https://huggingface.co/onnx-community/bge-reranker-v2-m3-ONNX/tree/90213ff/onnx), revision `90213ff`, ONNX Runtime 1.23.2, CPU 4 luồng, tối đa 384 token mỗi cặp và tối đa 8 cặp một batch. Đo A sau khi ghim và lập chỉ mục repo, chạy thật với pgvector/Ollama. Đo chi phí thêm của reranker sau khi nạp model trên chính các đoạn A đã truy xuất. Mỗi ca chấm ba lượt. Phép đo thêm gồm token hóa, suy luận và sắp lại, loại trừ tải model và độ trễ mạng triển khai.

## Kết quả

Cả 13 endpoint tham chiếu đều có mặt trong danh sách đầu vào của bước chọn. Trong bảng, độ chính xác tính trên số đoạn thực tế được hiển thị. Đoạn tham chiếu được chọn theo tên hàm hoặc route ứng với thao tác và đối tượng, rồi kiểm tra đường dẫn và khoảng dòng bằng mã gốc.

| Cấu hình | Đoạn đúng | Đoạn lệch | Độ chính xác | Ca đúng ở Top 1 | Ca có ít nhất một đoạn đúng | Ca đủ mọi endpoint |
|---|---:|---:|---:|---:|---:|---:|
| A — hiện tại | 10/55 | 45 | 18,2% | 6/11 | 9/11 | 9/11 |
| B1 — reranker, giữ số đoạn | 11/55 | 44 | 20,0% | 5/11 | 10/11 | 9/11 |
| B2 — reranker, cắt theo khoảng cách điểm | 9/31 | 22 | 29,0% | 5/11 | 8/11 | 7/11 |
| A cùng số đoạn với B2 | 9/31 | 22 | 29,0% | 6/11 | 8/11 | 8/11 |

B1 tìm được thêm một endpoint đúng trong Top 5 nhưng giảm số ca đúng ở hạng 1. B2 giảm 23/45 đoạn lệch so với A và giảm số ca tìm đủ handler từ 9 xuống 7. Đối chứng cosine ở cùng số đoạn giữ thêm một ca đúng Top 1 và một ca đủ handler so với B2. Đối chứng này dùng số đoạn B2 đã trả để phân tích tác động của thứ tự.

| Ca | A | B1 | B2 |
|---|---|---|---|
| Vô hiệu hóa sản phẩm | Đoạn đúng hạng 2 | Đoạn đúng hạng 1 | Một đoạn, đúng |
| Xóa chuyến đi | Đoạn đúng hạng 1 | Đoạn đúng hạng 3 | Hai đoạn lệch. Đoạn đầu xóa địa điểm. |
| Giảng viên duyệt và từ chối đề tài | Thiếu cả hai handler | Tìm thấy handler từ chối ở hạng 2 | Tìm thấy handler từ chối, vẫn thiếu handler duyệt |

## Độ trễ

Mỗi lượt của reranker chấm 10 cặp tiêu chí và đoạn mã. P95 được tính bằng hạng gần nhất trên 33 lượt cho mỗi phép đo.

| Khoảng đo cho một tiêu chí | Trung vị | P95 |
|---|---:|---:|
| A — chạy thật từ hàm đối sánh đến lưu kết quả | 37,42 ms | 57,42 ms |
| Phần tăng thêm do reranker, CPU sau khi nạp | 6,74 giây | 8,99 giây |
| A cộng phần tăng thêm ở lượt tương ứng | 6,77 giây | 9,02 giây |

Nạp model mất 3,23 giây trong lần đo. Dòng cuối là tổng của hai phép đo thành phần, chưa phải số đo end-to-end trên web. Thời gian CPU này áp dụng cho đúng máy và cấu hình đã thử.

## Quyết định

Chưa có cơ sở để bật mặc định cấu hình reranker này cho web. Cắt danh sách giúp giảm số đoạn lệch nhưng đối chứng cosine cho cùng số đoạn đúng và đoạn lệch ở cùng ngân sách. Reranker còn làm tụt các đoạn đúng trong những ca như xóa chuyến đi và tăng hơn sáu giây ở trung vị. Phạm vi đo gồm REST API trên ba repo có endpoint đích. Các ca repo thiếu hẳn endpoint và độ trễ GPU chưa nằm trong phép thử này.

[Kết quả chi tiết từng ca và từng lượt](reranker-ab.json) · [Mã chạy phép thử](../../apps/ai-engine/tests/reranker_ab.py)
