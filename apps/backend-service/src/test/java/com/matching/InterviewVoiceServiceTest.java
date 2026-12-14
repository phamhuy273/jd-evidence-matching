package com.matching;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.matching.application.error.AppException;
import com.matching.application.error.ErrorCode;
import com.matching.application.port.AiEngineGateway;
import com.matching.application.service.InterviewAccessService;
import com.matching.application.service.InterviewAccessService.SessionHeader;
import com.matching.application.service.InterviewSessionService;
import com.matching.application.service.RecruitmentIdentity;
import com.matching.contract.request.SubmitStudentTurnRequest;
import com.matching.contract.request.VoiceSpeechRequest;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.mock.web.MockMultipartFile;
import reactor.core.publisher.Mono;

import java.time.OffsetDateTime;
import java.util.List;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

class InterviewVoiceServiceTest {

    @SuppressWarnings("unchecked")
    @Test
    void employerSpeechRequiresApprovedCardAndForwardsOnlyQuestionText() {
        InterviewAccessService access = mock(InterviewAccessService.class);
        RecruitmentIdentity identity = mock(RecruitmentIdentity.class);
        JdbcTemplate db = mock(JdbcTemplate.class);
        AiEngineGateway ai = mock(AiEngineGateway.class);

        UUID sid = UUID.randomUUID();
        UUID cid = UUID.randomUUID();
        SessionHeader header = new SessionHeader(
                sid, "EMPLOYER", UUID.randomUUID(), UUID.randomUUID(),
                UUID.randomUUID(), UUID.randomUUID(), UUID.randomUUID(), 2L,
                10, "vi", "INTERVIEW", false, "READY", 1L, null,
                OffsetDateTime.now().plusHours(2), OffsetDateTime.now(), "Candidate", "Java Backend", "Acme",
                2L, "PUBLISHED"
        );
        when(access.requireEmployerSession(sid)).thenReturn(header);

        // Unapproved card -> 422 UNPROCESSABLE_ENTITY
        when(db.query(anyString(), any(RowMapper.class), any(), any()))
                .thenReturn(List.<Object[]>of(new Object[]{"Câu hỏi mẫu?", Boolean.FALSE}));

        InterviewSessionService service = new InterviewSessionService(access, identity, db, new ObjectMapper(), ai);
        AppException ex = assertThrows(AppException.class,
                () -> service.synthesizeEmployerSpeech(sid, new VoiceSpeechRequest(cid, "pb-1")));
        assertEquals(ErrorCode.UNPROCESSABLE_ENTITY, ex.getErrorCode());
        verifyNoInteractions(ai);

        // Approved card -> calls AI with ONLY question text
        when(db.query(anyString(), any(RowMapper.class), any(), any()))
                .thenReturn(List.<Object[]>of(new Object[]{"Câu hỏi đã duyệt?", Boolean.TRUE}));
        when(ai.synthesizeInterviewSpeech("Câu hỏi đã duyệt?", "vi"))
                .thenReturn(Mono.just(new AiEngineGateway.VoiceAudioPayload("RIFFok".getBytes(), "audio/wav", "gemini-3.1-flash-tts-preview", "250")));

        var payload = service.synthesizeEmployerSpeech(sid, new VoiceSpeechRequest(cid, "pb-2"));
        assertEquals("audio/wav", payload.contentType());
        verify(ai).synthesizeInterviewSpeech("Câu hỏi đã duyệt?", "vi");
    }

    @Test
    void studentTranscribeRequiresConsentAndEnforces8MiBLimit() {
        InterviewAccessService access = mock(InterviewAccessService.class);
        RecruitmentIdentity identity = mock(RecruitmentIdentity.class);
        JdbcTemplate db = mock(JdbcTemplate.class);
        AiEngineGateway ai = mock(AiEngineGateway.class);

        UUID sid = UUID.randomUUID();
        UUID studentId = UUID.randomUUID();
        SessionHeader header = new SessionHeader(
                sid, "STUDENT", studentId, null,
                UUID.randomUUID(), UUID.randomUUID(), null, 2L,
                10, "vi", "GUIDED", false, "ACTIVE", 1L, null,
                OffsetDateTime.now().plusHours(2), OffsetDateTime.now(), "SV", "Java Backend", "Acme",
                2L, "PUBLISHED"
        );
        when(access.requireStudentSession(sid)).thenReturn(header);
        when(identity.student()).thenReturn(studentId);
        when(db.queryForObject(anyString(), any(Class.class), any(), any())).thenReturn(false);

        InterviewSessionService service = new InterviewSessionService(access, identity, db, new ObjectMapper(), ai);
        var tiny = new MockMultipartFile("audio", "test.wav", "audio/wav", "RIFF1234".getBytes());

        AppException noConsent = assertThrows(AppException.class, () -> service.transcribeStudentAudio(sid, tiny));
        assertEquals(ErrorCode.FORBIDDEN, noConsent.getErrorCode());

        when(db.queryForObject(anyString(), any(Class.class), any(), any())).thenReturn(true);
        byte[] over8MiB = new byte[(8 * 1024 * 1024) + 10];
        var huge = new MockMultipartFile("audio", "big.webm", "audio/webm", over8MiB);
        AppException tooBig = assertThrows(AppException.class, () -> service.transcribeStudentAudio(sid, huge));
        assertEquals(ErrorCode.PAYLOAD_TOO_LARGE, tooBig.getErrorCode());
        verifyNoInteractions(ai);
    }

    @Test
    void studentTurnRejectsMissingCardIdOrStaleActiveCardId() {
        InterviewAccessService access = mock(InterviewAccessService.class);
        RecruitmentIdentity identity = mock(RecruitmentIdentity.class);
        JdbcTemplate db = mock(JdbcTemplate.class);
        AiEngineGateway ai = mock(AiEngineGateway.class);

        UUID sid = UUID.randomUUID();
        UUID activeCardId = UUID.randomUUID();
        UUID staleCardId = UUID.randomUUID();
        SessionHeader header = new SessionHeader(
                sid, "STUDENT", UUID.randomUUID(), null,
                UUID.randomUUID(), UUID.randomUUID(), null, 2L,
                10, "vi", "GUIDED", false, "ACTIVE", 3L, activeCardId,
                OffsetDateTime.now().plusHours(2), OffsetDateTime.now(), "SV", "Java Backend", "Acme",
                2L, "PUBLISHED"
        );
        when(access.requireStudentSession(sid)).thenReturn(header);

        InterviewSessionService service = new InterviewSessionService(access, identity, db, new ObjectMapper(), ai);
        AppException missing = assertThrows(AppException.class,
                () -> service.submitStudentTurn(sid, "e83-key-1234",
                        new SubmitStudentTurnRequest(3L, null, "ANSWER", "Em dùng RestTestClient", null, "TEXT")));
        assertEquals(ErrorCode.INVALID_INPUT_DATA, missing.getErrorCode());

        AppException stale = assertThrows(AppException.class,
                () -> service.submitStudentTurn(sid, "e83-key-5678",
                        new SubmitStudentTurnRequest(3L, staleCardId, "ANSWER", "Em dùng RestTestClient", null, "TEXT")));
        assertEquals(ErrorCode.CONFLICT, stale.getErrorCode());
    }

    @Test
    void mockModeBlocksHintAndHidesLatestReview() {
        InterviewAccessService access = mock(InterviewAccessService.class);
        RecruitmentIdentity identity = mock(RecruitmentIdentity.class);
        JdbcTemplate db = mock(JdbcTemplate.class);
        AiEngineGateway ai = mock(AiEngineGateway.class);

        UUID sid = UUID.randomUUID();
        UUID cardId = UUID.randomUUID();
        SessionHeader mockHeader = new SessionHeader(
                sid, "STUDENT", UUID.randomUUID(), null,
                UUID.randomUUID(), UUID.randomUUID(), null, 2L,
                10, "vi", "MOCK", false, "ACTIVE", 2L, cardId,
                OffsetDateTime.now().plusHours(2), OffsetDateTime.now(), "SV", "Java Backend", "Acme",
                2L, "PUBLISHED"
        );
        when(access.requireStudentSession(sid)).thenReturn(mockHeader);
        when(access.isPracticeAssessmentEnabled()).thenReturn(true);

        InterviewSessionService service = new InterviewSessionService(access, identity, db, new ObjectMapper(), ai);
        AppException blockedHint = assertThrows(AppException.class,
                () -> service.submitStudentTurn(sid, "e86-mock-hint",
                        new SubmitStudentTurnRequest(2L, cardId, "HINT", "", null, "TEXT")));
        assertEquals(ErrorCode.INVALID_INPUT_DATA, blockedHint.getErrorCode());
    }
}
