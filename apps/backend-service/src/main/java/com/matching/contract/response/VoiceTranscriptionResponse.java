package com.matching.contract.response;

import com.fasterxml.jackson.annotation.JsonProperty;

public record VoiceTranscriptionResponse(
        String transcript,
        boolean empty,
        @JsonProperty("reason_code") String reasonCode,
        @JsonProperty("model_id") String modelId,
        @JsonProperty("latency_ms") long latencyMs
) {
}
