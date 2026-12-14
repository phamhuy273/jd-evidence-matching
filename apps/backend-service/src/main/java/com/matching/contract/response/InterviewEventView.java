package com.matching.contract.response;

import java.time.OffsetDateTime;
import java.util.List;
import java.util.UUID;

public record InterviewEventView(
        int seq,
        UUID turnId,
        String tool,
        String status,
        int resultCount,
        int elapsedMs,
        String reasonCode,
        List<String> sourceKeys,
        OffsetDateTime createdAt
) {
}
