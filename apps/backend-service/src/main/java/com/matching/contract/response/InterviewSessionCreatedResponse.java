package com.matching.contract.response;

import java.util.UUID;

public record InterviewSessionCreatedResponse(
        UUID sessionId,
        UUID turnId,
        long version,
        String status,
        boolean reused
) {
}
