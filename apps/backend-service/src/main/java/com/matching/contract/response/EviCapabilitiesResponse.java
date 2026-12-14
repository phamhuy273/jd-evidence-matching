package com.matching.contract.response;

public record EviCapabilitiesResponse(
        boolean enabled,
        boolean studentEnabled,
        boolean voiceEnabled,
        boolean realtimeEnabled,
        boolean practiceAssessmentEnabled,
        boolean liveTranscribeEnabled, String nativeUrl
) {
}
