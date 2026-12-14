package com.matching.contract.response;

import java.time.OffsetDateTime;
import java.util.List;
import java.util.Map;
import java.util.UUID;

public record StudentPracticeSessionResponse(
        UUID sessionId,
        UUID applicationId,
        UUID jobId,
        String jobTitle,
        String company,
        long jdRevision,
        int durationMinutes,
        String language,
        String practiceMode,
        boolean allowPartial,
        String status,
        long version,
        int lastSeq,
        OffsetDateTime expiresAt,
        OffsetDateTime createdAt,
        List<InterviewSkillOptionView> skills,
        InterviewTurnResponse activeTurn,
        Map<String, Object> latestFeedback,
        Map<String, Object> latestReview,
        Map<String, Object> latestHint,
        Map<String, Object> summary,
        UUID activeCardId,
        List<StudentPracticeCardView> cards,
        List<InterviewEventView> events,
        Map<String, Boolean> consents
) {
}
