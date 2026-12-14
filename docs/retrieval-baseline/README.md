# Đường cơ sở truy xuất bằng chứng trước reranker

Đo ngày 11/12/2026 bằng mã AI Engine trong workspace, PostgreSQL/pgvector và BGE-M3 qua Ollama. Mỗi ca sử dụng một commit GitHub công khai đã ghim. Ngưỡng cosine là **0,35**. Bộ đo gọi luồng đối sánh hiện hành với tiêu chí đã duyệt, lấy danh sách đoạn từ truy vấn SQL thật và kiểm tra mọi liên kết kết quả bằng mã gốc ở đúng commit.

## Bộ hồi quy và kết quả

Chọn **27 ca trên 10 repo**, gồm 16 ca trên 7 repo dùng để chẩn đoán, và 11 ca trên 3 repo dành cho bước so sánh sau. Cả hai nhóm tận dụng bộ test từng được dự án sử dụng. Các repo dành cho bước so sánh vẫn cần có ca mới trước khi dùng làm tập nghiệm thu độc lập.

| Mức bằng chứng mong đợi | Số ca | Trạng thái đúng | Đoạn tham chiếu |
|---|---:|---:|---|
| Đúng thao tác | 19 | 19/19 | 19/19 có đoạn tham chiếu đã lập chỉ mục, lọt vào danh sách SQL, vượt 0,35 và đứng Top 1. |
| Chỉ có dấu hiệu công nghệ | 3 | 3/3 | JPA/Hibernate, MySQL và Node.js đều trả đoạn hỗ trợ ở Top 1. |
| Không tìm thấy bằng chứng | 5 | 5/5 | Cả 5 danh sách SQL và danh sách hiển thị đều rỗng. |

Không phát hiện trường hợp bỏ sót đoạn tham chiếu tốt nhất trong 19 ca có bằng chứng trực tiếp theo tiêu chí của bộ hồi quy. Một số đoạn khác trong danh sách chưa được gắn nhãn độc lập. Do đó, bảng đo tỷ lệ tìm thấy **đoạn tham chiếu** và trạng thái bằng chứng, chưa tính precision cho toàn bộ Top 5.

Ví dụ, ca JWT phát hành token trong mã ứng dụng của Smart Travel Planner trả `auth.service.ts:194–231` ở vị trí 1. Ca ký JWT trong kiểm thử trả `collab-invites.e2e-spec.ts:22–68` ở vị trí 1. Với MySQL, câu JD yêu cầu tối ưu truy vấn chỉ nhận bằng chứng công nghệ từ cấu hình kết nối và Docker Compose.

[Dữ liệu từng ca và từng đoạn](baseline.json)

## Bốn ca REST yêu cầu đúng chức năng

Đo thêm trên Smart Travel Planner tại commit [4687be2](https://github.com/phamhuy273/se347-smart-travel-planner/tree/4687be2911928ba7ac144b19081dc5839701b760). Dùng hai truy vấn tiếng Việt và hai truy vấn tiếng Anh. Đã đối chiếu các handler được hiển thị với mã gốc tại commit.

| Yêu cầu | Đoạn đúng | Hạng | Cosine | Ví dụ đoạn khác trong Top 5 |
|---|---|---:|---:|---|
| Xóa chuyến đi | `trips.controller.ts:75–82` | 1 | 0,620 | Xóa địa điểm đứng hạng 2. |
| Thống kê chuyến đi | `trips.controller.ts:45–48` | 1 | 0,659 | Lấy lịch trình đứng hạng 2. |
| Thêm ngày vào chuyến đi | `trips.controller.ts:58–64` | 1 | 0,667 | Lấy lịch trình đứng hạng 2. |
| Làm mới token | `auth.controller.ts:74–82` | 1 | 0,712 | Đặt lại mật khẩu đứng hạng 2. |

Cả 4 handler đích đều được lập chỉ mục, nằm trong danh sách SQL, vượt ngưỡng và đứng Top 1. Tuy nhiên, mỗi danh sách Top 5 có đúng **một** handler đáp ứng chức năng cụ thể. 16 đoạn còn lại là handler REST cho chức năng khác và đều mang vai trò triển khai. Theo tiêu chí chức năng chặt của bốn ca bổ sung, Top 1 là 4/4 và precision@5 là 4/20. Đây là phép đo trên bốn câu hỏi hẹp của một repo.

Kết quả xác định điểm yếu ở bước **giữ lại đoạn đủ sát yêu cầu chức năng**. Xếp lại một danh sách rồi tiếp tục điền đủ năm chỗ sẽ vẫn trả các handler lân cận khi chỉ có một handler đúng trong tập đang xét. Phép thử reranker tiếp theo cần đo thứ tự và kiểm tra riêng cách nhận biết đoạn chỉ liên quan về công nghệ.

[Dữ liệu bốn ca REST](focused.json)

## Thời gian đối sánh

Mỗi JD chạy ba lần liên tiếp sau khi lập chỉ mục repo. Bộ đo tính từ khi gọi hàm đối sánh đến khi đã ghi kết quả trong giao dịch. Khoảng đo bao gồm tạo embedding truy vấn và SQL nhưng không bao gồm tải repo, lập chỉ mục, hàng đợi hoặc giao diện.

| Tải đo | Số lượt | Trung vị | P95 | Lâu nhất |
|---|---:|---:|---:|---:|
| JD một tiêu chí, cả ba lượt | 60 | 60,32 ms | 155,91 ms | 7.894,24 ms |
| JD một tiêu chí, lượt 2 và 3 | 40 | 53,77 ms | 131,83 ms | 155,91 ms |
| Một JD gồm bảy tiêu chí | 3 | 416,93 ms | — | 622,99 ms |

Hai lượt đầu của các ca Spring Boot và MySQL lần lượt mất khoảng **6,44 giây** và **7,89 giây**, rồi giảm dưới 75 ms ở các lượt sau. Phép đo này chưa xác định nguyên nhân các đỉnh độ trễ và chỉ có một JD nhiều tiêu chí.

## Chạy lại

Từ thư mục gốc dự án, dùng các dịch vụ PostgreSQL/pgvector và Ollama đang hoạt động, với model `bge-m3` đã tải. Giao dịch kiểm tra được rollback sau khi đo mỗi repo. Lệnh ghi kết quả vào thư mục báo cáo, nên lưu bản đo cũ trước khi chạy lại nếu cần so sánh.

```powershell
docker compose run --rm --no-deps -T -v "${PWD}/apps/ai-engine:/app:ro" -v "${PWD}/docs/retrieval-baseline:/report" ai-engine python -B -m tests.retrieval_baseline /report
```

Thêm `--focused` sau `/report` để chạy bốn ca REST và tạo `focused.json`.
