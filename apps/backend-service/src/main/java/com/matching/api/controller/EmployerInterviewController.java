package com.matching.api.controller;

import com.matching.application.service.InterviewAccessService;
import com.matching.application.service.InterviewSessionService;
import com.matching.contract.request.CreateEmployerInterviewRequest;
import com.matching.contract.request.FinishInterviewRequest;
import com.matching.contract.request.InterviewConsentRequest;
import com.matching.contract.request.PatchEmployerCardRequest;
import com.matching.contract.request.SubmitEmployerTurnRequest;
import com.matching.contract.request.VoiceSpeechRequest;
import com.matching.contract.response.ApiResponse;
import com.matching.contract.response.EmployerInterviewCardView;
import com.matching.contract.response.EmployerInterviewSessionResponse;
import com.matching.contract.response.InterviewAudioGrantResponse;
import com.matching.contract.response.InterviewSessionCreatedResponse;
import com.matching.contract.response.InterviewSessionSummaryItem;
import com.matching.contract.response.InterviewSourceResponse;
import com.matching.contract.response.InterviewTurnResponse;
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
import org.springframework.web.bind.annotation.PatchMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

import java.util.Map;
import java.util.UUID;

@RestController
@RequestMapping("/api/v1/enterprise")
@RequiredArgsConstructor
public class EmployerInterviewController {

    private final InterviewSessionService sessions;
    private final InterviewAccessService access;

    @GetMapping("/evaluations/{evaluationId}/interviews")
    public ApiResponse<java.util.List<InterviewSessionSummaryItem>> list(@PathVariable UUID evaluationId) {
        return ApiResponse.success(sessions.listEmployerSessions(evaluationId));
    }

    @PostMapping("/evaluations/{evaluationId}/interviews")
    @ResponseStatus(HttpStatus.ACCEPTED)
    public ApiResponse<InterviewSessionCreatedResponse> create(
            @PathVariable UUID evaluationId,
            @RequestHeader(value = "Idempotency-Key", required = false) String idempotencyKey,
            @RequestBody(required = false) CreateEmployerInterviewRequest request) {
        return ApiResponse.accepted("Đã tiếp nhận yêu cầu chuẩn bị phỏng vấn với Evi.",
                sessions.createEmployerSession(evaluationId, idempotencyKey, request));
    }

    @GetMapping("/interviews/{sessionId}")
    public ApiResponse<EmployerInterviewSessionResponse> get(
            @PathVariable UUID sessionId,
            @RequestParam(defaultValue = "0") int afterSeq) {
        return ApiResponse.success(sessions.getEmployerSession(sessionId, afterSeq));
    }

    @GetMapping("/interviews/{sessionId}/sources/{sourceKey}")
    public ApiResponse<InterviewSourceResponse> source(
            @PathVariable UUID sessionId,
            @PathVariable String sourceKey) {
        return ApiResponse.success(sessions.getEmployerSource(sessionId, sourceKey));
    }

    @GetMapping("/interviews/{sessionId}/turns/{turnId}")
    public ApiResponse<InterviewTurnResponse> turn(
            @PathVariable UUID sessionId,
            @PathVariable UUID turnId) {
        return ApiResponse.success(sessions.getEmployerTurn(sessionId, turnId));
    }

    @GetMapping("/interviews/{sessionId}/audio/{audioId}")
    public ApiResponse<InterviewAudioGrantResponse> audio(
            @PathVariable UUID sessionId,
            @PathVariable UUID audioId) {
        return ApiResponse.success(sessions.getEmployerAudio(sessionId, audioId));
    }

    @PatchMapping("/interviews/{sessionId}/cards/{cardId}")
    public ApiResponse<EmployerInterviewCardView> patchCard(
            @PathVariable UUID sessionId,
            @PathVariable UUID cardId,
            @Valid @RequestBody PatchEmployerCardRequest request) {
        return ApiResponse.success(sessions.patchEmployerCard(sessionId, cardId, request));
    }

    @PostMapping("/interviews/{sessionId}/turns")
    @ResponseStatus(HttpStatus.ACCEPTED)
    public ApiResponse<InterviewSessionCreatedResponse> submitTurn(
            @PathVariable UUID sessionId,
            @RequestHeader(value = "Idempotency-Key", required = false) String idempotencyKey,
            @Valid @RequestBody SubmitEmployerTurnRequest request) {
        return ApiResponse.accepted("Đã tiếp nhận lượt phỏng vấn với Evi.",
                sessions.submitEmployerTurn(sessionId, idempotencyKey, request));
    }

    @PostMapping("/interviews/{sessionId}/finish")
    @ResponseStatus(HttpStatus.ACCEPTED)
    public ApiResponse<InterviewSessionCreatedResponse> finish(
            @PathVariable UUID sessionId,
            @RequestHeader(value = "Idempotency-Key", required = false) String idempotencyKey,
            @RequestBody(required = false) FinishInterviewRequest request) {
        return ApiResponse.accepted("Đã tiếp nhận yêu cầu tổng kết buổi phỏng vấn.",
                sessions.finishEmployerSession(sessionId, idempotencyKey, request));
    }

    @PostMapping("/interviews/{sessionId}/voice/consent")
    public ApiResponse<Map<String, Object>> consent(
            @PathVariable UUID sessionId,
            @Valid @RequestBody InterviewConsentRequest request) {
        return ApiResponse.success(sessions.recordEmployerConsent(sessionId, request));
    }

    @PostMapping("/interviews/{sessionId}/voice/speech")
    public ResponseEntity<byte[]> speech(
            @PathVariable UUID sessionId,
            @RequestBody(required = false) VoiceSpeechRequest request) {
        var audio = sessions.synthesizeEmployerSpeech(sessionId, request);
        return ResponseEntity.ok()
                .cacheControl(CacheControl.noStore().mustRevalidate())
                .header(HttpHeaders.PRAGMA, "no-cache")
                .header("X-Content-Type-Options", "nosniff")
                .header("X-Playback-Id", request != null && request.playbackId() != null ? request.playbackId() : "")
                .contentType(MediaType.parseMediaType(audio.contentType()))
                .body(audio.audioBytes());
    }

    @PostMapping(value = "/interviews/{sessionId}/voice/transcriptions", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public ApiResponse<VoiceTranscriptionResponse> transcribe(
            @PathVariable UUID sessionId,
            @RequestParam("audio") MultipartFile audio) {
        return ApiResponse.success(sessions.transcribeEmployerAudio(sessionId, audio));
    }

    @PostMapping("/interviews/{sessionId}/cancel")
    public ApiResponse<Map<String, Object>> cancel(@PathVariable UUID sessionId) {
        return ApiResponse.success(sessions.cancelEmployerSession(sessionId));
    }

    @DeleteMapping("/interviews/{sessionId}")
    public ApiResponse<Map<String, Object>> delete(@PathVariable UUID sessionId) {
        return ApiResponse.success(sessions.deleteEmployerSession(sessionId));
    }
}
