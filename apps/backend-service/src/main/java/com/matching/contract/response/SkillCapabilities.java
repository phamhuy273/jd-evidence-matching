package com.matching.contract.response;

import com.fasterxml.jackson.annotation.JsonProperty;
import java.util.List;

public record SkillCapabilities(List<String> skills, @JsonProperty("extractor_fingerprint") String extractorFingerprint) {}
