
package com.matching.application.service;

import com.matching.application.error.AppException;
import com.matching.application.error.ErrorCode;
import com.matching.contract.response.JobDetails;
import com.matching.infrastructure.persistence.repository.JobDescriptionRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.util.Arrays;
import java.util.List;
import java.util.UUID;

@Service
@RequiredArgsConstructor
public class PublicationService {
    private static final ZoneId RECRUITMENT_ZONE = ZoneId.of("Asia/Ho_Chi_Minh");
    private static final String PUBLIC_QUERY = """
            SELECT j.id,j.title,j.raw_content,j.level,j.deadline,j.revision,j.location,j.work_mode,o.name,
                   ARRAY(SELECT s.skill_name FROM required_skills s WHERE s.jd_id=j.id ORDER BY s.skill_name) AS skills
            FROM job_descriptions j JOIN organizations o ON o.id=j.organization_id
            WHERE j.publication_status='PUBLISHED' AND j.status='APPROVED' AND j.deadline>=?
            """;
    private static final RowMapper<Opening> OPENING = (rs, i) -> new Opening(
            rs.getObject("id", UUID.class), rs.getString("title"), rs.getString("raw_content"),
            rs.getString("name"), rs.getString("level"), rs.getObject("deadline", LocalDate.class),
            rs.getLong("revision"), rs.getString("location"), rs.getString("work_mode"),
            Arrays.asList((String[]) rs.getArray("skills").getArray()));

    private final JobDescriptionRepository jobs;
    private final JobCatalogService catalog;
    private final RecruitmentIdentity identity;
    private final JdbcTemplate database;

    @Transactional
    public JobDetails transition(UUID id, long version, String action) {
        identity.requireJob(id);
        var job = jobs.findForUpdate(id).orElseThrow(PublicationService::closed);
        if (job.getVersion() != version) throw new AppException(ErrorCode.CONFLICT, "Tin đã thay đổi. Hãy tải lại.");
        String state = job.getPublicationStatus();
        String next = switch (action) {
            case "publish" -> "DRAFT".equals(state) ? "PUBLISHED" : null;
            case "pause" -> "PUBLISHED".equals(state) ? "PAUSED" : null;
            case "resume" -> "PAUSED".equals(state) ? "PUBLISHED" : null;
            case "close" -> List.of("PUBLISHED", "PAUSED").contains(state) ? "CLOSED" : null;
            default -> null;
        };
        if (next == null) throw new AppException(ErrorCode.CONFLICT, "Không thể chuyển trạng thái tin.");
        if ("PUBLISHED".equals(next) && (!"APPROVED".equals(job.getStatus()) || job.getRequiredSkills().isEmpty()
                || job.getDeadline() == null || job.getDeadline().isBefore(today()))) {
            throw new AppException(ErrorCode.CONFLICT, "Duyệt kỹ năng và đặt hạn còn hiệu lực trước khi đăng.");
        }
        if ("DRAFT".equals(state)) job.setPublishedAt(OffsetDateTime.now());
        job.setPublicationStatus(next);
        return catalog.details(jobs.saveAndFlush(job));
    }

    public List<OpeningSummary> list(String keyword, String level, String skill, String location, int page) {
        return database.query(PUBLIC_QUERY + """
                AND (?='' OR strpos(lower(j.title || ' ' || o.name),lower(?))>0)
                AND (?='' OR j.level=?)
                AND (?='' OR EXISTS(SELECT 1 FROM required_skills s WHERE s.jd_id=j.id AND strpos(lower(s.skill_name),lower(?))>0))
                AND (?='' OR strpos(lower(coalesce(j.location,'')),lower(?))>0)
                ORDER BY j.published_at DESC,j.id LIMIT 20 OFFSET ?
                """, OPENING, today(), keyword.strip(), keyword.strip(), level, level, skill.strip(), skill.strip(),
                location.strip(), location.strip(), Math.max(0, Math.min(page, 10000)) * 20)
                .stream().map(o -> new OpeningSummary(o.id(), o.title(), o.company(), o.level(),
                        o.deadline(), o.location(), o.workMode(), o.skills())).toList();
    }

    public Opening detail(UUID id) {
        return database.query(PUBLIC_QUERY + " AND j.id=?", OPENING, today(), id)
                .stream().findFirst().orElseThrow(PublicationService::closed);
    }

    static LocalDate today() {
        return LocalDate.now(RECRUITMENT_ZONE);
    }

    static AppException closed() {
        return new AppException(ErrorCode.RESOURCE_NOT_FOUND, "Tin tuyển dụng hiện không nhận hồ sơ.");
    }

    public record Opening(UUID id, String title, String content, String company, String level, LocalDate deadline,
                          long revision, String location, String workMode, List<String> skills) {}

    public record OpeningSummary(UUID id, String title, String company, String level, LocalDate deadline,
                                 String location, String workMode, List<String> skills) {}
}
