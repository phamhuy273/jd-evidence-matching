package com.matching.application.service;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.matching.application.error.AppException;
import com.matching.application.error.ErrorCode;
import com.matching.application.port.AiEngineGateway;
import com.matching.application.port.AiEngineGateway.VoiceAudioPayload;
import com.matching.application.service.InterviewAccessService.SessionHeader;
import com.matching.contract.request.CreateEmployerInterviewRequest;
import com.matching.contract.request.CreateStudentPracticeRequest;
import com.matching.contract.request.FinishInterviewRequest;
import com.matching.contract.request.InterviewConsentRequest;
import com.matching.contract.request.PatchEmployerCardRequest;
import com.matching.contract.request.SubmitEmployerTurnRequest;
import com.matching.contract.request.SubmitStudentTurnRequest;
import com.matching.contract.request.VoiceSpeechRequest;
import com.matching.contract.response.VoiceTranscriptionResponse;
import com.matching.contract.response.EmployerInterviewCardView;
import com.matching.contract.response.EmployerInterviewSessionResponse;
import com.matching.contract.response.InterviewAudioGrantResponse;
import com.matching.contract.response.InterviewEventView;
import com.matching.contract.response.InterviewSessionCreatedResponse;
import com.matching.contract.response.InterviewSessionSummaryItem;
import com.matching.contract.response.InterviewSkillOptionView;
import com.matching.contract.response.InterviewSourceResponse;
import com.matching.contract.response.InterviewTurnResponse;
import com.matching.contract.response.StudentPracticeCardView;
import com.matching.contract.response.StudentPracticeSessionResponse;
import lombok.RequiredArgsConstructor;
import org.springframework.jdbc.core.ConnectionCallback;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.util.UriUtils;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.sql.Array;
import java.sql.Timestamp;
import java.time.Duration;
import java.time.OffsetDateTime;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HexFormat;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

@Service
@RequiredArgsConstructor
public class InterviewSessionService {

    private static final long MAX_AUDIO_BYTES = 8L * 1024L * 1024L;
    private static final String EXPECTED_ASSESSMENT_VERSION = "enterprise-evidence-v10.3";
    private static final Set<Integer> ALLOWED_DURATIONS = Set.of(5, 10, 15);
    private static final Set<String> ALLOWED_LANGUAGES = Set.of("vi", "en");
    private static final Set<String> ALLOWED_PRACTICE_MODES = Set.of("GUIDED", "MOCK");
    private static final Set<String> ALLOWED_CONSENT_SCOPES = Set.of("MIC_TRANSCRIPTION", "TTS_PLAYBACK", "NOTE_STORAGE");
    private static final Set<String> EMPLOYER_TURN_ACTIONS = Set.of("FOLLOW_UP", "SKIP", "SWITCH_SKILL", "CLARIFY");
    private static final Set<String> STUDENT_TURN_ACTIONS = Set.of("ANSWER", "HINT", "SKIP", "SWITCH_SKILL", "CLARIFY");
    private static final Set<String> INTERACTIVE_STATUSES = Set.of("READY", "ACTIVE", "PARTIAL");

    private final InterviewAccessService access;
    private final RecruitmentIdentity identity;
    private final JdbcTemplate database;
    private final ObjectMapper json;
    private final AiEngineGateway aiEngine;

    @Transactional
    public InterviewSessionCreatedResponse createEmployerSession(
            UUID evaluationId, String idempotencyKey, CreateEmployerInterviewRequest rawRequest) {
        access.requireEmployerFeature();
        String key = validateIdempotencyKey(idempotencyKey);
        CreateEmployerInterviewRequest req = rawRequest != null ? rawRequest : new CreateEmployerInterviewRequest(null, null, null, null);
        int duration = normalizeDuration(req.durationMinutes());
        String language = normalizeLanguage(req.language());
        boolean allowPartial = Boolean.TRUE.equals(req.allowPartial());

        var scope = access.requireEmployerEvaluation(evaluationId);
        if (!"APPROVED".equals(scope.jobStatus())
                || scope.jobRevision() != scope.currentRevision()
                || !EXPECTED_ASSESSMENT_VERSION.equals(scope.assessmentVersion())) {
            throw new AppException(ErrorCode.CONFLICT, "Kết quả đối sánh không còn khớp với phiên bản JD hiện tại. Hãy đối sánh lại.");
        }

        RepoState repoState = loadCandidateRepositories(scope.candidateId(), allowPartial);
        if (!repoState.completedRepoIds().equals(scope.snapshotIds())) {
            throw new AppException(ErrorCode.CONFLICT, "Danh sách kho mã nguồn đã thay đổi. Hãy đối sánh lại trước khi mở Evi.");
        }

        List<SkillSnapshotEntry> skillsSnapshot = parseEvaluationSkills(scope.skillsDetailJson(), scope.jobRevision());
        if (skillsSnapshot.isEmpty()) {
            throw new AppException(ErrorCode.UNPROCESSABLE_ENTITY, "Kết quả đối sánh chưa có kỹ năng hợp lệ để chuẩn bị phỏng vấn.");
        }
        List<String> selectedKeys = resolveSelectedSkillKeys(skillsSnapshot, req.skillKeys());

        String requestHash = sha256Json(Map.of(
                "mode", "EMPLOYER",
                "evaluationId", evaluationId.toString(),
                "jdRevision", scope.jobRevision(),
                "durationMinutes", duration,
                "language", language,
                "allowPartial", allowPartial,
                "skillKeys", selectedKeys
        ));

        return createOrReuseSession(new SessionCreateSpec(
                "EMPLOYER",
                identity.account().id(),
                scope.organizationId(),
                scope.jdId(),
                scope.candidateId(),
                evaluationId,
                scope.jobRevision(),
                repoState.completedRepoIds(),
                repoState.indexVersion(),
                scope.assessmentVersion(),
                skillsSnapshot,
                selectedKeys,
                duration,
                language,
                "INTERVIEW",
                allowPartial,
                key,
                requestHash
        ));
    }

    @Transactional
    public InterviewSessionCreatedResponse createStudentSession(
            UUID applicationId, String idempotencyKey, CreateStudentPracticeRequest rawRequest) {
        access.requireStudentFeature();
        String key = validateIdempotencyKey(idempotencyKey);
        CreateStudentPracticeRequest req = rawRequest != null ? rawRequest : new CreateStudentPracticeRequest(null, null, null, null, null);
        int duration = normalizeDuration(req.durationMinutes());
        String language = normalizeLanguage(req.language());
        String practiceMode = normalizePracticeMode(req.practiceMode());
        boolean allowPartial = Boolean.TRUE.equals(req.allowPartial());

        var scope = access.requireStudentApplication(applicationId);
        if (scope.appliedRevision() == null
                || !"APPROVED".equals(scope.jobStatus())
                || scope.appliedRevision() != scope.currentRevision()) {
            throw new AppException(ErrorCode.CONFLICT, "JD đã thay đổi so với thời điểm nộp đơn (STALE).");
        }

        RepoState repoState = loadCandidateRepositories(scope.applicationId(), allowPartial);
        List<SkillSnapshotEntry> skillsSnapshot = loadApprovedSkillsForStudent(scope.jdId(), scope.appliedRevision());
        if (skillsSnapshot.isEmpty()) {
            throw new AppException(ErrorCode.UNPROCESSABLE_ENTITY, "JD chưa có kỹ năng hợp lệ để bắt đầu luyện phỏng vấn.");
        }
        List<String> selectedKeys = resolveSelectedSkillKeys(skillsSnapshot, req.skillKeys());

        String requestHash = sha256Json(Map.of(
                "mode", "STUDENT",
                "applicationId", applicationId.toString(),
                "jdRevision", scope.appliedRevision(),
                "durationMinutes", duration,
                "language", language,
                "practiceMode", practiceMode,
                "allowPartial", allowPartial,
                "skillKeys", selectedKeys
        ));

        return createOrReuseSession(new SessionCreateSpec(
                "STUDENT",
                scope.studentId(),
                null,
                scope.jdId(),
                scope.applicationId(),
                null,
                scope.appliedRevision(),
                repoState.completedRepoIds(),
                repoState.indexVersion(),
                "student-practice-v1",
                skillsSnapshot,
                selectedKeys,
                duration,
                language,
                practiceMode,
                allowPartial,
                key,
                requestHash
        ));
    }

    @Transactional(readOnly = true)
    public List<InterviewSessionSummaryItem> listEmployerSessions(UUID evaluationId) {
        access.requireEmployerFeature();
        access.requireEmployerEvaluation(evaluationId);
        return database.query("""
                SELECT id, status, duration_minutes, language, practice_mode, version, created_at, updated_at
                FROM interview_sessions
                WHERE mode = 'EMPLOYER' AND evaluation_id = ? AND owner_user_id = ? AND organization_id = ?
                  AND deleted_at IS NULL
                ORDER BY created_at DESC
                LIMIT 10
                """, (rs, n) -> new InterviewSessionSummaryItem(
                rs.getObject("id", UUID.class),
                rs.getString("status"),
                rs.getInt("duration_minutes"),
                rs.getString("language"),
                rs.getString("practice_mode"),
                rs.getLong("version"),
                rs.getObject("created_at", OffsetDateTime.class),
                rs.getObject("updated_at", OffsetDateTime.class)
        ), evaluationId, identity.account().id(), identity.organization());
    }

    @Transactional(readOnly = true)
    public List<InterviewSessionSummaryItem> listStudentSessions(UUID applicationId) {
        access.requireStudentFeature();
        access.requireStudentApplication(applicationId);
        UUID studentId = identity.student();
        return database.query("""
                SELECT id, status, duration_minutes, language, practice_mode, version, created_at, updated_at
                FROM interview_sessions
                WHERE mode = 'STUDENT' AND candidate_id = ? AND owner_user_id = ? AND organization_id IS NULL
                  AND deleted_at IS NULL
                ORDER BY created_at DESC
                LIMIT 10
                """, (rs, n) -> new InterviewSessionSummaryItem(
                rs.getObject("id", UUID.class),
                rs.getString("status"),
                rs.getInt("duration_minutes"),
                rs.getString("language"),
                rs.getString("practice_mode"),
                rs.getLong("version"),
                rs.getObject("created_at", OffsetDateTime.class),
                rs.getObject("updated_at", OffsetDateTime.class)
        ), applicationId, studentId);
    }

    @Transactional(readOnly = true)
    public EmployerInterviewSessionResponse getEmployerSession(UUID sessionId, int afterSeq) {
        access.requireEmployerFeature();
        SessionHeader header = access.requireEmployerSession(sessionId);
        String effectiveStatus = effectiveStatus(header);
        List<InterviewSkillOptionView> skills = loadSessionSkills(sessionId);
        List<EmployerInterviewCardView> cards = loadEmployerCards(sessionId);
        List<InterviewEventView> events = loadEvents(sessionId, afterSeq);
        InterviewTurnResponse activeTurn = loadActiveTurn(sessionId, header.version());
        Map<String, Object> summary = loadLatestTurnResult(sessionId, "FINISH", "summary");
        int lastSeq = Math.max(afterSeq, maxSeq(events, sessionId));
        Map<String, Boolean> consents = loadActiveConsents(sessionId, identity.account().id());
        return new EmployerInterviewSessionResponse(
                header.sessionId(),
                header.evaluationId(),
                header.candidateId(),
                header.candidateName(),
                header.jdId(),
                header.jobTitle(),
                header.jdRevision(),
                header.durationMinutes(),
                header.language(),
                header.allowPartial(),
                effectiveStatus,
                header.version(),
                lastSeq,
                header.expiresAt(),
                header.createdAt(),
                skills,
                activeTurn,
                summary,
                cards,
                events,
                consents
        );
    }

    @Transactional(readOnly = true)
    public StudentPracticeSessionResponse getStudentSession(UUID sessionId, int afterSeq) {
        access.requireStudentFeature();
        SessionHeader header = access.requireStudentSession(sessionId);
        String effectiveStatus = effectiveStatus(header);
        List<InterviewSkillOptionView> skills = loadSessionSkills(sessionId);
        List<StudentPracticeCardView> cards = loadStudentCards(sessionId);
        List<InterviewEventView> events = loadEvents(sessionId, afterSeq);
        InterviewTurnResponse activeTurn = loadActiveTurn(sessionId, header.version());
        UUID effectiveActiveCardId = header.activeCardId() != null
                ? header.activeCardId()
                : (cards.isEmpty() ? null : cards.get(cards.size() - 1).id());
        Map<String, Object> latestFeedback = "GUIDED".equals(header.practiceMode())
                ? loadLatestStudentFeedback(sessionId)
                : null;
        Map<String, Object> latestReview = ("GUIDED".equals(header.practiceMode()) && access.isPracticeAssessmentEnabled())
                ? loadLatestStudentReview(sessionId)
                : null;
        Map<String, Object> latestHint = "GUIDED".equals(header.practiceMode())
                ? loadLatestStudentHint(sessionId, effectiveActiveCardId)
                : null;
        Map<String, Object> summary = "COMPLETED".equals(effectiveStatus)
                ? loadLatestTurnResult(sessionId, "FINISH", "summary")
                : null;
        int lastSeq = Math.max(afterSeq, maxSeq(events, sessionId));
        Map<String, Boolean> consents = loadActiveConsents(sessionId, identity.student());
        return new StudentPracticeSessionResponse(
                header.sessionId(),
                header.candidateId(),
                header.jdId(),
                header.jobTitle(),
                header.company(),
                header.jdRevision(),
                header.durationMinutes(),
                header.language(),
                header.practiceMode(),
                header.allowPartial(),
                effectiveStatus,
                header.version(),
                lastSeq,
                header.expiresAt(),
                header.createdAt(),
                skills,
                activeTurn,
                latestFeedback,
                latestReview,
                latestHint,
                summary,
                effectiveActiveCardId,
                cards,
                events,
                consents
        );
    }

    @Transactional
    public InterviewSessionCreatedResponse submitEmployerTurn(
            UUID sessionId, String idempotencyKey, SubmitEmployerTurnRequest req) {
        access.requireEmployerFeature();
        SessionHeader header = access.requireEmployerSession(sessionId);
        String key = validateIdempotencyKey(idempotencyKey);
        if (req == null || req.action() == null) {
            throw new AppException(ErrorCode.INVALID_INPUT_DATA, "Thiếu loại hành động lượt phỏng vấn.");
        }
        String action = req.action().strip().toUpperCase();
        if (!EMPLOYER_TURN_ACTIONS.contains(action)) {
            throw new AppException(ErrorCode.INVALID_INPUT_DATA, "Hành động HR chỉ hỗ trợ FOLLOW_UP, SKIP, SWITCH_SKILL hoặc CLARIFY.");
        }
        String inputMode = normalizeInputMode(req.inputMode());
        String note = req.note() == null ? "" : req.note().strip();
        if ("FOLLOW_UP".equals(action) && note.isEmpty()) {
            throw new AppException(ErrorCode.INVALID_INPUT_DATA, "Cần nhập ghi chú hoặc câu trả lời tóm tắt để Evi gợi ý câu hỏi tiếp theo.");
        }
        return submitTurnInternal(header, key, action, req.version(), req.cardId(), note, req.skillKey(), inputMode);
    }

    @Transactional
    public InterviewSessionCreatedResponse submitStudentTurn(
            UUID sessionId, String idempotencyKey, SubmitStudentTurnRequest req) {
        access.requireStudentFeature();
        SessionHeader header = access.requireStudentSession(sessionId);
        String key = validateIdempotencyKey(idempotencyKey);
        if (req == null || req.action() == null) {
            throw new AppException(ErrorCode.INVALID_INPUT_DATA, "Thiếu loại hành động luyện tập.");
        }
        String action = req.action().strip().toUpperCase();
        if (!STUDENT_TURN_ACTIONS.contains(action)) {
            throw new AppException(ErrorCode.INVALID_INPUT_DATA, "Hành động sinh viên chỉ hỗ trợ ANSWER, HINT, SKIP, SWITCH_SKILL hoặc CLARIFY.");
        }
        if ("MOCK".equalsIgnoreCase(header.practiceMode()) && "HINT".equals(action)) {
            throw new AppException(ErrorCode.INVALID_INPUT_DATA, "Chế độ thi thử không hỗ trợ gợi ý.");
        }
        String inputMode = normalizeInputMode(req.inputMode());
        String answer = req.answer() == null ? "" : req.answer().strip();
        if ("ANSWER".equals(action) && answer.isEmpty()) {
            throw new AppException(ErrorCode.INVALID_INPUT_DATA, "Cần nhập nội dung trả lời trước khi gửi lượt.");
        }
        if (Set.of("ANSWER", "HINT", "CLARIFY", "SKIP").contains(action)) {
            if (req.cardId() == null) {
                throw new AppException(ErrorCode.INVALID_INPUT_DATA, "Thiếu mã câu hỏi đang thực hiện.");
            }
            if (header.activeCardId() != null && !header.activeCardId().equals(req.cardId())) {
                throw new AppException(ErrorCode.CONFLICT, "Câu hỏi hiện tại đã chuyển sang lượt khác. Vui lòng tải lại trang.");
            }
        }
        return submitTurnInternal(header, key, action, req.version(), req.cardId(), answer, req.skillKey(), inputMode);
    }

    @Transactional
    public InterviewSessionCreatedResponse finishEmployerSession(
            UUID sessionId, String idempotencyKey, FinishInterviewRequest req) {
        access.requireEmployerFeature();
        SessionHeader header = access.requireEmployerSession(sessionId);
        String key = validateIdempotencyKey(idempotencyKey);
        long expectedVersion = req != null ? req.version() : header.version();
        return submitTurnInternal(header, key, "FINISH", expectedVersion, null, "", null, "TEXT");
    }

    @Transactional
    public InterviewSessionCreatedResponse finishStudentSession(
            UUID sessionId, String idempotencyKey, FinishInterviewRequest req) {
        access.requireStudentFeature();
        SessionHeader header = access.requireStudentSession(sessionId);
        String key = validateIdempotencyKey(idempotencyKey);
        long expectedVersion = req != null ? req.version() : header.version();
        return submitTurnInternal(header, key, "FINISH", expectedVersion, null, "", null, "TEXT");
    }

    @Transactional(readOnly = true)
    public InterviewSourceResponse getEmployerSource(UUID sessionId, String sourceKey) {
        access.requireEmployerFeature();
        access.requireEmployerSession(sessionId);
        return loadSource(sessionId, sourceKey);
    }

    @Transactional(readOnly = true)
    public InterviewSourceResponse getStudentSource(UUID sessionId, String sourceKey) {
        access.requireStudentFeature();
        access.requireStudentSession(sessionId);
        return loadSource(sessionId, sourceKey);
    }

    @Transactional(readOnly = true)
    public InterviewTurnResponse getEmployerTurn(UUID sessionId, UUID turnId) {
        access.requireEmployerFeature();
        SessionHeader header = access.requireEmployerSession(sessionId);
        return loadTurn(sessionId, turnId, header.version());
    }

    @Transactional(readOnly = true)
    public InterviewTurnResponse getStudentTurn(UUID sessionId, UUID turnId) {
        access.requireStudentFeature();
        SessionHeader header = access.requireStudentSession(sessionId);
        return loadTurn(sessionId, turnId, header.version());
    }

    @Transactional(readOnly = true)
    public InterviewAudioGrantResponse getEmployerAudio(UUID sessionId, UUID audioId) {
        access.requireEmployerFeature();
        access.requireEmployerSession(sessionId);
        return loadAudioGrant(sessionId, audioId);
    }

    @Transactional(readOnly = true)
    public InterviewAudioGrantResponse getStudentAudio(UUID sessionId, UUID audioId) {
        access.requireStudentFeature();
        access.requireStudentSession(sessionId);
        return loadAudioGrant(sessionId, audioId);
    }

    @Transactional
    public EmployerInterviewCardView patchEmployerCard(UUID sessionId, UUID cardId, PatchEmployerCardRequest req) {
        access.requireEmployerFeature();
        access.requireEmployerSession(sessionId);
        access.requireCardInSession(sessionId, cardId);
        if (req == null) {
            throw new AppException(ErrorCode.INVALID_INPUT_DATA, "Thiếu thông tin cập nhật thẻ câu hỏi.");
        }
        if (req.pinned() != null || req.skipped() != null || req.displayOrder() != null || req.approvedForSpeech() != null) {
            database.update("""
                    UPDATE interview_cards
                    SET pinned = COALESCE(?, pinned),
                        skipped = COALESCE(?, skipped),
                        display_order = COALESCE(?, display_order),
                        approved_for_speech = COALESCE(?, approved_for_speech),
                        updated_at = now()
                    WHERE id = ? AND session_id = ?
                    """, req.pinned(), req.skipped(), req.displayOrder(), req.approvedForSpeech(), cardId, sessionId);
        }
        if (req.interviewerNote() != null) {
            database.update("""
                    INSERT INTO interview_card_private_notes (card_id, session_id, interviewer_note, updated_at)
                    VALUES (?, ?, ?, now())
                    ON CONFLICT (card_id) DO UPDATE
                    SET interviewer_note = EXCLUDED.interviewer_note, updated_at = now()
                    """, cardId, sessionId, req.interviewerNote());
        }
        database.update("UPDATE interview_sessions SET version = version + 1, updated_at = now() WHERE id = ?", sessionId);
        return loadEmployerCards(sessionId).stream()
                .filter(card -> card.id().equals(cardId))
                .findFirst()
                .orElseThrow(InterviewAccessService::notFound);
    }

    @Transactional
    public Map<String, Object> recordEmployerConsent(UUID sessionId, InterviewConsentRequest req) {
        access.requireEmployerFeature();
        access.requireEmployerSession(sessionId);
        return persistConsent(sessionId, identity.account().id(), req);
    }

    @Transactional
    public Map<String, Object> recordStudentConsent(UUID sessionId, InterviewConsentRequest req) {
        access.requireStudentFeature();
        access.requireStudentSession(sessionId);
        return persistConsent(sessionId, identity.student(), req);
    }

    @Transactional(readOnly = true)
    public VoiceAudioPayload synthesizeEmployerSpeech(UUID sessionId, VoiceSpeechRequest req) {
        access.requireVoiceFeature();
        SessionHeader header = access.requireEmployerSession(sessionId);
        return synthesizeSpeechInternal(header, req, true);
    }

    @Transactional(readOnly = true)
    public VoiceAudioPayload synthesizeStudentSpeech(UUID sessionId, VoiceSpeechRequest req) {
        access.requireVoiceFeature();
        SessionHeader header = access.requireStudentSession(sessionId);
        return synthesizeSpeechInternal(header, req, false);
    }

    @Transactional(readOnly = true)
    public VoiceTranscriptionResponse transcribeEmployerAudio(UUID sessionId, MultipartFile audio) {
        access.requireVoiceFeature();
        SessionHeader header = access.requireEmployerSession(sessionId);
        return transcribeAudioInternal(header, identity.account().id(), audio);
    }

    @Transactional(readOnly = true)
    public VoiceTranscriptionResponse transcribeStudentAudio(UUID sessionId, MultipartFile audio) {
        access.requireVoiceFeature();
        SessionHeader header = access.requireStudentSession(sessionId);
        return transcribeAudioInternal(header, identity.student(), audio);
    }

    private VoiceAudioPayload synthesizeSpeechInternal(SessionHeader header, VoiceSpeechRequest req, boolean requireApproval) {
        if (req == null || req.cardId() == null || req.playbackId() == null || req.playbackId().isBlank()) {
            throw new AppException(ErrorCode.INVALID_INPUT_DATA, "Thiếu mã thẻ câu hỏi hoặc mã phát playbackId.");
        }
        String effective = effectiveStatus(header);
        if (!INTERACTIVE_STATUSES.contains(effective)) {
            throw new AppException(ErrorCode.CONFLICT, "Phiên không ở trạng thái có thể phát câu hỏi (" + effective + ").");
        }
        var rows = database.query("""
                SELECT question, approved_for_speech
                FROM interview_cards
                WHERE id = ? AND session_id = ?
                """, (rs, n) -> new Object[]{rs.getString("question"), rs.getBoolean("approved_for_speech")},
                req.cardId(), header.sessionId());
        if (rows.isEmpty()) {
            throw InterviewAccessService.notFound();
        }
        String question = (String) rows.get(0)[0];
        boolean approved = Boolean.TRUE.equals(rows.get(0)[1]);
        if (requireApproval && !approved) {
            throw new AppException(ErrorCode.UNPROCESSABLE_ENTITY, "Hãy duyệt câu hỏi để phát âm trước khi cho Evi đọc.");
        }
        if (question == null || question.isBlank()) {
            throw new AppException(ErrorCode.UNPROCESSABLE_ENTITY, "Thẻ câu hỏi không có nội dung để đọc.");
        }
        return aiEngine.synthesizeInterviewSpeech(question, header.language()).block(Duration.ofSeconds(30));
    }

    private VoiceTranscriptionResponse transcribeAudioInternal(SessionHeader header, UUID actorId, MultipartFile audio) {
        String effective = effectiveStatus(header);
        if (!INTERACTIVE_STATUSES.contains(effective)) {
            throw new AppException(ErrorCode.CONFLICT, "Phiên không ở trạng thái nhận chép lời (" + effective + ").");
        }
        Boolean granted = database.queryForObject("""
                SELECT EXISTS(
                    SELECT 1 FROM interview_consents
                    WHERE session_id = ? AND actor_id = ? AND scope = 'MIC_TRANSCRIPTION' AND revoked_at IS NULL
                )
                """, Boolean.class, header.sessionId(), actorId);
        if (!Boolean.TRUE.equals(granted)) {
            throw new AppException(ErrorCode.FORBIDDEN, "Bạn cần cấp quyền thu âm chép lời trước khi dùng micro.");
        }
        if (audio == null || audio.isEmpty()) {
            throw new AppException(ErrorCode.UNPROCESSABLE_ENTITY, "Tệp âm thanh trống. Hãy thử thu lại hoặc nhập chữ.");
        }
        if (audio.getSize() > MAX_AUDIO_BYTES) {
            throw new AppException(ErrorCode.PAYLOAD_TOO_LARGE, "Đoạn âm thanh vượt quá giới hạn 8 MiB mỗi lượt.");
        }
        byte[] bytes;
        try {
            bytes = audio.getBytes();
        } catch (IOException ex) {
            throw new AppException(ErrorCode.UNPROCESSABLE_ENTITY, "Không đọc được dữ liệu âm thanh vừa tải lên.");
        }
        return aiEngine.transcribeInterviewAudio(bytes, audio.getOriginalFilename(), audio.getContentType(), header.language())
                .block(Duration.ofSeconds(30));
    }

    private Map<String, Boolean> loadActiveConsents(UUID sessionId, UUID actorId) {
        List<String> active = database.queryForList("""
                SELECT DISTINCT scope
                FROM interview_consents
                WHERE session_id = ? AND actor_id = ? AND revoked_at IS NULL
                """, String.class, sessionId, actorId);
        Map<String, Boolean> map = new HashMap<>();
        for (String scope : ALLOWED_CONSENT_SCOPES) {
            map.put(scope, active.contains(scope));
        }
        return map;
    }

    @Transactional
    public Map<String, Object> cancelEmployerSession(UUID sessionId) {
        access.requireEmployerFeature();
        access.requireEmployerSession(sessionId);
        return cancelSessionInternal(sessionId);
    }

    @Transactional
    public Map<String, Object> cancelStudentSession(UUID sessionId) {
        access.requireStudentFeature();
        access.requireStudentSession(sessionId);
        return cancelSessionInternal(sessionId);
    }

    @Transactional
    public Map<String, Object> deleteEmployerSession(UUID sessionId) {
        access.requireEmployerFeature();
        access.requireEmployerSession(sessionId);
        return deleteSessionInternal(sessionId);
    }

    @Transactional
    public Map<String, Object> deleteStudentSession(UUID sessionId) {
        access.requireStudentFeature();
        access.requireStudentSession(sessionId);
        return deleteSessionInternal(sessionId);
    }

    private InterviewSessionCreatedResponse createOrReuseSession(SessionCreateSpec spec) {
        String skillsJson;
        try {
            skillsJson = json.writeValueAsString(spec.skillsSnapshot());
        } catch (JsonProcessingException ex) {
            throw new IllegalStateException("Không thể tuần tự hóa danh sách kỹ năng.", ex);
        }

        UUID insertedSessionId = database.execute((ConnectionCallback<UUID>) conn -> {
            String sql = """
                    INSERT INTO interview_sessions (
                        mode, owner_user_id, organization_id, jd_id, candidate_id, evaluation_id,
                        jd_revision, snapshot_ids, index_version, assessment_version, skills_snapshot,
                        selected_skill_keys, duration_minutes, language, practice_mode, allow_partial,
                        idempotency_key, request_hash, status, version
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?::jsonb, ?, ?, ?, ?, ?, ?, ?, 'PREPARING', 1)
                    ON CONFLICT (mode, owner_user_id, candidate_id, idempotency_key)
                    WHERE idempotency_key IS NOT NULL AND deleted_at IS NULL
                    DO NOTHING
                    RETURNING id
                    """;
            try (var ps = conn.prepareStatement(sql)) {
                Array snapshotArray = conn.createArrayOf("uuid", spec.snapshotIds().toArray(UUID[]::new));
                Array selectedArray = conn.createArrayOf("text", spec.selectedSkillKeys().toArray(String[]::new));
                ps.setString(1, spec.mode());
                ps.setObject(2, spec.ownerUserId());
                ps.setObject(3, spec.organizationId());
                ps.setObject(4, spec.jdId());
                ps.setObject(5, spec.candidateId());
                ps.setObject(6, spec.evaluationId());
                ps.setLong(7, spec.jdRevision());
                ps.setArray(8, snapshotArray);
                ps.setString(9, spec.indexVersion());
                ps.setString(10, spec.assessmentVersion());
                ps.setString(11, skillsJson);
                ps.setArray(12, selectedArray);
                ps.setInt(13, spec.durationMinutes());
                ps.setString(14, spec.language());
                ps.setString(15, spec.practiceMode());
                ps.setBoolean(16, spec.allowPartial());
                ps.setString(17, spec.idempotencyKey());
                ps.setString(18, spec.requestHash());
                try (var rs = ps.executeQuery()) {
                    return rs.next() ? rs.getObject(1, UUID.class) : null;
                }
            }
        });

        if (insertedSessionId != null) {
            UUID turnId = database.queryForObject("""
                    INSERT INTO interview_turns (session_id, kind, status, attempt, request_key, request_hash)
                    VALUES (?, 'PREPARE', 'QUEUED', 0, ?, ?)
                    RETURNING id
                    """, UUID.class, insertedSessionId, "prepare:" + spec.idempotencyKey(), spec.requestHash());
            database.update("INSERT INTO interview_commands (turn_id, attempt) VALUES (?, 0)", turnId);
            return new InterviewSessionCreatedResponse(insertedSessionId, turnId, 1L, "PREPARING", false);
        }

        var existing = database.query("""
                SELECT id, request_hash, status, version
                FROM interview_sessions
                WHERE mode = ? AND owner_user_id = ? AND candidate_id = ?
                  AND idempotency_key = ? AND deleted_at IS NULL
                """, (rs, n) -> new ExistingSessionRow(
                rs.getObject("id", UUID.class),
                rs.getString("request_hash"),
                rs.getString("status"),
                rs.getLong("version")
        ), spec.mode(), spec.ownerUserId(), spec.candidateId(), spec.idempotencyKey()).stream().findFirst().orElseThrow(
                () -> new AppException(ErrorCode.CONFLICT, "Phiên đang thay đổi. Vui lòng thử lại."));

        if (!spec.requestHash().equals(existing.requestHash())) {
            throw new AppException(ErrorCode.CONFLICT, "Khóa chống gửi trùng đã dùng cho cấu hình phiên khác.");
        }

        UUID existingTurnId = database.query("""
                SELECT id FROM interview_turns WHERE session_id = ? AND request_key = ?
                """, (rs, n) -> rs.getObject(1, UUID.class), existing.id(), "prepare:" + spec.idempotencyKey())
                .stream().findFirst().orElse(null);

        return new InterviewSessionCreatedResponse(
                existing.id(), existingTurnId, existing.version(), existing.status(), true);
    }

    private RepoState loadCandidateRepositories(UUID candidateId, boolean allowPartial) {
        var rows = database.query("""
                SELECT cr.status, cr.repo_id, COALESCE(r.pipeline_version, '') AS pipeline_version
                FROM candidate_repositories cr
                LEFT JOIN repositories r ON r.id = cr.repo_id
                WHERE cr.candidate_id = ?
                ORDER BY cr.repo_id NULLS LAST, cr.id
                """, (rs, n) -> new RepoRow(
                rs.getString("status"),
                rs.getObject("repo_id", UUID.class),
                rs.getString("pipeline_version")
        ), candidateId);

        if (rows.isEmpty()) {
            throw new AppException(ErrorCode.CONFLICT, "Hồ sơ chưa có kho mã nguồn để phỏng vấn.");
        }
        boolean anyPending = rows.stream().anyMatch(r -> "PENDING".equals(r.status()) || "PROCESSING".equals(r.status()));
        if (anyPending) {
            throw new AppException(ErrorCode.CONFLICT, "Kho mã nguồn vẫn đang lập chỉ mục. Hãy chờ hoàn tất.");
        }
        boolean anyFailed = rows.stream().anyMatch(r -> "FAILED".equals(r.status()));
        if (anyFailed && !allowPartial) {
            throw new AppException(ErrorCode.CONFLICT, "Có kho mã nguồn bị lỗi. Cần xác nhận phạm vi thiếu kho trước khi tiếp tục.");
        }
        Set<UUID> completedIds = new LinkedHashSet<>();
        Set<String> indexVersions = new LinkedHashSet<>();
        for (RepoRow row : rows) {
            if ("COMPLETED".equals(row.status()) && row.repoId() != null) {
                completedIds.add(row.repoId());
                if (row.pipelineVersion() != null && !row.pipelineVersion().isBlank()) {
                    indexVersions.add(row.pipelineVersion());
                }
            }
        }
        if (completedIds.isEmpty()) {
            throw new AppException(ErrorCode.CONFLICT, "Chưa có kho mã nguồn sẵn sàng.");
        }
        List<UUID> sortedIds = completedIds.stream().sorted().toList();
        String combinedVersion = indexVersions.isEmpty() ? "unknown" : String.join(",", indexVersions.stream().sorted().toList());
        return new RepoState(sortedIds, combinedVersion);
    }

    private List<SkillSnapshotEntry> parseEvaluationSkills(String skillsDetailJson, long jdRevision) {
        if (skillsDetailJson == null || skillsDetailJson.isBlank()) return List.of();
        try {
            JsonNode arr = json.readTree(skillsDetailJson);
            if (!arr.isArray()) return List.of();
            List<SkillSnapshotEntry> out = new ArrayList<>();
            for (int i = 0; i < arr.size(); i++) {
                JsonNode item = arr.get(i);
                String name = item.path("skill_name").asText("").strip();
                if (name.isEmpty()) continue;
                out.add(new SkillSnapshotEntry(
                        "rev-" + jdRevision + "-" + i,
                        i,
                        name,
                        item.path("category").asText("OTHER"),
                        item.path("importance").asText("MANDATORY"),
                        item.path("original_context").asText(""),
                        item.path("alternative_group").isNull() ? null : item.path("alternative_group").asText(null)
                ));
            }
            return out;
        } catch (JsonProcessingException ex) {
            throw new IllegalStateException("Không đọc được chi tiết kỹ năng đánh giá.", ex);
        }
    }

    private List<SkillSnapshotEntry> loadApprovedSkillsForStudent(UUID jdId, long jdRevision) {
        var rows = database.query("""
                SELECT s.skill_name, s.category, s.importance, s.original_context, s.alternative_group
                FROM required_skills s
                JOIN job_descriptions j ON j.id = s.jd_id
                WHERE j.id = ? AND j.revision = ? AND j.status = 'APPROVED'
                ORDER BY s.skill_name
                """, (rs, idx) -> new SkillSnapshotEntry(
                "rev-" + jdRevision + "-" + idx,
                idx,
                rs.getString("skill_name"),
                rs.getString("category"),
                rs.getString("importance"),
                rs.getString("original_context") == null ? "" : rs.getString("original_context"),
                rs.getString("alternative_group")
        ), jdId, jdRevision);
        return rows;
    }

    private static List<String> resolveSelectedSkillKeys(List<SkillSnapshotEntry> snapshot, List<String> requestedKeys) {
        if (requestedKeys == null || requestedKeys.isEmpty()) {
            return snapshot.stream().map(SkillSnapshotEntry::skillKey).toList();
        }
        Map<String, SkillSnapshotEntry> byKey = new HashMap<>();
        Map<String, SkillSnapshotEntry> byName = new HashMap<>();
        for (SkillSnapshotEntry entry : snapshot) {
            byKey.put(entry.skillKey(), entry);
            byName.put(entry.skillName().toLowerCase(), entry);
        }
        List<String> resolved = new ArrayList<>();
        Set<String> seen = new LinkedHashSet<>();
        for (String raw : requestedKeys) {
            if (raw == null || raw.isBlank()) continue;
            String trimmed = raw.strip();
            SkillSnapshotEntry match = byKey.get(trimmed);
            if (match == null) match = byName.get(trimmed.toLowerCase());
            if (match == null) {
                throw new AppException(ErrorCode.INVALID_INPUT_DATA, "Kỹ năng không thuộc phạm vi JD: " + trimmed);
            }
            if (seen.add(match.skillKey())) resolved.add(match.skillKey());
        }
        if (resolved.isEmpty()) {
            throw new AppException(ErrorCode.INVALID_INPUT_DATA, "Cần chọn ít nhất một kỹ năng hợp lệ.");
        }
        return resolved;
    }

    private List<EmployerInterviewCardView> loadEmployerCards(UUID sessionId) {
        return database.query("""
                SELECT c.id, c.skill_key, c.skill_name, c.question, c.purpose, c.evidence_level,
                       c.source_keys, c.limitations, c.minutes, c.display_order,
                       c.pinned, c.skipped, c.approved_for_speech,
                       COALESCE(p.listening_points::text, '[]') AS listening_points,
                       p.follow_up_hint, p.interviewer_note
                FROM interview_cards c
                LEFT JOIN interview_card_private_notes p ON p.card_id = c.id
                WHERE c.session_id = ?
                ORDER BY c.display_order, c.created_at
                """, (rs, n) -> new EmployerInterviewCardView(
                rs.getObject("id", UUID.class),
                rs.getString("skill_key"),
                rs.getString("skill_name"),
                rs.getString("question"),
                rs.getString("purpose"),
                rs.getString("evidence_level"),
                InterviewAccessService.readStringList(rs.getArray("source_keys")),
                rs.getString("limitations"),
                rs.getInt("minutes"),
                rs.getInt("display_order"),
                rs.getBoolean("pinned"),
                rs.getBoolean("skipped"),
                rs.getBoolean("approved_for_speech"),
                decodeStringList(rs.getString("listening_points")),
                rs.getString("follow_up_hint"),
                rs.getString("interviewer_note")
        ), sessionId);
    }

    private List<StudentPracticeCardView> loadStudentCards(UUID sessionId) {
        return database.query("""
                SELECT c.id, c.skill_key, c.skill_name, c.question, c.purpose, c.evidence_level,
                       c.source_keys, c.limitations, c.minutes, c.display_order,
                       c.parent_card_id, c.origin_turn_kind
                FROM interview_cards c
                WHERE c.session_id = ?
                ORDER BY c.display_order, c.created_at
                """, (rs, n) -> new StudentPracticeCardView(
                rs.getObject("id", UUID.class),
                rs.getString("skill_key"),
                rs.getString("skill_name"),
                rs.getString("question"),
                rs.getString("purpose"),
                rs.getString("evidence_level"),
                InterviewAccessService.readStringList(rs.getArray("source_keys")),
                rs.getString("limitations"),
                rs.getInt("minutes"),
                rs.getInt("display_order"),
                rs.getObject("parent_card_id", UUID.class),
                rs.getString("origin_turn_kind")
        ), sessionId);
    }

    private List<InterviewEventView> loadEvents(UUID sessionId, int afterSeq) {
        return database.query("""
                SELECT seq, turn_id, tool, status, result_count, elapsed_ms, reason_code, source_keys, created_at
                FROM interview_events
                WHERE session_id = ? AND seq > ?
                ORDER BY seq ASC
                """, (rs, n) -> new InterviewEventView(
                rs.getInt("seq"),
                rs.getObject("turn_id", UUID.class),
                rs.getString("tool"),
                rs.getString("status"),
                rs.getInt("result_count"),
                rs.getInt("elapsed_ms"),
                rs.getString("reason_code"),
                InterviewAccessService.readStringList(rs.getArray("source_keys")),
                rs.getObject("created_at", OffsetDateTime.class)
        ), sessionId, afterSeq);
    }

    private int maxSeq(List<InterviewEventView> events, UUID sessionId) {
        if (!events.isEmpty()) return events.get(events.size() - 1).seq();
        Integer max = database.queryForObject(
                "SELECT COALESCE(MAX(seq), 0) FROM interview_events WHERE session_id = ?",
                Integer.class, sessionId);
        return max != null ? max : 0;
    }

    private InterviewSourceResponse loadSource(UUID sessionId, String sourceKey) {
        if (sourceKey == null || sourceKey.isBlank() || sourceKey.length() > 32) {
            throw InterviewAccessService.notFound();
        }
        return database.query("""
                SELECT s.source_key, s.file_path, s.line_start, s.line_end, s.commit_sha, s.snippet, s.origin,
                       r.repo_url
                FROM interview_sources s
                JOIN repositories r ON r.id = s.repo_id
                WHERE s.session_id = ? AND s.source_key = ?
                """, (rs, n) -> {
            String path = rs.getString("file_path");
            String sha = rs.getString("commit_sha");
            int lineStart = rs.getInt("line_start");
            int lineEnd = rs.getInt("line_end");
            String repoUrl = rs.getString("repo_url").replaceAll("/+$", "");
            String encodedPath = UriUtils.encodePath(path, StandardCharsets.UTF_8);
            String sourceUrl = repoUrl + "/blob/" + sha + "/" + encodedPath + "#L" + lineStart + "-L" + lineEnd;
            return new InterviewSourceResponse(
                    rs.getString("source_key"),
                    path,
                    lineStart,
                    lineEnd,
                    sha,
                    rs.getString("snippet"),
                    rs.getString("origin"),
                    sourceUrl
            );
        }, sessionId, sourceKey.strip()).stream().findFirst().orElseThrow(InterviewAccessService::notFound);
    }

    private InterviewTurnResponse loadTurn(UUID sessionId, UUID turnId, long sessionVersion) {
        return database.query("""
                SELECT id, session_id, kind, status, created_at, finished_at, error_code
                FROM interview_turns
                WHERE id = ? AND session_id = ?
                """, (rs, n) -> new InterviewTurnResponse(
                rs.getObject("id", UUID.class),
                rs.getObject("session_id", UUID.class),
                rs.getString("kind"),
                rs.getString("status"),
                sessionVersion,
                rs.getObject("created_at", OffsetDateTime.class),
                rs.getObject("finished_at", OffsetDateTime.class),
                rs.getString("error_code")
        ), turnId, sessionId).stream().findFirst().orElseThrow(InterviewAccessService::notFound);
    }

    private InterviewAudioGrantResponse loadAudioGrant(UUID sessionId, UUID audioId) {
        return database.query("""
                SELECT id, session_id, card_id, playback_id, expires_at
                FROM interview_audio_grants
                WHERE id = ? AND session_id = ? AND expires_at > now()
                """, (rs, n) -> new InterviewAudioGrantResponse(
                rs.getObject("id", UUID.class),
                rs.getObject("session_id", UUID.class),
                rs.getObject("card_id", UUID.class),
                rs.getString("playback_id"),
                rs.getObject("expires_at", OffsetDateTime.class)
        ), audioId, sessionId).stream().findFirst().orElseThrow(InterviewAccessService::notFound);
    }

    private Map<String, Object> persistConsent(UUID sessionId, UUID actorId, InterviewConsentRequest req) {
        if (!ALLOWED_CONSENT_SCOPES.contains(req.scope())) {
            throw new AppException(ErrorCode.INVALID_INPUT_DATA, "Phạm vi đồng ý không hợp lệ.");
        }
        String policy = (req.policyVersion() == null || req.policyVersion().isBlank())
                ? "evi-voice-v1" : req.policyVersion().strip();
        if (Boolean.TRUE.equals(req.granted())) {
            UUID id = database.queryForObject("""
                    INSERT INTO interview_consents (session_id, actor_id, scope, policy_version)
                    VALUES (?, ?, ?, ?)
                    RETURNING id
                    """, UUID.class, sessionId, actorId, req.scope(), policy);
            return Map.of("consentId", id, "scope", req.scope(), "granted", true, "policyVersion", policy);
        }
        database.update("""
                UPDATE interview_consents
                SET revoked_at = now()
                WHERE session_id = ? AND actor_id = ? AND scope = ? AND revoked_at IS NULL
                """, sessionId, actorId, req.scope());
        return Map.of("scope", req.scope(), "granted", false, "revoked", true);
    }

    private Map<String, Object> cancelSessionInternal(UUID sessionId) {
        database.update("""
                UPDATE interview_sessions
                SET status = 'CANCELLED', version = version + 1, updated_at = now()
                WHERE id = ? AND status IN ('CREATED', 'PREPARING', 'READY', 'ACTIVE', 'PARTIAL')
                """, sessionId);
        database.update("""
                UPDATE interview_turns
                SET status = 'CANCELLED', finished_at = now()
                WHERE session_id = ? AND status IN ('QUEUED', 'RUNNING')
                """, sessionId);
        database.update("""
                UPDATE interview_commands
                SET cancelled_at = now()
                WHERE cancelled_at IS NULL AND turn_id IN (SELECT id FROM interview_turns WHERE session_id = ?)
                """, sessionId);
        String status = database.queryForObject("SELECT status FROM interview_sessions WHERE id = ?", String.class, sessionId);
        return Map.of("sessionId", sessionId, "status", status != null ? status : "CANCELLED");
    }

    private Map<String, Object> deleteSessionInternal(UUID sessionId) {
        cancelSessionInternal(sessionId);
        database.update("""
                UPDATE interview_sessions
                SET deleted_at = now(), updated_at = now()
                WHERE id = ? AND deleted_at IS NULL
                """, sessionId);
        return Map.of("sessionId", sessionId, "deleted", true);
    }

    private static String effectiveStatus(SessionHeader header) {
        if ("APPROVED".equals(header.jobStatus()) && header.jdRevision() != header.currentRevision()) {
            return "STALE";
        }
        if (header.expiresAt() != null && !header.expiresAt().isAfter(OffsetDateTime.now())
                && List.of("CREATED", "PREPARING", "READY", "ACTIVE", "PARTIAL").contains(header.status())) {
            return "EXPIRED";
        }
        return header.status();
    }

    private static String validateIdempotencyKey(String key) {
        if (key == null || !key.matches("[a-zA-Z0-9_.:-]{8,120}")) {
            throw new AppException(ErrorCode.INVALID_INPUT_DATA, "Thiếu khóa chống gửi trùng Idempotency-Key hợp lệ (8–120 ký tự).");
        }
        return key;
    }

    private static int normalizeDuration(Integer value) {
        int duration = value == null ? 10 : value;
        if (!ALLOWED_DURATIONS.contains(duration)) {
            throw new AppException(ErrorCode.INVALID_INPUT_DATA, "Thời lượng phiên chỉ nhận 5, 10 hoặc 15 phút.");
        }
        return duration;
    }

    private static String normalizeLanguage(String value) {
        String lang = (value == null || value.isBlank()) ? "vi" : value.strip().toLowerCase();
        if (!ALLOWED_LANGUAGES.contains(lang)) {
            throw new AppException(ErrorCode.INVALID_INPUT_DATA, "Ngôn ngữ phiên hiện hỗ trợ vi hoặc en.");
        }
        return lang;
    }

    private static String normalizePracticeMode(String value) {
        String mode = (value == null || value.isBlank()) ? "GUIDED" : value.strip().toUpperCase();
        if (!ALLOWED_PRACTICE_MODES.contains(mode)) {
            throw new AppException(ErrorCode.INVALID_INPUT_DATA, "Chế độ luyện tập chỉ nhận GUIDED hoặc MOCK.");
        }
        return mode;
    }

    private List<String> decodeStringList(String rawJson) {
        if (rawJson == null || rawJson.isBlank()) return List.of();
        try {
            return json.readValue(rawJson, new TypeReference<>() {});
        } catch (JsonProcessingException ex) {
            return List.of();
        }
    }

    private String sha256Json(Object payload) {
        try {
            byte[] encoded = json.writeValueAsString(payload).getBytes(StandardCharsets.UTF_8);
            byte[] digest = MessageDigest.getInstance("SHA-256").digest(encoded);
            return HexFormat.of().formatHex(digest);
        } catch (Exception ex) {
            throw new IllegalStateException("Không tạo được mã băm yêu cầu.", ex);
        }
    }

    private InterviewSessionCreatedResponse submitTurnInternal(
            SessionHeader header,
            String idempotencyKey,
            String action,
            long expectedVersion,
            UUID cardId,
            String text,
            String skillKey,
            String inputMode) {
        UUID sessionId = header.sessionId();
        String effective = effectiveStatus(header);
        if ("STALE".equals(effective)) {
            throw new AppException(ErrorCode.CONFLICT, "JD đã thay đổi so với lúc tạo phiên (STALE). Hãy tạo phiên mới.");
        }
        if ("EXPIRED".equals(effective)) {
            throw new AppException(ErrorCode.CONFLICT, "Phiên phỏng vấn đã hết hạn.");
        }

        if (cardId != null) {
            access.requireCardInSession(sessionId, cardId);
        }

        String normalizedSkillKey = skillKey == null || skillKey.isBlank() ? null : skillKey.strip();
        if ("SWITCH_SKILL".equals(action)) {
            if (normalizedSkillKey == null) {
                throw new AppException(ErrorCode.INVALID_INPUT_DATA, "Cần chọn kỹ năng muốn chuyển sang.");
            }
            boolean knownSkill = loadSessionSkills(sessionId).stream()
                    .anyMatch(opt -> opt.skillKey().equals(normalizedSkillKey));
            if (!knownSkill) {
                throw new AppException(ErrorCode.INVALID_INPUT_DATA, "Kỹ năng không thuộc phạm vi phiên hiện tại.");
            }
        }

        Map<String, Object> payload = new HashMap<>();
        payload.put("action", action);
        payload.put("inputMode", inputMode);
        if (cardId != null) payload.put("cardId", cardId.toString());
        if (normalizedSkillKey != null) payload.put("skillKey", normalizedSkillKey);
        if ("EMPLOYER".equals(header.mode())) {
            if (!text.isEmpty()) payload.put("note", text);
        } else {
            if (!text.isEmpty()) payload.put("answer", text);
        }

        String requestHash = sha256Json(payload);
        String requestKey = "turn:" + idempotencyKey;

        var lockRow = database.query("""
                SELECT version, status, active_card_id FROM interview_sessions WHERE id = ? FOR UPDATE
                """, (rs, n) -> new LockedSession(rs.getLong("version"), rs.getString("status"), rs.getObject("active_card_id", UUID.class)), sessionId)
                .stream().findFirst().orElseThrow(InterviewAccessService::notFound);

        var existingTurn = database.query("""
                SELECT id, request_hash, status FROM interview_turns WHERE session_id = ? AND request_key = ?
                """, (rs, n) -> new ExistingTurnRow(
                rs.getObject("id", UUID.class),
                rs.getString("request_hash"),
                rs.getString("status")
        ), sessionId, requestKey).stream().findFirst().orElse(null);

        if (existingTurn != null) {
            if (!requestHash.equals(existingTurn.requestHash())) {
                throw new AppException(ErrorCode.CONFLICT, "Khóa chống gửi trùng đã dùng cho lượt khác.");
            }
            return new InterviewSessionCreatedResponse(
                    sessionId, existingTurn.id(), lockRow.version(), lockRow.status(), true);
        }

        if (!INTERACTIVE_STATUSES.contains(lockRow.status())) {
            throw new AppException(ErrorCode.CONFLICT, "Phiên không ở trạng thái cho phép gửi lượt mới (" + lockRow.status() + ").");
        }
        if (lockRow.version() != expectedVersion) {
            throw new AppException(ErrorCode.CONFLICT, "Phiên phỏng vấn đã cập nhật. Vui lòng tải lại trạng thái mới nhất.");
        }
        if ("STUDENT".equals(header.mode()) && Set.of("ANSWER", "HINT", "CLARIFY", "SKIP").contains(action)
                && lockRow.activeCardId() != null && !lockRow.activeCardId().equals(cardId)) {
            throw new AppException(ErrorCode.CONFLICT, "Câu hỏi đang chờ trả lời đã thay đổi. Vui lòng tải lại trạng thái mới nhất.");
        }
        Boolean busy = database.queryForObject(
                "SELECT EXISTS(SELECT 1 FROM interview_turns WHERE session_id = ? AND status IN ('QUEUED', 'RUNNING'))",
                Boolean.class, sessionId);
        if (Boolean.TRUE.equals(busy)) {
            throw new AppException(ErrorCode.CONFLICT, "Đang có lượt xử lý khác cho phiên này. Vui lòng chờ hoàn tất.");
        }

        String payloadJson;
        try {
            payloadJson = json.writeValueAsString(payload);
        } catch (JsonProcessingException ex) {
            throw new IllegalStateException("Không thể tuần tự hóa dữ liệu lượt phỏng vấn.", ex);
        }

        UUID answeredCardId = ("STUDENT".equals(header.mode()) && "ANSWER".equals(action)) ? cardId : null;
        UUID turnId = database.queryForObject("""
                INSERT INTO interview_turns (session_id, kind, status, attempt, request_key, request_hash, payload_json, answered_card_id)
                VALUES (?, ?, 'QUEUED', 0, ?, ?, ?::jsonb, ?)
                RETURNING id
                """, UUID.class, sessionId, action, requestKey, requestHash, payloadJson, answeredCardId);
        database.update("INSERT INTO interview_commands (turn_id, attempt) VALUES (?, 0)", turnId);
        long newVersion = lockRow.version() + 1;
        database.update("UPDATE interview_sessions SET version = ?, updated_at = now() WHERE id = ?", newVersion, sessionId);
        return new InterviewSessionCreatedResponse(sessionId, turnId, newVersion, lockRow.status(), false);
    }

    private List<InterviewSkillOptionView> loadSessionSkills(UUID sessionId) {
        String raw = database.queryForObject("""
                SELECT skills_snapshot::text FROM interview_sessions WHERE id = ?
                """, String.class, sessionId);
        if (raw == null || raw.isBlank()) return List.of();
        try {
            JsonNode arr = json.readTree(raw);
            if (!arr.isArray()) return List.of();
            List<InterviewSkillOptionView> out = new ArrayList<>();
            for (JsonNode item : arr) {
                out.add(new InterviewSkillOptionView(
                        item.path("skillKey").asText(""),
                        item.path("skillName").asText(""),
                        item.path("category").asText("OTHER"),
                        item.path("importance").asText("MANDATORY")
                ));
            }
            return out;
        } catch (JsonProcessingException ex) {
            return List.of();
        }
    }

    private InterviewTurnResponse loadActiveTurn(UUID sessionId, long sessionVersion) {
        return database.query("""
                SELECT id, session_id, kind, status, created_at, finished_at, error_code
                FROM interview_turns
                WHERE session_id = ? AND status IN ('QUEUED', 'RUNNING')
                ORDER BY created_at DESC
                LIMIT 1
                """, (rs, n) -> new InterviewTurnResponse(
                rs.getObject("id", UUID.class),
                rs.getObject("session_id", UUID.class),
                rs.getString("kind"),
                rs.getString("status"),
                sessionVersion,
                rs.getObject("created_at", OffsetDateTime.class),
                rs.getObject("finished_at", OffsetDateTime.class),
                rs.getString("error_code")
        ), sessionId).stream().findFirst().orElse(null);
    }

    private Map<String, Object> loadLatestStudentFeedback(UUID sessionId) {
        String raw = database.query("""
                SELECT CASE WHEN kind = 'ANSWER' THEN payload_json::text END
                FROM interview_turns
                WHERE session_id = ? AND status = 'SUCCEEDED'
                  AND kind IN ('ANSWER', 'SKIP', 'SWITCH_SKILL', 'CLARIFY')
                ORDER BY finished_at DESC NULLS LAST, created_at DESC
                LIMIT 1
                """, (rs, n) -> rs.getString(1), sessionId).stream()
                .filter(java.util.Objects::nonNull).findFirst().orElse(null);
        return extractTurnResultObject(raw, "feedback");
    }

    private Map<String, Object> loadLatestStudentReview(UUID sessionId) {
        String raw = database.query("""
                SELECT CASE
                           WHEN t.kind = 'ANSWER' THEN COALESCE(
                               NULLIF(t.payload_json->'result'->'review', 'null'::jsonb)::text,
                               r.review_json::text
                           )
                       END
                FROM interview_turns t
                LEFT JOIN practice_turn_reviews r ON r.answer_turn_id = t.id
                WHERE t.session_id = ? AND t.status = 'SUCCEEDED'
                  AND t.kind IN ('ANSWER', 'SKIP', 'SWITCH_SKILL', 'CLARIFY')
                ORDER BY t.finished_at DESC NULLS LAST, t.created_at DESC
                LIMIT 1
                """, (rs, n) -> rs.getString(1), sessionId).stream()
                .filter(java.util.Objects::nonNull).findFirst().orElse(null);
        if (raw == null || raw.isBlank()) return null;
        try {
            return json.readValue(raw, new TypeReference<>() {});
        } catch (Exception ex) {
            return null;
        }
    }

    private Map<String, Object> loadLatestStudentHint(UUID sessionId, UUID activeCardId) {
        String raw = database.query("""
                SELECT payload_json::text
                FROM interview_turns
                WHERE session_id = ? AND kind = 'HINT' AND status = 'SUCCEEDED'
                ORDER BY finished_at DESC NULLS LAST, created_at DESC
                LIMIT 1
                """, (rs, n) -> rs.getString(1), sessionId).stream()
                .filter(java.util.Objects::nonNull).findFirst().orElse(null);
        Map<String, Object> hint = extractTurnResultObject(raw, "hint");
        if (hint == null) return null;
        Object hintCardId = hint.get("card_id");
        if (activeCardId != null && hintCardId != null && !activeCardId.toString().equals(hintCardId.toString())) {
            return null;
        }
        return hint;
    }

    private Map<String, Object> loadLatestTurnResult(UUID sessionId, String kind, String key) {
        String raw = database.query("""
                SELECT payload_json::text
                FROM interview_turns
                WHERE session_id = ? AND kind = ? AND status = 'SUCCEEDED'
                ORDER BY finished_at DESC NULLS LAST, created_at DESC
                LIMIT 1
                """, (rs, n) -> rs.getString(1), sessionId, kind).stream()
                .filter(java.util.Objects::nonNull).findFirst().orElse(null);
        return extractTurnResultObject(raw, key);
    }

    private Map<String, Object> extractTurnResultObject(String raw, String key) {
        if (raw == null || raw.isBlank()) return null;
        try {
            JsonNode root = json.readTree(raw);
            JsonNode node = root.path("result").path(key);
            if (node.isMissingNode() || node.isNull()) return null;
            return json.convertValue(node, new TypeReference<>() {});
        } catch (Exception ex) {
            return null;
        }
    }

    private static String normalizeInputMode(String value) {
        if (value == null || value.isBlank()) return "TEXT";
        String mode = value.strip().toUpperCase();
        if (!Set.of("TEXT", "VOICE").contains(mode)) {
            throw new AppException(ErrorCode.INVALID_INPUT_DATA, "Hình thức nhập liệu chỉ hỗ trợ TEXT hoặc VOICE.");
        }
        return mode;
    }

    private record LockedSession(long version, String status, UUID activeCardId) {}
    private record ExistingTurnRow(UUID id, String requestHash, String status) {}
    private record RepoRow(String status, UUID repoId, String pipelineVersion) {}
    private record RepoState(List<UUID> completedRepoIds, String indexVersion) {}
    private record ExistingSessionRow(UUID id, String requestHash, String status, long version) {}
    public record SkillSnapshotEntry(String skillKey, int skillIndex, String skillName, String category,
                                     String importance, String originalContext, String alternativeGroup) {}
    private record SessionCreateSpec(
            String mode, UUID ownerUserId, UUID organizationId, UUID jdId, UUID candidateId,
            UUID evaluationId, long jdRevision, List<UUID> snapshotIds, String indexVersion,
            String assessmentVersion, List<SkillSnapshotEntry> skillsSnapshot, List<String> selectedSkillKeys,
            int durationMinutes, String language, String practiceMode, boolean allowPartial,
            String idempotencyKey, String requestHash
    ) {}
}
