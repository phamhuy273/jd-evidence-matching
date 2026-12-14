package com.matching.contract.request;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

import java.util.UUID;

public record SubmitStudentTurnRequest(
        long version,
        UUID cardId,
        @NotBlank String action,
        @Size(max = 4000) String answer,
        @Size(max = 64) String skillKey,
        @Size(max = 16) String inputMode
) {
}
