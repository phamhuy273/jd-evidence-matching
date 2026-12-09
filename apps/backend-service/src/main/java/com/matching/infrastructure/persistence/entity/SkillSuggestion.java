package com.matching.infrastructure.persistence.entity;

import com.matching.contract.response.ExtractSkillsResponse;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import lombok.AllArgsConstructor;
import lombok.Getter;
import lombok.NoArgsConstructor;
import org.hibernate.annotations.JdbcTypeCode;
import org.hibernate.type.SqlTypes;

@Entity
@Table(name = "jd_skill_suggestions")
@Getter
@NoArgsConstructor
@AllArgsConstructor
public class SkillSuggestion {
    @Id
    @Column(name = "input_key", length = 64)
    private String inputKey;

    @JdbcTypeCode(SqlTypes.JSON)
    @Column(nullable = false, columnDefinition = "jsonb")
    private ExtractSkillsResponse suggestion;
}
