package com.matching.contract.response;

public record InterviewSourceResponse(
        String sourceKey,
        String filePath,
        int lineStart,
        int lineEnd,
        String commitSha,
        String snippet,
        String origin,
        String sourceUrl
) {
}
