package com.matching.application.service;

import com.matching.application.error.AppException;
import com.matching.application.error.ErrorCode;
import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import java.util.Map;
import java.util.UUID;

@Service
@RequiredArgsConstructor
public class EmployerInboxService {
    private final RecruitmentIdentity identity;
    private final JdbcTemplate database;
    private static final Map<String,String> NEXT = Map.of(
        "SUBMITTED", "REVIEWING", "REVIEWING", "SHORTLISTED",
        "SHORTLISTED", "INTERVIEW", "INTERVIEW", "ACCEPTED");

    @Transactional
    public String transition(UUID id, Long version, String next) {
        var row = database.queryForList("""
            SELECT c.status,c.status_version FROM candidates c JOIN job_descriptions j ON j.id=c.jd_id
            WHERE c.id=? AND j.organization_id=? FOR UPDATE OF c
            """, id, identity.organization()).stream().findFirst().orElseThrow(StudentProfileService::missing);
        String previous = (String) row.get("status");
        if (version == null || !version.equals(row.get("status_version")) || !NEXT.containsKey(previous)
                || (!NEXT.get(previous).equals(next) && !"REJECTED".equals(next))) {
            throw new AppException(ErrorCode.CONFLICT, "Trạng thái không hợp lệ hoặc hồ sơ đã thay đổi. Hãy tải lại.");
        }
        database.update("UPDATE candidates SET status=?,status_version=status_version+1,updated_at=now() WHERE id=?", next, id);
        database.update("INSERT INTO application_events(candidate_id,actor_id,from_status,to_status) VALUES (?,?,?,?)",
                id, identity.account().id(), previous, next);
        return next;
    }

    public Map<String,Object> run(UUID id) {
        return database.queryForList("""
            SELECT r.id,r.status,r.progress AS progress_percent,r.error_code,r.partial,r.evaluation_id,r.batch_id,
                   CASE WHEN r.status='SUCCEEDED' THEN 'COMPLETED'
                        WHEN r.status IN ('QUEUED','RUNNING') THEN 'PROCESSING' ELSE 'FAILED' END AS progress_status
            FROM evaluation_runs r JOIN candidates c ON c.id=r.candidate_id
            JOIN job_descriptions j ON j.id=c.jd_id
            WHERE r.id=? AND j.organization_id=? AND c.status<>'WITHDRAWN'
            """, id, identity.organization()).stream().findFirst().orElseThrow(StudentProfileService::missing);
    }

    @Transactional
    public Map<String,Object> cancel(UUID id) {
        run(id);
        database.update("""
            UPDATE evaluation_runs SET status='CANCELLED',finished_at=now()
            WHERE id=? AND status IN ('QUEUED','RUNNING')
            """, id);
        return run(id);
    }
}
