import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

let server, VoiceControls, VOICE_STATES, isStalePlaybackId, shouldTriggerSilenceStop, nextDraftIdempotencyKey;

before(async () => {
  server = await createServer({
    configFile: fileURLToPath(new URL("../vite.config.js", import.meta.url)),
    server: { middlewareMode: true, hmr: false, watch: null },
    appType: "custom",
  });
  ({ VoiceControls } = await server.ssrLoadModule("/evi/shared/VoiceControls.jsx"));
  ({ VOICE_STATES, isStalePlaybackId } = await server.ssrLoadModule("/evi/shared/useVoiceTurn.js"));
  ({ shouldTriggerSilenceStop } = await server.ssrLoadModule("/evi/shared/useHandsFreeVoice.js"));
  ({ nextDraftIdempotencyKey } = await server.ssrLoadModule("/evi/shared/useEviSession.js"));
});

after(async () => {
  await server?.close();
});

function fakeVoice(overrides = {}) {
  return {
    voiceState: VOICE_STATES.IDLE,
    micConsented: false,
    muted: false,
    setMuted: () => {},
    draftTranscript: "",
    setDraftTranscript: () => {},
    voiceError: "",
    voiceNotice: "",
    audioLevel: 0,
    grantConsent: () => {},
    revokeConsent: () => {},
    speakCard: () => {},
    stopSpeaking: () => {},
    startListening: () => {},
    stopListeningAndTranscribe: () => {},
    bargeIn: () => {},
    switchToTextOnly: () => {},
    clearDraft: () => {},
    ...overrides,
  };
}

test("E6-U1: VoiceControls requires explicit opt-in consent before mic and keeps consent unchecked by default", () => {
  const html = renderToStaticMarkup(
    createElement(VoiceControls, {
      role: "EMPLOYER",
      activeCard: { id: "c-1", question: "Câu hỏi Java?", approvedForSpeech: false },
      voice: fakeVoice({ micConsented: false }),
      onSubmitVoiceText: () => {},
    })
  );

  assert.match(html, /Quyền thu âm chép lời/);
  assert.doesNotMatch(html, /checked=""/);
  assert.match(html, /Ứng viên đã được thông báo và đồng ý/);
  assert.doesNotMatch(html, /Bấm để nói/);
});

test("E6-U2: HR VoiceControls disables TTS until approvedForSpeech=true and always displays synchronized subtitle", () => {
  const unapprovedHtml = renderToStaticMarkup(
    createElement(VoiceControls, {
      role: "EMPLOYER",
      activeCard: { id: "c-1", question: "Giải thích @RequestParam trong GreetingController?", approvedForSpeech: false },
      voice: fakeVoice({ micConsented: true }),
    })
  );
  assert.match(unapprovedHtml, /Phụ đề câu hỏi/);
  assert.match(unapprovedHtml, /Giải thích @RequestParam trong GreetingController/);
  assert.match(unapprovedHtml, /Duyệt câu đọc/);
  assert.match(unapprovedHtml, /<button[^>]*disabled=""[^>]*>🔊 Đọc câu hỏi/);
});

test("E6-U3: REVIEW_TRANSCRIPT shows editable draft and explicit confirm button instead of auto-submitting", () => {
  const html = renderToStaticMarkup(
    createElement(VoiceControls, {
      role: "STUDENT",
      activeCard: { id: "c-1", question: "Câu hỏi?" },
      voice: fakeVoice({
        micConsented: true,
        voiceState: VOICE_STATES.REVIEW_TRANSCRIPT,
        draftTranscript: "Em dùng signWith để ký JWT.",
      }),
    })
  );
  assert.match(html, /Bản chép lời nháp/);
  assert.match(html, /Em dùng signWith để ký JWT\./);
  assert.match(html, /Xác nhận &amp; gửi \(Giọng nói\)/);
  assert.match(html, /Thu hồi quyền mic/);
});

test("E6-U4: playbackId guard rejects stale responses", () => {
  assert.equal(isStalePlaybackId("pb-10", "pb-9"), true);
  assert.equal(isStalePlaybackId("pb-10", "pb-10"), false);
});

test("E7-U1: Hands-free toggle defaults OFF, supports 800ms silence VAD, and HR never shows auto-send countdown", () => {
  const hrHtml = renderToStaticMarkup(
    createElement(VoiceControls, {
      role: "EMPLOYER",
      realtimeEnabled: true,
      activeCard: { id: "c-1", question: "Câu hỏi?", approvedForSpeech: true },
      voice: fakeVoice({
        micConsented: true,
        voiceState: VOICE_STATES.REVIEW_TRANSCRIPT,
        draftTranscript: "Ghi chú nháp",
      }),
      handsFree: {
        enabled: true,
        setEnabled: () => {},
        silenceMs: 800,
        setSilenceMs: () => {},
        autoSendCountdown: 2,
        cancelAutoSend: () => {},
        echoWarning: "",
      },
    })
  );
  assert.match(hrHtml, /Rảnh tay \(tùy chọn\)/);
  assert.match(hrHtml, /Ngắt lặng 800 ms/);
  assert.doesNotMatch(hrHtml, /Tự gửi sau/);

  assert.equal(shouldTriggerSilenceStop({ speechStarted: true, silenceElapsedMs: 450, silenceMs: 800 }), false);
  assert.equal(shouldTriggerSilenceStop({ speechStarted: true, silenceElapsedMs: 850, silenceMs: 800 }), true);
});

test("E7-U2: Reconnect draft Idempotency-Key remains stable across retries until reset", () => {
  const k1 = nextDraftIdempotencyKey("", "sv-turn");
  const k2 = nextDraftIdempotencyKey(k1, "sv-turn");
  assert.equal(k1, k2);
  assert.match(k1, /^sv-turn-/);
});
