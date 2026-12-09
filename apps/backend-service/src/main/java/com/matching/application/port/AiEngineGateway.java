package com.matching.application.port;

import com.matching.contract.response.SkillCapabilities;
import com.fasterxml.jackson.databind.JsonNode;
import org.springframework.http.HttpMethod;
import org.springframework.web.multipart.MultipartFile;
import reactor.core.publisher.Mono;
import com.matching.contract.request.ExtractSkillsRequest;
import com.matching.contract.request.FilterSkillsRequest;
import com.matching.contract.response.ApiResponse;
import com.matching.contract.response.CvExtractResponse;
import com.matching.contract.response.ExtractSkillsResponse;
import com.matching.contract.response.TaskStatusResponse;
import java.util.Map;

public interface AiEngineGateway {
    Mono<ApiResponse<ExtractSkillsResponse>> extractSkills(ExtractSkillsRequest request);

    Mono<ApiResponse<ExtractSkillsResponse>> filterSkills(FilterSkillsRequest request);

    Mono<ApiResponse<SkillCapabilities>> skillCapabilities();

    Mono<ApiResponse<TaskStatusResponse>> getTaskStatus(String taskId);

    Mono<ApiResponse<CvExtractResponse>> extractCv(MultipartFile file);

    Mono<ApiResponse<Map<String, String>>> extractJobDocument(MultipartFile file);

    Mono<JsonNode> enterpriseRequest(HttpMethod method, String path, JsonNode body);
}
