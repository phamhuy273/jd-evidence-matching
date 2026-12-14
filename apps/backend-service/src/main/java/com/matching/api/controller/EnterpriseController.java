package com.matching.api.controller;

import com.fasterxml.jackson.databind.JsonNode;
import com.matching.application.service.RecruitmentIdentity;
import com.matching.application.service.EmployerInboxService;
import com.matching.contract.response.ApiResponse;
import java.util.Map;
import com.matching.application.port.AiEngineGateway;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.*;

import java.util.UUID;

@RestController
@RequestMapping("/api/v1/enterprise")
@RequiredArgsConstructor
public class EnterpriseController {
    private final AiEngineGateway ai;
    private final RecruitmentIdentity identity;
    private final EmployerInboxService inbox;

    @GetMapping("/jobs/{jobId}/candidates")
    public JsonNode candidates(@PathVariable UUID jobId) {
        identity.requireJob(jobId);
        return forward(HttpMethod.GET, "/jobs/" + jobId + "/candidates", null);
    }

    @PostMapping("/jobs/{jobId}/candidates")
    @ResponseStatus(HttpStatus.ACCEPTED)
    public JsonNode createCandidate(@PathVariable UUID jobId, @RequestBody JsonNode request) {
        identity.requireJob(jobId);
        return forward(HttpMethod.POST, "/jobs/" + jobId + "/candidates", request);
    }

    @PostMapping("/repositories/{repoId}/retry")
    @ResponseStatus(HttpStatus.ACCEPTED)
    public JsonNode retry(@PathVariable UUID repoId) {
        identity.requireRepository(repoId);
        return forward(HttpMethod.POST, "/repositories/" + repoId + "/retry", null);
    }

    @PostMapping("/jobs/{jobId}/candidates/{candidateId}/evaluate")
    @ResponseStatus(HttpStatus.ACCEPTED)
    public JsonNode evaluate(@PathVariable UUID jobId, @PathVariable UUID candidateId, @RequestBody JsonNode request) {
        identity.requireJob(jobId);
        return forward(HttpMethod.POST, "/jobs/" + jobId + "/candidates/" + candidateId + "/evaluate", request);
    }

    @PostMapping("/jobs/{jobId}/evaluations/batch")
    @ResponseStatus(HttpStatus.ACCEPTED)
    public JsonNode batch(@PathVariable UUID jobId, @RequestBody JsonNode request) {
        identity.requireJob(jobId);
        return forward(HttpMethod.POST, "/jobs/" + jobId + "/evaluations/batch", request);
    }

    @GetMapping("/runs/{id}")
    public ApiResponse<Map<String,Object>> run(@PathVariable UUID id) {
        return ApiResponse.success(inbox.run(id));
    }

    @PostMapping("/runs/{id}/cancel")
    public ApiResponse<Map<String,Object>> cancel(@PathVariable UUID id) {
        return ApiResponse.success(inbox.cancel(id));
    }

    public record Transition(Long version, String status) {}

    @PatchMapping("/applications/{id}/status")
    public ApiResponse<String> transition(@PathVariable UUID id, @RequestBody Transition request) {
        return ApiResponse.success(inbox.transition(id, request.version(), request.status()));
    }

    @GetMapping("/jobs/{jobId}/results")
    public JsonNode results(@PathVariable UUID jobId) {
        identity.requireJob(jobId);
        return forward(HttpMethod.GET, "/jobs/" + jobId + "/results", null);
    }

    @PostMapping("/evaluations/{evaluationId}/skills/{skillIndex}/explanation")
    public JsonNode explain(@PathVariable UUID evaluationId, @PathVariable int skillIndex) {
        identity.requireEvaluation(evaluationId);
        return forward(HttpMethod.POST, "/evaluations/" + evaluationId + "/skills/" + skillIndex + "/explanation", null);
    }

    @PutMapping("/evaluations/{evaluationId}/skills/{skillIndex}/evidence/{evidenceIndex}/review")
    public JsonNode review(@PathVariable UUID evaluationId, @PathVariable int skillIndex,
                           @PathVariable int evidenceIndex, @RequestBody JsonNode request) {
        identity.requireEvaluation(evaluationId);
        return forward(HttpMethod.PUT, "/evaluations/" + evaluationId + "/skills/" + skillIndex
                + "/evidence/" + evidenceIndex + "/review", request);
    }

    private JsonNode forward(HttpMethod method, String path, JsonNode request) {
        return ai.enterpriseRequest(method, path, request).block();
    }
}
