package com.matching.contract.request;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

/** One remembered remark of a session. An empty concept means the remark covers the whole skill. */
public record LearningNoteRequest(
        @NotBlank @Size(max = 200) String skillName,
        @NotNull @Size(max = 100) String conceptId,
        @NotNull Boolean excluded) {
}
