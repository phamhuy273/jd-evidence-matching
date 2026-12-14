package com.matching.application.service;

import com.matching.application.error.AppException;
import com.matching.application.error.ErrorCode;
import com.matching.configuration.EviProperties;
import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

import java.sql.Array;
import java.time.OffsetDateTime;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

@Service
@RequiredArgsConstructor
public class InterviewAccessService {

    private final EviProperties properties;
    private final RecruitmentIdentity identity;
    private final JdbcTemplate database;

    public void requireEmployerFeature() {
        if (!properties.isEnabled()) {
            throw new AppException(ErrorCode.FEATURE_DISABLED, "Trợ lý phỏng vấn Evi chưa được bật trên môi trường này.");
        }
    }

    public void requireStudentFeature() {
        if (!properties.isEnabled() || !properties.isStudentEnabled()) {
            throw new AppException(ErrorCode.FEATURE_DISABLED, "Chế độ luyện phỏng vấn Evi cho sinh viên chưa được bật.");
        }
    }

    public void requireVoiceFeature() {
        if (!properties.isEnabled() || !properties.isVoiceEnabled()) {
            throw new AppException(ErrorCode.FEATURE_DISABLED, "Tính năng đối thoại giọng nói Evi chưa được bật.");
        }
    }

    public void requireRealtimeFeature() {
        if (!properties.isEnabled() || !properties.isRealtimeEnabled()) {
            throw new AppException(ErrorCode.FEATURE_DISABLED, "Chế độ hội thoại thời gian thực Evi chưa được bật.");
        }
    }

    public boolean isPracticeAssessmentEnabled() {
        return properties.isEnabled() && properties.isStudentEnabled() && properties.isPracticeAssessmentEnabled();
    }

    public EmployerEvaluationScope requireEmployerEvaluation(UUID evaluationId) {
        UUID orgId = identity.organization();
        var list = database.query("""
                SELECT e.id, e.jd_id, e.candidate_id, e.job_revision, e.snapshot_ids,
                       e.assessment_version, e.skills_detail::text,
                       c.name AS candidate_name, j.title AS job_title,
                       j.revision AS current_revision, j.status AS job_status
                FROM evaluation_results e
                JOIN candidates c ON c.id = e.candidate_id
                JOIN job_descriptions j ON j.id = e.jd_id
                WHERE e.id = ? AND j.organization_id = ? AND e.candidate_id IS NOT NULL AND c.status <> 'WITHDRAWN'
                """, (rs, n) -> new EmployerEvaluationScope(
                rs.getObject("id", UUID.class),
                rs.getObject("jd_id", UUID.class),
                rs.getObject("candidate_id", UUID.class),
                orgId,
                rs.getLong("job_revision"),
                readUuidList(rs.getArray("snapshot_ids")),
                rs.getString("assessment_version"),
                rs.getString("skills_detail"),
                rs.getString("candidate_name"),
                rs.getString("job_title"),
                rs.getLong("current_revision"),
                rs.getString("job_status")
        ), evaluationId, orgId);
        return list.stream().findFirst().orElseThrow(InterviewAccessService::notFound);
    }

    public StudentApplicationScope requireStudentApplication(UUID applicationId) {
        UUID studentId = identity.student();
        var list = database.query("""
                SELECT c.id AS application_id, c.jd_id, c.applied_revision, c.status AS application_status,
                       j.title AS job_title, j.revision AS current_revision, j.status AS job_status,
                       o.name AS company
                FROM candidates c
                JOIN job_descriptions j ON j.id = c.jd_id
                JOIN organizations o ON o.id = j.organization_id
                WHERE c.id = ? AND c.student_id = ? AND c.status <> 'WITHDRAWN'
                """, (rs, n) -> new StudentApplicationScope(
                rs.getObject("application_id", UUID.class),
                rs.getObject("jd_id", UUID.class),
                studentId,
                rs.getObject("applied_revision", Long.class),
                rs.getString("application_status"),
                rs.getString("job_title"),
                rs.getString("company"),
                rs.getLong("current_revision"),
                rs.getString("job_status")
        ), applicationId, studentId);
        return list.stream().findFirst().orElseThrow(InterviewAccessService::notFound);
    }

    public SessionHeader requireEmployerSession(UUID sessionId) {
        UUID userId = identity.account().id();
        UUID orgId = identity.organization();
        var list = database.query("""
                SELECT s.id, s.mode, s.owner_user_id, s.organization_id, s.jd_id, s.candidate_id,
                       s.evaluation_id, s.jd_revision, s.duration_minutes, s.language, s.practice_mode,
                       s.allow_partial, s.status, s.version, s.active_card_id, s.expires_at, s.created_at,
                       c.name AS candidate_name, j.title AS job_title, o.name AS company,
                       j.revision AS current_revision, j.status AS job_status
                FROM interview_sessions s
                JOIN candidates c ON c.id = s.candidate_id
                JOIN job_descriptions j ON j.id = s.jd_id
                JOIN organizations o ON o.id = j.organization_id
                WHERE s.id = ? AND s.mode = 'EMPLOYER'
                  AND s.owner_user_id = ? AND s.organization_id = ?
                  AND s.deleted_at IS NULL AND c.status <> 'WITHDRAWN'
                """, (rs, n) -> mapHeader(rs), sessionId, userId, orgId);
        return list.stream().findFirst().orElseThrow(InterviewAccessService::notFound);
    }

    public SessionHeader requireStudentSession(UUID sessionId) {
        UUID studentId = identity.student();
        var list = database.query("""
                SELECT s.id, s.mode, s.owner_user_id, s.organization_id, s.jd_id, s.candidate_id,
                       s.evaluation_id, s.jd_revision, s.duration_minutes, s.language, s.practice_mode,
                       s.allow_partial, s.status, s.version, s.active_card_id, s.expires_at, s.created_at,
                       c.name AS candidate_name, j.title AS job_title, o.name AS company,
                       j.revision AS current_revision, j.status AS job_status
                FROM interview_sessions s
                JOIN candidates c ON c.id = s.candidate_id
                JOIN job_descriptions j ON j.id = s.jd_id
                JOIN organizations o ON o.id = j.organization_id
                WHERE s.id = ? AND s.mode = 'STUDENT'
                  AND s.owner_user_id = ? AND s.organization_id IS NULL AND s.evaluation_id IS NULL
                  AND s.deleted_at IS NULL AND c.status <> 'WITHDRAWN' AND c.student_id = ?
                """, (rs, n) -> mapHeader(rs), sessionId, studentId, studentId);
        return list.stream().findFirst().orElseThrow(InterviewAccessService::notFound);
    }

    public void requireCardInSession(UUID sessionId, UUID cardId) {
        Boolean exists = database.queryForObject(
                "SELECT EXISTS(SELECT 1 FROM interview_cards WHERE id = ? AND session_id = ?)",
                Boolean.class, cardId, sessionId);
        if (!Boolean.TRUE.equals(exists)) {
            throw notFound();
        }
    }

    public static AppException notFound() {
        return new AppException(ErrorCode.RESOURCE_NOT_FOUND, "Không tìm thấy tài nguyên.");
    }

    static List<UUID> readUuidList(Array array) throws java.sql.SQLException {
        if (array == null) return List.of();
        Object raw = array.getArray();
        if (!(raw instanceof Object[] items)) return List.of();
        List<UUID> out = new ArrayList<>(items.length);
        for (Object item : items) {
            if (item instanceof UUID u) out.add(u);
            else if (item != null) out.add(UUID.fromString(item.toString()));
        }
        return out;
    }

    static List<String> readStringList(Array array) throws java.sql.SQLException {
        if (array == null) return List.of();
        Object raw = array.getArray();
        if (!(raw instanceof Object[] items)) return List.of();
        List<String> out = new ArrayList<>(items.length);
        for (Object item : items) {
            if (item != null) out.add(item.toString());
        }
        return out;
    }

    private static SessionHeader mapHeader(java.sql.ResultSet rs) throws java.sql.SQLException {
        return new SessionHeader(
                rs.getObject("id", UUID.class),
                rs.getString("mode"),
                rs.getObject("owner_user_id", UUID.class),
                rs.getObject("organization_id", UUID.class),
                rs.getObject("jd_id", UUID.class),
                rs.getObject("candidate_id", UUID.class),
                rs.getObject("evaluation_id", UUID.class),
                rs.getLong("jd_revision"),
                rs.getInt("duration_minutes"),
                rs.getString("language"),
                rs.getString("practice_mode"),
                rs.getBoolean("allow_partial"),
                rs.getString("status"),
                rs.getLong("version"),
                rs.getObject("active_card_id", UUID.class),
                rs.getObject("expires_at", OffsetDateTime.class),
                rs.getObject("created_at", OffsetDateTime.class),
                rs.getString("candidate_name"),
                rs.getString("job_title"),
                rs.getString("company"),
                rs.getLong("current_revision"),
                rs.getString("job_status")
        );
    }

    public record EmployerEvaluationScope(
            UUID evaluationId, UUID jdId, UUID candidateId, UUID organizationId,
            long jobRevision, List<UUID> snapshotIds, String assessmentVersion, String skillsDetailJson,
            String candidateName, String jobTitle, long currentRevision, String jobStatus
    ) {}

    public record StudentApplicationScope(
            UUID applicationId, UUID jdId, UUID studentId, Long appliedRevision,
            String applicationStatus, String jobTitle, String company, long currentRevision, String jobStatus
    ) {}

    public record SessionHeader(
            UUID sessionId, String mode, UUID ownerUserId, UUID organizationId,
            UUID jdId, UUID candidateId, UUID evaluationId, long jdRevision,
            int durationMinutes, String language, String practiceMode, boolean allowPartial,
            String status, long version, UUID activeCardId, OffsetDateTime expiresAt, OffsetDateTime createdAt,
            String candidateName, String jobTitle, String company, long currentRevision, String jobStatus
    ) {}
}
