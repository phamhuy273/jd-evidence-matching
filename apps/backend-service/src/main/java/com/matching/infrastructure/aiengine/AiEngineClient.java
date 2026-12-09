package com.matching.infrastructure.aiengine;

import com.matching.contract.response.SkillCapabilities;
import com.fasterxml.jackson.databind.JsonNode;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.core.ParameterizedTypeReference;
import org.springframework.core.io.ByteArrayResource;
import org.springframework.http.HttpStatusCode;
import org.springframework.http.HttpMethod;
import org.springframework.http.MediaType;
import org.springframework.http.client.MultipartBodyBuilder;
import org.springframework.stereotype.Component;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.reactive.function.BodyInserters;
import org.springframework.web.reactive.function.client.WebClient;
import org.springframework.web.reactive.function.client.ClientResponse;
import org.springframework.web.reactive.function.client.WebClientRequestException;
import reactor.core.publisher.Mono;
import com.matching.application.port.AiEngineGateway;
import com.matching.contract.request.ExtractSkillsRequest;
import com.matching.contract.request.FilterSkillsRequest;
import com.matching.contract.response.ApiResponse;
import com.matching.contract.response.CvExtractResponse;
import com.matching.contract.response.ExtractSkillsResponse;
import com.matching.contract.response.TaskStatusResponse;
import com.matching.application.error.AppException;
import com.matching.application.error.ErrorCode;

import java.io.IOException;
import java.util.Map;

@Slf4j
@Component
@RequiredArgsConstructor
public class AiEngineClient implements AiEngineGateway {

    private final WebClient aiEngineWebClient;

    @Override
    public Mono<ApiResponse<ExtractSkillsResponse>> extractSkills(ExtractSkillsRequest request) {
        log.info("Điều phối gọi FastAPI: POST /api/v1/jobs/extract-skills cho tiêu đề: {}", request.getJobTitle());
        return aiEngineWebClient.post()
                .uri("/api/v1/jobs/extract-skills")
                .bodyValue(request)
                .retrieve()
                .onStatus(HttpStatusCode::isError, response -> {
                    log.error("FastAPI trả về mã lỗi HTTP {}", response.statusCode());
                    return response.bodyToMono(com.fasterxml.jackson.databind.JsonNode.class)
                            .map(body -> body.path("detail").asText(""))
                            .filter(message -> !message.isBlank())
                            .onErrorComplete()
                            .defaultIfEmpty("Chưa trích được kỹ năng từ JD. Vui lòng thử lại.")
                            .map(message -> new AppException(ErrorCode.INTERNAL_AI_ERROR, message));
                })
                .bodyToMono(new ParameterizedTypeReference<ApiResponse<ExtractSkillsResponse>>() {});
    }

    @Override
    public Mono<ApiResponse<ExtractSkillsResponse>> filterSkills(FilterSkillsRequest request) {
        return aiEngineWebClient.post().uri("/api/v1/jobs/filter-skills").bodyValue(request)
                .retrieve().onStatus(HttpStatusCode::isError, response -> downstreamError(response, "Chưa kiểm tra được kỹ năng."))
                .bodyToMono(new ParameterizedTypeReference<ApiResponse<ExtractSkillsResponse>>() {})
                .onErrorMap(WebClientRequestException.class,
                        error -> new AppException(ErrorCode.SERVICE_UNAVAILABLE, "Không kết nối được bộ lọc kỹ năng."));
    }

    @Override
    public Mono<ApiResponse<SkillCapabilities>> skillCapabilities() {
        return aiEngineWebClient.get().uri("/api/v1/jobs/skill-capabilities").retrieve()
                .onStatus(HttpStatusCode::isError, response -> downstreamError(response, "Chưa tải được danh sách kỹ năng."))
                .bodyToMono(new ParameterizedTypeReference<ApiResponse<SkillCapabilities>>() {})
                .onErrorMap(WebClientRequestException.class,
                        error -> new AppException(ErrorCode.SERVICE_UNAVAILABLE, "Không kết nối được bộ lọc kỹ năng."));
    }

    @Override
    public Mono<ApiResponse<TaskStatusResponse>> getTaskStatus(String taskId) {
        log.info("Điều phối gọi FastAPI: GET /api/v1/matching/tasks/{}/status", taskId);
        return aiEngineWebClient.get()
                .uri("/api/v1/matching/tasks/{taskId}/status", taskId)
                .retrieve()
                .onStatus(HttpStatusCode::isError, response -> {
                    log.error("FastAPI trả về mã lỗi HTTP {}", response.statusCode());
                    return downstreamError(response, "Không đọc được trạng thái tác vụ.");
                })
                .bodyToMono(new ParameterizedTypeReference<ApiResponse<TaskStatusResponse>>() {});
    }

    @Override
    public Mono<JsonNode> enterpriseRequest(HttpMethod method, String path, JsonNode body) {
        var request = aiEngineWebClient.method(method).uri("/api/v1/enterprise" + path);
        return (body == null ? request : request.bodyValue(body))
                .retrieve()
                .onStatus(HttpStatusCode::isError, response -> downstreamError(response, "Dịch vụ xử lý chưa sẵn sàng."))
                .bodyToMono(JsonNode.class)
                .onErrorMap(WebClientRequestException.class,
                        error -> new AppException(ErrorCode.SERVICE_UNAVAILABLE, "Không kết nối được AI Engine."));
    }

    private Mono<AppException> downstreamError(ClientResponse response, String defaultMessage) {
        ErrorCode code = switch (response.statusCode().value()) {
            case 400, 422 -> ErrorCode.INVALID_INPUT_DATA;
            case 404 -> ErrorCode.RESOURCE_NOT_FOUND;
            case 409 -> ErrorCode.CONFLICT;
            case 429 -> ErrorCode.RATE_LIMIT_EXCEEDED;
            case 502, 503, 504 -> ErrorCode.SERVICE_UNAVAILABLE;
            default -> ErrorCode.INTERNAL_AI_ERROR;
        };
        return response.bodyToMono(JsonNode.class)
                .map(body -> body.path("detail").asText(""))
                .filter(message -> !message.isBlank())
                .onErrorComplete()
                .defaultIfEmpty(defaultMessage)
                .map(message -> new AppException(code, message));
    }

    @Override
    public Mono<ApiResponse<CvExtractResponse>> extractCv(MultipartFile file) {
        log.info("Điều phối gọi FastAPI: POST /api/v1/cv/extract cho tệp: {}", file.getOriginalFilename());
        return upload(file, "/api/v1/cv/extract", MediaType.APPLICATION_PDF,
                new ParameterizedTypeReference<ApiResponse<CvExtractResponse>>() {});
    }

    @Override
    public Mono<ApiResponse<Map<String, String>>> extractJobDocument(MultipartFile file) {
        return upload(file, "/api/v1/jobs/document", MediaType.APPLICATION_OCTET_STREAM,
                new ParameterizedTypeReference<ApiResponse<Map<String, String>>>() {});
    }

    private <T> Mono<ApiResponse<T>> upload(MultipartFile file, String path, MediaType type,
                                           ParameterizedTypeReference<ApiResponse<T>> responseType) {
        byte[] bytes;
        try {
            bytes = file.getBytes();
        } catch (IOException e) {
            return Mono.error(new AppException(ErrorCode.INVALID_INPUT_DATA, "Không thể đọc dữ liệu tệp vừa tải lên."));
        }

        String filename = file.getOriginalFilename() != null ? file.getOriginalFilename() : "cv.pdf";
        ByteArrayResource resource = new ByteArrayResource(bytes) {
            @Override
            public String getFilename() {
                return filename;
            }
        };

        MultipartBodyBuilder builder = new MultipartBodyBuilder();
        builder.part("file", resource).contentType(type);

        return aiEngineWebClient.post()
                .uri(path)
                .contentType(MediaType.MULTIPART_FORM_DATA)
                .body(BodyInserters.fromMultipartData(builder.build()))
                .retrieve()
                .onStatus(HttpStatusCode::isError, response -> {
                    log.error("FastAPI trả về mã lỗi HTTP {} khi đọc tệp", response.statusCode());
                    return response.bodyToMono(com.fasterxml.jackson.databind.JsonNode.class)
                            .map(body -> body.path("detail").asText(""))
                            .filter(message -> !message.isBlank())
                            .onErrorComplete()
                            .defaultIfEmpty("Không thể đọc tệp. Vui lòng thử lại.")
                            .map(message -> new AppException(
                                    response.statusCode().is4xxClientError() ? ErrorCode.INVALID_INPUT_DATA : ErrorCode.INTERNAL_AI_ERROR,
                                    message
                            ));
                })
                .bodyToMono(responseType);
    }
}
