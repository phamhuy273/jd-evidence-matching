import { api } from "./matching.js";

export function makeIdempotencyKey(prefix = "evi") {
  const cleanPrefix = String(prefix || "evi").replace(/[^a-zA-Z0-9_-]/g, "").slice(0, 24) || "evi";
  if (typeof globalThis.crypto?.randomUUID === "function") {
    return `${cleanPrefix}-${globalThis.crypto.randomUUID()}`;
  }
  return `${cleanPrefix}-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

export function getEviCapabilities() {
  return api("evi/capabilities");
}

/* ---------- Employer (HR) API ---------- */

export function listEmployerInterviews(evaluationId) {
  return api(`enterprise/evaluations/${evaluationId}/interviews`);
}

export function createEmployerInterview(evaluationId, body, idempotencyKey = makeIdempotencyKey("hr-prep")) {
  return api(`enterprise/evaluations/${evaluationId}/interviews`, body, "POST", {
    "Idempotency-Key": idempotencyKey,
  });
}

export function getEmployerInterview(sessionId, afterSeq = 0) {
  return api(`enterprise/interviews/${sessionId}?afterSeq=${Math.max(0, Number(afterSeq) || 0)}`);
}

export function getEmployerSource(sessionId, sourceKey) {
  return api(`enterprise/interviews/${sessionId}/sources/${encodeURIComponent(sourceKey)}`);
}

export function patchEmployerCard(sessionId, cardId, patch) {
  return api(`enterprise/interviews/${sessionId}/cards/${cardId}`, patch, "PATCH");
}

export function submitEmployerTurn(sessionId, body, idempotencyKey = makeIdempotencyKey("hr-turn")) {
  return api(`enterprise/interviews/${sessionId}/turns`, body, "POST", {
    "Idempotency-Key": idempotencyKey,
  });
}

export function finishEmployerInterview(sessionId, version, idempotencyKey = makeIdempotencyKey("hr-fin")) {
  return api(`enterprise/interviews/${sessionId}/finish`, { version }, "POST", {
    "Idempotency-Key": idempotencyKey,
  });
}

export function cancelEmployerInterview(sessionId) {
  return api(`enterprise/interviews/${sessionId}/cancel`, {});
}

export function deleteEmployerInterview(sessionId) {
  return api(`enterprise/interviews/${sessionId}`, undefined, "DELETE");
}

/* ---------- Student (SV) API ---------- */

export function listStudentPracticeSessions(applicationId) {
  return api(`student/applications/${applicationId}/practice-sessions`);
}

export function createStudentPracticeSession(applicationId, body, idempotencyKey = makeIdempotencyKey("sv-prep")) {
  return api(`student/applications/${applicationId}/practice-sessions`, body, "POST", {
    "Idempotency-Key": idempotencyKey,
  });
}

export function getStudentPracticeSession(sessionId, afterSeq = 0) {
  return api(`student/practice-sessions/${sessionId}?afterSeq=${Math.max(0, Number(afterSeq) || 0)}`);
}

export function getStudentSource(sessionId, sourceKey) {
  return api(`student/practice-sessions/${sessionId}/sources/${encodeURIComponent(sourceKey)}`);
}

export function submitStudentTurn(sessionId, body, idempotencyKey = makeIdempotencyKey("sv-turn")) {
  return api(`student/practice-sessions/${sessionId}/turns`, body, "POST", {
    "Idempotency-Key": idempotencyKey,
  });
}

export function finishStudentPracticeSession(sessionId, version, idempotencyKey = makeIdempotencyKey("sv-fin")) {
  return api(`student/practice-sessions/${sessionId}/finish`, { version }, "POST", {
    "Idempotency-Key": idempotencyKey,
  });
}

export function cancelStudentPracticeSession(sessionId) {
  return api(`student/practice-sessions/${sessionId}/cancel`, {});
}

export function deleteStudentPracticeSession(sessionId) {
  return api(`student/practice-sessions/${sessionId}`, undefined, "DELETE");
}

export function getLearningPath(applicationId) {
  return api(`student/applications/${applicationId}/learning-path`);
}

export function setLearningEnabled(enabled) {
  return api("student/learning/preference", { enabled }, "PUT");
}

export function setLearningNote({ sessionId, skillName, conceptId }, excluded) {
  return api(`student/practice-sessions/${sessionId}/learning-note`, { skillName, conceptId, excluded }, "PUT");
}

/* ---------- Voice & Consent API (E6) ---------- */

let cachedVoiceCsrf = null;

async function getVoiceCsrfToken() {
  if (cachedVoiceCsrf) return cachedVoiceCsrf;
  const res = await fetch("/api/v1/auth/csrf", { credentials: "same-origin" });
  const body = await res.json().catch(() => null);
  cachedVoiceCsrf = body?.data?.token || "";
  return cachedVoiceCsrf;
}

async function parseErrorResponse(res, fallback) {
  const body = await res.json().catch(() => null);
  const err = new Error(body?.message || body?.detail || fallback);
  err.httpStatus = res.status;
  err.reasonCode = body?.status || body?.reasonCode || "";
  return err;
}

export function recordEmployerConsent(sessionId, body) {
  return api(`enterprise/interviews/${sessionId}/voice/consent`, body);
}

export function recordStudentConsent(sessionId, body) {
  return api(`student/practice-sessions/${sessionId}/voice/consent`, body);
}

async function fetchSpeech(url, { cardId, playbackId, signal }) {
  for (let attempt = 0; attempt < 2; attempt++) {
    const token = await getVoiceCsrfToken();
    const res = await fetch(url, {
      method: "POST",
      credentials: "same-origin",
      signal,
      headers: {
        "Content-Type": "application/json",
        ...(token ? { "X-CSRF-TOKEN": token } : {}),
      },
      body: JSON.stringify({ cardId, playbackId }),
    });
    if (res.status === 403 && attempt === 0) {
      cachedVoiceCsrf = null;
      continue;
    }
    if (!res.ok) {
      throw await parseErrorResponse(res, "Không phát được giọng nói Evi.");
    }
    const blob = await res.blob();
    return {
      blob,
      playbackId: res.headers.get("X-Playback-Id") || playbackId,
      contentType: res.headers.get("Content-Type") || blob.type || "audio/wav",
    };
  }
  throw new Error("Không phát được giọng nói Evi.");
}

export function fetchEmployerSpeech(sessionId, opts) {
  return fetchSpeech(`/api/v1/enterprise/interviews/${sessionId}/voice/speech`, opts);
}

export function fetchStudentSpeech(sessionId, opts) {
  return fetchSpeech(`/api/v1/student/practice-sessions/${sessionId}/voice/speech`, opts);
}

async function uploadTranscription(url, { audioBlob, filename = "utterance.webm", signal }) {
  for (let attempt = 0; attempt < 2; attempt++) {
    const token = await getVoiceCsrfToken();
    const form = new FormData();
    form.append("audio", audioBlob, filename);
    const res = await fetch(url, {
      method: "POST",
      credentials: "same-origin",
      signal,
      headers: token ? { "X-CSRF-TOKEN": token } : {},
      body: form,
    });
    if (res.status === 403 && attempt === 0) {
      cachedVoiceCsrf = null;
      continue;
    }
    const body = await res.json().catch(() => null);
    if (!res.ok) {
      const err = new Error(body?.message || body?.detail || "Không chép lời được âm thanh.");
      err.httpStatus = res.status;
      err.reasonCode = body?.status || "";
      throw err;
    }
    return body?.data ?? body;
  }
  throw new Error("Không chép lời được âm thanh.");
}

export function transcribeEmployerAudio(sessionId, opts) {
  return uploadTranscription(`/api/v1/enterprise/interviews/${sessionId}/voice/transcriptions`, opts);
}

export function transcribeStudentAudio(sessionId, opts) {
  return uploadTranscription(`/api/v1/student/practice-sessions/${sessionId}/voice/transcriptions`, opts);
}
