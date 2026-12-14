package com.matching.contract.request;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

import java.util.UUID;

public record SubmitEmployerTurnRequest(
        long version,
        UUID cardId,
        @NotBlank String action,
        @Size(max = 4000) String note,
        @Size(max = 64) String skillKey,
        @Size(max = 16) String inputMode
) {
}
