package com.matching.api.controller;

import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import lombok.RequiredArgsConstructor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import com.matching.contract.response.ApiResponse;
import com.matching.contract.response.TaskStatusResponse;
import com.matching.application.service.MatchingService;
import com.matching.application.service.RecruitmentIdentity;
import java.util.UUID;

@RestController
@RequestMapping("/api/v1/matching")
@RequiredArgsConstructor
@Tag(name = "Matching", description = "Theo dõi tiến trình tác vụ đối sánh bất đồng bộ")
public class MatchingController {

    private final MatchingService matchingService;
    private final RecruitmentIdentity identity;

    @GetMapping("/tasks/{task_id}/status")
    @Operation(summary = "Kiểm tra tiến trình tác vụ ngầm")
    public ResponseEntity<ApiResponse<TaskStatusResponse>> getTaskStatus(
            @PathVariable("task_id") UUID taskId) {
        identity.requireTask(taskId);
        ApiResponse<TaskStatusResponse> response = matchingService.getTaskStatus(taskId.toString());
        return ResponseEntity.ok(response);
    }
}
