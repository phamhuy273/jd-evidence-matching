# JD–GitHub Evidence Matching

<div align="center">

[![Java](https://img.shields.io/badge/Java-21%20(Spring%20Boot%203)-orange.svg?style=flat-square)](apps/backend-service/)
[![Python](https://img.shields.io/badge/Python-3.11%2B%20(FastAPI%20%2B%20Celery)-blue.svg?style=flat-square)](apps/ai-engine/)
[![React](https://img.shields.io/badge/Frontend-React%20%2B%20Vite-61dafb.svg?style=flat-square)](apps/frontend/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16%20%2B%20pgvector-336791.svg?style=flat-square)](apps/database/)
[![Ollama](https://img.shields.io/badge/Embedding-BGE--M3%20(NVIDIA%20GPU)-2f9e44.svg?style=flat-square)](docker-compose.yml)
[![License](https://img.shields.io/badge/License-MIT-green.svg?style=flat-square)](LICENSE)

**Hệ thống đánh giá năng lực ứng viên phần mềm từ mã nguồn GitHub dựa trên Tree-sitter AST, Hybrid RAG (`BGE-M3` + `pgvector`) và đối chiếu bằng chứng theo Job Description (JD).**

</div>

---

## Giới thiệu

Trong tuyển dụng kỹ sư phần mềm, đánh giá ứng viên chỉ dựa trên CV thường gặp tình trạng liệt kê từ khóa phóng đại (*keyword stuffing*). **JD–GitHub Evidence Matching** giải quyết bài toán này bằng cách đối chiếu trực tiếp các yêu cầu kỹ thuật trong **Job Description (JD)** với **mã nguồn thực tế trên GitHub** của ứng viên, trả về **điểm độ phủ yêu cầu** cùng **Top-5 đoạn bằng chứng mã nguồn** kèm đường dẫn tệp, commit SHA và số dòng chính xác để nhà tuyển dụng kiểm chứng ngay.

### Tính năng chính
- **Quản lý JD & trích xuất kỹ năng có kiểm soát**: Hỗ trợ nhập trực tiếp hoặc tải tệp `TXT`, `Markdown`, `PDF`, `DOCX`; trích xuất gợi ý kỹ năng qua **Google Gemini**, gắn trích dẫn câu gốc, phân biệt yêu cầu bắt buộc / ưu tiên và nhóm thay thế (*"hoặc"*), cho phép nhà tuyển dụng duyệt trước khi đánh giá.
- **Bóc tách CV PDF thông minh**: Tự động trích xuất tên ứng viên và các liên kết kho GitHub từ cả văn bản thuần lẫn hyperlink ẩn trong file PDF.
- **Lập chỉ mục mã nguồn bằng Tree-sitter AST + Commit Cache**: Phân tách chính xác theo đơn vị cú pháp (Java/Spring Boot, Kotlin, TypeScript/JavaScript/NestJS, Python, SQL, YAML, Properties, Dockerfile) và tái sử dụng vector đã nhúng theo `repo + commit SHA`.
- **Truy xuất lai (Hybrid Retrieval) & Bộ quy tắc bằng chứng (`v10.3`)**: Kết hợp **BGE-M3** (1024 chiều, hỗ trợ song ngữ Anh–Việt và mã nguồn trên **NVIDIA GPU**) trên **PostgreSQL + `pgvector` (HNSW)** với tín hiệu AST/Lexical, phân tách rõ mã ứng dụng, cấu hình và kiểm thử, hạn chế tối đa bằng chứng giả (*false positives*).
- **Xử lý bất đồng bộ & Giải thích bằng chứng**: Dùng **Redis + Celery Worker** cho các tác vụ nặng; cung cấp giải thích chi tiết từng đoạn bằng chứng qua **Gemini API** và xếp hạng nhiều ứng viên trên cùng một JD.

---

## Kiến trúc & Pipeline Hệ thống

![Architecture Pipeline](docs/diagrams/architecture-pipeline.png)

> File nguồn chỉnh sửa được lưu tại [docs/diagrams/architecture-pipeline.excalidraw](docs/diagrams/architecture-pipeline.excalidraw) (mở trực tiếp trên [excalidraw.com](https://excalidraw.com)) và bản vector tại [docs/diagrams/architecture-pipeline.svg](docs/diagrams/architecture-pipeline.svg).

### Luồng xử lý chính

1. **Lập chỉ mục kho mã nguồn (Indexing — bất đồng bộ qua Celery):**
   - Kiểm định kho GitHub công khai (không phải fork, có đủ lịch sử commit), chốt **commit SHA** và kiểm tra **Commit Cache**.
   - Phân tách tệp nguồn bằng **Tree-sitter AST**, gắn ngữ cảnh tệp/lớp/hàm và bộ nhãn công nghệ (Java Spring Boot, NestJS, JPA, JWT, SQL/ORM, cấu hình YAML/Properties...).
   - Nhúng vector 1024 chiều qua **Ollama `bge-m3` (NVIDIA GPU)** và lưu vào **PostgreSQL 16 + `pgvector`**.
2. **Đánh giá & truy xuất bằng chứng (Evaluation):**
   - **Spring Boot Gateway + React UI (`:8080`)** tiếp nhận JD đã duyệt cùng danh sách repo của ứng viên và điều phối sang **FastAPI AI Engine (`:8001`)**.
   - **Celery Worker** tạo câu truy vấn kỹ năng kèm trích đoạn JD, nhúng vector bằng **BGE-M3**, thực hiện truy vấn lai (**Vector Cosine + Lexical + AST signals**) trên `pgvector`.
   - **AST & Evidence Rule Engine (`v10.3`)** lọc bằng chứng hợp lệ theo ngữ cảnh thực thi (chống khớp nhầm import/mock/handler phụ) và chọn tối đa **Top-5 đoạn bằng chứng** cho mỗi yêu cầu.
   - Tính điểm độ phủ theo nhóm bắt buộc (70%) và ưu tiên (30%), đồng hạng minh bạch và hỗ trợ sinh giải thích chi tiết từng bằng chứng qua **Google Gemini API**.

---

## Công nghệ sử dụng

| Tầng | Công nghệ | Vai trò |
|---|---|---|
| **Frontend** | React, Vite | Giao diện quản lý JD, duyệt kỹ năng, tải CV, xem bảng xếp hạng & bằng chứng mã nguồn |
| **Backend Gateway** | Java 21, Spring Boot 3, JPA, WebClient | API Gateway, quản lý JD/kỹ năng, phục vụ giao diện React cùng origin |
| **AI Engine & Worker** | Python 3.11+, FastAPI, Celery, Redis (AOF) | Điều phối tác vụ nền, phân tích AST, truy xuất bằng chứng và tính điểm |
| **AST & Code Rules** | Tree-sitter (Java, Kotlin, JS/TS/TSX), PyYAML | Phân đoạn cú pháp và bộ nhận diện tín hiệu Spring Boot / NestJS / DB / JWT |
| **Vector & Embedding** | PostgreSQL 16 + `pgvector` (HNSW), Ollama (`bge-m3`) | Nhúng vector 1024 chiều trên NVIDIA GPU và truy vấn tương đồng cosine |
| **LLM** | Google Gemini API | Gợi ý kỹ năng từ JD và sinh giải thích/tóm tắt bằng chứng tiếng Việt |
| **Hạ tầng & CI/CD** | Docker Compose, Prometheus, Grafana, GitHub Actions, GHCR | Đóng gói đa dịch vụ, giám sát metrics real-time, kiểm thử tự động và xuất bản Docker image |

---

## Cấu trúc dự án

```text
jd-evidence-matching/
├── apps/
│   ├── frontend/                        # React + Vite web UI (chia theo feature)
│   │   └── src/
│   │       ├── api/                     # HTTP client gọi cùng origin tới Backend Gateway
│   │       ├── jobs/                    # Biểu mẫu JD, duyệt & lọc yêu cầu kỹ năng
│   │       ├── candidates/              # Hồ sơ ứng viên & trạng thái lập chỉ mục repo
│   │       ├── matching/                # Tải CV, bảng xếp hạng & giải thích bằng chứng
│   │       ├── landing/                 # Trang giới thiệu sản phẩm
│   │       └── ui/                      # Component & theme dùng chung
│   ├── backend-service/                 # Spring Boot 3 (Java 21) — Clean / Hexagonal Architecture
│   │   └── src/main/java/com/matching/
│   │       ├── api/                     # REST Controllers & xử lý lỗi toàn cục
│   │       ├── application/             # Nghiệp vụ JD/kỹ năng/đối sánh & port AiEngineGateway
│   │       ├── contract/                # Request / Response DTO tách biệt khỏi entity
│   │       ├── infrastructure/          # WebClient gọi AI Engine & JPA persistence
│   │       └── configuration/           # Spring Beans & Swagger/OpenAPI
│   ├── ai-engine/                       # FastAPI + Celery + Tree-sitter AST + BGE-M3
│   │   ├── main.py                      # Khởi tạo FastAPI, routers & Prometheus /metrics
│   │   ├── engine/
│   │   │   ├── api/                     # FastAPI routers (jobs, cv, matching, enterprise)
│   │   │   ├── application/
│   │   │   │   ├── jd/                  # Chuẩn hóa JD, lọc kỹ năng & dấu vân tay bộ trích xuất
│   │   │   │   ├── evidence/            # Intent, tín hiệu bằng chứng, chọn Top-5, chấm điểm & xếp hạng
│   │   │   │   └── workflows/           # Indexing, đánh giá ứng viên, giải thích Gemini & Celery tasks
│   │   │   ├── chunking/
│   │   │   │   ├── core/                # Tree-sitter loader, token fallback, source spans & orchestrator
│   │   │   │   ├── java/                # Luật Java/Spring Boot, YAML/Properties & Kotlin
│   │   │   │   ├── typescript/          # Luật NestJS, TS contracts, JS ORM & Prisma
│   │   │   │   └── python/              # Luật Python HTTP, JWT & PostgreSQL
│   │   │   └── infrastructure/          # PostgreSQL/pgvector, Ollama GPU, Gemini, GitHub & PDF/DOCX
│   │   ├── scripts/                     # Công cụ truy vết truy xuất (trace_retrieval.py)
│   │   └── tests/                       # Bộ kiểm thử hồi quy & benchmark (pytest)
│   ├── database/init/                   # Schema PostgreSQL 16 + pgvector (01-Schema, 02-Enterprise)
│   ├── tests/                           # End-to-end smoke test (smoke.mjs)
│   └── README.md                        # Tài liệu kỹ thuật chi tiết tầng ứng dụng
├── monitoring/
│   ├── prometheus/                      # Cấu hình scrape Spring Boot, FastAPI & Redis Exporter
│   └── grafana/                         # Datasource & dashboard dựng sẵn (auto-provisioned)
├── docs/
│   └── diagrams/                        # Sơ đồ kiến trúc pipeline (.png, .svg, .excalidraw)
├── .github/workflows/                   # CI (test & build validation) và CD (push image lên GHCR)
├── docker-compose.yml                   # Stack chính (mặc định NVIDIA GPU cho BGE-M3)
├── docker-compose.monitoring.yml        # Overlay chạy thêm Prometheus, Grafana & Redis Exporter
├── .env.example                         # Mẫu biến môi trường
└── pytest.ini                           # Cấu hình pytest mặc định trỏ vào apps/ai-engine/tests
```

Xem mô tả chi tiết luồng nghiệp vụ và kỹ thuật tại [apps/README.md](apps/README.md).

---

## Cài đặt & Khởi chạy

### Yêu cầu
- **Docker** và **Docker Compose** (hỗ trợ **NVIDIA Container Toolkit** cho dịch vụ `embeddings` chạy `bge-m3` trên GPU).
- API key của **Google Gemini** (`GEMINI_API_KEY`) để dùng tính năng gợi ý kỹ năng JD và giải thích bằng chứng.

### 1. Cấu hình biến môi trường
```bash
cp .env.example .env
```
Cập nhật các giá trị cần thiết trong `.env` (đặc biệt là `GEMINI_API_KEY` và tùy chọn `GITHUB_PERSONAL_TOKEN` để tăng giới hạn gọi GitHub API).

### 2. Khởi chạy toàn bộ hệ thống bằng Docker Compose
```bash
docker compose up -d --build
```
Docker Compose sẽ tự động khởi chạy PostgreSQL + `pgvector`, chạy migration schema, kéo mô hình `bge-m3` vào Ollama (GPU), khởi động Redis, FastAPI AI Engine, Celery Worker và đóng gói React Frontend vào Spring Boot Backend.

Để chạy kèm **giám sát Prometheus + Grafana + Redis Exporter**:
```bash
docker compose -f docker-compose.yml -f docker-compose.monitoring.yml up -d --build
```

### 3. Địa chỉ truy cập
- **Web Application (React + Spring Boot):** `http://localhost:8080` (hoặc cổng `WEB_PORT` trong `.env`)
- **Landing Page:** `http://localhost:8080/landing.html`
- **AI Engine Swagger UI (FastAPI):** `http://localhost:8001/docs`
- **AI Engine Health & Metrics:** `http://localhost:8001/health` · `http://localhost:8001/metrics`
- **PostgreSQL + pgvector:** `localhost:5433`
- **Grafana Dashboard (khi bật monitoring):** `http://localhost:3000` (mặc định `admin` / `admin`)
- **Prometheus UI (khi bật monitoring):** `http://localhost:9090`

---

## Kiểm thử

- **AI Engine (Python / pytest):**
  ```bash
  # Chạy từ thư mục gốc (đã cấu hình sẵn trong pytest.ini)
  python -m pytest -v
  ```
- **Backend Service (Spring Boot / Maven):**
  ```bash
  cd apps/backend-service
  ./mvnw test          # Trên Windows: .\mvnw.cmd test
  ```
- **Frontend (React / Node 22+):**
  ```bash
  cd apps/frontend
  npm ci
  node --test tests/*.test.mjs
  npm run build
  ```
- **Kiểm tra cấu hình Docker Compose:**
  ```bash
  docker compose config --quiet
  ```
- **Smoke Test End-to-End (khi stack đang chạy tại `http://localhost:8080`):**
  ```bash
  node apps/tests/smoke.mjs
  ```

---

## Giấy phép

Dự án được phát hành theo giấy phép **MIT** — xem chi tiết tại [LICENSE](LICENSE).
