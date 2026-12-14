package com.matching.contract.response;

import java.time.OffsetDateTime;
import java.util.List;
import java.util.Map;
import java.util.UUID;

public record EmployerInterviewSessionResponse(
        UUID sessionId,
        UUID evaluationId,
        UUID candidateId,
        String candidateName,
        UUID jobId,
        String jobTitle,
        long jdRevision,
        int durationMinutes,
        String language,
        boolean allowPartial,
        String status,
        long version,
        int lastSeq,
        OffsetDateTime expiresAt,
        OffsetDateTime createdAt,
        List<InterviewSkillOptionView> skills,
        InterviewTurnResponse activeTurn,
        Map<String, Object> summary,
        List<EmployerInterviewCardView> cards,
        List<InterviewEventView> events,
        Map<String, Boolean> consents
) {
}
