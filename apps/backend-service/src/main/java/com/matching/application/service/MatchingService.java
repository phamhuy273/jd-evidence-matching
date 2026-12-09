package com.matching.application.service;

import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import com.matching.application.port.AiEngineGateway;
import com.matching.contract.response.ApiResponse;
import com.matching.contract.response.TaskStatusResponse;

@Service
@RequiredArgsConstructor
public class MatchingService {

    private final AiEngineGateway aiEngineClient;

    public ApiResponse<TaskStatusResponse> getTaskStatus(String taskId) {
        return aiEngineClient.getTaskStatus(taskId).block();
    }
}
