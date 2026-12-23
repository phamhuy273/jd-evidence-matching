# Đo lại FR4, FR5 và NFR1 sau khi sửa mã (23/12/2026, chiều)

Đo từ khoảng 15:09 đến 16:00 (giờ Việt Nam) bằng cùng script, cùng 50 kho, cùng 2 JD, cơ sở dữ liệu trống riêng, 3 worker lập chỉ mục và 1 worker đối sánh. 49 kho giữ nguyên commit so với lần trước. Mã là bản chưa commit có chỉ mục `v7.5` và cách chấm `v10.5`. Kết quả cũ trong `README.md` và `raw/` không bị sửa. Kết quả mới có tên bắt đầu bằng `raw/remeasure-`.

| Cam kết | Số cũ | Số mới | Kết luận |
|---|---|---|---|
| FR5: 100% nhận định có tệp và dòng | 73/73 | 88/88 | Đạt |
| FR5: trích dẫn trùng nội dung trên GitHub | 170/170 | 254/254 | Đạt |
| FR5: Faithfulness ≥ 0,85 | 0,948 (51 giải thích) | 0,970 (52 giải thích) | Đạt |
| FR5: 0% phát biểu thiếu căn cứ | 7/171 (4,1%), đọc lại còn 2 (1,2%) | 5/181 (2,8%), đọc lại còn 3 (1,7%) | **Chưa đạt** |
| NFR1: giải thích đã lưu ≤ 500 ms | trung vị 31 ms, P95 60 ms, lâu nhất 76 ms | trung vị 28 ms, P95 41 ms, lâu nhất 51 ms | Đạt |
| NFR1: commit đã có chỉ mục < 1 giây (worker) | trung vị 431 và 452 ms, P95 478 và 542 ms, lâu nhất 548 ms | trung vị 449 và 450 ms, P95 607 và 585 ms, lâu nhất 759 ms, 49/49 lượt đạt | Đạt |
| NFR1: tính cả hàng đợi (tham khảo) | trung vị 594 và 643 ms, 48/50 lượt dưới 1 giây | trung vị 628 và 661 ms, 49/50 lượt dưới 1 giây | Tham khảo |
| FR4: đối sánh ≤ 3 giây mỗi ứng viên | trung vị 571 ms, P95 852 ms, lâu nhất 965 ms, 49/49 lượt đạt | 6 lần đo, trung vị từng lần 623 đến 1.095 ms, 290/294 lượt đạt, lâu nhất 15,8 giây | **Chưa đạt trọn vẹn** |

## FR4: từng lần đo

| Lần | Trung vị | P95 | Lâu nhất | Lượt trên 3 giây |
|---|---|---|---|---|
| Bản mới, lần 1 | 623 ms | 1.005 ms | 15.808 ms | 1 |
| Bản mới, lần 2 | 1.095 ms | 3.393 ms | 3.809 ms | 3 |
| Bản mới, lần 3 | 912 ms | 1.630 ms | 2.035 ms | 0 |
| Xen kẽ 1: bản cũ / bản mới | 846 / 854 ms | 1.546 / 1.490 ms | 1.569 / 2.172 ms | 0 / 0 |
| Xen kẽ 2: bản cũ / bản mới | 774 / 770 ms | 1.398 / 1.060 ms | 1.741 / 1.497 ms | 0 / 0 |
| Xen kẽ 3: bản cũ / bản mới | 728 / 996 ms | 1.312 / 1.678 ms | 1.751 / 1.756 ms | 0 / 0 |

- Khi chạy xen kẽ, bản cũ cũng chậm hơn số buổi trưa (728 đến 846 ms so với 571 ms), nên phần lớn chênh lệch là do máy. Hai cặp đầu gần bằng nhau, cặp thứ ba bản mới chậm hơn, nên chưa loại trừ được bản mới chậm hơn một chút.
- "Bản cũ" ở đây là mã worker đối sánh trước khi sửa, chạy trên cùng chỉ mục mới.
- Lượt 15,8 giây: log của bộ nhúng cho thấy riêng một câu truy vấn 16 token mất khoảng 15 giây ở GPU. Chưa biết vì sao bộ nhúng bị khựng.
- Ba lượt 3,4 đến 3,8 giây ở lần 2 chưa rõ nguyên nhân.

## FR5: năm phát biểu bị đánh dấu

- Thiếu căn cứ thật (3): suy ra "bộ nhớ đệm" chỉ từ dòng `image: redis:7.4-alpine`; nhắc `@RestController` khi đoạn trích không có annotation này; nói hàm có khai báo kiểu trả về khi mã không ghi.
- Mô hình chấm nhầm (2): kiểu tham số `: string` có trong mã; câu còn lại là phần nêu giới hạn.
- Việc đọc lại do Claude làm, nhóm nên xem lại. Lần chấm đầu có 9 giải thích lỗi do Gemini và đã chấm lại, bản đầu ở `raw/remeasure-fr5-faithfulness-attempt1.json`.
