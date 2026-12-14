package com.matching.contract.response;

public record InterviewSkillOptionView(
        String skillKey,
        String skillName,
        String category,
        String importance
) {
}
