package com.matching.contract.request;

import java.util.List;

public record CreateStudentPracticeRequest(
        Integer durationMinutes,
        String language,
        String practiceMode,
        List<String> skillKeys,
        Boolean allowPartial
) {
}
