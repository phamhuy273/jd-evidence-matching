package com.matching.contract.request;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

public record InterviewConsentRequest(
        @NotBlank(message = "Thiếu phạm vi đồng ý.") String scope,
        @NotNull(message = "Thiếu lựa chọn đồng ý.") Boolean granted,
        @Size(max = 32) String policyVersion
) {
}
