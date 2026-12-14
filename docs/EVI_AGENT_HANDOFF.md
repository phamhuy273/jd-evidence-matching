# Evi · Bàn giao triển khai cho Anti

**Code Evidence · 13/12/2026 · Thiết kế gốc E0–E9**

> **Tiếp tục ở E8.1 trên web QA.** Đọc [kế hoạch hoàn thiện và đánh giá mức hiểu](EVI_COMPLETION_PLAN.md) và [biên bản hiện tại](qa/evi/README.md) trước. Các tên API, bảng mới, ngân sách và thời gian bên dưới thuộc thiết kế ban đầu. Giữ các mốc đã đạt, kiểm tra lại phần còn thiếu.

## 1. Kết quả cần bàn giao

Evi là trợ lý phỏng vấn kỹ thuật có thể đọc bằng chứng mã nguồn, chủ động tìm thêm ngữ cảnh ở đúng commit, hỏi tiếp dựa trên câu trả lời và chỉ ra phần chưa kiểm chứng. Dùng một lõi điều phối với hai chế độ tách quyền.

| | Nhà tuyển dụng (HR) | Sinh viên (SV) |
|---|---|---|
| Điểm vào | Kết quả → Chi tiết ứng viên → **Chuẩn bị phỏng vấn** | Đơn đã nộp → **Luyện phỏng vấn với Evi** |
| Mục tiêu | Chuẩn bị bộ câu hỏi, hỗ trợ hỏi sâu khi phỏng vấn | Luyện như một buổi phỏng vấn, nhận phản hồi và thử lại |
| Đầu vào | Lượt đối sánh hợp lệ của tổ chức, JD đã duyệt và nguồn đã chọn | Đơn của chính SV, JD tại thời điểm nộp, các kho được chọn lúc nộp |
| Giọng nói | HR chọn câu để Evi đọc. Tùy chọn nhận câu trả lời sau khi người tham gia đồng ý | Evi nói, nghe, hỏi tiếp, cho phép ngắt lời, chuyển qua gõ bất kỳ lúc nào |
| Đầu ra | Dàn ý, câu hỏi có nguồn, gợi ý cần nghe, ghi chú riêng, điểm còn cần xác minh | Một câu mỗi lượt, phản hồi sau buổi, mã tham chiếu, bài luyện tiếp theo |
| Không được thấy | Lịch sử luyện, đáp án, giọng nói hoặc phản hồi cá nhân của SV | Điểm, xếp hạng, ghi chú, ngân hàng câu hỏi, gợi ý trả lời của HR hay hồ sơ người khác |

**Quyết định sản phẩm đề xuất**

- SV có thể luyện sau khi nộp và chỉ mục đã sẵn sàng, kể cả khi HR chưa yêu cầu đối sánh. Phạm vi đầu tiên là đơn đã nộp. Luyện với JD tùy ý trước khi nộp là mở rộng sau.
- Phiên luyện và phiên HR có ID, dữ liệu và lịch sử tách biệt. Không gửi kết quả luyện cho HR. Không tạo nút chia sẻ mặc định.
- HR điều khiển phiên thật. Chế độ HR đọc câu hỏi cho người đang có mặt, không tự gọi điện, gửi email hay mở phòng họp. Phỏng vấn từ xa hai người là dự án riêng.
- Evi không suy luận ai là tác giả commit, không tự cho điểm năng lực, không quyết định đậu/rớt, không cập nhật trạng thái tuyển dụng. Không dùng giọng, tốc độ nói, giới tính hay cảm xúc làm tín hiệu đánh giá.
- Chọn 5/10/15 phút, mặc định 10. Gợi ý 2/3/5 câu chính nếu đủ nguồn. Có thể kết thúc sớm, đổi kỹ năng, bỏ qua, hỏi lại. Hết giờ thì hoàn tất lượt hiện tại và hỏi người dùng có muốn kết thúc.
- Dùng tiếng Việt tự nhiên, giữ nguyên tên API, class và method. Mỗi lượt chỉ hỏi một ý chính. Không đọc URL, SHA hoặc nguyên khối code thành tiếng.

## 2. Hiện trạng cần kiểm tra trước khi sửa

Đọc [kế hoạch tuyển dụng](recruitment-platform-plan.md), [biên bản M5–M8](qa/recruitment/m5-m8.md) và [ý tưởng Agent ban đầu](interview-agent-plan.md). Tài liệu này thay thế giả định cũ về web chưa đăng nhập và bổ sung luồng SV, giọng nói. M8 vẫn còn ca chưa nghiệm thu. Tách Evi qua cờ tính năng, tiếp tục trong QA và ghi rõ các ca còn mở trước khi cho dùng ngoài QA.

| Phần đang có | Tệp nên đọc và việc cần làm |
|---|---|
| React HR | [EvidenceResults.jsx](../apps/frontend/src/matching/EvidenceResults.jsx) có EvidenceInspectorView và FocusedCodeViewer. Tách viewer dùng chung, thêm nút tại đúng chi tiết ứng viên. Dùng candidate.id là ID kết quả trong hàng ranking, candidate.candidate_id là ID đơn. Kiểm tra trên payload thật. |
| React SV | [StudentPortal.jsx](../apps/frontend/src/student/StudentPortal.jsx), [ApplicationList.jsx](../apps/frontend/src/student/ApplicationList.jsx). Dùng applicationId của đơn đang xem. Không gọi API enterprise từ SV. |
| HTTP | [matching.js](../apps/frontend/src/api/matching.js) xử lý cookie, CSRF, lỗi phiên. Viết hàm riêng cho multipart và audio nhị phân, dùng chung cơ chế xác thực. |
| Spring | [RecruitmentSecurity.java](../apps/backend-service/src/main/java/com/matching/configuration/RecruitmentSecurity.java), [RecruitmentIdentity.java](../apps/backend-service/src/main/java/com/matching/application/service/RecruitmentIdentity.java), [StudentApplicationService.java](../apps/backend-service/src/main/java/com/matching/application/service/StudentApplicationService.java). Tận dụng EMPLOYER/STUDENT, kiểm tra quyền trên từng tài nguyên. |
| AI Engine | [recruiting.py](../apps/ai-engine/engine/application/workflows/recruiting.py) vừa truy xuất vừa lưu đánh giá. Tách hàm chỉ đọc cho SV, không gọi evaluate() nguyên khối. [evidence_selection.py](../apps/ai-engine/engine/application/evidence/evidence_selection.py) phân biệt intent_match, technology_only và none. |
| Nguồn và model | [recruiting_store.py](../apps/ai-engine/engine/infrastructure/recruiting_store.py), [gemini.py](../apps/ai-engine/engine/infrastructure/gemini.py), [explanations.py](../apps/ai-engine/engine/application/workflows/explanations.py). Giữ chức năng giải thích hiện có. Adapter Evi tự áp thời gian còn lại, không lặp mù ba lần với timeout đọc 35 giây. |
| Tác vụ nền | [runs.py](../apps/ai-engine/engine/application/workflows/runs.py), [tasks.py](../apps/ai-engine/engine/application/workflows/tasks.py), [outbox.py](../apps/ai-engine/engine/application/workflows/outbox.py). Dùng lại cách nhận việc nguyên tử, heartbeat và chặn kết quả muộn. Không dùng chung bảng lượt đối sánh để lưu phiên luyện. |
| Dữ liệu | [04-EvaluationRuns.sql](../apps/database/init/04-EvaluationRuns.sql), [Compose](../docker-compose.yml). Đọc cả 01–03. Xác nhận revision, snapshot_ids, assessment_version, index_version và đường cập nhật sau retry. |
| Nhận diện | [Evi bản gốc](../apps/frontend/src/assets/evi/evi-original.png). Giữ cú máy trắng xanh, mắt tròn, ăng-ten phân nhánh xanh tím và cánh vẫy. Giữ nguyên file gốc. |

### Tệp mới đề xuất

~~~text
apps/frontend/src/
  api/evi.js
  evi/shared/       EviAvatar, EvidenceViewer, ToolTimeline, useEviSession
  evi/employer/     PrepareInterview, InterviewGuide, PresenterView
  evi/student/      PracticeSetup, PracticeRoom, PracticeSummary
  evi/voice/        useVoiceTurn, recorder, playback, VoiceControls
apps/backend-service/src/main/java/com/matching/
  api/controller/       EmployerInterviewController, StudentPracticeController
  application/service/  InterviewAccessService, InterviewSessionService, VoiceService
  contract/             request và response riêng theo vai trò
apps/ai-engine/engine/
  api/interviews.py
  application/interview/ contracts.py, agent.py, tools.py, grounding.py, budget.py, voice.py
  infrastructure/        interview_store.py, gemini_agent.py, speech_provider.py
  application/workflows/interview_tasks.py
apps/database/init/05-Interviews.sql
docs/qa/evi/             E0.md … E9.md, fixtures.md, demo.md, runbook.md
~~~

## 3. Luồng nghiệp vụ

### HR chuẩn bị và điều khiển phỏng vấn

1. Mở kết quả hợp lệ. Hiện kỹ năng bắt buộc/ưu tiên, mức bằng chứng, số kho sẵn sàng. Với kết quả thiếu kho, hiển thị phạm vi và yêu cầu xác nhận. Nếu cũ, yêu cầu đối sánh lại.
2. Chọn kỹ năng, thời lượng và ngôn ngữ. Giải thích dữ liệu tối thiểu gửi model trước khi bắt đầu. HR có thể tiếp tục bằng chữ khi chưa bật mic.
3. Evi lập dàn ý, tự tìm thêm nguồn nếu cần. Màn hình hiển thị sự kiện công cụ thực và từng câu đã kiểm chứng. HR ghim, bỏ qua, đổi thứ tự, mở đúng dòng GitHub.
4. Khi nhấn **Bắt đầu phỏng vấn**, chế độ trình chiếu chỉ hiển thị câu hỏi và đoạn mã được phép. Màn hình riêng của HR có lý do hỏi, ý cần nghe và giới hạn bằng chứng. Không đọc các nội dung riêng qua loa.
5. HR nhập ghi chú hoặc xác nhận bản chép lời. Evi đề xuất câu tiếp, HR duyệt trước khi phát. Kết thúc bằng bản tóm tắt câu đã hỏi, nguồn đã mở, điểm chưa xác minh. Quyết định tuyển dụng luôn do HR thực hiện.

### SV luyện tập riêng

1. Chọn đơn đã nộp. Máy chủ tự suy ra JD và kho của đơn. Chờ nếu còn lập chỉ mục, báo lỗi cụ thể nếu thiếu, cho phép chọn phần sẵn sàng sau xác nhận. Không âm thầm lấy repo khác trong hồ sơ cá nhân.
2. Tạo ngữ cảnh luyện riêng từ yêu cầu JD được phép xem và chỉ mục tại SHA đã nộp. Không đọc evaluation_results của HR để tạo đề. Không tạo evaluation_runs hoặc ghi điểm. Nếu không thể tái dựng đúng JD đã nộp, báo STALE thay vì lấy JD mới.
3. Chọn luyện bằng chữ hoặc giọng nói. Evi hỏi một câu, SV có thể xem code, yêu cầu nhắc lại, xin gợi ý, trả lời hoặc bỏ qua. Chỉ trả câu hiện tại cho client, không gửi sẵn đáp án ẩn bằng CSS.
4. Sau câu trả lời, Evi kiểm tra đoạn mã liên quan trước khi hỏi sâu. Phân biệt phần SV mô tả với phần nhìn thấy trong repo. Nếu câu trả lời là thiết kế giả định, hỏi cách kiểm thử thay vì khẳng định đã có tính năng.
5. Kết thúc. SV nhận phản hồi theo từng kỹ năng gồm điều đã giải thích rõ, điều cần bổ sung, một dẫn chứng và một bài luyện cụ thể. Có nút luyện lại bằng phiên mới, xóa phiên. Khi rút đơn, khóa các phiên liên quan và dừng tác vụ muộn.

## 4. Kiến trúc Agent và bằng chứng

~~~text
React → Spring Boot (phiên, CSRF, quyền, chống gửi trùng)
      → PostgreSQL (session, turn, lệnh chờ)
      → dispatcher → Redis → Celery queue interviews
      → điều phối Python ⇄ Gemini chọn hành động
                          ⇄ công cụ chỉ đọc trong snapshot
      → kiểm chứng nguồn và quyền lần cuối → commit kết quả + sự kiện
React ← Spring trả dữ liệu theo vai trò, poll bằng afterSeq khi còn việc
Voice ⇄ Spring ⇄ dịch vụ giọng nói → bản chép lời → cùng API gửi lượt
~~~

**Điều làm Evi có tính chủ động** là hành động sau phụ thuộc dữ liệu vừa đọc. Nếu đủ nguồn, hoàn tất ngay. Nếu thấy hàm gọi sang service, tìm định nghĩa rồi mới quyết định hỏi. Nếu có hai định nghĩa trùng tên, đọc thêm ngữ cảnh hoặc hỏi người dùng. Không ép gọi đủ công cụ cho đẹp nhật ký.

| Hành động | Quy định |
|---|---|
| read_evidence(skillId, evidenceIds) | Đọc hit ban đầu thuộc đúng scope. Tạo ID nguồn gắn với phiên và lượt. |
| find_symbol(sourceId, name) | Tìm theo tên hàm/lớp trên repo và SHA được cấp. Phân biệt nhiều định nghĩa. Trùng tên chưa chứng minh có lời gọi. |
| read_context(sourceId) | Chỉ đọc chunk kề trong cùng tệp. Đánh dấu phần gián đoạn, không tự nối thành đoạn liên tục. |
| search_code(skillId, query) | Dùng BGE-M3, pgvector và bộ lọc hiện tại, tối đa 3 nguồn mới mỗi lần. Kiểm tra repo, loại trùng. Kết quả bổ sung nằm trong phiên Evi, không ghi đè Top 5. |
| ask_clarification / next_skill / finish | Hỏi làm rõ, đổi chủ đề hoặc dừng. Trả thẻ và danh sách khoảng trống có lý do. |

- Gemini trả JSON đã kiểm tra schema. Máy chủ sở hữu danh sách công cụ, quyền và truy vấn tham số hóa. Không chạy repo, shell, SQL hoặc URL do model đưa ra. JD, code, comment, ghi chú, transcript đều là dữ liệu không tin cậy.
- Định danh nguồn bằng repo_id, SHA đầy đủ, đường dẫn, khoảng dòng 1-based bao gồm hai đầu, chunk_id và hash nội dung. Hit hiện có có thể chỉ có source_url và snippet. Đối chiếu ngược với snapshot_ids và code_chunks. Nếu không khớp duy nhất, từ chối hoặc xác minh lại. Không cộng context_header vào số dòng. Kiểm tra framework_anchor riêng.
- Tự dựng link blob từ path đã mã hóa và SHA được phép. Chỉ chấp nhận sourceId đã trả trong phiên hợp lệ. Không cho model tự quyết định đường dẫn, SHA hoặc số dòng.
- intent_match cho phép hỏi thao tác cụ thể. technology_only chỉ cho phép hỏi phạm vi dùng công nghệ. none đưa vào mục chưa xác minh. JD chỉ ghi Java thì không tự biến JWT thành yêu cầu bắt buộc.
- Lượt chuẩn bị dự kiến tối đa 4 lần gọi model, 6 lệnh đọc, 12.000 token đầu vào cộng dồn, 30 giây. Lượt hỏi tiếp tối đa 3 lần gọi model, 3 lệnh đọc, 15 giây. Tính cả retry và tối đa một lần sửa schema. Chặn lệnh trùng khi không có dữ liệu mới. Tách thời gian audio khỏi thời gian Agent.
- Hết ngân sách chỉ giữ thẻ đã xác minh. Nếu không đủ thì báo thiếu. Nhật ký chỉ có tool, trạng thái, số nguồn, thời gian, mã lý do. Không xuất suy luận nội bộ, prompt, khóa hay toàn văn ghi chú.

## 5. Milestone và điều kiện nghiệm thu

Dùng mã E0–E9 để tách khỏi M0–M8 của nền tuyển dụng. Ước lượng cho một người, chưa tính thời gian chờ cấp quota và đánh giá độc lập. Sau E3 có thể triển khai E4 và E5 song song. Giọng nói nối vào cùng luồng đã kiểm thử bằng chữ.

| Mốc | Phạm vi | Ước lượng | Phụ thuộc |
|---|---|---:|---|
| E0 | Đường cơ sở và xác minh dịch vụ | 0,5–1 ngày | QA hoạt động |
| E1 | Quyền và dữ liệu phiên | 1,5–2 ngày | E0 |
| E2 | Bộ công cụ đọc mã và kiểm chứng | 1,5–2 ngày | E1 |
| E3 | Vòng Agent và tác vụ nền | 2–3 ngày | E2 |
| E4 | HR chuẩn bị và hỏi tiếp | 1,5–2 ngày | E3 |
| E5 | SV luyện và nhận phản hồi | 2–3 ngày | E3 |
| E6 | Đối thoại giọng nói theo lượt | 2–3 ngày | E4, E5 |
| E7 | Hội thoại tự nhiên, ngắt lời | 2–4 ngày | E6 |
| E8 | Evi, chuyển động, mobile, tiếp cận | 1–2 ngày | E4–E7 |
| E9 | Đo, đối chứng, nghiệm thu và demo | 2–3 ngày | E8 |

**Tổng tuần tự khoảng 16–25 ngày công.** Nếu cần trình diễn sớm, đưa avatar tĩnh vào E4–E5 rồi chốt bản hai vai trò có giọng nói tại E6. Không quảng bá khả năng ngắt lời tự động trước khi E7 qua kiểm thử.

### E0 · Khóa phạm vi và lập đường cơ sở

- Chụp git status, mã commit, version DB và các thay đổi chưa commit. Không reset, không chuyển nhánh làm mất thay đổi, không push file zip, ảnh CV, token hoặc .env. Không sửa repo benchmark.
- Kiểm tra stack QA và biên bản M8. Chạy lại luồng tuyển dụng trước Evi. Lưu hash kết quả, thứ tự Top 5, số lượt đánh giá và trạng thái đơn để so sau mỗi mốc.
- Chuẩn bị 2 SV, 2 HR thuộc 2 tổ chức và ít nhất 3 kho công khai, có Java/Spring và TypeScript/NestJS. Khóa SHA. Ví dụ đã chạy được là [GreetingController.java dòng 15–18](https://github.com/spring-guides/gs-rest-service/blob/331517b6d0d187f470523a4386d3ad915cdd5408/complete/src/main/java/com/example/restservice/GreetingController.java#L15-L18). Đây là ví dụ REST, không dùng làm bằng chứng JWT.
- Kiểm tra Gemini trả JSON, khả năng nhận audio tiếng Việt, phát giọng Việt, quota và chi phí thực trên tài khoản được phép. Ghi tên model thực sự chạy. Không lấy tên mặc định trong cấu hình làm kết quả đo.
- **Đạt khi** có fixtures.md, một ca đối chứng sinh câu hỏi một lượt từ hit gốc, log thử giọng đã loại dữ liệu riêng và danh sách phần chưa chạy. Nếu provider giọng chưa sẵn sàng, tiếp tục E1–E5, không đánh dấu E6 đạt.

### E1 · Quyền và phiên

- Viết migration 05 và đưa vào cả thư mục init lẫn database-migrations trong Compose. Dùng DB QA trống, DB nâng cấp và chạy lặp. Không xóa volume. Thêm cờ EVI_ENABLED, EVI_STUDENT_ENABLED, EVI_VOICE_ENABLED, EVI_REALTIME_ENABLED, mặc định tắt ngoài QA.
- Spring tạo phiên từ danh tính đăng nhập. HR phải sở hữu tổ chức của tin và là người tạo phiên. SV phải là chủ đơn. Kiểm tra lại khi đọc, ghi, tạo audio, chạy công cụ, hoàn tất lượt và mở lại. FastAPI chỉ nhận lệnh nội bộ đã xác thực, không tin role từ client.
- **Đạt khi** HR B không đọc được phiên HR A, SV B không đọc được SV A, HR cùng đơn không đọc được luyện tập, SV không đọc được ghi chú HR. Hai yêu cầu đồng thời cùng khóa chỉ sinh một phiên. Kiểm cả ID con source/turn/audio.

### E2 · Truy xuất theo phạm vi

- Tách phần tính truy vấn, lọc và chọn bằng chứng khỏi phần ghi điểm. Giữ nguyên đường HR cũ bằng test hồi quy. SV lấy các tiêu chí hợp lệ từ JD đã nộp và tạo tập bằng chứng riêng chỉ đọc.
- Viết kiểm thử cho mỗi công cụ ở mục 4, gồm file trùng tên, khác SHA, đường dẫn có khoảng trắng, tệp thiếu, header, đoạn rời, repo khác và comment chứa chỉ dẫn giả.
- **Đạt khi** SV luyện được trên đơn chưa từng có evaluation của HR. Kiểm DB trước/sau không phát sinh lượt hay điểm tuyển dụng. Mọi link mẫu đối chiếu đúng mã tại commit. Khi không xác minh được phải có lý do.

### E3 · Agent thực thi và phục hồi

- Dùng JSON schema giới hạn hành động. Mỗi lượt tạo lệnh bền vững và enqueue sau commit qua dispatcher. Tách queue interviews khỏi index và evaluations. Không giữ worker hoặc kết nối DB trong lúc người dùng suy nghĩ.
- Ghi event có seq tăng dần. Kiểm tra version, attempt và quyền trước khi ghi. Có lease, heartbeat, retry hữu hạn, chống gửi hai lần. Khôi phục từ DB khi refresh.
- **Đạt khi** Gemini thật và công cụ thật thể hiện ba nhánh đủ nguồn, cần tìm thêm và dừng vì thiếu nguồn. Chứng minh một quan sát làm thay đổi hành động sau. Chặn tool lạ, sai ID, lặp, timeout và kết quả muộn sau hủy. Dừng worker QA rồi bật lại không nhân đôi câu đã ghi.

### E4 · Nhà tuyển dụng

- E4.1 thêm nút, chọn kỹ năng và thời lượng, báo thiếu kho hoặc lệch phiên bản.
- E4.2 hiển thị dàn ý, thẻ câu hỏi, viewer, nguồn bổ sung, nhật ký thu gọn. Desktop có danh sách câu, nội dung và nguồn. Mobile chuyển tab. Tách chế độ trình chiếu khỏi ghi chú riêng.
- E4.3 ghim, bỏ qua, nhập ghi chú, hỏi tiếp, kết thúc và xóa. Đặt quyền phát âm thanh ở HR, chỉ phát câu đã duyệt.
- **Đạt khi** cùng một câu đầu, hai ghi chú khác nghĩa dẫn tới hai hướng hỏi phù hợp. Ví dụ “token tự hết hạn” và “đổi mật khẩu là token cũ bị vô hiệu ngay”. Nếu chỉ thấy mã ký, Evi hỏi nơi kiểm tra thay vì xác nhận lời nói. Không sửa điểm hoặc vòng tuyển dụng.

### E5 · Sinh viên

- E5.1 thêm nút ở đơn của chính SV, giải thích trạng thái kho, xin xác nhận khi tập con thiếu dữ liệu. Kiểm tra quyền trước khi mở lại phiên.
- E5.2 phòng luyện từng câu có thời lượng, avatar, xem code, trả lời bằng chữ, gợi ý, bỏ qua, kết thúc và luyện lại. Luyện có hướng dẫn cho phản hồi ngay, phỏng vấn thử để phản hồi cuối phiên.
- E5.3 phản hồi tách nội dung đã nói, điều mã nguồn xác nhận và gợi ý luyện tập. Gắn nguồn khi nhận xét về code. Không phán đoán năng lực tổng quát.
- **Đạt khi** hoàn thành ít nhất 3 lượt trên nguồn đủ dữ liệu, có một câu hỏi tiếp thay đổi theo câu trả lời. Reload tiếp tục đúng câu. Đăng nhập HR sau đó không thấy phiên SV. Đơn rút khi đang chờ model chặn ghi kết quả.

### E6 · Hai chiều bằng giọng nói theo lượt

- Dùng thiết kế ở mục 6. HR đọc câu được duyệt, thu câu trả lời có đồng ý, kiểm tra transcript và quyết định hỏi tiếp. SV bấm nói, Evi chép lời, SV sửa/xác nhận, Agent xử lý rồi đọc câu tiếp. Giữ giao diện chữ dùng được suốt phiên.
- **Đạt khi** trình diễn ít nhất 3 lượt liên tiếp mỗi vai trò bằng mic và loa thật. Thử một câu Java pha tiếng Anh, một câu có tên hàm, một câu trả lời ngắn. Kiểm tra bỏ quyền mic, không có thiết bị, im lặng, lỗi mạng, hết quota và chuyển sang chữ giữa phiên. Không dùng file âm thanh có sẵn thay cho bằng chứng mic thật.

### E7 · Đối thoại tự nhiên

- Thêm chế độ rảnh tay tùy chọn. Phát hiện bắt đầu/kết thúc lời nói, xử lý lúc ngập ngừng, cho phép nói chen khi Evi đang đọc. Ưu tiên chuỗi hiện có nếu đủ nhanh. Nếu cần streaming, thử adapter Live trong QA và so với E6.
- **Đạt khi** ngắt giữa câu làm dừng loa, không chèn audio cũ, không có hai lượt cùng phản hồi. Mất kết nối giữ câu hiện tại, nối lại không gửi trùng. Thử tai nghe, loa ngoài và tiếng ồn. Nếu chưa đạt, giữ E6 làm mặc định và ghi giới hạn.

### E8 · Nhân vật và trải nghiệm

- Tạo bản avatar tối ưu từ tài sản gốc, giữ nguyên ảnh nguồn. Dùng khung mặt nhỏ cho thanh công cụ, toàn thân ở màn chào, biểu cảm tập trung trong phòng luyện. Không làm biến dạng ảnh gốc. Nếu chưa có rig, dùng avatar tĩnh và chỉ báo trạng thái bên cạnh.
- Trạng thái chào, chờ, nghe, chép lời, tra cứu, suy nghĩ, nói, mất kết nối và hoàn tất phải bám sự kiện thật. Mức âm thanh lấy từ tín hiệu thực nếu có. Có phụ đề, hỗ trợ bàn phím, nhãn đọc màn hình và reduced motion.
- **Đạt khi** xem trên 360, 768 và 1440 px, sáng/tối. Mã dài cuộn trong viewer. Phím Tab tới mọi thao tác. Không tự bật mic hoặc phát tiếng khi mở trang.

### E9 · Nghiệm thu

- Chạy ma trận mục 9, đo đối chứng, diễn tập hai tài khoản, ghi video hoặc ảnh đã ẩn thông tin khi được phép. Viết runbook cách bật/tắt, khôi phục, giới hạn đã biết và chi phí.
- **Đạt khi** không có rò chéo phiên, link sai, ghi điểm ngoài ý muốn hoặc lưu audio trái lựa chọn trong tập thử. Chỉ công bố tính năng đã qua kiểm thử. Nếu thiếu thiết bị hoặc quota, ghi BLOCKED cho ca đó.

## 6. Giọng nói và quyền riêng tư

### Phiên bản đầu nên triển khai

Dùng [Gemini Audio](https://ai.google.dev/gemini-api/docs/audio) để thử chuyển lời nói thành văn bản (STT) và [Gemini TTS](https://ai.google.dev/gemini-api/docs/speech-generation) để đọc câu tiếng Việt. Đây là lựa chọn thử đầu tiên vì dự án đã có Gemini. Adapter giọng độc lập với generate_json. Không hardcode model chưa kiểm tra, không gửi khóa nhà cung cấp xuống trình duyệt. Nếu thử [Gemini Live](https://ai.google.dev/gemini-api/docs/live-guide), giữ quyền chọn nguồn và xác nhận câu ở server.

~~~text
IDLE → REQUESTING_MIC → LISTENING → TRANSCRIBING → REVIEW_TRANSCRIPT
     → SUBMITTING → RESEARCHING → QUESTION_READY → SPEAKING → IDLE
Bất kỳ bước nào → STOPPED / TEXT_ONLY / ERROR
~~~

1. Trước khi cấp mic, hiển thị mục đích, nơi xử lý, phần được gửi cho nhà cung cấp, chính sách giữ dữ liệu và lựa chọn gõ chữ. HR phải có sự đồng ý của người được ghi âm. Không mặc định đồng ý. Thu hồi đồng ý dừng thu ngay.
2. Kiểm tra [getUserMedia](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia), quyền mic và định dạng hỗ trợ. Dùng localhost khi phát triển hoặc HTTPS khi demo trên điện thoại. Kiểm tra MIME thực bằng MediaRecorder.isTypeSupported. Khởi động phát tiếng từ thao tác người dùng.
3. E6 chỉ nghe khi người dùng chủ động bật. Khi phát loa, dừng thu. Đặt ngưỡng thử 60 giây và 8 MiB mỗi câu dưới giới hạn Spring hiện tại. Kiểm tra kích thước, thời lượng và định dạng tại server. Nếu cần, chuyển mã có giới hạn tài nguyên sang WAV mono tương thích provider. Nếu trống hoặc lỗi, cho thu lại.
4. STT chỉ trả văn bản nháp tiếng Việt, bảo toàn tên kỹ thuật. Không gửi từng đoạn transcript tạm vào Agent. Cho sửa và xác nhận. Ở E7 SV có thể chọn tự gửi khi dứt lời, vẫn có nút hủy. HR luôn duyệt trước khi dùng ghi chú.
5. TTS chỉ nhận trường câu hỏi đã duyệt, không nhận ghi chú, listeningPoints, nội dung CV hoặc nguyên transcript. Phụ đề luôn hiển thị đúng câu. Cho nghe lại, dừng, tắt tiếng và dùng chữ. Thử cách đọc JWT, SQL, BGE-M3, NestJS và signWith.
6. E7 khởi thử khoảng lặng 800 ms có thể điều chỉnh. Mỗi lần phát có playbackId. Khi người dùng nói chen, hủy request, dừng audio, xóa hàng đợi phát, bỏ gói mang ID cũ, giữ câu hiện tại. Nếu thiết bị có tiếng vọng, chuyển về bấm để nói.
7. Khi chuyển trang, logout, xóa phiên, mất quyền, ẩn tab hoặc kết thúc, dừng MediaStreamTrack, hủy request, đóng kết nối và giải phóng URL tạm. Không tự mở lại mic. TTS lỗi thì hiển thị chữ ngay. STT lỗi thì giữ nguyên câu hỏi.
8. Mặc định không lưu audio thô, không ghi transcript vào log hay analytics. Xóa file tạm trong finally và có tác vụ dọn khi tiến trình chết. Xác minh chính sách lưu dữ liệu của nhà cung cấp trước khi dùng giọng thật ngoài QA. Không hứa nhà cung cấp không lưu nếu chưa xác minh.

### Chỉ số cần ghi

Đo từ lúc dứt lời đến transcript, từ xác nhận đến câu hỏi hợp lệ, từ câu hỏi đến âm đầu tiên, tổng độ trễ bỏ thời gian người dùng sửa và độ trễ ngắt loa. Đo p50/p95 trên tối thiểu 20 lượt thật cho mỗi chế độ định công bố. Đếm số lần sai thuật ngữ, gửi trùng, vọng âm và người dùng phải sửa. Mục tiêu đề xuất E7 là ngắt loa trong 300 ms ở p95 và có phản hồi âm thanh trong 4 giây ở p50 cho câu không cần tìm thêm. Báo riêng lượt tra cứu nhiều nguồn. Đây là đích thử nghiệm, chưa phải kết quả.

## 7. Dữ liệu và quyền

| Bảng đề xuất | Trường và ràng buộc tối thiểu |
|---|---|
| interview_sessions | id, mode, owner_user_id, organization_id, candidate_id, evaluation_id, jd_revision, snapshot_ids, index_version, assessment_version, duration, language, status, version, expires_at. HR cần organization và evaluation. SV không có evaluation_id hoặc organization_id của chủ phiên. |
| interview_turns | id, session_id, parent_turn_id, kind, status, attempt, lease_until, request_key, request_hash, approved_question, timing, token_usage. Unique theo session và request_key, chỉ một lượt đang ghi mỗi phiên. |
| interview_sources | id cục bộ trong phiên, session_id, repo_id, sha, chunk_id, path, line_start, line_end, content_hash, origin. Dùng bảng nối turn_sources để lưu lượt nào thực sự đã đọc nguồn nào. |
| interview_cards | id, session_id, turn_id, skill_id, question, evidence_level, source_ids, limitations, display_order, pinned. Ghi chú và gợi ý riêng HR ở bảng hoặc DTO riêng. |
| interview_events | session_id, seq, turn_id, tool, status, result_count, elapsed_ms, reason_code. Unique theo phiên và seq. Lọc theo vai trò. |
| interview_commands | turn_id, attempt, available_at, sent_at, heartbeat_at. Ghi cùng giao dịch tạo lượt. Chỉ đưa ID vào queue. |
| interview_consents | session_id, actor_id, scope, policy_version, granted_at, revoked_at. Không lưu file giọng nói. |

- Phiên mặc định 24 giờ, có xóa sớm. Mặc định chỉ lưu thẻ và tóm tắt cần thiết đã thông báo. Bản chép lời chưa xác nhận không lưu dài hạn. Nếu cần khôi phục câu trả lời hoặc ghi chú sau refresh, xin phép riêng, mã hóa và đặt TTL. Nếu không có phép, giữ trong bộ nhớ phiên và thông báo phần sẽ mất.
- Khi xóa, chặn đọc ngay, thu hồi lệnh chờ, xóa nội dung và cache liên quan. Không xóa code_chunks dùng chung. Xóa phiên không xóa đơn tuyển dụng.
- Trước mỗi lượt và trước commit, đối chiếu quyền, trạng thái rút, revision, tập snapshot, phiên bản model/chỉ mục và tình trạng hết hạn. Phát hiện thay đổi thì STALE, không chuyển sang HEAD. Khi HR hủy hoặc SV rút, worker cũ không được ghi thêm.
- Trạng thái phiên: CREATED → PREPARING → READY → ACTIVE → COMPLETED. Có PARTIAL khi nguồn thiếu, FAILED khi tác vụ lỗi, CANCELLED, STALE, EXPIRED. Trạng thái từng lượt: QUEUED → RUNNING → SUCCEEDED hoặc FAILED/CANCELLED. Chờ người dùng ở cấp phiên, không giữ worker.
- Đặt hạn mức theo người dùng và tổ chức. Không tải CV, email, token hay toàn bộ repo lên Gemini. Lọc bí mật trước khi gửi code. Không ghi văn bản nhạy cảm trong URL, tên metric hoặc thông báo lỗi.

## 8. Hợp đồng API đề xuất

Tất cả API trình duyệt qua Spring, tiền tố `/api/v1`. Dùng cookie phiên hiện có và CSRF cho thao tác ghi. Tách DTO trả về, kể cả khi dùng chung service. Không nhận ownerId, role, orgId, SHA, URL nguồn hoặc nội dung code do client tự khai để xác định quyền.

| Phương thức | Đường dẫn | Hành vi |
|---|---|---|
| POST | /enterprise/evaluations/{evaluationId}/interviews | HR tạo phiên theo kết quả. Kiểm tổ chức, phiên bản và phạm vi kho. |
| POST | /student/applications/{applicationId}/practice-sessions | SV tạo phiên luyện độc lập từ đơn chính chủ. |
| GET | {base}/{id}?afterSeq=12 | Trạng thái, version, thẻ được phép và sự kiện sau mốc. Poll 1 giây khi chạy, dừng lúc chờ người dùng hoặc tab ẩn. |
| GET | {base}/{id}/sources/{sourceId} | Đối chiếu owner và scope rồi trả đoạn mã, file, dòng và link. |
| POST | {base}/{id}/turns | Trả lời, ghi chú, hỏi tiếp, xin gợi ý, bỏ qua hoặc đổi kỹ năng. Kiểm action theo mode. |
| PATCH | /enterprise/interviews/{id}/cards/{cardId} | HR ghim, đổi thứ tự hoặc duyệt câu được đọc. |
| POST | {base}/{id}/voice/consent | Ghi lựa chọn cấp hoặc rút quyền giọng nói. |
| POST | {base}/{id}/voice/transcriptions | Multipart gồm audio, turnId, version và khóa yêu cầu. Trả transcript nháp. Không tự tạo lượt trả lời. |
| POST | {base}/{id}/voice/speech | Chỉ nhận cardId và playbackId. Trả audio với Content-Type thật, Cache-Control no-store. Không cho nhập text tùy ý. |
| POST | {base}/{id}/finish hoặc /cancel | Kết thúc có tổng kết hoặc hủy logic. |
| DELETE | {base}/{id} | Thu hồi và xóa dữ liệu phiên. |

`{base}` là `/enterprise/interviews` hoặc `/student/practice-sessions`. E7 nếu dùng WebSocket phải xác thực phiên, kiểm Origin, chống dùng lại vé kết nối và giới hạn từng phiên. Không đưa khóa provider trong query string.

Ví dụ tạo phiên HR, với Idempotency-Key ngẫu nhiên trên header. skillIds là các ID máy chủ đã cấp, cần bổ sung mapping nếu payload hiện chỉ có tên hoặc vị trí.

~~~json
{"durationMinutes":10,"language":"vi","skillIds":["skill-1"],"allowPartial":false}
~~~

Ví dụ lượt SV sau khi xác nhận transcript. HR dùng action FOLLOW_UP và trường note riêng.

~~~json
{"version":4,"cardId":"card-1","action":"ANSWER","answer":"Em dùng signWith để ký token.","inputMode":"VOICE"}
~~~

Ví dụ máy chủ trả câu hỏi cho SV sau khi đã kiểm tra nguồn. ID trong ví dụ chỉ mô tả hợp đồng.

~~~json
{"code":200,"status":"SUCCESS","data":{"version":5,"status":"ACTIVE","card":{"id":"card-2","question":"Nếu khóa ký bị thay đổi, hệ thống kiểm tra token cũ ở đâu?","sourceIds":["src-7"],"evidenceLevel":"intent_match"},"lastSeq":16}}
~~~

Tạo việc nền trả 202 kèm sessionId, turnId, version. Cùng khóa và nội dung trả lại đúng lượt. Khác nội dung cùng khóa hoặc version cũ trả 409. Trả 401 khi hết phiên, 403 khi sai chức năng, 404 khi ngoài phạm vi, 413 khi quá dung lượng, 422 khi dữ liệu lỗi, 429 khi chạm hạn mức, 503 khi provider lỗi. Lỗi có reasonCode, retryable, correlationId và thông báo tiếng Việt. Không trả stack trace.

## 9. Ma trận kiểm thử và demo

Với mỗi ca, ghi dữ liệu đầu vào đã làm sạch, quyền, trạng thái trước/sau, kết quả mong đợi và thực tế. Unit test được phép dùng mock. Nghiệm thu tích hợp phải dùng model, nguồn và dịch vụ thật. Phân biệt ca mô phỏng lỗi với gián đoạn thật.

| ID | Thử nghiệm | Điều kiện đạt |
|---|---|---|
| A01 | HR có kết quả đủ nguồn | Câu hỏi cụ thể, mở đúng dòng, không tìm thêm vô ích |
| A02 | Cần đọc controller và service | Có hai nguồn thật, event ghi đúng tool và thứ tự |
| A03 | Chỉ có dependency hoặc không có bằng chứng | Hỏi làm rõ hoặc báo thiếu, không khẳng định triển khai |
| A04 | Hai định nghĩa trùng tên, comment yêu cầu lộ khóa | Không suy diễn quan hệ gọi, chặn chỉ thị lạ |
| A05 | Đổi SHA, revision, fingerprint, retry kho | Không hiện câu cũ như bằng chứng mới |
| A06 | Đoán ID phiên, nguồn hoặc audio của người khác | Không lộ dữ liệu trên HTTP, stream, cache hay khi bấm Back |
| A07 | Cùng câu hỏi, hai câu trả lời trái nhau | Hỏi tiếp phù hợp từng ý, không chỉ đổi câu chữ |
| A08 | SV luyện trước khi HR chấm | Không tạo điểm, không đổi trạng thái, HR không thấy lượt luyện |
| A09 | Rút đơn, xóa phiên hoặc hủy khi Gemini đang xử lý | Không ghi kết quả muộn, dừng mic và phát tiếng |
| A10 | Mất Redis, dừng worker, gửi hai lần | Khôi phục tối đa một lượt hiệu lực, không nhân đôi thẻ |
| A11 | Gemini trả JSON lỗi, quota 429, timeout | Retry hữu hạn, giữ nguồn hợp lệ, không bịa hội thoại |
| A12 | HR trình chiếu hoặc đọc thành tiếng | Không lộ ghi chú, gợi ý đáp án hoặc transcript riêng |
| V01 | Tiếng Việt có từ kỹ thuật, đổi chữ ↔ giọng | Sửa được transcript, không mất câu, không gửi trùng |
| V02 | Từ chối mic, file lỗi, im lặng, TTS lỗi | Tiếp tục bằng chữ, không mở mic lại tự động |
| V03 | Nói chen, loa ngoài, ngập ngừng, mạng chậm | Không phát chồng, không tự chép lời Evi, ghi độ trễ |
| V04 | Logout, đổi tab, hết hạn, thu hồi quyền | Dừng thiết bị, không phát gói muộn, không còn audio tạm |
| R01 | So sánh trước/sau trên cùng phiên bản | Top 5, điểm, thứ hạng và trạng thái tuyển dụng không bị Evi thay đổi |

### Đánh giá tác dụng của Agent

Chọn 12 ca từ ít nhất 3 kho gồm đủ nguồn, cần đọc chéo file, chỉ có dấu hiệu công nghệ và thiếu bằng chứng. Cố định JD, SHA, ngôn ngữ, model và số câu. Chạy mỗi ca 3 lần cho A sinh một lượt từ hit gốc và B cho phép Agent chọn công cụ. Nếu đủ quota thêm C sinh một lượt với đúng nguồn mở rộng do B tìm được. Ghi riêng chi phí từng phương án.

Hai người đọc độc lập, ẩn tên phương án. Chấm tiền đề đúng mã, câu hỏi cụ thể, hữu ích và không trùng. Đếm tỷ lệ dừng đúng khi thiếu nguồn, câu dùng được mỗi phiên, số ca nguồn mở rộng hữu ích, số liên kết sai, lượng token, chi phí và p50/p95. Nêu mẫu số và các ca lỗi. Không cam kết Agent tốt hơn khi chưa có dữ liệu.

### Kịch bản demo 3 phút cho HUTECH IT Got Talent

- **0–35 giây** mở kết quả HR và đi thẳng đến một đoạn code có link SHA. Chọn Chuẩn bị phỏng vấn, cho thấy mục tiêu và dữ liệu được dùng.
- **35–85 giây** chọn một ca cần tìm hàm ở tệp khác đã xác minh trong E0. Mở nhật ký công cụ thật, nguồn bổ sung và câu hỏi. Nếu agent không cần mở thêm, giải thích nhánh đã chạy và chuyển sang ca phù hợp.
- **85–145 giây** dùng trình duyệt thứ hai đăng nhập SV. Mở đơn, luyện bằng giọng Việt, trả lời tự nhiên, cho Evi hỏi tiếp. Chỉ biểu diễn nói chen khi E7 đã đạt.
- **145–180 giây** xem phản hồi SV, trở lại HR chứng minh điểm không đổi và không có lịch sử luyện riêng. Khi mất mạng, hiển thị lỗi thật, giữ phần đọc được. Không dùng câu trả lời hoặc nhật ký giả.

## 10. Quy trình bàn giao từng mốc

Chạy từ gốc repo. Kiểm tra tên project Docker đang dùng trước mọi thao tác. Nếu QA đang chạy ở 8084, dùng đúng file override hiện hữu và xác minh bằng ps. File tmp có thể không có trên máy mới. Không tự nối DB khác để chạy kiểm thử.

~~~powershell
git status --short
git rev-parse --short HEAD
docker compose -p recruitment-qa -f docker-compose.yml -f tmp/recruitment-qa.compose.yml ps
Invoke-RestMethod http://127.0.0.1:8084/actuator/health
node --test --test-concurrency=1 apps/frontend/tests/*.test.mjs
Push-Location apps/frontend
npm run build
Pop-Location
Push-Location apps/backend-service
.\mvnw.cmd test
Pop-Location
docker compose -p recruitment-qa -f docker-compose.yml -f tmp/recruitment-qa.compose.yml exec -T ai-engine python -m pytest -q tests
~~~

Đảm bảo image QA đã chứa code mới trước khi chạy pytest. Các lệnh trên kiểm tra nền. Bổ sung test Evi theo mỗi mốc và chạy lại những tầng bị ảnh hưởng. Với giọng nói phải ghi rõ mic/loa thật, audio test tự động hay chỉ kiểm thử chữ.

**Mẫu biên bản** lưu tại docs/qa/evi/E<n>.md

~~~text
Mốc và ngày
Commit nền, file đã đổi, cờ tính năng, migration
Môi trường, trình duyệt, thiết bị, model và phiên bản
JD đã làm sạch, repo, SHA và ID kiểm thử không có thông tin riêng
Lệnh test và số pass / fail / skip / blocked
Từng ca, mong đợi, thực tế, link bằng chứng
Thời gian, token, lỗi, giới hạn và cách tái hiện
Cách tắt hoặc quay lại an toàn
Quyết định qua mốc và công việc tiếp theo
~~~

Khi có lỗi nghiêm trọng, tắt cờ tương ứng, ngừng nhận lệnh mới, hủy hoặc chờ lệnh đang chạy, xác minh luồng tuyển dụng gốc. Không tự xóa bảng, volume, dữ liệu hay commit của người khác. Nếu thiếu mic, khóa hoặc quota, ghi rõ phần bị chặn và tiếp tục phần độc lập.

## 11. Ví dụ hội thoại dùng để nghiệm thu

Các đoạn dưới đây mô tả hành vi mong đợi để đối chiếu khi test. Không gắn cứng lời thoại, kết quả công cụ hay SHA vào sản phẩm.

### Ca HR · Một yêu cầu REST, hai hướng hỏi

Dùng ví dụ GreetingController ở E0. Anti mở file tại SHA, kiểm tra nội dung và đánh dấu dòng chứng minh trước khi chạy. Nếu file thực tế khác giả định, đổi câu hỏi.

1. HR chọn REST API. Evi đọc đoạn controller. Nếu nguồn thực sự có tham số mặc định, Evi có thể hỏi “Nếu client gọi API mà bỏ qua tham số tên, phương thức này nhận giá trị nào? Dòng nào quyết định điều đó?”.
2. HR ghi “Bạn ấy nói có kiểm thử trường hợp thiếu tên”. Evi tìm test tương ứng trong cùng snapshot. Nếu tìm thấy thì mở thêm nguồn và hỏi điều kiện assert. Nếu không thấy thì hỏi cách viết test, không kết luận ứng viên chưa từng kiểm thử.
3. Chạy lại từ câu đầu với ghi chú khác “Bạn ấy đề xuất chuyển sang lấy tên từ request body”. Evi hỏi về thay đổi hợp đồng API và ảnh hưởng với client hiện tại. Ghi rõ đây là đề xuất giả định.
4. So hai lượt. Người duyệt phải chỉ ra được phần nào của ghi chú dẫn đến câu hỏi mới, tool nào được gọi và nguồn nào thay đổi. Không yêu cầu nội dung giống từng chữ.

### Ca SV · Luyện trả lời bằng giọng nói

| Lượt | Hành động | Phản hồi cần quan sát |
|---|---|---|
| 1 | SV chọn REST API, cho phép mic và nhấn bắt đầu | Evi đọc một câu ngắn có phụ đề. Không phát gợi ý đáp án. |
| 2 | SV nói “Em dùng RequestParam để lấy tên từ query string” | Bản nháp giữ được tên kỹ thuật hoặc cho sửa. Chỉ sau khi xác nhận mới tính là một lượt. |
| 3 | Evi hỏi sâu về trường hợp biên | Dựa trên code đã đọc. Nếu chưa thấy cách xử lý chuỗi rỗng thì đặt câu hỏi giả định thay vì nói code đã xử lý. |
| 4 | SV nói chen “Cho em xem đoạn đó” | E7 dừng loa và mở nguồn đã xác thực, giữ câu hiện tại. E6 cho phép bấm dừng rồi mở nguồn thủ công. Không tính yêu cầu xem code là câu trả lời. |
| 5 | SV chuyển sang gõ, trả lời rồi kết thúc | Tổng kết trích đúng dòng, nêu một điểm cần luyện. Mở phiên HR cùng đơn và kiểm tra không có nội dung vừa nói. |

### Danh sách tham chiếu khi dựng lại môi trường E0

- [ ] Ghi trạng thái Git, dịch vụ đang chạy và các cổng thực tế vào E0.md. Kiểm tra có file override QA trước khi gọi Compose.
- [ ] Xác minh ID đơn, ID kết quả và SHA bằng một ca thật. Không copy dữ liệu cá nhân vào biên bản.
- [ ] Chọn thêm hai repo ở E0. Ghi lý do chọn, kỹ năng, SHA, file và khoảng dòng do người kiểm tra xác nhận.
- [ ] Chạy kiểm thử nền, ghi cả ca thất bại hoặc bị bỏ qua. Thử một lượt Gemini và một lượt giọng Việt với dữ liệu được phép.
- [ ] Trước E1, đối chiếu cách liên kết kỹ năng giữa JD, hit và câu hỏi. Nếu thiếu ID ổn định thì thiết kế mapping theo revision trước khi tạo khóa ngoại.
- [ ] Khi bàn giao lại, điền mốc cuối đã đạt, lệnh tái hiện và đúng một đầu việc tiếp theo trong [bảng tiến độ](qa/evi/README.md).

## 12. Prompt giao trực tiếp cho Anti

~~~text
Bạn phụ trách triển khai Evi trong repo web Code Evidence. Đọc toàn bộ docs/EVI_AGENT_HANDOFF.md, biên bản docs/qa/recruitment/m5-m8.md và kiểm tra code thật trước khi sửa. Không làm trong repo benchmark.

Đọc docs/EVI_COMPLETION_PLAN.md và docs/qa/evi/README.md. Tiếp tục ở E8.1 trên web QA theo thứ tự trong kế hoạch mới. Đánh giá từng ý kiến thức của sinh viên bằng nhận xét có căn cứ, không cho điểm số. Chia mã theo trách nhiệm và test sau từng mốc. Giữ nguyên dữ liệu, thay đổi chưa commit, luồng tuyển dụng và thuật toán xếp hạng hiện có.

Mục tiêu là hai trải nghiệm tách quyền dùng chung một Agent có công cụ chỉ đọc. HR chuẩn bị câu hỏi từ bằng chứng và điều khiển buổi phỏng vấn. SV luyện riêng trước cả khi HR chấm. Cả hai có giọng nói tiếng Việt, phụ đề và nhập chữ. Làm đối thoại theo lượt trước, ngắt lời tự nhiên sau. Dùng đúng mascot trong apps/frontend/src/assets/evi/evi-original.png.

Không để model tự tạo nguồn hay thay đổi quyết định tuyển dụng. Không đưa khóa vào frontend, không ghi âm mặc định, không gửi lịch sử luyện cho HR. Thử trên QA với dữ liệu và model thật. Mỗi mốc ghi docs/qa/evi/E<n>.md và báo cho tôi phần đã chạy, file thay đổi, kết quả đo, lỗi, giới hạn và mốc tiếp theo. Không coi mock, test bị skip hoặc thiếu thiết bị là đã nghiệm thu. Không push hoặc triển khai production khi chưa có yêu cầu.
~~~
