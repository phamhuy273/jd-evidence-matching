package com.matching.contract.response;

import java.util.List;
import java.util.UUID;

public record EmployerInterviewCardView(
        UUID id,
        String skillKey,
        String skillName,
        String question,
        String purpose,
        String evidenceLevel,
        List<String> sourceKeys,
        String limitations,
        int minutes,
        int displayOrder,
        boolean pinned,
        boolean skipped,
        boolean approvedForSpeech,
        List<String> listeningPoints,
        String followUpHint,
        String interviewerNote
) {
}
