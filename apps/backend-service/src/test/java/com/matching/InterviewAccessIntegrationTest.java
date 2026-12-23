package com.matching;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.matching.application.service.RecruitmentIdentity;
import com.matching.contract.response.StudentPracticeCardView;
import com.matching.contract.response.StudentPracticeSessionResponse;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.http.MediaType;
import org.springframework.security.test.context.support.WithMockUser;
import org.springframework.test.web.servlet.MockMvc;

import java.time.OffsetDateTime;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import static org.hamcrest.Matchers.containsString;
import static org.hamcrest.Matchers.not;
import static org.hamcrest.MatcherAssert.assertThat;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.csrf;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.multipart;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@SpringBootTest
@AutoConfigureMockMvc
public class InterviewAccessIntegrationTest {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private ObjectMapper objectMapper;

    @MockBean
    private RecruitmentIdentity identity;

    @Test
    @DisplayName("E1-T1: Chưa đăng nhập gọi endpoint Evi trả 401")
    void unauthenticatedRequestsReturn401() throws Exception {
        UUID id = UUID.randomUUID();
        mockMvc.perform(get("/api/v1/evi/capabilities"))
                .andExpect(status().isUnauthorized());
        mockMvc.perform(get("/api/v1/enterprise/interviews/" + id))
                .andExpect(status().isUnauthorized());
        mockMvc.perform(get("/api/v1/student/practice-sessions/" + id))
                .andExpect(status().isUnauthorized());
    }

    @Test
    @WithMockUser(roles = "STUDENT")
    @DisplayName("E1-T2: Sinh viên gọi đường dẫn doanh nghiệp bị chặn 403")
    void studentCannotAccessEmployerInterviewRoutes() throws Exception {
        UUID id = UUID.randomUUID();
        mockMvc.perform(get("/api/v1/enterprise/interviews/" + id))
                .andExpect(status().isForbidden());
        mockMvc.perform(post("/api/v1/enterprise/evaluations/" + id + "/interviews")
                        .with(csrf())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{}"))
                .andExpect(status().isForbidden());
    }

    @Test
    @WithMockUser(roles = "EMPLOYER")
    @DisplayName("E1-T3: Doanh nghiệp gọi đường dẫn luyện tập sinh viên bị chặn 403")
    void employerCannotAccessStudentPracticeRoutes() throws Exception {
        UUID id = UUID.randomUUID();
        mockMvc.perform(get("/api/v1/student/practice-sessions/" + id))
                .andExpect(status().isForbidden());
        mockMvc.perform(post("/api/v1/student/applications/" + id + "/practice-sessions")
                        .with(csrf())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{}"))
                .andExpect(status().isForbidden());
    }

    @Test
    @WithMockUser(roles = "EMPLOYER")
    @DisplayName("E1-T4: Thao tác ghi thiếu CSRF token bị từ chối 403")
    void writeWithoutCsrfIsRejected() throws Exception {
        UUID id = UUID.randomUUID();
        mockMvc.perform(post("/api/v1/enterprise/evaluations/" + id + "/interviews")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{}"))
                .andExpect(status().isForbidden());
    }

    @Test
    @WithMockUser(roles = "EMPLOYER")
    @DisplayName("E1-T5: Ngoài QA mặc định cờ Evi tắt, trả FEATURE_DISABLED 403")
    void disabledFeatureFlagsReturn403() throws Exception {
        mockMvc.perform(get("/api/v1/evi/capabilities"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.data.enabled").value(false))
                .andExpect(jsonPath("$.data.studentEnabled").value(false))
                .andExpect(jsonPath("$.data.voiceEnabled").value(false))
                .andExpect(jsonPath("$.data.realtimeEnabled").value(false))
                .andExpect(jsonPath("$.data.practiceAssessmentEnabled").value(false));

        UUID id = UUID.randomUUID();
        mockMvc.perform(post("/api/v1/enterprise/evaluations/" + id + "/interviews")
                        .with(csrf())
                        .header("Idempotency-Key", "evi-test-key-123456")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"durationMinutes\":10,\"language\":\"vi\"}"))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.status").value("FEATURE_DISABLED"));

        mockMvc.perform(post("/api/v1/enterprise/interviews/" + id + "/voice/speech")
                        .with(csrf()))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.status").value("FEATURE_DISABLED"));
    }

    @Test
    @DisplayName("E1-T6: DTO sinh viên không chứa trường nội bộ của HR")
    void studentDtoExcludesEmployerFields() throws Exception {
        UUID cardId = UUID.randomUUID();
        var dto = new StudentPracticeSessionResponse(
                UUID.randomUUID(),
                UUID.randomUUID(),
                UUID.randomUUID(),
                "Java Backend",
                "QA Corp",
                2L,
                10,
                "vi",
                "GUIDED",
                false,
                "READY",
                1L,
                0,
                OffsetDateTime.now().plusHours(24),
                OffsetDateTime.now(),
                List.of(),
                null,
                null,
                null,
                null,
                null,
                cardId,
                List.of(new StudentPracticeCardView(
                        cardId,
                        "rev-2-0",
                        "REST API",
                        "Câu hỏi mẫu?",
                        "Kiểm tra @GetMapping",
                        "intent_match",
                        List.of("src-1"),
                        "",
                        3,
                        0,
                        null,
                        "PREPARE"
                )),
                List.of(),
                Map.of("MIC_TRANSCRIPTION", false)
        );
        String json = objectMapper.writeValueAsString(dto);
        assertThat(json, not(containsString("evaluationId")));
        assertThat(json, not(containsString("organizationId")));
        assertThat(json, not(containsString("totalScore")));
        assertThat(json, not(containsString("listeningPoints")));
        assertThat(json, not(containsString("followUpHint")));
        assertThat(json, not(containsString("interviewerNote")));
    }

    @Test
    @WithMockUser(roles = "STUDENT")
    @DisplayName("E3-T1: Sinh viên không thể gửi lượt hoặc kết thúc phiên trên endpoint doanh nghiệp")
    void studentBlockedFromEmployerTurnAndFinishEndpoints() throws Exception {
        UUID id = UUID.randomUUID();
        mockMvc.perform(post("/api/v1/enterprise/interviews/" + id + "/turns")
                        .with(csrf())
                        .header("Idempotency-Key", "e3-test-key-123456")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"version\":1,\"action\":\"FOLLOW_UP\",\"note\":\"test\"}"))
                .andExpect(status().isForbidden());
        mockMvc.perform(post("/api/v1/enterprise/interviews/" + id + "/finish")
                        .with(csrf())
                        .header("Idempotency-Key", "e3-test-key-123457")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"version\":1}"))
                .andExpect(status().isForbidden());
    }

    @Test
    @WithMockUser(roles = "EMPLOYER")
    @DisplayName("E3-T2: Doanh nghiệp không thể gửi lượt hoặc kết thúc trên endpoint sinh viên")
    void employerBlockedFromStudentTurnAndFinishEndpoints() throws Exception {
        UUID id = UUID.randomUUID();
        mockMvc.perform(post("/api/v1/student/practice-sessions/" + id + "/turns")
                        .with(csrf())
                        .header("Idempotency-Key", "e3-test-key-123458")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"version\":1,\"action\":\"ANSWER\",\"answer\":\"test\"}"))
                .andExpect(status().isForbidden());
        mockMvc.perform(post("/api/v1/student/practice-sessions/" + id + "/finish")
                        .with(csrf())
                        .header("Idempotency-Key", "e3-test-key-123459")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"version\":1}"))
                .andExpect(status().isForbidden());
    }

    @Test
    @WithMockUser(roles = "STUDENT")
    @DisplayName("E6-T1: Cờ giọng nói tắt mặc định trả 403 trên TTS và STT")
    void voiceEndpointsBlockedWhenFlagDisabled() throws Exception {
        UUID sid = UUID.randomUUID();
        UUID cid = UUID.randomUUID();
        mockMvc.perform(post("/api/v1/student/practice-sessions/" + sid + "/voice/speech")
                        .with(csrf())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"cardId\":\"" + cid + "\",\"playbackId\":\"pb-1\"}"))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.status").value("FEATURE_DISABLED"));

        mockMvc.perform(multipart("/api/v1/student/practice-sessions/" + sid + "/voice/transcriptions")
                        .file("audio", "RIFFtest".getBytes())
                        .with(csrf()))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.status").value("FEATURE_DISABLED"));
    }

    @Test
    @WithMockUser(roles = "EMPLOYER")
    @DisplayName("E6-T2: HR không thể gọi endpoint giọng nói của Sinh viên")
    void employerBlockedFromStudentVoiceEndpoints() throws Exception {
        UUID sid = UUID.randomUUID();
        UUID cid = UUID.randomUUID();
        mockMvc.perform(post("/api/v1/student/practice-sessions/" + sid + "/voice/speech")
                        .with(csrf())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"cardId\":\"" + cid + "\",\"playbackId\":\"pb-2\"}"))
                .andExpect(status().isForbidden());
    }

    @Test
    @WithMockUser(roles = "EMPLOYER")
    @DisplayName("Lộ trình học: nhà tuyển dụng không đọc hoặc sửa được")
    void employerCannotReachLearningPath() throws Exception {
        UUID id = UUID.randomUUID();
        mockMvc.perform(get("/api/v1/student/applications/" + id + "/learning-path"))
                .andExpect(status().isForbidden());
        mockMvc.perform(put("/api/v1/student/learning/preference").with(csrf())
                        .contentType(MediaType.APPLICATION_JSON).content("{\"enabled\":false}"))
                .andExpect(status().isForbidden());
    }

    @Test
    @WithMockUser(roles = "STUDENT")
    @DisplayName("Lộ trình học: thiếu CSRF bị chặn, thiếu trường bị từ chối")
    void learningWritesNeedCsrfAndCompleteBody() throws Exception {
        mockMvc.perform(put("/api/v1/student/learning/preference")
                        .contentType(MediaType.APPLICATION_JSON).content("{\"enabled\":false}"))
                .andExpect(status().isForbidden());
        mockMvc.perform(put("/api/v1/student/practice-sessions/" + UUID.randomUUID() + "/learning-note").with(csrf())
                        .contentType(MediaType.APPLICATION_JSON).content("{\"skillName\":\"Java\"}"))
                .andExpect(status().isBadRequest());
    }
}
