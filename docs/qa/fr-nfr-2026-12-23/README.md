# Đo bù FR/NFR ngày 23/12/2026

Đo từ 11:54 đến 12:27 (giờ Việt Nam) trên máy của Harry: Windows 11, Docker Desktop, RTX 4060 Laptop, BGE-M3 chạy GPU. Ứng dụng là mã nguồn trong thư mục làm việc ngày 23/12 (chưa commit), chạy ở cổng 8095 với cơ sở dữ liệu trống riêng. Phần FR1, lập chỉ mục 50 kho và cache "trước" chạy trước khi sửa mã.

## Kết quả

| Cam kết | Đo được | Mẫu | Kết luận | Tệp trong `raw/` |
|---|---|---|---|---|
| FR1: tải JD lên tới khi hiện bản ghi ≤ 2 giây | PDF trung vị 83 ms, P95 145 ms. DOCX trung vị 80 ms, P95 102 ms. Lâu nhất 1.763 ms, là lượt đầu sau khi khởi động lại | 60 lượt | Đạt | `fr1-upload.json` |
| FR2: nhận ra ≥ 90% công nghệ JD nêu đích danh | Sau khi sửa: 97,0% và 98,3%. Trước khi sửa: 78,0% và 73,6% | 25 JD, 295 công nghệ, 2 lượt | Đạt sau khi sửa, xem lưu ý | `fr2-score*.json`, `fr2-extractions*.json` |
| FR2: riêng công nghệ hệ thống chấm được | Sau khi sửa: 91,0% và 91,6% được đưa vào danh sách chấm. Đúng mức bắt buộc hay ưu tiên: 99,3% và 100% | 166 công nghệ, 2 lượt | Đạt | như trên |
| FR3: nhận yêu cầu < 500 ms | Trung vị 31 ms, P95 46 ms, lâu nhất 60 ms | 50 kho | Đạt | `index-50-repos.json` |
| FR3: chỉ nhận kho gốc, từ 10 commit | 1 kho fork và 1 kho dưới 10 commit bị từ chối kèm lý do | 2 kho | Đạt | `fr4-ranking.json`, `index-50-repos.json` |
| FR4: thiếu toàn bộ kỹ năng bắt buộc thì giảm 50% và cảnh báo | Hồ sơ React nộp cho JD Java: độ phủ 15%, điểm xếp hạng 7,5%, có cảnh báo trên web | 1 ca thật, 3 test tự động | Đạt sau khi sửa | `fr4-ranking.json` |
| FR4: đối sánh ≤ 3 giây mỗi ứng viên | Từ lúc gửi tới khi có kết quả: trung vị 571 ms, P95 852 ms, lâu nhất 965 ms | 49 ứng viên, 49 kho | Đạt | `nfr-match-49-repos.json` |
| NFR1: commit đã có chỉ mục < 1 giây | Worker xử lý: trung vị 431 và 452 ms, P95 478 và 542 ms, lâu nhất 548 ms. Trước khi sửa: trung vị 1.824 ms, 0/25 lượt dưới 1 giây | 49 lượt sau, 25 lượt trước | Đạt sau khi sửa | `nfr1-cache-*.json` |
| NFR1: tính cả hàng đợi, từ lúc gửi tới khi sẵn sàng | Trung vị 594 và 643 ms, P95 807 và 940 ms, 48/50 lượt dưới 1 giây, lâu nhất 2.211 ms | 50 lượt, gồm 1 kho bị từ chối | Tham khảo | như trên |
| NFR1: giải thích đã lưu ≤ 500 ms | Trung vị 31 ms, P95 60 ms, lâu nhất 76 ms | 51 lượt | Đạt | `fr5-explanations.json` |
| FR5: 100% nhận định có tệp và dòng | 73/73 nhận định. 170/170 trích dẫn trùng nội dung với tệp trên GitHub | 51 giải thích, 12 ứng viên | Đạt | `fr5-explanations.json`, `fr5-citation-text.json` |
| FR5: Faithfulness ≥ 0,85 | 0,948 | 51 giải thích, 171 phát biểu | Đạt | `fr5-faithfulness.json` |
| FR5: 0% phát biểu thiếu căn cứ | 7/171 (4,1%) theo mô hình chấm. Đọc lại 7 câu: 5 câu là phần nêu giới hạn bị chấm nhầm, 2 câu suy rộng thật (1,2%) | như trên | **Chưa đạt** | `fr5-faithfulness.json` |

## Lưu ý khi trích số

- **50 kho còn 49.** `adrianhajdin/social_media_app` (REACT_19) hiện có dưới 10 commit nên hệ thống từ chối đúng luật. Tổng lập chỉ mục 50 kho mất 1.026 giây với 3 worker (hai worker được thêm khi đang chạy).
- **FR2 "nhận ra" gồm hai nhóm:** được chấm, và được liệt kê ở mục "đã loại khỏi tiêu chí chấm" để người duyệt thấy. Redux Toolkit được liệt kê ở cả 6 JD có nêu nó nhưng vẫn chưa được chấm, vì hệ thống chưa có bộ nhận diện Redux trong mã.
- **Khóa đáp án FR2 do Claude lập** bằng cách đọc 25 JD trước khi chạy. Nhóm cần rà soát `fr2_answer_key.json`. Câu lệnh được sửa sau khi xem lỗi trên chính 25 JD này, nên số sau khi sửa có thể cao hơn trên JD mới.
- **Lượt chạy FR2 đầu tiên có 12/50 lần gọi lỗi** khi gửi 4 JD song song, nghi do giới hạn tần suất của Gemini nhưng chưa xác nhận. Lượt tính số gửi mỗi 5 giây một JD và không có lỗi.
- **Faithfulness dùng `gemini-3.5-flash-lite` chấm**, tách câu như Ragas nhưng không chạy thư viện Ragas. Mô hình viết mặc định là `gemini-3.1-flash-lite`, cùng họ. Lần chấm đầu có 6 giải thích lỗi, được chấm lại (`fr5-faithfulness-attempt1.json` là bản đầu).
- **Giải thích lần đầu** (chưa lưu) có trung vị 1,1 giây, P95 5,1 giây, một lượt 37,6 giây do chờ Gemini.
- **Con số cũ 2,975 giây** của FR1 là lượt đầu sau khi khởi động và là tệp .txt. **Con số cũ khoảng 75%** của trích dẫn thuộc thí nghiệm nghiên cứu Ragas, không phải ứng dụng.
- Thời gian FR1 đo ở mức API, chưa gồm thời gian trình duyệt vẽ. Trong video, thao tác trên trình duyệt mất dưới 1 giây.

## Đã sửa trong mã

- **FR4:** `portfolio_ranking.py` thêm `ranking_score` và `mandatory_missing`. Web xếp hạng theo điểm này và hiện cảnh báo. Thứ hạng vẫn dựa trên độ phủ 70/30, không dùng trung bình cosine như câu chữ trong SRS.
- **Cache:** nguyên nhân là ba lần gọi GitHub API nối tiếp cho mỗi lượt. Commit đã qua kiểm định nay chỉ cần đọc HEAD công khai một lần (`github.py`, `postgres.py`, `indexing.py`, `tasks.py`). Kho hoặc commit mới vẫn qua đủ các bước kiểm tra. Bộ phân phối nghỉ 0,25 giây thay vì 1 giây (`outbox.py`).
- **FR2:** `gemini.py` yêu cầu liệt kê đủ công nghệ được nêu tên, vẫn chấm tối đa 20 kỹ năng.

## Chạy lại

Đặt `BENCH_WEB`, `BENCH_EMAIL`, `BENCH_PASSWORD` rồi chạy các tệp `.py` theo dòng `Usage` ở đầu tệp. `fr2_extract.py` và `fr5_judge.py` chạy trong container AI.

## Kiểm thử và video

- `raw/tests.txt`: ai-engine 800 đạt, 105 bỏ qua. 66 test trong các tệp cần PostgreSQL chạy lại với cơ sở dữ liệu thật đều đạt. Frontend 48/48 đạt. Test Java không chạy lại vì không sửa mã Java.
- Video demo dài 3 phút 24 giây, quay bằng `demo.mjs` trên ứng dụng thật, chỉ dùng ứng viên giả và kho công khai. Video chưa có phần RQ1 trong kịch bản.
