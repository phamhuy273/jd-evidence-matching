package com.matching.contract.request;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

import java.util.UUID;

public record VoiceSpeechRequest(
        @NotNull(message = "Thiếu mã thẻ câu hỏi cần đọc.") UUID cardId,
        @NotBlank(message = "Thiếu mã phiên phát playbackId.") @Size(max = 64) String playbackId
) {
}
