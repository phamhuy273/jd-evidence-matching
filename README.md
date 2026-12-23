# Code Evidence · JD–GitHub Evidence Matching

[![Java](https://img.shields.io/badge/Java_17-Spring_Boot_3-6DB33F?style=flat-square)](apps/backend-service/)
[![Python](https://img.shields.io/badge/Python_3.11-FastAPI_+_Celery-087F8C?style=flat-square)](apps/ai-engine/)
[![React](https://img.shields.io/badge/React_19-Vite_+_Three.js-2563EB?style=flat-square)](apps/frontend/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL_16-pgvector-336791?style=flat-square)](apps/database/)
[![Evi](https://img.shields.io/badge/Evi-Gemini_+_Live-7353BA?style=flat-square)](#agentic-evi)
[![MIT](https://img.shields.io/badge/License-MIT-408048?style=flat-square)](LICENSE)

**Code Evidence** đối chiếu yêu cầu trong mô tả công việc (JD) với mã nguồn GitHub. Nhà tuyển dụng có thể mở đúng tệp, dòng và commit để kiểm tra từng minh chứng. **Evi** dùng các đoạn mã đó để giúp người phỏng vấn chuẩn bị câu hỏi và sinh viên luyện giải thích dự án của mình.

> **Ví dụ** · JD yêu cầu *gửi thông điệp qua Redis*. Đoạn khởi tạo kết nối cho thấy dự án dùng Redis. Lệnh `client.publish("orders", event)` cho thấy thao tác gửi. Từ đây, người phỏng vấn có thể hỏi “Nếu gửi lại cùng một sự kiện, em sẽ xử lý thế nào để tránh cập nhật đơn hàng hai lần?”

[Tính năng](#tinh-nang) · [Pipeline hệ thống](#pipeline) · [Agentic Evi](#agentic-evi) · [Chạy dự án](#khoi-chay) · [Bật Evi](#bat-evi) · [Cấu trúc mã nguồn](#cau-truc) · [Kiểm thử](#kiem-thu)

<a id="tinh-nang"></a>
## Tính năng theo vai trò

| Công việc | Nhà tuyển dụng | Sinh viên |
|---|---|---|
| Tuyển dụng | Nhập JD hoặc tải TXT, Markdown, PDF, DOCX. Đối chiếu kỹ năng Gemini đề xuất với câu gốc, chỉnh yêu cầu bắt buộc, ưu tiên và nhóm lựa chọn trước khi duyệt và đăng tin. | Tìm vị trí đang tuyển, nộp hồ sơ, xem đơn đã gửi, theo dõi trạng thái hoặc rút đơn. |
| Mã nguồn | Thêm ứng viên và kho GitHub, lấy liên kết từ CV PDF, theo dõi lập chỉ mục, chạy đối sánh riêng lẻ hoặc theo đợt. | Kiểm tra kho mã, phiên bản commit và trạng thái lập chỉ mục trong đơn đã nộp. |
| Minh chứng | So sánh độ phủ trên cùng JD, mở đoạn mã theo kỹ năng, xem giải thích và đánh dấu nhận xét cho từng nguồn. | Dùng mã nguồn thuộc hồ sơ của mình để luyện trả lời và xem lại căn cứ cho nhận xét. |
| Phỏng vấn | Chuẩn bị dàn ý với Evi, ghim hoặc bỏ qua câu hỏi, đổi thứ tự, hỏi tiếp và trình chiếu mà vẫn ẩn ghi chú riêng. | Phỏng vấn thử bằng văn bản hoặc giọng nói khi được bật. Xem tổng kết sau buổi luyện và luyện lại phần còn thiếu. |

<a id="pipeline"></a>
## Pipeline hệ thống

![Từ JD và kho GitHub qua lập chỉ mục, truy xuất, kiểm tra vai trò đoạn mã đến kết quả đối sánh](docs/diagrams/architecture-pipeline.png)

[Phóng to bản SVG](docs/diagrams/architecture-pipeline.svg) · [Chỉnh sửa bằng Excalidraw](docs/diagrams/architecture-pipeline.excalidraw)

1. **Chốt yêu cầu và phiên bản mã.** Spring Boot tiếp nhận JD đã duyệt và hồ sơ. Hệ thống xác định commit SHA cho từng kho GitHub công khai. Một đợt đối sánh dùng các phiên bản đã chốt để kết quả có thể kiểm tra lại.
2. **Lập chỉ mục.** Worker đọc tệp, dùng Tree-sitter và các bộ phân tích theo ngôn ngữ để tách mã thành các đoạn có ngữ cảnh (*chunk*). Mỗi đoạn giữ đường dẫn, khoảng dòng và tín hiệu công nghệ. Ollama chạy `bge-m3` để tạo vector 1.024 chiều, lưu trong PostgreSQL với pgvector.
3. **Tìm đoạn mã phù hợp.** Từ tên kỹ năng, nhóm kỹ năng và câu gốc trong JD, hệ thống xác định thao tác cần tìm. Truy vấn kết hợp độ tương đồng cosine với nhãn công nghệ, cấu trúc mã và vai trò của từng đoạn.
4. **Chọn minh chứng.** Hệ thống xét ngưỡng tương đồng, ưu tiên đoạn thực hiện đúng thao tác, xét công nghệ ưu tiên rồi loại nội dung trùng. Mỗi trích dẫn có thể mở lại ở đúng commit.
5. **Tổng hợp kết quả.** Nhà tuyển dụng xem độ phủ công nghệ, số tiêu chí có bằng chứng đúng thao tác và các nguồn đi kèm. Từ trang chi tiết, có thể mở Evi để hỏi sâu hơn.

### Đọc kết quả đúng cách

| Mức minh chứng | Ý nghĩa | Kết quả mặc định khi đối sánh JD |
|---|---|---|
| `intent_match` | Có đoạn qua ngưỡng và thực hiện đúng thao tác | Tối đa 5 đoạn khác nội dung |
| `technology_only` | Có dấu vết công nghệ, chưa xác nhận được thao tác | Tối đa 2 đoạn hỗ trợ khác vai trò nếu qua ngưỡng. Nếu tất cả đều dưới ngưỡng, chỉ giữ 1 gợi ý để kiểm tra. |
| `none` | Không tìm thấy đoạn phù hợp trong phạm vi đã lập chỉ mục | Không có trích dẫn |

Ngưỡng mặc định là `MIN_EVIDENCE_SIMILARITY=0.35`. Giới hạn 5 đoạn áp dụng cho đối sánh JD. Khi sinh viên luyện tập, Evi có thể lấy một tập đoạn mã lớn hơn để luân phiên ví dụ giữa các buổi.

**Bảng xếp hạng** dùng tỷ lệ nhóm yêu cầu có minh chứng. Nhóm bắt buộc chiếm 70%, nhóm ưu tiên chiếm 30%. Nếu JD chỉ có một loại, loại đó chiếm 100%. Các lựa chọn cùng nhóm “hoặc” tính một lần. Nếu JD có yêu cầu bắt buộc mà hồ sơ không có minh chứng cho nhóm nào, điểm xếp hạng giảm còn một nửa và giao diện hiện cảnh báo “Thiếu toàn bộ kỹ năng bắt buộc”. Hồ sơ chưa lập chỉ mục đủ kho được tách khỏi phần xếp hạng. Hồ sơ cùng điểm được đồng hạng.

Ví dụ, hồ sơ có minh chứng cho 5/5 nhóm bắt buộc và 1/2 nhóm ưu tiên đạt **85% độ phủ công nghệ**. Tỷ lệ này mô tả mã trong các kho đã xét. Người phỏng vấn vẫn cần kiểm tra phần đóng góp và mức độ hiểu của ứng viên.

[Xem truy vấn](apps/ai-engine/engine/infrastructure/purpose_query.py) · [Quy tắc chọn minh chứng](apps/ai-engine/engine/application/evidence/evidence_selection.py) · [Cách xếp hạng](apps/ai-engine/engine/application/evidence/portfolio_ranking.py)

<a id="agentic-evi"></a>
## Agentic Evi

**Mỗi lượt, Evi có thể quyết định đọc thêm mã hoặc kết thúc để đưa ra câu hỏi.** Ứng dụng giới hạn công cụ, kiểm tra nguồn và lưu kết quả theo từng phiên. Người dùng có thể mở lại đoạn mã mà Evi đã dựa vào.

![Pipeline Agentic Evi từ phiên của nhà tuyển dụng hoặc sinh viên, qua hàng đợi, vòng lặp Gemini và công cụ đọc mã, đến dàn ý, phỏng vấn thử và tổng kết](docs/diagrams/evi-agent-pipeline.png)

[Phóng to bản SVG](docs/diagrams/evi-agent-pipeline.svg) · [Chỉnh sửa bằng Excalidraw](docs/diagrams/evi-agent-pipeline.excalidraw)

### Hai điểm bắt đầu

| | Nhà tuyển dụng | Sinh viên |
|---|---|---|
| Mở Evi | **Kết quả đối sánh → Chi tiết ứng viên → Chuẩn bị phỏng vấn với Evi** | **Đơn đã nộp → Luyện phỏng vấn với Evi** |
| Phạm vi | Kết quả đối sánh còn khớp với phiên bản JD và danh sách kho mã. | Đơn của chính sinh viên, kỹ năng đã duyệt và các kho sẵn sàng. Nếu chỉ dùng một phần kho, sinh viên cần xác nhận phạm vi đó. |
| Trong phiên | Chọn kỹ năng, xem ý cần lắng nghe, ghi chú riêng, duyệt câu để Evi đọc và chuyển sang chế độ trình chiếu. | Trả lời, yêu cầu làm rõ, bỏ qua hoặc đổi kỹ năng. Evi có thể hỏi tiếp dựa trên phần vừa trả lời. |
| Sau phiên | Xem lại dàn ý, các thẻ câu hỏi và nguồn liên quan. | Xem tổng kết, trích dẫn và đề xuất luyện tiếp. Nhà tuyển dụng không xem được lịch sử luyện tập của sinh viên. |

Cả hai vai trò có thể chọn **5, 10 hoặc 15 phút** và **tiếng Việt hoặc tiếng Anh**. Phiên sinh viên mới dùng `MOCK`, nhận xét sau khi kết thúc. Phiên `GUIDED` cũ vẫn có thể được xem lại nhưng không nhận thêm câu trả lời.

### Bên trong một lượt Evi

1. **Xác định phạm vi.** [InterviewSessionService](apps/backend-service/src/main/java/com/matching/application/service/InterviewSessionService.java) kiểm tra chủ phiên, phiên bản JD, kỹ năng và các kho đã lập chỉ mục. Yêu cầu xử lý được ghi vào PostgreSQL cùng phiên.
2. **Đưa lượt vào hàng đợi.** [Dispatcher](apps/ai-engine/engine/application/workflows/outbox.py) đọc lệnh chờ và chuyển qua Redis vào hàng đợi `interviews`. [Interview worker](apps/ai-engine/engine/application/workflows/interview_tasks.py) kiểm tra lại phạm vi trước khi xử lý.
3. **Đọc minh chứng.** Khi chuẩn bị hoặc đổi kỹ năng, Evi đọc nguồn ban đầu. Với nhà tuyển dụng, nguồn đến từ kết quả đối sánh. Với sinh viên, Evi truy xuất trực tiếp trên các kho thuộc đơn đã nộp.
4. **Quyết định có cần đọc thêm.** [Agent](apps/ai-engine/engine/application/interview/agent.py) gửi ngữ cảnh cho Gemini. Mỗi lần gọi công cụ, kết quả được đưa trở lại vòng lặp. [Ngân sách từng lượt](apps/ai-engine/engine/application/interview/budget.py) giới hạn thời gian, token, số lần gọi mô hình và công cụ, đồng thời chặn yêu cầu lặp cùng tham số.
5. **Kiểm tra và trả kết quả.** Evi đối chiếu mã tham chiếu nguồn với dữ liệu của phiên và giới hạn kết luận theo mức minh chứng. Nếu thiếu căn cứ, Evi có thể dùng câu hỏi dự phòng hoặc ghi nhận chưa đủ dữ liệu. Giao diện hiển thị thẻ câu hỏi, nguồn và lịch sử hoạt động tương ứng.

| [Công cụ chỉ đọc](apps/ai-engine/engine/application/interview/tools.py) | Khi nào Evi sử dụng |
|---|---|
| `read_evidence` | Lấy minh chứng ban đầu của một kỹ năng trong JD. |
| `find_symbol` | Tìm định nghĩa lớp hoặc hàm được nhắc tới trong đoạn đang xem. |
| `read_context` | Đọc các đoạn liền kề trong cùng tệp để hiểu luồng xử lý. |
| `search_code` | Tìm thêm đoạn liên quan theo nghĩa bằng BGE-M3 và pgvector trong các kho đã chốt. |

### Thoại trực tiếp với Evi 3D

Khi cấu hình **Gemini Live**, sinh viên xác nhận đồng ý truyền âm thanh, thông tin JD và trích đoạn mã đến Gemini. Trình duyệt kết nối WebSocket tới `evi-live` bằng vé phiên dùng một lần. Ứng dụng lưu bản chép lời hai chiều và nội dung cần ôn, không lưu âm thanh gốc của phiên Live.

- **Trong buổi phỏng vấn**, Evi đi từ phần giới thiệu dự án đến câu hỏi về mã, làm rõ kỹ năng còn thiếu và kết thúc theo thời lượng. Avatar Three.js phản hồi khi nghe và nói.
- **Điều khiển cuộc trò chuyện** bằng cách chọn *Nói liên tục* hoặc *Nhấn giữ để nói*. Sinh viên có thể mở mã nguồn, tắt micro, thu hồi quyền micro hoặc chuyển sang *Nhập chữ*.
- **Ở buổi luyện tiếp theo**, Evi có thể ưu tiên chủ đề sinh viên còn hiểu sai hoặc cần tìm hiểu thêm và luân phiên các ví dụ phù hợp trong kho hiện tại. [Kho mẫu câu hỏi](apps/ai-engine/engine/application/interview/experience.py) chỉ cung cấp mẫu đã duyệt theo kỹ năng và công nghệ, không chuyển mã của ứng viên khác sang phiên mới.

Luồng trực tiếp có [ba công cụ riêng](apps/ai-engine/engine/application/interview/native.py) để đọc ngữ cảnh theo mã nguồn đã xác minh (`read_code_context`), tìm trong tập minh chứng (`search_evidence`) và xem kỹ năng thiếu bằng chứng trực tiếp (`get_skill_gaps`).

Khi kết thúc, [`native_review.py`](apps/ai-engine/engine/application/interview/native_review.py) ghép hội thoại với các lượt gõ trong cùng phiên, kiểm tra câu trả lời và nguồn trước khi trả nhận xét. Bốn mức là **Đã hiểu**, **Cần hiểu thêm**, **Đang hiểu sai** và **Chưa đủ dữ liệu**. Sinh viên có thể xem lại câu nói liên quan và bước luyện tiếp theo.

<a id="khoi-chay"></a>
## Chạy dự án bằng Docker Compose

Chạy các lệnh ở thư mục gốc. Dùng Docker Compose có hỗ trợ `env_file.required`. Cấu hình hiện tại yêu cầu Docker nhận được **GPU NVIDIA** cho dịch vụ `embeddings`. Lần chạy đầu cần kết nối mạng để tải image và mô hình `bge-m3`.

### 1. Tạo tệp cấu hình

Nếu đã có `.env`, giữ nguyên tệp và đối chiếu với [`.env.example`](.env.example).

```powershell
# Windows PowerShell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

```bash
# Linux / macOS
test -f .env || cp .env.example .env
```

| Biến trong `.env` | Mục đích |
|---|---|
| `RECRUITMENT_EMPLOYER_EMAIL`, `RECRUITMENT_EMPLOYER_PASSWORD`, `RECRUITMENT_EMPLOYER_NAME` | Điền đủ cả ba để Spring Boot khởi tạo tài khoản doanh nghiệp đầu tiên. Sinh viên đăng ký từ giao diện. |
| `GEMINI_API_KEY` | Dùng cho gợi ý kỹ năng JD, giải thích minh chứng và các lượt Evi dùng Gemini. |
| `GITHUB_PERSONAL_TOKEN` hoặc `GITHUB_PAT_POOL` | Tùy chọn cho các yêu cầu tới GitHub API. |
| `WEB_PORT`, `POSTGRES_PORT` | Cổng web mặc định `8080` và PostgreSQL trên máy cục bộ `5433`. |
| `MIN_EVIDENCE_SIMILARITY` | Ngưỡng tương đồng khi chọn minh chứng, mặc định `0.35`. |

Chỉ điền khóa và mật khẩu vào `.env` trên máy chạy. Nếu muốn thử phỏng vấn ngay, cấu hình thêm [các biến Evi](#bat-evi) trước khi khởi động.

### 2. Khởi động và kiểm tra

```bash
docker compose config --quiet
docker compose up -d --build
docker compose ps -a
docker compose logs --tail=50 database-migrations load-embedding-model
```

`database-migrations` và `load-embedding-model` là tác vụ chạy một lần. Trạng thái `Exited (0)` cho hai dịch vụ này có nghĩa là đã hoàn tất. Đợi tải xong mô hình trước khi lập chỉ mục kho mã.

| Địa chỉ mặc định | Nội dung |
|---|---|
| [localhost:8080](http://localhost:8080/) | Trang giới thiệu Code Evidence |
| [localhost:8080/workspace.html](http://localhost:8080/workspace.html) | Đăng nhập và làm việc theo vai trò |
| [localhost:8080/swagger-ui.html](http://localhost:8080/swagger-ui.html) | Swagger UI của Spring Boot |
| `http://ai-engine:8001/docs` | Tài liệu FastAPI trong mạng Compose |

### 3. Thử một vòng tuyển dụng

1. Với tài khoản doanh nghiệp, tạo JD, kiểm tra câu gốc, duyệt kỹ năng và đăng tin.
2. Với tài khoản sinh viên, nộp hồ sơ có kho GitHub công khai. Mở **Đơn đã nộp** và đợi ít nhất một kho chuyển sang **Sẵn sàng**.
3. Quay lại doanh nghiệp, chạy đối sánh và mở chi tiết ứng viên. Kiểm tra đường dẫn, commit và số dòng trước khi chọn câu hỏi.
4. Nếu đã bật Evi, thử cùng kỹ năng ở hai vai trò. Khi JD hoặc danh sách kho thay đổi, hãy cập nhật kết quả đối sánh trước khi mở phiên mới từ phía doanh nghiệp.

<a id="bat-evi"></a>
## Bật Evi

Các cờ Evi mặc định tắt. Có thể thêm các biến còn thiếu trong tệp mẫu vào `.env`. Sau khi đổi cấu hình, chạy lại lệnh `docker compose up` phù hợp để các dịch vụ nhận giá trị mới.

### Phỏng vấn qua văn bản

Điền `GEMINI_API_KEY` ở bước trên, đặt `EVI_INTERNAL_TOKEN` thành một giá trị ngẫu nhiên riêng cho môi trường chạy và bật các cờ cần dùng.

```dotenv
EVI_ENABLED=true
EVI_STUDENT_ENABLED=true
EVI_PRACTICE_ASSESSMENT_ENABLED=true
```

- `EVI_ENABLED` bật Evi cho nhà tuyển dụng và cho phép dispatcher chuyển các lượt phỏng vấn.
- `EVI_STUDENT_ENABLED` mở thêm phòng phỏng vấn thử cho sinh viên.
- `EVI_PRACTICE_ASSESSMENT_ENABLED` bật đánh giá theo tiêu chí cho các thẻ luyện tập có đủ dữ liệu. Đây là tính năng tùy chọn.

```bash
docker compose up -d --build
docker compose logs --tail=50 index-dispatcher interview-worker
```

### Giọng nói và Gemini Live

| Chế độ bổ sung | Cấu hình |
|---|---|
| Đọc câu hỏi và gửi câu trả lời bằng giọng nói theo lượt | Bật `EVI_VOICE_ENABLED`. Dịch vụ dùng `GEMINI_API_KEY` để tổng hợp và nhận dạng giọng nói. |
| Chép lời trực tiếp và phỏng vấn liên tục | Bật thêm `EVI_LIVE_TRANSCRIBE_ENABLED`, `EVI_REALTIME_ENABLED` và điền `EVI_LIVE_API_KEY`. |
| Hội thoại âm thanh trực tiếp qua `evi-live` | Giữ các cờ trên, đặt URL và origin như bên dưới rồi chạy profile `native`. |

Ví dụ khi mở web ở `http://localhost:8080`, thêm cấu hình sau vào `.env` và điền riêng `EVI_LIVE_API_KEY`.

```dotenv
EVI_VOICE_ENABLED=true
EVI_LIVE_TRANSCRIBE_ENABLED=true
EVI_REALTIME_ENABLED=true
EVI_NATIVE_URL=ws://127.0.0.1:8012/live
EVI_LIVE_ORIGINS=http://localhost:8080,http://127.0.0.1:8080
```

```bash
docker compose --profile native up -d --build
docker compose --profile native logs --tail=50 evi-live interview-worker
```

> **Lưu ý về cổng** · [Compose](docker-compose.yml) mặc định cho phép origin của cổng `8084` ở `evi-live`, trong khi web mặc định dùng `8080`. Đặt `EVI_LIVE_ORIGINS` khớp chính xác với địa chỉ trên trình duyệt. Cổng `8012` chỉ được công bố trên máy chạy Docker. Để dùng lại chế độ theo lượt, bỏ `EVI_NATIVE_URL` và tạo lại dịch vụ web.

### Khi gặp lỗi

| Dấu hiệu | Kiểm tra |
|---|---|
| Không thấy nút Evi | Sau khi đăng nhập, xem [capabilities](http://localhost:8080/api/v1/evi/capabilities), vai trò hiện tại và trạng thái đơn hoặc kết quả đối sánh. |
| Phiên ở trạng thái chuẩn bị quá lâu | Xem log của `index-dispatcher`, `interview-worker` và trạng thái Redis. Worker xử lý đối sánh dùng hàng đợi khác. |
| Evi báo phiên đã cũ | Kiểm tra phiên bản JD và kho đã lập chỉ mục. Với nhà tuyển dụng, chạy lại đối sánh. Với sinh viên, kiểm tra đơn có còn khớp JD hiện tại. |
| Có văn bản nhưng không có thoại | Kiểm tra quyền micro, đồng ý trong phiên, các cờ thoại và đúng khóa cho từng chế độ. Với Native Audio, kiểm tra thêm profile, URL và origin. |

<a id="cau-truc"></a>
## Cấu trúc mã nguồn

Các thư mục chính trong bản chạy từ [`docker-compose.yml`](docker-compose.yml) ở gốc dự án.

```text
.
├── apps/
│   ├── frontend/                        React 19, Vite, Three.js
│   │   ├── src/
│   │   │   ├── landing/                 Trang giới thiệu và Evi 3D
│   │   │   ├── auth/                    Đăng nhập, đăng ký
│   │   │   ├── employer/                Đăng tin tuyển dụng
│   │   │   ├── student/                 Việc làm, hồ sơ và đơn đã nộp
│   │   │   ├── jobs/                    JD và duyệt kỹ năng
│   │   │   ├── candidates/              Ứng viên, CV và kho mã
│   │   │   ├── matching/                Xếp hạng và chi tiết minh chứng
│   │   │   ├── api/                     matching.js, recruiting.js, evi.js
│   │   │   └── evi/
│   │   │       ├── employer/            Dàn ý, ghi chú, trình chiếu
│   │   │       ├── student/             Phòng luyện, Native Audio, tổng kết
│   │   │       └── shared/              Avatar, âm thanh, nguồn và sự kiện
│   │   └── tests/                       Node tests và kịch bản trình duyệt
│   ├── backend-service/                 Spring Boot 3.2, Java 17
│   │   ├── src/main/java/com/matching/
│   │   │   ├── api/                     REST, xử lý lỗi và thoại
│   │   │   ├── application/             Dịch vụ nghiệp vụ và phiên Evi
│   │   │   ├── configuration/           Cấu hình ứng dụng và tài khoản
│   │   │   ├── contract/                Dữ liệu yêu cầu và phản hồi
│   │   │   └── infrastructure/          Lưu trữ và kết nối AI Engine
│   │   └── src/test/                    Kiểm thử backend
│   ├── ai-engine/                       Python 3.11
│   │   ├── main.py                      Ứng dụng FastAPI chính
│   │   ├── engine/
│   │   │   ├── api/                     JD, CV, matching, Evi và WebSocket
│   │   │   ├── application/
│   │   │   │   ├── jd/                  Trích xuất và chuẩn hóa kỹ năng
│   │   │   │   ├── evidence/            Truy xuất, chọn nguồn, xếp hạng
│   │   │   │   ├── interview/           Agent, công cụ, luyện tập và Live
│   │   │   │   └── workflows/           Lập chỉ mục, đợt đánh giá, outbox, Celery
│   │   │   ├── chunking/                core, java, typescript, python
│   │   │   └── infrastructure/          PostgreSQL, GitHub, Ollama, Gemini
│   │   └── tests/                       pytest
│   ├── database/init/                   01–04 dữ liệu và tuyển dụng, 05–08 Evi
│   └── tests/                           Smoke test, trình duyệt và benchmark
├── docs/
│   ├── diagrams/                        Hai pipeline ở dạng PNG, SVG, Excalidraw
│   ├── qa/                              Kịch bản kiểm tra Evi và tuyển dụng
│   └── retrieval-baseline/              Đánh giá chất lượng truy xuất
├── monitoring/                          Prometheus và Grafana
├── .github/workflows/                   CI và CD
├── .env.example                         Cấu hình mẫu
├── docker-compose.yml                   Stack chính và profile native
├── docker-compose.gpu.yml               Điều chỉnh GPU và nạp trước BGE-M3
├── docker-compose.monitoring.yml        Prometheus, Grafana, Redis Exporter
└── pytest.ini                           Cấu hình kiểm thử Python
```

### Các tệp nên đọc khi phát triển Evi

| Thành phần | Mã nguồn |
|---|---|
| Giao diện phiên | [Chuẩn bị phỏng vấn](apps/frontend/src/evi/employer/PrepareInterview.jsx) · [Phòng luyện](apps/frontend/src/evi/student/PracticeRoom.jsx) · [Evi 3D](apps/frontend/src/evi/shared/Evi3DStage.jsx) |
| Ngữ cảnh và nguồn | [Kho phiên](apps/ai-engine/engine/infrastructure/interview_store.py) · [Đối chiếu mã](apps/ai-engine/engine/application/interview/grounding.py) · [Logic phỏng vấn](apps/ai-engine/engine/application/interview/) (`practice_pool.py` chọn ví dụ, `response_guard.py` kiểm tra phản hồi thoại) |
| Hội thoại | [Phỏng vấn thử](apps/frontend/src/evi/student/MockInterview.jsx) · [Giao diện Live](apps/frontend/src/evi/student/NativeInterview.jsx) · [WebSocket](apps/ai-engine/engine/api/native_voice.py) |
| Đánh giá | [Tiêu chí](apps/ai-engine/engine/application/interview/criteria.py) · [Nhận xét](apps/ai-engine/engine/application/interview/assessment.py) · [Tổng kết](apps/ai-engine/engine/application/interview/practice_summary.py) |
| Dữ liệu | [Phiên và nguồn](apps/database/init/05-Interviews.sql) · [Đánh giá luyện tập](apps/database/init/06-PracticeAssessment.sql) · [Hội thoại Live](apps/database/init/07-NativeInterview.sql) · [Kho mẫu câu hỏi](apps/database/init/08-ExperienceBank.sql) |

<a id="kiem-thu"></a>
## Kiểm thử và giám sát

Chạy từ thư mục gốc. Khi phát triển ngoài Docker, dùng Python 3.11 trong môi trường ảo, Node.js 22 và JDK 17 hoặc 21. Dockerfile dùng Java 17, còn [CI](.github/workflows/ci.yml) chạy Maven với JDK 21.

```bash
# AI Engine
python -m pip install -r apps/ai-engine/requirements.txt
python -m pytest -v

# Kiểm tra riêng vòng lặp Evi và công cụ đọc mã
python -m pytest -q apps/ai-engine/tests/test_interview_agent.py apps/ai-engine/tests/test_interview_tools.py

# Frontend
npm --prefix apps/frontend ci
node --test --test-concurrency=1 "apps/frontend/tests/*.test.mjs"
npm --prefix apps/frontend run build

# Backend trên Linux hoặc macOS
(cd apps/backend-service && ./mvnw test)
```

Trên Windows PowerShell, vào thư mục `apps/backend-service` rồi chạy `.\mvnw.cmd test`.

**Smoke test** cần stack đang chạy và tài khoản doanh nghiệp. Đặt `SMOKE_EMPLOYER_EMAIL`, `SMOKE_EMPLOYER_PASSWORD` trong môi trường của tiến trình kiểm thử và `SMOKE_WEB_URL` nếu web dùng cổng khác. Lệnh `node apps/tests/smoke.mjs` tạo dữ liệu thử.

**Giám sát** là tùy chọn. Chạy lệnh dưới đây để thêm [Prometheus](http://localhost:9090) và [Grafana](http://localhost:3000). Thêm `--profile native` trước `up` nếu đang sử dụng dịch vụ thoại trực tiếp.

```bash
docker compose -f docker-compose.yml -f docker-compose.monitoring.yml up -d --build
```

[Kiểm thử Evi](docs/qa/evi/README.md) · [Native Audio](docs/qa/evi/NATIVE_AUDIO.md) · [Đánh giá truy xuất](docs/retrieval-baseline/README.md) · [Giấy phép MIT](LICENSE)
