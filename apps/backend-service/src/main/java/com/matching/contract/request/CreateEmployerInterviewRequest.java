package com.matching.contract.request;

import java.util.List;

public record CreateEmployerInterviewRequest(
        Integer durationMinutes,
        String language,
        List<String> skillKeys,
        Boolean allowPartial
) {
}
