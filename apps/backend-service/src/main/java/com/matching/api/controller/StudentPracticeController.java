package com.matching.api.controller;

import com.matching.application.service.InterviewAccessService;
import com.matching.application.service.InterviewSessionService;
import com.matching.application.service.StudentLearningService;
import com.matching.contract.request.LearningNoteRequest;
import com.matching.contract.request.LearningPreferenceRequest;
import com.matching.contract.request.CreateStudentPracticeRequest;
import com.matching.contract.request.FinishInterviewRequest;
import com.matching.contract.request.InterviewConsentRequest;
import com.matching.contract.request.SubmitStudentTurnRequest;
import com.matching.contract.request.VoiceSpeechRequest;
import com.matching.contract.response.ApiResponse;
import com.matching.contract.response.InterviewAudioGrantResponse;
import com.matching.contract.response.InterviewSessionCreatedResponse;
import com.matching.contract.response.InterviewSessionSummaryItem;
import com.matching.contract.response.InterviewSourceResponse;
import com.matching.contract.response.InterviewTurnResponse;
import com.matching.contract.response.StudentPracticeSessionResponse;
import com.matching.contract.response.VoiceTranscriptionResponse;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.http.CacheControl;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

import java.util.Map;
import java.util.UUID;

@RestController
@RequestMapping("/api/v1/student")
@RequiredArgsConstructor
public class StudentPracticeController {

    private final InterviewSessionService sessions;
    private final InterviewAccessService access;
    private final StudentLearningService learning;

    @GetMapping("/applications/{applicationId}/practice-sessions")
    public ApiResponse<java.util.List<InterviewSessionSummaryItem>> list(@PathVariable UUID applicationId) {
        return ApiResponse.success(sessions.listStudentSessions(applicationId));
    }

    @PostMapping("/applications/{applicationId}/practice-sessions")
    @ResponseStatus(HttpStatus.ACCEPTED)
    public ApiResponse<InterviewSessionCreatedResponse> create(
            @PathVariable UUID applicationId,
            @RequestHeader(value = "Idempotency-Key", required = false) String idempotencyKey,
            @RequestBody(required = false) CreateStudentPracticeRequest request) {
        return ApiResponse.accepted("Đã tiếp nhận yêu cầu tạo phiên luyện phỏng vấn với Evi.",
                sessions.createStudentSession(applicationId, idempotencyKey, request));
    }

    @GetMapping("/applications/{applicationId}/learning-path")
    public ApiResponse<Map<String, Object>> learningPath(@PathVariable UUID applicationId) {
        return ApiResponse.success(learning.path(applicationId));
    }

    @PutMapping("/learning/preference")
    public ApiResponse<Map<String, Object>> learningPreference(@Valid @RequestBody LearningPreferenceRequest request) {
        return ApiResponse.success(learning.setEnabled(request.enabled()));
    }

    @PutMapping("/practice-sessions/{sessionId}/learning-note")
    public ApiResponse<Map<String, Object>> learningNote(
            @PathVariable UUID sessionId, @Valid @RequestBody LearningNoteRequest request) {
        return ApiResponse.success(learning.setExcluded(sessionId, request));
    }

    @GetMapping("/practice-sessions/{sessionId}")
    public ApiResponse<StudentPracticeSessionResponse> get(
            @PathVariable UUID sessionId,
            @RequestParam(defaultValue = "0") int afterSeq) {
        return ApiResponse.success(sessions.getStudentSession(sessionId, afterSeq));
    }

    @GetMapping("/practice-sessions/{sessionId}/sources/{sourceKey}")
    public ApiResponse<InterviewSourceResponse> source(
            @PathVariable UUID sessionId,
            @PathVariable String sourceKey) {
        return ApiResponse.success(sessions.getStudentSource(sessionId, sourceKey));
    }

    @GetMapping("/practice-sessions/{sessionId}/turns/{turnId}")
    public ApiResponse<InterviewTurnResponse> turn(
            @PathVariable UUID sessionId,
            @PathVariable UUID turnId) {
        return ApiResponse.success(sessions.getStudentTurn(sessionId, turnId));
    }

    @GetMapping("/practice-sessions/{sessionId}/audio/{audioId}")
    public ApiResponse<InterviewAudioGrantResponse> audio(
            @PathVariable UUID sessionId,
            @PathVariable UUID audioId) {
        return ApiResponse.success(sessions.getStudentAudio(sessionId, audioId));
    }

    @PostMapping("/practice-sessions/{sessionId}/turns")
    @ResponseStatus(HttpStatus.ACCEPTED)
    public ApiResponse<InterviewSessionCreatedResponse> submitTurn(
            @PathVariable UUID sessionId,
            @RequestHeader(value = "Idempotency-Key", required = false) String idempotencyKey,
            @Valid @RequestBody SubmitStudentTurnRequest request) {
        return ApiResponse.accepted("Đã tiếp nhận lượt luyện tập với Evi.",
                sessions.submitStudentTurn(sessionId, idempotencyKey, request));
    }

    @PostMapping("/practice-sessions/{sessionId}/finish")
    @ResponseStatus(HttpStatus.ACCEPTED)
    public ApiResponse<InterviewSessionCreatedResponse> finish(
            @PathVariable UUID sessionId,
            @RequestHeader(value = "Idempotency-Key", required = false) String idempotencyKey,
            @RequestBody(required = false) FinishInterviewRequest request) {
        return ApiResponse.accepted("Đã tiếp nhận yêu cầu kết thúc phiên luyện tập.",
                sessions.finishStudentSession(sessionId, idempotencyKey, request));
    }

    @PostMapping("/practice-sessions/{sessionId}/voice/consent")
    public ApiResponse<Map<String, Object>> consent(
            @PathVariable UUID sessionId,
            @Valid @RequestBody InterviewConsentRequest request) {
        return ApiResponse.success(sessions.recordStudentConsent(sessionId, request));
    }

    @PostMapping("/practice-sessions/{sessionId}/voice/speech")
    public ResponseEntity<byte[]> speech(
            @PathVariable UUID sessionId,
            @RequestBody(required = false) VoiceSpeechRequest request) {
        var audio = sessions.synthesizeStudentSpeech(sessionId, request);
        return ResponseEntity.ok()
                .cacheControl(CacheControl.noStore().mustRevalidate())
                .header(HttpHeaders.PRAGMA, "no-cache")
                .header("X-Content-Type-Options", "nosniff")
                .header("X-Playback-Id", request != null && request.playbackId() != null ? request.playbackId() : "")
                .contentType(MediaType.parseMediaType(audio.contentType()))
                .body(audio.audioBytes());
    }

    @PostMapping(value = "/practice-sessions/{sessionId}/voice/transcriptions", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public ApiResponse<VoiceTranscriptionResponse> transcribe(
            @PathVariable UUID sessionId,
            @RequestParam("audio") MultipartFile audio) {
        return ApiResponse.success(sessions.transcribeStudentAudio(sessionId, audio));
    }

    @PostMapping("/practice-sessions/{sessionId}/cancel")
    public ApiResponse<Map<String, Object>> cancel(@PathVariable UUID sessionId) {
        return ApiResponse.success(sessions.cancelStudentSession(sessionId));
    }

    @DeleteMapping("/practice-sessions/{sessionId}")
    public ApiResponse<Map<String, Object>> delete(@PathVariable UUID sessionId) {
        return ApiResponse.success(sessions.deleteStudentSession(sessionId));
    }
}
