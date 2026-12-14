package com.matching.configuration;

import lombok.Data;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.context.annotation.Configuration;

@Data
@Configuration
@ConfigurationProperties(prefix = "evi")
public class EviProperties {
    private boolean enabled = false;
    private boolean studentEnabled = false;
    private boolean liveTranscribeEnabled = false;
    private boolean voiceEnabled = false;
    private boolean realtimeEnabled = false;
    private boolean practiceAssessmentEnabled = false;
    private String nativeUrl = "";
    private String internalToken = "";
}
