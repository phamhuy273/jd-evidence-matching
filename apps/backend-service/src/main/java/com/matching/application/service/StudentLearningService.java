package com.matching.application.service;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.matching.application.port.AiEngineGateway;
import com.matching.contract.request.LearningNoteRequest;
import java.time.Duration;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpMethod;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** A student's own learning history. The identity always comes from the login, never from the request. */
@Service
@RequiredArgsConstructor
public class StudentLearningService {

    private final InterviewAccessService access;
    private final RecruitmentIdentity identity;
    private final JdbcTemplate database;
    private final ObjectMapper json;
    private final AiEngineGateway aiEngine;

    public Map<String, Object> path(UUID applicationId) {
        access.requireStudentFeature();
        access.requireStudentApplication(applicationId);
        UUID student = identity.student();
        List<String> skills = database.queryForList("""
                SELECT s.skill_name FROM required_skills s
                JOIN job_descriptions j ON j.id = s.jd_id
                JOIN candidates c ON c.jd_id = j.id
                WHERE c.id = ? AND j.status = 'APPROVED'
                ORDER BY s.skill_name
                """, String.class, applicationId);
        Map<String, Object> result = new HashMap<>();
        result.put("enabled", isEnabled(student));
        if (!skills.isEmpty()) {
            JsonNode response = aiEngine.internalInterviewRequest(HttpMethod.POST,
                    "/learning-path",
                    json.valueToTree(Map.of("owner_user_id", student.toString(), "skills", skills)))
                    .block(Duration.ofSeconds(10));
            if (response != null) {
                result.putAll(json.convertValue(response.path("data"), new TypeReference<Map<String, Object>>() {}));
            }
        }
        result.put("excluded", database.queryForList("""
                SELECT o.session_id AS "sessionId", o.concept_id AS "conceptId",
                       o.focus_title AS "title", o.skill_id AS "skillName"
                FROM evi_learning_observations o
                JOIN interview_sessions s ON s.id = o.session_id
                WHERE s.owner_user_id = ? AND s.mode = 'STUDENT' AND s.deleted_at IS NULL AND o.excluded_at IS NOT NULL
                ORDER BY o.excluded_at DESC LIMIT 10
                """, student));
        return result;
    }

    @Transactional
    public Map<String, Object> setEnabled(boolean enabled) {
        access.requireStudentFeature();
        database.update("""
                INSERT INTO evi_learning_preferences (owner_user_id, enabled) VALUES (?, ?)
                ON CONFLICT (owner_user_id) DO UPDATE SET enabled = EXCLUDED.enabled
                """, identity.student(), enabled);
        return Map.of("enabled", enabled);
    }

    @Transactional
    public Map<String, Object> setExcluded(UUID sessionId, LearningNoteRequest request) {
        access.requireStudentFeature();
        access.requireStudentSession(sessionId);
        int changed = database.update("""
                UPDATE evi_learning_observations SET excluded_at = CASE WHEN ? THEN now() END
                WHERE session_id = ? AND skill_id = lower(btrim(?)) AND concept_id = ?
                """, request.excluded(), sessionId, request.skillName(), request.conceptId());
        if (changed == 0) throw InterviewAccessService.notFound();
        return Map.of("excluded", request.excluded());
    }

    private boolean isEnabled(UUID student) {
        return database.queryForList("SELECT enabled FROM evi_learning_preferences WHERE owner_user_id = ?",
                Boolean.class, student).stream().findFirst().orElse(true);
    }
}
