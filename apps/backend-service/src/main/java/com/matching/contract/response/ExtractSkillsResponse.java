package com.matching.contract.response;

import com.fasterxml.jackson.annotation.JsonProperty;
import com.fasterxml.jackson.annotation.JsonInclude;
import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

import java.util.List;

@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class ExtractSkillsResponse {
    @JsonProperty("job_id")
    private java.util.UUID jobId;
    private List<SkillItemDto> skills;
    @JsonProperty("excluded_skills")
    private List<ExcludedSkill> excludedSkills;
    @JsonProperty("review_warnings")
    private List<ReviewWarning> reviewWarnings;
    @JsonProperty("extractor_fingerprint")
    private String extractorFingerprint;

    public record ExcludedSkill(@JsonProperty("skill_name") String skillName, String reason) {}
    public record ReviewWarning(@JsonProperty("skill_name") String skillName, String reason,
                                @JsonProperty("original_context") String originalContext) {
        public ReviewWarning(String skillName, String reason) { this(skillName, reason, null); }
    }

    @Data
    @Builder
    @NoArgsConstructor
    @AllArgsConstructor
    @JsonInclude(JsonInclude.Include.NON_NULL)
    public static class SkillItemDto {
        @JsonProperty("skill_name")
        private String skillName;

        private String category;
        private String importance;
        private Double weight;

        @JsonProperty("original_context")
        private String originalContext;

        @JsonProperty("alternative_group")
        private String alternativeGroup;
    }
}
