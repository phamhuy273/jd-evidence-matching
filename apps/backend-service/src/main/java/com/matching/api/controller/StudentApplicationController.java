
package com.matching.api.controller;

import com.matching.application.service.StudentApplicationService;
import com.matching.application.service.StudentApplicationService.Application;
import com.matching.application.service.StudentApplicationService.Preview;
import com.matching.contract.response.ApiResponse;
import jakarta.validation.Valid;
import jakarta.validation.constraints.*;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping("/api/v1")
@RequiredArgsConstructor
public class StudentApplicationController {
    private final StudentApplicationService applications;

    @PostMapping("/openings/{id}/application-preview")
    public ApiResponse<Preview> preview(@PathVariable UUID id, @Valid @RequestBody PreviewRequest request) {
        return ApiResponse.success(applications.preview(id, request.revision(), request.cvId(), request.repositories()));
    }

    @PostMapping("/openings/{id}/applications")
    public ResponseEntity<ApiResponse<Application>> submit(@PathVariable UUID id,
            @RequestHeader(value="Idempotency-Key", required=false) String key, @Valid @RequestBody SubmitRequest request) {
        var submitted = applications.submit(id, request.previewId(), key);
        return ResponseEntity.status(submitted.created() ? HttpStatus.CREATED : HttpStatus.OK)
                .body(ApiResponse.success(submitted.application()));
    }

    @GetMapping("/student/applications")
    public ApiResponse<List<Application>> list(@RequestParam(defaultValue="0") int page) {
        return ApiResponse.success(applications.list(page));
    }

    @GetMapping("/student/applications/{id}")
    public ApiResponse<Application> detail(@PathVariable UUID id) {
        return ApiResponse.success(applications.detail(id));
    }

    @PostMapping("/student/applications/{id}/withdraw")
    public ApiResponse<Application> withdraw(@PathVariable UUID id) {
        return ApiResponse.success(applications.withdraw(id));
    }

    public record PreviewRequest(@PositiveOrZero long revision, UUID cvId,
                                 @NotNull @Size(min=1,max=10) List<@NotBlank @Size(max=255) String> repositories) {}
    public record SubmitRequest(@NotNull UUID previewId) {}
}
