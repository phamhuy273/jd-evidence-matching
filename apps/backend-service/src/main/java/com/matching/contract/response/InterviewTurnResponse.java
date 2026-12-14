package com.matching.contract.response;

import java.time.OffsetDateTime;
import java.util.UUID;

public record InterviewTurnResponse(
        UUID turnId,
        UUID sessionId,
        String kind,
        String status,
        long version,
        OffsetDateTime createdAt,
        OffsetDateTime finishedAt,
        String errorCode
) {
}
