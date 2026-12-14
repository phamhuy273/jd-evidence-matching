package com.matching;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.matching.contract.request.FilterSkillsRequest;
import com.matching.application.service.JobSkillService;
import com.matching.contract.response.ApiResponse;
import com.matching.contract.response.ExtractSkillsResponse;
import com.matching.contract.response.ExtractSkillsResponse.ExcludedSkill;
import com.matching.contract.response.ExtractSkillsResponse.ReviewWarning;
import com.matching.contract.response.SkillCapabilities;
import com.matching.contract.response.ExtractSkillsResponse.SkillItemDto;
import com.matching.infrastructure.aiengine.AiEngineClient;
import reactor.core.publisher.Mono;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.jdbc.core.JdbcTemplate;

import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;
import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.*;
import static org.junit.jupiter.api.Assertions.*;

@SpringBootTest
@AutoConfigureMockMvc
@org.springframework.context.annotation.Import(AuthenticatedApiTestSetup.class)
@org.springframework.security.test.context.support.WithMockUser(roles = "EMPLOYER")
class JobCatalogIntegrationTest {
    @Autowired MockMvc mvc;
    @Autowired ObjectMapper json;
    @Autowired JobSkillService skills;
    @Autowired JdbcTemplate database;
    @MockBean AiEngineClient engine;
    @MockBean com.matching.application.service.RecruitmentIdentity identity;

    @BeforeEach
    void configureExtractor() {
        UUID ownedBy = UUID.fromString("fbf73bb1-8144-429a-87b0-2bc9e0646e10");
        when(identity.organization()).thenReturn(ownedBy);
        when(identity.account()).thenReturn(new com.matching.application.service.RecruitmentIdentity.Account(
                ownedBy, "employer@example.test", "", "EMPLOYER", ownedBy, true));
        when(engine.skillCapabilities()).thenReturn(Mono.just(ApiResponse.success(new SkillCapabilities(List.of("Java"), "policy-v1"))));
    }

    @Test
    void savesRealPilotJdAndPersistsApprovedSkills() throws Exception {
        String jd = pilotJd();
        var java = SkillItemDto.builder().skillName("Java").importance("MANDATORY").category("LANGUAGE").build();
        var result = ExtractSkillsResponse.builder().skills(List.of(java))
                .excludedSkills(List.of(new ExcludedSkill("Git", "Cần lịch sử cộng tác."))).build();
        when(engine.filterSkills(any(FilterSkillsRequest.class))).thenReturn(Mono.just(ApiResponse.success(result)));
        var draft = Map.of("title", "Nghiệm thu JD pilot", "content", jd, "level", "INTERN",
                "deadline", "2026-12-20", "confirmDuplicate", false);
        String path = "/api/v1/jobs";
        JsonNode saved = json.readTree(mvc.perform(post(path)
                        .contentType(MediaType.APPLICATION_JSON).content(json.writeValueAsString(draft)))
                .andExpect(status().isOk()).andExpect(jsonPath("$.data.status").value("DRAFT"))
                .andReturn().getResponse().getContentAsByteArray()).path("data");
        String job = path + "/" + saved.path("id").asText();
        mvc.perform(post(path).contentType(MediaType.APPLICATION_JSON).content(json.writeValueAsString(draft)))
                .andExpect(status().isConflict()).andExpect(jsonPath("$.status").value("DUPLICATE_JOB_TITLE"));
        mvc.perform(get(job)).andExpect(status().isOk()).andExpect(jsonPath("$.data.level").value("INTERN"));
        var review = Map.of("revision", saved.path("revision").asLong(), "skills",
                List.of(Map.of("skill_name", "Java 17", "category", "LANGUAGE", "importance", "MANDATORY"),
                        Map.of("skill_name", "Git", "importance", "PREFERRED")));
        mvc.perform(put(job + "/skills").contentType(MediaType.APPLICATION_JSON)
                        .content(json.writeValueAsString(review)))
                .andExpect(status().isOk()).andExpect(jsonPath("$.data.status").value("APPROVED"));
        verify(engine).filterSkills(argThat(request -> jd.strip().replace("\r\n", "\n").equals(request.rawJdText())
                && request.reviewed() && request.skills().size() == 2));
        mvc.perform(get(job)).andExpect(jsonPath("$.data.skills.length()").value(1))
                .andExpect(jsonPath("$.data.skills[0].skill_name").value("Java"))
                .andExpect(jsonPath("$.data.excluded_skills[0].skill_name").value("Git"));
        mvc.perform(put(job + "/skills").contentType(MediaType.APPLICATION_JSON)
                        .content(json.writeValueAsString(review)))
                .andExpect(status().isConflict());
    }

    @Test
    void allExcludedExtractionLeavesReviewableDraftAndCannotApproveEmptyScope() throws Exception {
        var excluded = ExtractSkillsResponse.builder().skills(List.of())
                .excludedSkills(List.of(new ExcludedSkill("Clean Code", "Cần đánh giá thủ công."))).build();
        when(engine.extractSkills(any())).thenReturn(Mono.just(ApiResponse.success(excluded)));
        when(engine.filterSkills(any())).thenReturn(Mono.just(ApiResponse.success(excluded)));
        var draft = Map.of("title", "JD ngoài phạm vi", "content", ("Clean Code ").repeat(60), "level", "INTERN");
        var saved = json.readTree(mvc.perform(post("/api/v1/jobs").contentType(MediaType.APPLICATION_JSON)
                .content(json.writeValueAsString(draft))).andExpect(status().isOk())
                .andReturn().getResponse().getContentAsByteArray()).path("data");
        String job = "/api/v1/jobs/" + saved.path("id").asText();
        mvc.perform(post(job + "/skills/extract")).andExpect(status().isOk())
                .andExpect(jsonPath("$.data.status").value("MANUAL_REVIEW_REQUIRED"))
                .andExpect(jsonPath("$.data.skills.length()").value(0));
        mvc.perform(get(job)).andExpect(jsonPath("$.data.excluded_skills[0].reason").value("Cần đánh giá thủ công."));
        var request = Map.of("revision", saved.path("revision").asLong() + 1, "skills",
                List.of(Map.of("skill_name", "Clean Code", "importance", "MANDATORY")));
        mvc.perform(put(job + "/skills").contentType(MediaType.APPLICATION_JSON).content(json.writeValueAsString(request)))
                .andExpect(status().is4xxClientError());
        mvc.perform(get(job)).andExpect(jsonPath("$.data.status").value("MANUAL_REVIEW_REQUIRED"));
    }

    @Test
    void reusesSuggestionAcrossJobsAndKeepsApprovedChangesSeparate() throws Exception {
        String quote = "Java hoặc Python.";
        String jd = quote + " PostgreSQL. " + "Viết phần mềm. ".repeat(45);
        var java = SkillItemDto.builder().skillName("Java").category("Language").importance("MANDATORY")
                .alternativeGroup("any:java|python").originalContext(quote).build();
        var python = SkillItemDto.builder().skillName("Python").category("Language").importance("MANDATORY")
                .alternativeGroup("any:java|python").originalContext(quote).build();
        var generated = ExtractSkillsResponse.builder().skills(List.of(java, python)).extractorFingerprint("policy-v1")
                .excludedSkills(List.of(new ExcludedSkill("PostgreSQL", "Old suggestion")))
                .reviewWarnings(List.of(new ReviewWarning("PostgreSQL", "Kiểm tra kỹ năng trong JD.", "PostgreSQL."))).build();
        when(engine.extractSkills(any())).thenReturn(Mono.just(ApiResponse.success(generated)));
        var request = Map.of("title", "Cache kiểm thử lựa chọn", "content", jd, "level", "INTERN", "confirmDuplicate", true);
        String first = createJob(request);
        String second = createJob(request);
        var extracted = mvc.perform(post(first + "/skills/extract")).andExpect(status().isOk())
                .andExpect(jsonPath("$.data.skills[0].alternative_group").value("any:java|python"))
                .andExpect(jsonPath("$.data.review_warnings[0].skill_name").value("PostgreSQL"))
                .andExpect(jsonPath("$.data.review_warnings[0].original_context").value("PostgreSQL."))
                .andReturn().getResponse().getContentAsByteArray();
        int revision = json.readTree(extracted).path("data").path("revision").asInt();
        mvc.perform(post(first + "/skills/extract")).andExpect(status().isOk()).andExpect(jsonPath("$.data.revision").value(revision));
        mvc.perform(post(second + "/skills/extract")).andExpect(status().isOk()).andExpect(jsonPath("$.data.skills.length()").value(2));
        verify(engine, times(1)).extractSkills(any());

        var reviewed = SkillItemDto.builder().skillName("Java").category("Language").importance("PREFERRED")
                .originalContext(quote).build();
        when(engine.filterSkills(any())).thenReturn(Mono.just(ApiResponse.success(ExtractSkillsResponse.builder()
                .skills(List.of(reviewed)).build())));
        mvc.perform(put(first + "/skills").contentType(MediaType.APPLICATION_JSON).content(json.writeValueAsBytes(
                    Map.of("revision", revision, "skills", List.of(reviewed))))).andExpect(status().isOk());
        mvc.perform(post(first + "/skills/extract")).andExpect(status().isOk())
                .andExpect(jsonPath("$.data.status").value("APPROVED")).andExpect(jsonPath("$.data.skills.length()").value(1))
                .andExpect(jsonPath("$.data.skills[0].importance").value("PREFERRED"))
                .andExpect(jsonPath("$.data.review_warnings.length()").value(0));
        mvc.perform(get(second)).andExpect(jsonPath("$.data.skills.length()").value(2))
                .andExpect(jsonPath("$.data.skills[0].alternative_group").value("any:java|python"));
        verify(engine, times(1)).extractSkills(any());

        // A policy/model update invalidates the generated proposal, including for an otherwise identical JD.
        when(engine.skillCapabilities()).thenReturn(Mono.just(ApiResponse.success(new SkillCapabilities(List.of("Java"), "policy-v2"))));
        when(engine.extractSkills(any())).thenReturn(Mono.error(new IllegalStateException("Extractor unavailable")));
        mvc.perform(post(first + "/skills/extract?refresh=true")).andExpect(status().is5xxServerError());
        mvc.perform(get(first)).andExpect(jsonPath("$.data.status").value("APPROVED"))
                .andExpect(jsonPath("$.data.revision").value(revision + 1));
        when(engine.extractSkills(any())).thenReturn(Mono.just(ApiResponse.success(ExtractSkillsResponse.builder()
                .extractorFingerprint("policy-v2").skills(List.of(java, python)).build())));
        mvc.perform(post(first + "/skills/extract?refresh=true")).andExpect(status().isOk())
                .andExpect(jsonPath("$.data.status").value("PENDING_REVIEW"))
                .andExpect(jsonPath("$.data.revision").value(revision + 2))
                .andExpect(jsonPath("$.data.skills.length()").value(2))
                .andExpect(jsonPath("$.data.excluded_skills.length()").value(0));
        mvc.perform(post(second + "/skills/extract")).andExpect(status().isOk())
                .andExpect(jsonPath("$.data.review_warnings.length()").value(0));
        verify(engine, times(3)).extractSkills(any());

        mvc.perform(put(first).contentType(MediaType.APPLICATION_JSON).content(json.writeValueAsBytes(Map.of(
                "title", "Cache kiểm thử lựa chọn", "content", jd + "Kinh nghiệm khác.", "level", "INTERN", "confirmDuplicate", true))))
                .andExpect(status().isOk()).andExpect(jsonPath("$.data.status").value("DRAFT"));
        mvc.perform(post(first + "/skills/extract")).andExpect(status().isOk());
        verify(engine, times(4)).extractSkills(any());
    }

    private String createJob(Map<String, ?> request) throws Exception {
        var body = mvc.perform(post("/api/v1/jobs").contentType(MediaType.APPLICATION_JSON).content(json.writeValueAsBytes(request)))
                .andExpect(status().isOk()).andReturn().getResponse().getContentAsByteArray();
        return "/api/v1/jobs/" + json.readTree(body).path("data").path("id").asText();
    }

    @Test
    void concurrentExtractionOfSameJobGeneratesAndAppliesSuggestionsOnlyOnce() throws Exception {
        String path = createJob(Map.of("title", "Concurrent JD", "content", "Java ".repeat(110), "level", "INTERN"));
        UUID id = UUID.fromString(path.substring(path.lastIndexOf('/') + 1));
        var checkedCapabilities = new CountDownLatch(2);
        when(engine.skillCapabilities()).thenAnswer(ignored -> {
            checkedCapabilities.countDown();
            return Mono.just(ApiResponse.success(new SkillCapabilities(List.of("Java"), "policy-v1")));
        });
        var generated = ExtractSkillsResponse.builder().extractorFingerprint("policy-v1").skills(List.of(
                SkillItemDto.builder().skillName("Java").category("Language").importance("MANDATORY").originalContext("Java").build())).build();
        when(engine.extractSkills(any())).thenAnswer(ignored -> Mono.fromCallable(() -> {
            if (!checkedCapabilities.await(10, TimeUnit.SECONDS)) throw new IllegalStateException("Concurrent request did not start");
            return ApiResponse.success(generated);
        }));
        var pool = Executors.newFixedThreadPool(2);
        try {
            var first = pool.submit(() -> skills.extract(id));
            var second = pool.submit(() -> skills.extract(id));
            assertEquals(2, first.get(15, TimeUnit.SECONDS).revision());
            assertEquals(2, second.get(15, TimeUnit.SECONDS).revision());
        } finally {
            pool.shutdownNow();
        }
        verify(engine, times(1)).extractSkills(any());
    }

    @Test
    void oldApprovedJdWithAlternativeShowsReviewWarningWithoutRewritingItsEvaluation() throws Exception {
        String path = createJob(Map.of("title", "Older JD", "content", "Java hoặc Python. ".repeat(50), "level", "INTERN"));
        UUID id = UUID.fromString(path.substring(path.lastIndexOf('/') + 1));
        database.update("UPDATE job_descriptions SET review_warnings=NULL, status='APPROVED' WHERE id=?", id);
        mvc.perform(get(path)).andExpect(status().isOk())
                .andExpect(jsonPath("$.data.review_warnings[0].skill_name").value("Nhóm lựa chọn"))
                .andExpect(jsonPath("$.data.revision").value(1));
    }

    private String pilotJd() {
        return """
                Vị trí: Backend Developer (Java / Spring Boot)

                Mô tả công việc:
                - Tham gia phát triển và bảo trì hệ thống backend cho ứng dụng thương mại điện tử sử dụng Java 17 và Spring Boot 3.
                - Thiết kế và xây dựng hệ thống RESTful API bảo mật với Spring Security, xác thực người dùng bằng JWT và phân quyền chi tiết.
                - Thiết kế lược đồ cơ sở dữ liệu PostgreSQL hoặc MySQL, làm việc với Spring Data JPA và Hibernate để tối ưu truy vấn dữ liệu.
                - Phối hợp cùng đội ngũ kỹ thuật triển khai dịch vụ qua Docker, viết bài kiểm thử tích hợp và đảm bảo độ ổn định khi vận hành.

                Yêu cầu ứng viên:
                - Nắm vững ngôn ngữ lập trình Java 17 và có kinh nghiệm thực tế phát triển dự án web backend bằng Spring Boot.
                - Có kiến thức tốt về thiết kế cơ sở dữ liệu quan hệ, xử lý giao dịch và quản lý mã nguồn bằng Git trong quy trình phát triển nhóm.
                """;
    }
}
