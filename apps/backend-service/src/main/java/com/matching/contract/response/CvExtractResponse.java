package com.matching.contract.response;

import com.fasterxml.jackson.annotation.JsonProperty;
import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

import java.util.List;

@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class CvExtractResponse {

    @JsonProperty("candidate_name")
    private String candidateName;

    @JsonProperty("github_repos")
    private List<GitHubRepoDto> githubRepos;

    @Data
    @Builder
    @NoArgsConstructor
    @AllArgsConstructor
    public static class GitHubRepoDto {
        private String url;
        private String owner;

        @JsonProperty("repo_name")
        private String repoName;

        private String source;
    }
}
