package com.matching.contract.request;

import com.fasterxml.jackson.annotation.JsonProperty;
import com.matching.contract.response.ExtractSkillsResponse.SkillItemDto;
import java.util.List;

public record FilterSkillsRequest(List<SkillItemDto> skills, @JsonProperty("raw_jd_text") String rawJdText, boolean reviewed) {}
