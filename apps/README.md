# Kiến trúc ứng dụng

```text
apps/
├── frontend/src/              React, Vite và CSS
│   ├── api/                    Gọi API cùng origin
│   ├── candidates/             Quản lý hồ sơ ứng viên và trạng thái lập chỉ mục repo
│   ├── jobs/                   Biểu mẫu JD và duyệt yêu cầu kỹ năng
│   ├── landing/                Trang giới thiệu và ví dụ đối sánh
│   ├── matching/               Không gian đối sánh, tải CV và hiển thị bằng chứng
│   ├── styles/                 CSS theo trang
│   └── ui/                     Theme và tương tác dùng chung
├── backend-service/            Spring Boot 3, Java 21
│   └── src/main/java/com/matching/
│       ├── api/                 Controller HTTP và xử lý lỗi toàn cục
│       ├── application/         Nghiệp vụ JD/kỹ năng/đối sánh và cổng AiEngineGateway
│       ├── contract/            DTO request/response
│       ├── infrastructure/      WebClient và JPA repositories/entities
│       └── configuration/       Spring beans, OpenAPI
├── ai-engine/                  FastAPI + Celery, Python 3.11+
│   ├── main.py                 Khởi tạo FastAPI, đăng ký router & Prometheus /metrics
│   ├── scripts/                Công cụ truy vết xếp hạng truy xuất (trace_retrieval.py)
│   └── engine/
│       ├── api/                 Router JD, CV, trạng thái tác vụ và đối sánh Enterprise
│       ├── application/
│       │   ├── jd/              Chuẩn hóa JD, lọc kỹ năng, ngữ cảnh kỹ năng & dấu vân tay bộ trích xuất
│       │   ├── evidence/        Ý định truy vấn, tín hiệu bằng chứng, chọn Top-5, chấm điểm & xếp hạng hồ sơ
│       │   └── workflows/       Lập chỉ mục, luồng đánh giá ứng viên, giải thích Gemini & tác vụ Celery
│       ├── chunking/
│       │   ├── core/            Tree-sitter loader, token fallback, source spans, enterprise orchestrator & DB images
│       │   ├── java/            Java annotations/behavior/DB, Spring properties/YAML & Kotlin
│       │   ├── typescript/      NestJS framework/behavior/integrations/JWT, TS bindings/contracts, JS ORM & Prisma
│       │   └── python/          Python HTTP, JWT & PostgreSQL evidence extractors
│       └── infrastructure/      GitHub, Gemini, Ollama (BGE-M3), PDF/DOCX và PostgreSQL/pgvector
├── database/init/              Schema PostgreSQL và pgvector (01-Schema.sql, 02-Enterprise.sql)
└── tests/                      Smoke test end-to-end (smoke.mjs)
```

---

## Phạm vi và đầu ra của hệ thống

Hệ thống giúp nhà tuyển dụng trả lời câu hỏi: **“Trong các kho GitHub ứng viên đã nộp, có bằng chứng sử dụng những công nghệ nào mà JD yêu cầu, và có thể kiểm tra trực tiếp ở đâu?”** Đầu vào gồm JD, danh sách yêu cầu đã được người tuyển dụng duyệt và các repo GitHub công khai. Đầu ra là bảng xếp hạng ứng viên theo độ phủ yêu cầu cùng từng trích dẫn mã nguồn có thể kiểm chứng.

| Nhu cầu nhà tuyển dụng | Đầu ra hệ thống |
|---|---|
| Đã tìm thấy những công nghệ nào? | Số yêu cầu có bằng chứng trên tổng số yêu cầu có thể kiểm chứng, tách nhóm bắt buộc và ưu tiên; phân biệt rõ “chưa tìm thấy”, “ngoài phạm vi” và repo đang xử lý. |
| Có thể kiểm tra bằng chứng ở đâu? | Tối đa 5 đoạn mã hoặc cấu hình cho mỗi kỹ năng kèm đường dẫn tệp, khoảng dòng, loại nguồn (`application`, `config`, `test`) và liên kết thẳng tới đúng commit SHA trên GitHub. |
| Nên xem hồ sơ nào trước? | Xếp hạng theo độ phủ yêu cầu đã có bằng chứng (nhóm bắt buộc 70%, ưu tiên 30%; yêu cầu dạng “A hoặc B” tính một tiêu chí). Các hồ sơ có cùng độ phủ chia sẻ cùng thứ hạng. |

---

## Luồng xử lý chính (Enterprise Flow)

1. **Tạo và chuẩn hóa JD**: Người tuyển dụng nhập văn bản hoặc tải tệp `TXT`, `Markdown`, `PDF`, `DOCX`. Spring Boot lưu JD nháp trong PostgreSQL.
2. **Trích xuất và duyệt kỹ năng**: Spring Boot kiểm tra bộ nhớ đệm gợi ý theo nội dung JD và phiên bản bộ trích xuất. Nếu chưa có, **Gemini API** đề xuất kỹ năng; AI Engine đối chiếu với danh mục hỗ trợ, câu gốc, phủ định, mức ưu tiên và các nhóm lựa chọn “hoặc”. Người tuyển dụng kiểm tra và xác nhận danh sách yêu cầu ([SkillSuggestionService.java](backend-service/src/main/java/com/matching/application/service/SkillSuggestionService.java), [jd_skills.py](ai-engine/engine/application/jd/jd_skills.py)).
3. **Nạp và lập chỉ mục kho GitHub**: Với từng kho GitHub của ứng viên, **Celery Worker** kiểm định repo công khai, không phải fork và có lịch sử tối thiểu 10 commit, chốt commit SHA và kiểm tra cache (`URL + SHA + phiên bản chỉ mục`). Worker lọc tệp hợp lệ (bỏ nhị phân/thư mục sinh tự động, tối đa 2 MiB), phân đoạn bằng **Tree-sitter AST** (Java, Kotlin, JS/JSX, TS/TSX, Python) và cửa sổ dòng cho cấu hình/SQL/YAML/Properties/Dockerfile, gắn nhãn công nghệ & vai trò thực thi (`enterprise-ast-bge-m3-v7.3`).
4. **Nhúng vector trên GPU**: **Ollama `bge-m3`** (mặc định chạy trên **NVIDIA GPU**, ngữ cảnh 2.048 token) mã hóa từng đoạn mã kèm header thành vector 1.024 chiều và lưu vào **PostgreSQL 16 + `pgvector`**. Các đoạn giữ nguyên đầu vào giữa các commit được tái sử dụng vector đã lưu.
5. **Truy xuất lai, lọc bằng chứng và tính điểm (`enterprise-evidence-v10.3`)**:
   - Với mỗi kỹ năng đã duyệt, engine tạo truy vấn từ tên kỹ năng, danh mục và câu trích gốc trong JD rồi nhúng qua `bge-m3`.
   - Hệ thống kết hợp tìm kiếm vector cosine trên `pgvector`, tín hiệu từ khóa và bộ quy tắc AST/vai trò thực thi (hỗ trợ chuyên sâu **Java Spring Boot / JPA / JWT / YAML** và **NestJS / TypeORM / Prisma / Passport / Guards / Interceptors**) để loại bỏ dương tính giả.
   - Các đoạn đạt chuẩn được xếp theo cosine và loại trùng, chọn tối đa **Top-5 bằng chứng** đạt ngưỡng (mặc định `0.35`); nếu chưa đạt ngưỡng nhưng có dấu hiệu công nghệ trực tiếp, engine trích đoạn gần nhất và gắn nhãn chỉ xác nhận công nghệ.
6. **Hiển thị & giải thích bằng chứng**: Tab Kết quả hiển thị bảng xếp hạng ứng viên, độ phủ từng kỹ năng, đường dẫn tới đúng dòng code trên GitHub và hỗ trợ gọi **Gemini API** giải thích trực tiếp từng đoạn trích dẫn.

Spring Boot quản lý JD và kỹ năng qua JPA; FastAPI và Celery quản lý hồ sơ ứng viên, chỉ mục vector, kết quả đánh giá và giải thích trong PostgreSQL. **Redis (AOF)** lưu hàng đợi tác vụ và trạng thái theo dõi trong 24 giờ. Dịch vụ `database-migrations` tự động áp dụng schema khi khởi chạy Docker Compose.

---

## Truy vết xếp hạng một truy vấn cụ thể

Để kiểm tra vì sao một đoạn mã được chọn vào Top-5 trên một repo đã lập chỉ mục (không thay đổi dữ liệu ứng viên):

```powershell
docker compose exec -T ai-engine python -m scripts.trace_retrieval `
  --repo https://github.com/spring-guides/gs-rest-service `
  --sha <COMMIT_SHA> `
  --skill 'Spring Boot' --category FRAMEWORK --depth 20 `
  --context 'Xây dựng REST API backend bằng Java và Spring Boot.'
```

---

## Khởi chạy & Phát triển

### Chạy toàn bộ stack bằng Docker Compose
Từ thư mục gốc:
```bash
docker compose up -d --build
```
Hoặc chạy kèm giám sát **Prometheus + Grafana + Redis Exporter**:
```bash
docker compose -f docker-compose.yml -f docker-compose.monitoring.yml up -d --build
```
- Dịch vụ `embeddings` (Ollama `bge-m3`) được cấu hình mặc định sử dụng **NVIDIA GPU** và giữ model sẵn trong VRAM (`OLLAMA_KEEP_ALIVE=-1`).
- React Frontend được build qua Vite và đóng gói vào thư mục `static` của Spring Boot JAR, phục vụ cùng origin tại `/` và `/landing.html` qua cổng `WEB_PORT` (mặc định `8080`).
- AI Engine mở `/health` và `/docs` trên cổng `8001`; Celery Worker và Redis chạy trong mạng nội bộ của Compose.

### Phát triển Frontend độc lập
```bash
cd apps/frontend
npm ci
npm run dev
```
Proxy mặc định chuyển API tới `http://localhost:8080` (có thể đổi bằng biến `FRONTEND_API_TARGET`).

---

## Kiểm thử

- **Frontend:** `cd apps/frontend && npm ci && node --test tests/*.test.mjs && npm run build`
- **Backend Spring Boot:** `cd apps/backend-service && ./mvnw test` (Windows: `.\mvnw.cmd test`)
- **AI Engine:** từ thư mục gốc chạy `python -m pytest -v` (hoặc từ `apps/ai-engine` chạy `python -m pytest tests -v`)
- **Cấu hình Compose:** `docker compose config --quiet`
- **Smoke test End-to-End** (khi stack đã khởi chạy): `node apps/tests/smoke.mjs` (đặt `SMOKE_WEB_URL` nếu đổi cổng).
