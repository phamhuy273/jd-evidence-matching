
package com.matching.application.service;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.matching.application.error.AppException;
import com.matching.application.error.ErrorCode;
import com.matching.application.port.AiEngineGateway;
import com.matching.configuration.EviProperties;
import com.matching.infrastructure.persistence.repository.JobDescriptionRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpMethod;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.Duration;
import java.time.OffsetDateTime;
import java.util.List;
import java.util.Map;
import java.util.UUID;

@Service
@RequiredArgsConstructor
public class StudentApplicationService {
    private final JdbcTemplate database;
    private final RecruitmentIdentity identity;
    private final StudentProfileService profiles;
    private final PublicationService publication;
    private final JobDescriptionRepository jobs;
    private final AiEngineGateway ai;
    private final ObjectMapper json;
    private final EviProperties eviProperties;

    public Preview preview(UUID jobId, long revision, UUID cvId, List<String> selected) {
        var opening = publication.detail(jobId);
        if (opening.revision() != revision) throw conflict("Tin đã thay đổi. Hãy mở lại trước khi nộp.");
        var profile = profiles.profile();
        if (cvId != null && profile.cvs().stream().noneMatch(cv -> cv.id().equals(cvId))) {
            throw StudentProfileService.missing();
        }
        var urls = selected.stream().map(StudentProfileService::canonicalRepo).distinct().toList();
        if (!profile.repositories().containsAll(urls)) {
            throw StudentProfileService.invalid("Hãy lưu các repository vào hồ sơ trước khi nộp.");
        }
        JsonNode response;
        try {
            response = ai.enterpriseRequest(HttpMethod.POST, "/snapshots/resolve", json.valueToTree(Map.of("urls", urls)))
                    .block(Duration.ofSeconds(40));
        } catch (IllegalStateException timeout) {
            throw new AppException(ErrorCode.SERVICE_UNAVAILABLE, "GitHub phản hồi quá lâu. Vui lòng thử lại.");
        }
        if (response == null || !response.path("data").isArray()) {
            throw new AppException(ErrorCode.SERVICE_UNAVAILABLE, "Chưa xác định được phiên bản GitHub.");
        }
        List<Snapshot> snapshots = java.util.stream.StreamSupport.stream(response.path("data").spliterator(), false)
                .map(row -> new Snapshot(row.path("url").asText(), row.path("sha").asText())).toList();
        if (!snapshots.stream().map(Snapshot::url).toList().equals(urls)
                || snapshots.stream().anyMatch(s -> !s.sha().matches("[a-f0-9]{40}"))) {
            throw new AppException(ErrorCode.SERVICE_UNAVAILABLE, "Phiên bản GitHub trả về không hợp lệ.");
        }
        OffsetDateTime resolvedAt = OffsetDateTime.now();
        OffsetDateTime expiration = resolvedAt.plusMinutes(10);
        UUID id = database.queryForObject("""
                INSERT INTO application_previews(student_id,job_id,job_revision,profile_version,cv_id,snapshots,expires_at)
                VALUES (?,?,?,?,?,?::jsonb,?) RETURNING id
                """, UUID.class, identity.student(), jobId, revision, profile.version(), cvId, encode(snapshots), expiration);
        return new Preview(id, resolvedAt, expiration, profile.name(), profile.email(), cvId, snapshots);
    }

    @Transactional
    public Submission submit(UUID jobId, UUID previewId, String key) {
        if (key == null || !key.matches("[a-zA-Z0-9_-]{8,120}")) {
            throw StudentProfileService.invalid("Thiếu mã xác nhận nộp hồ sơ hợp lệ.");
        }
        UUID student = identity.student();
        var job = jobs.findForUpdate(jobId).orElseThrow(PublicationService::closed);
        var existing = database.query("""
                SELECT id,preview_id,idempotency_key FROM candidates WHERE jd_id=? AND student_id=?
                """, (rs, n) -> new Previous(rs.getObject(1, UUID.class), rs.getObject(2, UUID.class), rs.getString(3)),
                jobId, student).stream().findFirst().orElse(null);
        if (existing != null) {
            if (previewId.equals(existing.previewId()) && key.equals(existing.key())) {
                return new Submission(detail(existing.id()), false);
            }
            throw conflict("Bạn đã ứng tuyển tin này. Mở Đơn đã nộp để xem hồ sơ.");
        }
        if (!"PUBLISHED".equals(job.getPublicationStatus()) || !"APPROVED".equals(job.getStatus())
                || job.getDeadline() == null || job.getDeadline().isBefore(PublicationService.today())) {
            throw PublicationService.closed();
        }
        var preview = database.query("""
                SELECT job_revision,profile_version,cv_id,snapshots::text,expires_at
                FROM application_previews WHERE id=? AND student_id=? AND job_id=?
                """, (rs, n) -> new StoredPreview(rs.getLong(1), rs.getLong(2), rs.getObject(3, UUID.class),
                decode(rs.getString(4)), rs.getObject(5, OffsetDateTime.class)), previewId, student, jobId)
                .stream().findFirst().orElseThrow(() -> conflict("Hãy xem trước lại hồ sơ."));
        var profile = profiles.read(student, true);
        if (!preview.expiresAt().isAfter(OffsetDateTime.now()) || preview.revision() != job.getRevision()
                || preview.profileVersion() != profile.version()) {
            throw conflict("Hồ sơ xem trước đã hết hiệu lực. Hãy kiểm tra và xác nhận lại.");
        }
        UUID id = database.queryForObject("""
                INSERT INTO candidates(jd_id,student_id,name,email,source,applied_revision,cv_document_id,
                                       idempotency_key,preview_id)
                VALUES (?,?,?,?,'STUDENT',?,?,?,?) RETURNING id
                """, UUID.class, jobId, student, profile.name(), profile.email(), job.getRevision(),
                preview.cvId(), key, previewId);
        database.update("INSERT INTO application_events(candidate_id,actor_id,to_status) VALUES (?,?,'SUBMITTED')",
                id, student);
        for (Snapshot snapshot : preview.snapshots()) {
            UUID task = UUID.randomUUID();
            UUID repositoryId = database.queryForObject("""
                    INSERT INTO candidate_repositories(candidate_id,url,requested_ref,task_id,resolved_at)
                    VALUES (?,?,?,?,?) RETURNING id
                    """, UUID.class, id, snapshot.url(), snapshot.sha(), task, preview.expiresAt().minusMinutes(10));
            database.update("INSERT INTO task_outbox(id,repository_id) VALUES (?,?)", task, repositoryId);
        }
        return new Submission(detail(id), true);
    }

    @Transactional(readOnly = true)
    public List<Application> list(int page) {
        return database.query(APPLICATION + " ORDER BY c.created_at DESC,c.id LIMIT 20 OFFSET ?", mapper(),
                identity.student(), Math.max(0, Math.min(page, 10000)) * 20);
    }

    @Transactional(readOnly = true)
    public Application detail(UUID id) {
        return database.query(APPLICATION + " AND c.id=?", mapper(), identity.student(), id)
                .stream().findFirst().orElseThrow(StudentProfileService::missing);
    }

    @Transactional
    public Application withdraw(UUID id) {
        UUID student = identity.student();
        String state = database.query("SELECT status FROM candidates WHERE id=? AND student_id=? FOR UPDATE",
                (rs, n) -> rs.getString(1), id, student).stream().findFirst().orElseThrow(StudentProfileService::missing);
        if ("WITHDRAWN".equals(state)) return detail(id);
        if (List.of("ACCEPTED", "REJECTED").contains(state)) throw conflict("Đơn đã có kết quả tuyển dụng.");
        database.update("UPDATE candidates SET status='WITHDRAWN',status_version=status_version+1,updated_at=now() WHERE id=?", id);
        database.update("""
                UPDATE evaluation_runs SET status='CANCELLED',finished_at=now()
                 WHERE candidate_id=? AND status IN ('QUEUED','RUNNING')
                """, id);
        database.update("""
                UPDATE task_outbox SET cancelled_at=now() WHERE sent_at IS NULL AND repository_id IN
                 (SELECT id FROM candidate_repositories WHERE candidate_id=?)
                """, id);
        database.update("UPDATE candidate_repositories SET status='CANCELLED' WHERE candidate_id=? AND status IN ('PENDING','PROCESSING')",
                id);
        if (eviProperties.isEnabled()) {
            database.update("""
                    UPDATE interview_sessions
                    SET status='CANCELLED', version=version+1, updated_at=now()
                    WHERE candidate_id=? AND status IN ('CREATED','PREPARING','READY','ACTIVE','PARTIAL')
                    """, id);
            database.update("""
                    UPDATE interview_turns
                    SET status='CANCELLED', finished_at=now()
                    WHERE status IN ('QUEUED','RUNNING')
                      AND session_id IN (SELECT id FROM interview_sessions WHERE candidate_id=?)
                    """, id);
            database.update("""
                    UPDATE interview_commands
                    SET cancelled_at=now()
                    WHERE cancelled_at IS NULL
                      AND turn_id IN (
                          SELECT t.id FROM interview_turns t
                          JOIN interview_sessions s ON s.id=t.session_id
                          WHERE s.candidate_id=?
                      )
                    """, id);
        }
        database.update("INSERT INTO application_events(candidate_id,actor_id,from_status,to_status) VALUES (?,?,?,'WITHDRAWN')",
                id, student, state);
        return detail(id);
    }

    private static final String APPLICATION = """
            SELECT c.id,c.jd_id,j.title,o.name AS company,c.status,c.created_at,c.name AS applicant,c.email,j.raw_content,
                   c.applied_revision,c.cv_document_id
            FROM candidates c JOIN job_descriptions j ON j.id=c.jd_id JOIN organizations o ON o.id=j.organization_id
            WHERE c.student_id=?
            """;

    private RowMapper<Application> mapper() {
        return (rs, n) -> {
            UUID id = rs.getObject("id", UUID.class);
            var repositories = database.query("""
                    SELECT url,requested_ref,status,error FROM candidate_repositories WHERE candidate_id=? ORDER BY url
                    """, (repo, i) -> new RepositoryStatus(repo.getString(1), repo.getString(2), repo.getString(3), repo.getString(4)), id);
            return new Application(id, rs.getObject("jd_id", UUID.class), rs.getString("title"), rs.getString("company"),
                    rs.getString("status"), rs.getObject("created_at", OffsetDateTime.class), rs.getString("applicant"),
                    rs.getString("email"), rs.getString("raw_content"), rs.getLong("applied_revision"),
                    rs.getObject("cv_document_id", UUID.class), repositories);
        };
    }

    private String encode(List<Snapshot> snapshots) {
        try {
            return json.writeValueAsString(snapshots);
        } catch (JsonProcessingException ex) {
            throw new IllegalStateException(ex);
        }
    }

    private List<Snapshot> decode(String snapshots) {
        try {
            return json.readerForListOf(Snapshot.class).readValue(snapshots);
        } catch (JsonProcessingException ex) {
            throw new IllegalStateException(ex);
        }
    }

    private static AppException conflict(String message) {
        return new AppException(ErrorCode.CONFLICT, message);
    }

    private record Previous(UUID id, UUID previewId, String key) {}
    private record StoredPreview(long revision, long profileVersion, UUID cvId, List<Snapshot> snapshots, OffsetDateTime expiresAt) {}
    public record Snapshot(String url, String sha) {}
    public record Preview(UUID previewId, OffsetDateTime resolvedAt, OffsetDateTime expiresAt, String name,
                          String email, UUID cvId, List<Snapshot> repositories) {}
    public record RepositoryStatus(String url, String sha, String status, String error) {}
    public record Application(UUID applicationId, UUID jobId, String title, String company, String status,
                              OffsetDateTime submittedAt, String name, String email, String content, long revision,
                              UUID cvId, List<RepositoryStatus> repositories) {}
    public record Submission(Application application, boolean created) {}
}
