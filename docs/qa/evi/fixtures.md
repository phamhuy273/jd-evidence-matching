# Evi QA Fixtures · Mốc E0

Ngày khóa: **13/12/2026** · Môi trường QA: `recruitment-qa` (`http://127.0.0.1:8084`) · Nền Git: `6725338`.

> Không lưu mật khẩu tài khoản, `GEMINI_API_KEY`, âm thanh thô, nội dung CV cá nhân hoặc ghi chú phỏng vấn thật trong tệp này. Các tài khoản thử nghiệm lấy thông tin đăng nhập từ cấu hình môi trường QA cục bộ.

---

## 1. Tài khoản tách quyền dùng cho kiểm thử chéo (E1–E9)

| Vai trò ký hiệu | Email | Tổ chức | User ID (QA DB) | Ghi chú |
|---|---|---|---|---|
| HR A (Tổ chức 1) | `employer1@example.test` | Code Evidence QA (`e50c9b1d-bf0a-4d6b-a7d6-e37fdfeb1a72`) | `f976adea-4eb9-4db3-8610-a6ce014103bc` | Chủ sở hữu JD nền tuyển dụng & lượt đánh giá QA |
| HR B (Tổ chức 2) | `employer2@example.test` | Independent QA Organization (`43332471-5a13-49e0-baec-1b4b9620741c`) | `94545508-a2f3-4506-8605-ca954c23af24` | Dùng kiểm tra rò rỉ dữ liệu khác tổ chức (403/404) |
| SV A (Ứng viên 1) | `evi-student1@example.test` | — | `5788a859-d606-44c3-aab6-513ccf37a3a7` | Tạo mới ở E0 qua `/api/v1/auth/register` (`Evi QA Student A`) |
| SV B (Ứng viên 2) | `evi-student2@example.test` | — | `f390ac01-2ae7-4394-b8ad-9880397557ff` | Tạo mới ở E0 qua `/api/v1/auth/register` (`Evi QA Student B`) |

---

## 2. Đường cơ sở hồi quy R01 (Trước khi thêm Evi)

Dùng tin tuyển dụng QA đang chạy trên cổng `8084`:
- `job_id`: `f3cfeb75-78d0-426f-8fe6-fe962b14a6c6` (`Frontend Flow 1797149733175`, `APPROVED`, `PUBLISHED`, `revision=3`, `organization_id=e50c9b1d-bf0a-4d6b-a7d6-e37fdfeb1a72`)
- **JD đã làm sạch:** *"Backend Java / Spring Boot xây dựng REST API theo mô hình web."* (chi tiết tiêu chí duyệt ở revision 3: `Java`, `REST API`, `Spring Boot`).
- **Kho đã lập chỉ mục dùng chung trong DB QA:** `repo_id = af52936c-aaba-4609-87ce-fd6a3919ead9`, `pipeline_version = enterprise-ast-bge-m3-v7.3:Ypd-rZApXuniUWRUu9TGf1S0imUhPTdumO4ovUZLdXg`, `15` tệp, `21` đoạn mã (`code_chunks`).
- **3 kết quả xếp hạng (`GET /api/v1/enterprise/jobs/f3cfeb75-78d0-426f-8fe6-fe962b14a6c6/results`):**
  1. `evaluation_id = 7fc455e7-ddd2-4237-aaea-8c228289ed6e`, `candidate_id = bb6d7f7e-4874-4a79-a846-119bdc02b521`, `total_score = 53.93`, `status = SUBMITTED`
  2. `evaluation_id = e2cf9b17-adbf-4a6a-86e2-78c84d0199ae`, `candidate_id = 97d0f045-dca0-4b4c-9ff2-b10817e3190f`, `total_score = 53.93`, `status = SUBMITTED`
  3. `evaluation_id = 3b7abd94-4663-4e23-8721-b82c6a2f53d1`, `candidate_id = a595aedb-c199-4290-ad65-72853ff6f50e`, `total_score = 53.93`, `status = REVIEWING`
- **SHA-256 chuẩn hóa bảng xếp hạng & Top 5 (`R01_HASH`):**
  `25b261bd5f1dc97d45173799873e65480d119f3f5057349cbfc5d119e0bba385`
- **Số lượng bản ghi DB QA lúc chốt E0:** `candidates=22`, `candidate_repositories=22`, `evaluation_results=15`, `evaluation_runs=4`.

---

## 3. Ba kho mã nguồn công khai đã khóa SHA (Xác thực HTTP 200 tại từng dòng)

### Kho 1 · Java / Spring Boot REST (`spring-guides/gs-rest-service`)
- **Commit SHA khóa cứng:** `331517b6d0d187f470523a4386d3ad915cdd5408`
- **Lý do chọn:** Kho mẫu chuẩn trong DB QA cho luồng REST đơn giản (đủ bằng chứng trong 1 tệp), có tệp test tách biệt để thử `find_symbol` / `search_code`, đồng thời vắng hoàn toàn JWT / PostgreSQL để làm mẫu ca thiếu bằng chứng.
- **Tệp & khoảng dòng đã xác minh trực tiếp (1-based):**
  - `complete/src/main/java/com/example/restservice/GreetingController.java#L15-L18` ([GitHub ↗](https://github.com/spring-guides/gs-rest-service/blob/331517b6d0d187f470523a4386d3ad915cdd5408/complete/src/main/java/com/example/restservice/GreetingController.java#L15-L18)):
    `@GetMapping("/greeting") public Greeting greeting(@RequestParam(defaultValue = "World") String name)` — kiểm chứng ở chunk `faa68bd2-ec5c-4b55-a1bd-e23dce5957e0` (`sha16=b5cf11cf760024bc`).
  - `complete/src/test/java/com/example/restservice/GreetingControllerTests.java#L17-L25` ([GitHub ↗](https://github.com/spring-guides/gs-rest-service/blob/331517b6d0d187f470523a4386d3ad915cdd5408/complete/src/test/java/com/example/restservice/GreetingControllerTests.java#L17-L25)):
    Kiểm thử `noParamGreetingShouldReturnDefaultMessage` gọi `/greeting` và assert `$.content == "Hello, World!"`.
  - `complete/src/main/java/com/example/restservice/Greeting.java#L3`: Record `public record Greeting(long id, String content) { }` (để kiểm tra tìm symbol sang DTO).
- **Ca kiểm thử ánh xạ:** `A01` (đủ nguồn tại 1 hàm), `A03` (yêu cầu JWT/PostgreSQL phải đưa vào `limitations` / thiếu bằng chứng), `E4` (hai hướng ghi chú cho `/greeting`), `E0` ca đối chứng một lượt Gemini.

### Kho 2 · Java / Spring Security + JWT (`angel-raa/spring-security-jwt-authentication-and-authorization`)
- **Commit SHA khóa cứng:** `f6670a91711b6852123fa9b98c6b81a0b3d6b7a7`
- **Lý do chọn:** Dự án Spring Boot hoàn chỉnh tách lớp rõ (`AuthenticationController` → `AuthenticationServiceImpl` → `JwtTokenService` + `JwtAuthenticationFilter` + `TokenRepository`), phù hợp để kiểm chứng Agent tự lần chuỗi gọi hàm chéo tệp (`find_symbol` / `search_code`) thay vì chỉ dừng ở endpoint.
- **Tệp & khoảng dòng đã xác minh trực tiếp (1-based):**
  - `src/main/java/com/github/angel/raa/modules/controller/AuthenticationController.java#L38-L45` ([GitHub ↗](https://github.com/angel-raa/spring-security-jwt-authentication-and-authorization/blob/f6670a91711b6852123fa9b98c6b81a0b3d6b7a7/src/main/java/com/github/angel/raa/modules/controller/AuthenticationController.java#L38-L45)):
    `@PostMapping("/login")` gọi `authenticateService.login(request)`.
  - `src/main/java/com/github/angel/raa/modules/service/implementation/AuthenticationServiceImpl.java#L68-L85`:
    `login()` xác thực qua `AuthenticationManager`, sinh JWT qua `jwtTokenService.generateToken(...)` và lưu bảng `Token`.
  - `src/main/java/com/github/angel/raa/modules/configuration/jwt/JwtTokenService.java#L29-L40` ([GitHub ↗](https://github.com/angel-raa/spring-security-jwt-authentication-and-authorization/blob/f6670a91711b6852123fa9b98c6b81a0b3d6b7a7/src/main/java/com/github/angel/raa/modules/configuration/jwt/JwtTokenService.java#L29-L40)):
    `generateToken()` cấu hình `expiration`, ký `SignatureAlgorithm.HS256` bằng `generateKey()`.
  - `src/main/java/com/github/angel/raa/modules/configuration/filter/JwtAuthenticationFilter.java#L41-L78`:
    Trích Bearer JWT, kiểm tra token hợp lệ và chưa hết hạn từ `tokenRepository` (lưu ý quan trọng để kiểm chứng ghi chú *"đổi mật khẩu/logout có thu hồi token không"*).
- **Ca kiểm thử ánh xạ:** `A02` (đọc chéo controller → service → filter), `A07` (hai hướng trả lời khác nhau cho JWT revocation), demo chuẩn bị phỏng vấn.

### Kho 3 · TypeScript / NestJS + Prisma (`phamhuy273/se347-smart-travel-planner`)
- **Commit SHA khóa cứng:** `4687be2911928ba7ac144b19081dc5839701b760`
- **Lý do chọn:** Kho TypeScript / NestJS + Prisma ORM đã có trong tập benchmark hồi quy của dự án, cho phép thử `AuthController` → `AuthService` (JWT `signAsync` + refresh token hash SHA-256 trong cookie HttpOnly), `TripsController` REST, và kiểm tra ca thiếu bằng chứng khi dùng JD Java/Spring Boot.
- **Tệp & khoảng dòng đã xác minh trực tiếp (1-based):**
  - `backend/src/modules/auth/auth.controller.ts#L56-L63` ([GitHub ↗](https://github.com/phamhuy273/se347-smart-travel-planner/blob/4687be2911928ba7ac144b19081dc5839701b760/backend/src/modules/auth/auth.controller.ts#L56-L63)):
    `@Post('login')` chuyển sang `this.authService.login(dto, res)`.
  - `backend/src/modules/auth/auth.service.ts#L194-L231` ([GitHub ↗](https://github.com/phamhuy273/se347-smart-travel-planner/blob/4687be2911928ba7ac144b19081dc5839701b760/backend/src/modules/auth/auth.service.ts#L194-L231)):
    `createSession()` gọi `this.jwtService.signAsync(payload, ...)` và lưu SHA-256 của refresh token vào `prisma.refreshToken`.
  - `backend/src/modules/trips/trips.controller.ts#L58-L82`: Các endpoint CRUD với `JwtAuthGuard` và `@CurrentUser('id')`.
  - `backend/package.json#L23-L44`: Khai báo `@nestjs/common`, `@nestjs/jwt`, `@prisma/client`, `bcrypt`.
- **Ca kiểm thử ánh xạ:** `A02` (NestJS controller → service), `A03` (thiếu Java/Spring khi đưa nhầm JD Java vào kho NestJS), `E5` (luyện tập sinh viên trên Stack TypeScript).
