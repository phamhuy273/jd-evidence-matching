package com.matching.contract.request;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import java.time.LocalDate;

public record SaveJobRequest(
        @NotBlank @Size(max = 255) String title,
        @NotBlank String content,
        @NotBlank @Pattern(regexp = "INTERN|FRESHER") String level,
        LocalDate deadline,
        boolean confirmDuplicate,
        @Size(max=120) String location,
        @Pattern(regexp = "ONSITE|HYBRID|REMOTE|^$") String workMode) {
}
