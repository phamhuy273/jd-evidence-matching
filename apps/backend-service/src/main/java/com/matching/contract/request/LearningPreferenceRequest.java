package com.matching.contract.request;

import jakarta.validation.constraints.NotNull;

public record LearningPreferenceRequest(@NotNull Boolean enabled) {
}
