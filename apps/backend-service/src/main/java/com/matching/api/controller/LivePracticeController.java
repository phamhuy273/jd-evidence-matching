package com.matching.api.controller;

import com.matching.application.service.LivePracticeTickets;
import com.matching.contract.response.ApiResponse;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotNull;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.*;

import java.util.Map;
import java.util.UUID;

@RestController
@RequiredArgsConstructor
@RequestMapping("/api/v1/student/practice-sessions")
public class LivePracticeController {
    private final LivePracticeTickets tickets;

    @PostMapping("/{sessionId}/live-ticket")
    public ApiResponse<Map<String, UUID>> ticket(@PathVariable UUID sessionId, @Valid @RequestBody TicketRequest request) {
        return ApiResponse.success(Map.of("ticket", tickets.issue(sessionId, request.cardId(), request.version())));
    }

    @PostMapping("/{sessionId}/native-ticket")
    public ApiResponse<Map<String, UUID>> nativeTicket(@PathVariable UUID sessionId, @Valid @RequestBody TicketRequest request) {
        return ApiResponse.success(Map.of("ticket", tickets.nativeTicket(sessionId, request.cardId(), request.version())));
    }

    public record TicketRequest(@NotNull UUID cardId, long version) {}
}
