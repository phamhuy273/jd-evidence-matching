package com.matching.contract.response;

import java.time.OffsetDateTime;
import java.util.UUID;

public record InterviewSessionSummaryItem(
        UUID sessionId,
        String status,
        int durationMinutes,
        String language,
        String practiceMode,
        long version,
        OffsetDateTime createdAt,
        OffsetDateTime updatedAt
) {
}
