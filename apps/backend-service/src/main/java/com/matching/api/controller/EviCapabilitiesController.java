package com.matching.api.controller;

import com.matching.configuration.EviProperties;
import com.matching.contract.response.ApiResponse;
import com.matching.contract.response.EviCapabilitiesResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/evi")
@RequiredArgsConstructor
public class EviCapabilitiesController {

    private final EviProperties properties;

    @GetMapping("/capabilities")
    public ApiResponse<EviCapabilitiesResponse> capabilities() {
        return ApiResponse.success(new EviCapabilitiesResponse(
                properties.isEnabled(),
                properties.isEnabled() && properties.isStudentEnabled(),
                properties.isEnabled() && properties.isVoiceEnabled(),
                properties.isEnabled() && properties.isRealtimeEnabled(),
                properties.isEnabled() && properties.isStudentEnabled() && properties.isPracticeAssessmentEnabled(),
                properties.isEnabled() && properties.isStudentEnabled() && properties.isVoiceEnabled()
                        && properties.isLiveTranscribeEnabled(), properties.getNativeUrl()
        ));
    }
}
