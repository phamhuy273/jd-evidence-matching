# Tiến độ Evi

[Kế hoạch tiếp theo cho Anti](../../EVI_COMPLETION_PLAN.md) · [Thiết kế gốc](../../EVI_AGENT_HANDOFF.md) · [Biên bản nền tuyển dụng](../recruitment/m5-m8.md)

**Mốc cuối đã đạt** — **Đợt 2 (E8.5 Lần đo 1 & E8.6a–g)** (13/12/2026: đã đo trùng HR vs SV trên 72 phiên thực tế trong [E8.5.md](E8.5.md) và hoàn tất thiết kế đánh giá nhận thức định tính cấp ý kiến thức `E8.6a–g`, tách 2 bảng `practice_card_criteria`/`practice_turn_reviews`, cờ `EVI_PRACTICE_ASSESSMENT_ENABLED`, API & UI `GUIDED`/`MOCK`).

**14/12/2026** — E8.6h đã có [60 ca tự động và báo cáo kiểm tra vòng hỏi lại](E8.6h.md). Còn đối chiếu hai người chấm độc lập, kiểm tra lại giao diện với worker mới, đo lại E8.5 và nghiệm thu E9.

| Mốc | Đầu ra chính | Trạng thái | Biên bản cần tạo |
|---|---|---|---|
| E0 | Môi trường, kho tại SHA, model, giọng Việt | **Đạt** | [E0.md](E0.md), [fixtures.md](fixtures.md) |
| E1 | Phiên và phân quyền hai vai trò | **Đạt** | [E1.md](E1.md) |
| E2 | Công cụ đọc mã, xác minh nguồn, SV luyện độc lập | **Đạt** | [E2.md](E2.md) |
| E3 | Agent tự chọn hành động, hàng đợi và phục hồi | **Đạt** | [E3.md](E3.md) |
| E4 | HR chuẩn bị và điều khiển phỏng vấn | **Đạt** | [E4.md](E4.md) |
| E5 | SV luyện riêng và nhận phản hồi | **Đạt** | [E5.md](E5.md) |
| E6 | Hội thoại giọng Việt theo lượt trên cả hai phân hệ | **Đạt** (mic/loa vật lý: **Bị chặn**) | [E6.md](E6.md) |
| E7 | Ngắt lời, rảnh tay, khôi phục kết nối | **Đạt** (tai nghe/loa thật & CDP offline: **Bị chặn** · giữ E6 mặc định) | [E7.md](E7.md) |
| E8 | Mascot, phụ đề, mobile, bàn phím | **Đạt** | [E8.md](E8.md) |
| E8.1 | Ràng buộc nguồn theo kỹ năng, thẻ và lượt | **Đạt** | [E8.1.md](E8.1.md) |
| E8.2 | Chiến lược đặt câu hỏi riêng theo vai trò | **Đạt** | [E8.2.md](E8.2.md) |
| E8.3 | Liên kết thẻ, câu trả lời và nguồn qua các lượt | **Đạt** | [E8.3.md](E8.3.md) |
| E8.4 | Dự phòng và phục hồi lỗi theo từng phần | **Đạt** | [E8.4.md](E8.4.md) |
| E8.5 | Đo trùng câu hỏi, trùng ý và nguồn | **Đạt (Lần đo 1 sau E8.2)** | [E8.5.md](E8.5.md) |
| E8.6a–d | Tiêu chí, dữ liệu, đánh giá từng ý và hỏi lại | **Đạt** | [E8.6a-d.md](E8.6a-d.md) |
| E8.6e–g | Tổng kết, UI và phân quyền đánh giá nhận thức | **Đạt** | [E8.6e-g.md](E8.6e-g.md) |
| E8.6h | 60 lượt trên 3 kho và kiểm tra hỏi lại | **Đã chạy tự động, chờ chấm độc lập** | [E8.6h.md](E8.6h.md) |
| E9 | Bộ nhớ học tập, lộ trình riêng, nghiệm thu máy | **Đang làm, chờ hai người chấm và mic thật** | [E9.md](E9.md) |

Đổi trạng thái theo kết quả thực tế. Dùng **Chưa thực hiện**, **Đang làm**, **Bị chặn**, **Chưa đạt** hoặc **Đạt**. Ghi rõ phần phụ thuộc còn thiếu nếu bị chặn. Khi có biên bản, đổi tên tệp ở cột cuối thành liên kết tương đối. Không ghi khóa dịch vụ, audio gốc, dữ liệu CV hay ghi chú phỏng vấn cá nhân vào Git.
