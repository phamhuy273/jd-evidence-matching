package com.matching;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.mockito.Mockito;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.http.HttpMethod;
import org.springframework.http.MediaType;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.web.multipart.MultipartFile;
import reactor.core.publisher.Mono;
import com.matching.infrastructure.aiengine.AiEngineClient;
import com.matching.contract.response.*;

import java.util.List;
import java.util.UUID;

import static org.hamcrest.Matchers.*;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.multipart;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@SpringBootTest
@AutoConfigureMockMvc
@org.springframework.context.annotation.Import(AuthenticatedApiTestSetup.class)
@org.springframework.security.test.context.support.WithMockUser(roles = "EMPLOYER")
public class MatchingFlowIntegrationTest {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private ObjectMapper objectMapper;

    @MockBean
    private AiEngineClient aiEngineClient;

    @MockBean
    private com.matching.application.service.RecruitmentIdentity identity;

    @Autowired
    private org.springframework.jdbc.core.JdbcTemplate database;

    @org.junit.jupiter.api.BeforeEach
    void prepareTaskTable() {
        database.execute("CREATE TABLE IF NOT EXISTS employer_tasks(task_id UUID PRIMARY KEY, job_id UUID NOT NULL)");
    }

    @Test
    @DisplayName("Test 1: Polling trạng thái tác vụ ngầm nhận mã 200 OK")
    void testPollingTaskStatusFlow() throws Exception {
        String taskId = UUID.randomUUID().toString();

        TaskStatusResponse mockResponse = TaskStatusResponse.builder()
                .taskId(taskId)
                .progressStatus("COMPLETED")
                .progressPercent(100)
                .build();

        Mockito.when(aiEngineClient.getTaskStatus(taskId))
                .thenReturn(Mono.just(ApiResponse.success(mockResponse)));

        mockMvc.perform(get("/api/v1/matching/tasks/{task_id}/status", taskId)
                        .accept(MediaType.APPLICATION_JSON))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.code", is(200)))
                .andExpect(jsonPath("$.status", is("SUCCESS")))
                .andExpect(jsonPath("$.data.task_id", is(taskId)))
                .andExpect(jsonPath("$.data.progress_status", is("COMPLETED")))
                .andExpect(jsonPath("$.data.progress_percent", is(100)));
    }

    @Test
    @DisplayName("Test 2: Chuyển tiếp luồng Enterprise lấy kết quả xếp hạng ứng viên")
    void testEnterpriseResultsFlow() throws Exception {
        UUID jobId = UUID.randomUUID();
        JsonNode mockNode = objectMapper.readTree("""
                {
                  "code": 200,
                  "status": "SUCCESS",
                  "data": {
                    "outdated_count": 0,
                    "ranking": [
                      {
                        "rank": 1,
                        "candidate_name": "Nguyễn Văn A",
                        "coverage_score": 100.0,
                        "total_score": 78.5,
                        "skills_assessment": [
                          { "skill_name": "Spring Boot", "score": 82.0, "evidence_level": "intent_match" }
                        ]
                      }
                    ]
                  }
                }
                """);

        Mockito.when(aiEngineClient.enterpriseRequest(
                        Mockito.eq(HttpMethod.GET),
                        Mockito.eq("/jobs/" + jobId + "/results"),
                        Mockito.isNull()))
                .thenReturn(Mono.just(mockNode));

        mockMvc.perform(get("/api/v1/enterprise/jobs/{job_id}/results", jobId)
                        .accept(MediaType.APPLICATION_JSON))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.code", is(200)))
                .andExpect(jsonPath("$.data.ranking[0].candidate_name", is("Nguyễn Văn A")))
                .andExpect(jsonPath("$.data.ranking[0].skills_assessment[0].skill_name", is("Spring Boot")));
    }

    @Test
    @DisplayName("Test 3: Chuyển tiếp luồng Enterprise kích hoạt đối sánh ứng viên (202 Accepted)")
    void testEnterpriseEvaluateFlow() throws Exception {
        UUID jobId = UUID.randomUUID();
        UUID candidateId = UUID.randomUUID();
        String taskId = UUID.randomUUID().toString();
        JsonNode mockNode = objectMapper.readTree(
                "{\"code\":202,\"status\":\"ACCEPTED\",\"data\":{\"task_id\":\"" + taskId + "\"}}");

        Mockito.when(aiEngineClient.enterpriseRequest(
                        Mockito.eq(HttpMethod.POST),
                        Mockito.eq("/jobs/" + jobId + "/candidates/" + candidateId + "/evaluate"),
                        Mockito.any(JsonNode.class)))
                .thenReturn(Mono.just(mockNode));

        mockMvc.perform(post("/api/v1/enterprise/jobs/{job_id}/candidates/{candidate_id}/evaluate", jobId, candidateId)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"revision\":1}"))
                .andExpect(status().isAccepted())
                .andExpect(jsonPath("$.data.task_id", is(taskId)));
    }

    @Test
    @DisplayName("Test 4: Upload CV PDF và bóc tách tên ứng viên + kho GitHub")
    void testExtractCvPdfFlow() throws Exception {
        CvExtractResponse mockResponse = CvExtractResponse.builder()
                .candidateName("Nguyễn Văn A")
                .githubRepos(List.of(
                        CvExtractResponse.GitHubRepoDto.builder()
                                .url("https://github.com/example-org/sample-backend")
                                .owner("example-org")
                                .repoName("sample-backend")
                                .source("annotation")
                                .build()
                ))
                .build();

        Mockito.when(aiEngineClient.extractCv(Mockito.any(MultipartFile.class)))
                .thenReturn(Mono.just(ApiResponse.success(mockResponse)));

        MockMultipartFile pdfFile = new MockMultipartFile(
                "file",
                "candidate-cv.pdf",
                MediaType.APPLICATION_PDF_VALUE,
                "%PDF-1.4 fake pdf content".getBytes()
        );

        mockMvc.perform(multipart("/api/v1/cv/extract").file(pdfFile))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.code", is(200)))
                .andExpect(jsonPath("$.data.candidate_name", is("Nguyễn Văn A")))
                .andExpect(jsonPath("$.data.github_repos[0].repo_name", is("sample-backend")))
                .andExpect(jsonPath("$.data.github_repos[0].source", is("annotation")));
    }

    @Test
    @DisplayName("Test 5: Từ chối tệp CV không phải định dạng PDF (400)")
    void testExtractCvRejectsNonPdf() throws Exception {
        MockMultipartFile docFile = new MockMultipartFile(
                "file",
                "resume.docx",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                "fake docx".getBytes()
        );

        mockMvc.perform(multipart("/api/v1/cv/extract").file(docFile))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code", is(400)))
                .andExpect(jsonPath("$.status", is("INVALID_INPUT_DATA")));
    }
}
