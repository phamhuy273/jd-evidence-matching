package com.matching.application.service;

import com.matching.application.error.AppException;
import com.matching.application.error.ErrorCode;
import com.matching.configuration.EviProperties;
import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

import java.time.Instant;
import java.util.Objects;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

@Service
@RequiredArgsConstructor
public class LivePracticeTickets {
    private final EviProperties properties;
    private final RecruitmentIdentity identity;
    private final InterviewAccessService access;
    private final JdbcTemplate database;
    private final ConcurrentHashMap<UUID, Grant> tickets = new ConcurrentHashMap<>();

    public UUID issue(UUID sessionId, UUID cardId, long version) {
        access.requireStudentFeature();
        access.requireVoiceFeature();
        if (!properties.isLiveTranscribeEnabled()) {
            throw new AppException(ErrorCode.FEATURE_DISABLED, "Chép lời trực tiếp chưa được bật.");
        }
        access.requireStudentSession(sessionId);
        Grant grant = new Grant(identity.student(), sessionId, cardId, version, Instant.now().plusSeconds(30));
        if (!isCurrent(grant)) {
            throw new AppException(ErrorCode.FORBIDDEN, "Cần đồng ý thu âm và chọn đúng câu hỏi đang mở.");
        }
        tickets.entrySet().removeIf(entry -> entry.getValue().expires().isBefore(Instant.now())
                || entry.getValue().owner().equals(grant.owner()));
        UUID token = UUID.randomUUID();
        tickets.put(token, grant);
        return token;
    }

    public UUID nativeTicket(UUID sessionId, UUID cardId, long version) {
        if (properties.getNativeUrl().isBlank() || !properties.isRealtimeEnabled()) {
            throw new AppException(ErrorCode.FEATURE_DISABLED, "Native Audio disabled");
        }
        UUID token = issue(sessionId, cardId, version);
        Grant grant = tickets.remove(token);
        if (grant == null || database.update("""
                INSERT INTO evi_native_tickets(session_id,token,owner_id,card_id,version,expires_at)
                SELECT id, ?, owner_user_id, active_card_id, version, now()+interval '30 seconds'
                FROM interview_sessions WHERE id=? AND owner_user_id=? AND practice_mode='MOCK'
                    AND active_card_id=? AND version=?
                ON CONFLICT(session_id) DO UPDATE SET token=excluded.token,card_id=excluded.card_id,
                    version=excluded.version,expires_at=excluded.expires_at
                """, token, sessionId, grant.owner(), cardId, version) != 1) {
            throw new AppException(ErrorCode.FORBIDDEN, "Invalid mock session");
        }
        return token;
    }

    public Grant consume(UUID token, UUID owner) {
        Grant grant = tickets.remove(token);
        if (grant == null || !Objects.equals(owner, grant.owner())
                || grant.expires().isBefore(Instant.now()) || !isCurrent(grant)) return null;
        return grant;
    }

    public boolean isCurrent(Grant grant) {
        return Boolean.TRUE.equals(database.queryForObject("""
                SELECT EXISTS (
                  SELECT 1 FROM interview_sessions s
                  JOIN candidates c ON c.id = s.candidate_id
                  JOIN job_descriptions j ON j.id = s.jd_id
                  WHERE s.id = ? AND s.owner_user_id = ? AND s.mode = 'STUDENT'
                    AND c.student_id = s.owner_user_id AND c.status <> 'WITHDRAWN'
                    AND s.active_card_id = ? AND s.version = ?
                    AND s.deleted_at IS NULL AND (s.expires_at IS NULL OR s.expires_at > NOW())
                    AND (j.status <> 'APPROVED' OR s.jd_revision = j.revision)
                    AND s.status IN ('READY','ACTIVE','PARTIAL')
                    AND EXISTS (SELECT 1 FROM interview_consents k WHERE k.session_id = s.id
                        AND k.actor_id = s.owner_user_id AND k.scope = 'MIC_TRANSCRIPTION'
                        AND k.revoked_at IS NULL)
                )
                """, Boolean.class, grant.session(), grant.owner(), grant.card(), grant.version()));
    }

    public record Grant(UUID owner, UUID session, UUID card, long version, Instant expires) {}
}
