package com.matching.contract.response;

import java.util.List;
import java.util.UUID;

public record StudentPracticeCardView(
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
        UUID parentCardId,
        String originTurnKind
) {
}
