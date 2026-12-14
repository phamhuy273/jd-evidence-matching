package com.matching.contract.response;

import com.fasterxml.jackson.annotation.JsonProperty;
import java.time.LocalDate;
import java.util.List;
import java.util.UUID;

public record JobDetails(UUID id, String title, String content, String level, LocalDate deadline,
                         String status, long revision, List<ExtractSkillsResponse.SkillItemDto> skills,
                         @JsonProperty("excluded_skills") List<ExtractSkillsResponse.ExcludedSkill> excludedSkills,
                         @JsonProperty("review_warnings") List<ExtractSkillsResponse.ReviewWarning> reviewWarnings,
                         String publicationStatus, long version, String location, String workMode) {
}
