package com.matching.contract.request;

import jakarta.validation.constraints.Size;

public record PatchEmployerCardRequest(
        Boolean pinned,
        Boolean skipped,
        Integer displayOrder,
        Boolean approvedForSpeech,
        @Size(max = 2000, message = "Ghi chú tối đa 2000 ký tự.") String interviewerNote
) {
}
