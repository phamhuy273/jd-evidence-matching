package com.matching.contract.response;

import java.time.OffsetDateTime;
import java.util.UUID;

public record InterviewAudioGrantResponse(
        UUID audioId,
        UUID sessionId,
        UUID cardId,
        String playbackId,
        OffsetDateTime expiresAt
) {
}
