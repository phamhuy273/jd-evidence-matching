package com.matching.infrastructure.persistence.repository;

import com.matching.infrastructure.persistence.entity.SkillSuggestion;
import org.springframework.data.jpa.repository.JpaRepository;

public interface SkillSuggestionRepository extends JpaRepository<SkillSuggestion, String> {}
