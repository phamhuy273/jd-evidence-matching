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
import com.matching.contract.response.VoiceTranscriptionResponse;
import java.util.Map;

public interface AiEngineGateway {
    record VoiceAudioPayload(byte[] audioBytes, String contentType, String modelId, String latencyMs) {}

    Mono<ApiResponse<ExtractSkillsResponse>> extractSkills(ExtractSkillsRequest request);

    Mono<ApiResponse<ExtractSkillsResponse>> filterSkills(FilterSkillsRequest request);

    Mono<ApiResponse<SkillCapabilities>> skillCapabilities();

    Mono<ApiResponse<TaskStatusResponse>> getTaskStatus(String taskId);

    Mono<ApiResponse<CvExtractResponse>> extractCv(MultipartFile file);

    Mono<ApiResponse<Map<String, String>>> extractJobDocument(MultipartFile file);

    Mono<JsonNode> enterpriseRequest(HttpMethod method, String path, JsonNode body);

    Mono<JsonNode> internalInterviewRequest(HttpMethod method, String path, JsonNode body);

    Mono<VoiceAudioPayload> synthesizeInterviewSpeech(String text, String language);

    Mono<VoiceTranscriptionResponse> transcribeInterviewAudio(byte[] audioBytes, String filename, String contentType, String language);
}
