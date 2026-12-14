package com.matching.infrastructure.persistence.entity;

import jakarta.persistence.*;
import com.matching.contract.response.ExtractSkillsResponse.ExcludedSkill;
import com.matching.contract.response.ExtractSkillsResponse.ReviewWarning;
import lombok.*;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;
import org.hibernate.annotations.CreationTimestamp;
import org.hibernate.annotations.UpdateTimestamp;

import java.time.OffsetDateTime;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

@Entity
@Table(name = "job_descriptions")
@Getter
@Setter
@NoArgsConstructor
@AllArgsConstructor
@Builder
public class JobDescription {

    @Id
    @GeneratedValue(strategy = GenerationType.AUTO)
    private UUID id;

    @Column(nullable = false)
    private String title;

    @Column(nullable = false, length = 50)
    private String domain;

    @Column(name = "raw_content", nullable = false, columnDefinition = "TEXT")
    private String rawContent;

    @JdbcTypeCode(SqlTypes.JSON)
    @Column(name = "excluded_skills", columnDefinition = "jsonb")
    @Builder.Default
    private List<ExcludedSkill> excludedSkills = List.of();

    @JdbcTypeCode(SqlTypes.JSON)
    @Column(name = "review_warnings", columnDefinition = "jsonb")
    @Builder.Default
    private List<ReviewWarning> reviewWarnings = List.of();

    @Column(name = "last_suggestion_key", length = 64)
    private String lastSuggestionKey;

    @Column(length = 20)
    private String level;

    private LocalDate deadline;

    private UUID organizationId;
    private UUID createdBy;

    @Builder.Default
    private String publicationStatus = "DRAFT";

    private OffsetDateTime publishedAt;
    private String location;
    private String workMode;

    @Builder.Default
    @Column(length = 32)
    private String status = "DRAFT";

    @Builder.Default
    @Column(nullable = false)
    private long revision = 0;

    @Version
    private long version;

    @CreationTimestamp
    @Column(name = "created_at", nullable = false, updatable = false)
    private OffsetDateTime createdAt;

    @UpdateTimestamp
    @Column(name = "updated_at", nullable = false)
    private OffsetDateTime updatedAt;

    @OneToMany(mappedBy = "jobDescription", cascade = CascadeType.ALL, orphanRemoval = true)
    @Builder.Default
    private List<RequiredSkill> requiredSkills = new ArrayList<>();
}
