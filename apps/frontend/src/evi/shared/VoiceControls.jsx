import { useState } from "react";
import { VOICE_STATES } from "./useVoiceTurn.js";

const stateCaptions = {
  IDLE: "Sẵn sàng thoại hoặc nhập chữ",
  REQUESTING_MIC: "Đang xin quyền micro…",
  LISTENING: "Đang nghe câu trả lời…",
  TRANSCRIBING: "Evi đang chép lời nháp…",
  REVIEW_TRANSCRIPT: "Kiểm tra & sửa bản chép lời trước khi gửi",
  SPEAKING: "Evi đang đọc câu hỏi…",
  STOPPED: "Đã dừng phát âm",
  TEXT_ONLY: "Đang dùng chế độ nhập chữ",
  ERROR: "Giọng nói tạm gián đoạn — vẫn nhập chữ bình thường",
};

export function VoiceControls({
  embedded = false,
  role = "STUDENT",
  activeCard = null,
  voice,
  handsFree = null,
  realtimeEnabled = false,
  busy = false,
  disabled = false,
  onSubmitVoiceText,
}) {
  const [policyAccepted, setPolicyAccepted] = useState(false);
  const [candidateAccepted, setCandidateAccepted] = useState(false);

  if (!voice) return null;

  const isEmployer = role === "EMPLOYER";
  const canSpeak = isEmployer ? Boolean(activeCard?.approvedForSpeech) : Boolean(activeCard?.id);
  const isSpeaking = voice.voiceState === VOICE_STATES.SPEAKING;
  const isListening = voice.voiceState === VOICE_STATES.LISTENING;
  const isTranscribing = voice.voiceState === VOICE_STATES.TRANSCRIBING;
  const isReviewing = voice.voiceState === VOICE_STATES.REVIEW_TRANSCRIPT;
  const canConfirmConsent = policyAccepted && (!isEmployer || candidateAccepted);

  return (
    <section className="evi-voice-panel" aria-label="Điều khiển giọng nói Evi">
      <div className="evi-voice-header">
        <span className="evi-voice-badge">{embedded && ["IDLE","ERROR","STOPPED","TEXT_ONLY"].includes(voice.voiceState)
          ? voice.micConsented ? "Bấm để bắt đầu ghi âm" : "Cho phép Evi chép lời"
          : stateCaptions[voice.voiceState] || stateCaptions.IDLE}</span>
        {isListening && (
          <div className="evi-audio-meter" aria-label="Mức âm thanh micro" data-level={voice.audioLevel}>
            {[0.15, 0.35, 0.6, 0.85].map((thresh, i) => (
              <span
                key={i}
                className={"evi-audio-bar" + (voice.audioLevel >= thresh ? " is-lit" : "")}
              />
            ))}
          </div>
        )}
      </div>

      {!embedded && <>
      {/* Always-visible synchronized subtitle box for active question */}
      {activeCard?.question && (
        <div className="evi-subtitle-box" aria-live="polite">
          <span className="evi-subtitle-label">Phụ đề câu hỏi</span>
          <p className="evi-subtitle-text">{activeCard.question}</p>
        </div>
      )}

      {/* TTS controls */}
      <div className="evi-voice-row">
        <button
          type="button"
          className="btn-ghost btn-xs"
          disabled={disabled || busy || !canSpeak || isSpeaking}
          title={isEmployer && !activeCard?.approvedForSpeech ? "Hãy bấm 'Duyệt câu đọc' trước khi cho Evi phát âm" : ""}
          onClick={() => voice.speakCard(activeCard?.id)}
        >
          🔊 Đọc câu hỏi
        </button>
        {isSpeaking && (
          <>
            <button type="button" className="btn-ghost btn-xs" onClick={voice.stopSpeaking}>
              ⏹ Dừng đọc
            </button>
            {voice.micConsented && (
              <button type="button" className="btn-ghost btn-xs" onClick={voice.bargeIn}>
                🎙 Nói chen / Ngắt
              </button>
            )}
          </>
        )}
        <button
          type="button"
          className={"btn-ghost btn-xs" + (voice.muted ? " is-active" : "")}
          aria-pressed={voice.muted}
          onClick={() => {
            if (!voice.muted && isSpeaking) voice.stopSpeaking();
            voice.setMuted((m) => !m);
          }}
        >
          {voice.muted ? "🔇 Đang tắt tiếng" : "🔈 Tắt tiếng"}
        </button>
        <button type="button" className="btn-ghost btn-xs" onClick={voice.switchToTextOnly}>
          ⌨ Dùng nhập chữ
        </button>
      </div>

      </>}
      {isEmployer && activeCard && !activeCard.approvedForSpeech && (
        <p className="evi-muted evi-voice-hint">
          Câu này chưa được đánh dấu <strong>Duyệt câu đọc</strong> — hãy duyệt thẻ trước khi phát loa cho ứng viên nghe.
        </p>
      )}

      {/* Explicit opt-in consent gate before microphone access */}
      {!voice.micConsented ? (
        <div className="evi-consent-box" role="region" aria-label="Xác nhận quyền micro">
          <p>
            {embedded ? "Gemini sẽ chuyển giọng nói thành văn bản để bạn kiểm tra trước khi gửi. Hệ thống không lưu bản ghi âm gốc." : <>
            <strong>Quyền thu âm chép lời:</strong> Âm thanh chỉ dùng để chép lời nháp cho câu hiện tại qua máy chủ bảo mật tới Gemini STT; không lưu file audio gốc và không tự gửi khi bạn chưa xác nhận.</>}
          </p>
          <label className="evi-checkbox-row">
            <input
              type="checkbox"
              checked={policyAccepted}
              onChange={(e) => setPolicyAccepted(e.target.checked)}
            />
            <span>Tôi đồng ý thu âm tạm để chép lời nháp trong phiên này</span>
          </label>
          {isEmployer && (
            <label className="evi-checkbox-row">
              <input
                type="checkbox"
                checked={candidateAccepted}
                onChange={(e) => setCandidateAccepted(e.target.checked)}
              />
              <span>Ứng viên đã được thông báo và đồng ý thu âm chép lời nháp</span>
            </label>
          )}
          <div className="evi-voice-row">
            <button
              type="button"
              className="btn-ghost btn-xs"
              disabled={disabled || !canConfirmConsent}
              onClick={voice.grantConsent}
            >
              {embedded ? "Xác nhận quyền thu âm" : "Đồng ý & Bật micro"}
            </button>
          </div>
        </div>
      ) : (
        <div className="evi-mic-box">
          <div className="evi-voice-row">
            {!isListening ? (
              <button
                type="button"
                className={embedded ? "btn-next" : "btn-ghost btn-xs"}
                disabled={disabled || busy || isTranscribing || voice.voiceState === VOICE_STATES.REQUESTING_MIC}
                onClick={voice.startListening}
              >
                {isTranscribing ? "Đang chép lời…" : embedded ? "Bắt đầu nói · 60 giây" : "🎙 Bấm để nói (tối đa 60s)"}
              </button>
            ) : (
              <button
                type="button"
                className="btn-next"
                onClick={voice.stopListeningAndTranscribe}
              >
                {embedded ? "Dừng và chép lời" : "⏹ Dừng & chép lời"}
              </button>
            )}

            {realtimeEnabled && handsFree && (
              <label className="evi-checkbox-row evi-handsfree-toggle">
                <input
                  type="checkbox"
                  checked={Boolean(handsFree.enabled)}
                  onChange={(e) => handsFree.setEnabled(e.target.checked)}
                />
                <span>{embedded ? "Rảnh tay · Tự gửi sau 3 giây" : "Rảnh tay (tùy chọn)"}</span>
              </label>
            )}

            {realtimeEnabled && handsFree?.enabled && (
              <select
                aria-label="Ngưỡng im lặng rảnh tay"
                value={handsFree.silenceMs}
                onChange={(e) => handsFree.setSilenceMs(Number(e.target.value))}
              >
                <option value={600}>Ngắt lặng 600 ms</option>
                <option value={800}>Ngắt lặng 800 ms</option>
                <option value={1200}>Ngắt lặng 1200 ms</option>
              </select>
            )}

            <button
              type="button"
              className="btn-ghost btn-xs evi-btn-danger"
              onClick={voice.revokeConsent}
            >
              Thu hồi quyền mic
            </button>
          </div>

          {isReviewing && (
            <div className="evi-transcript-review" role="region" aria-label="Kiểm tra bản chép lời nháp">
              <label className="evi-note-label">
                Bản chép lời nháp (hãy kiểm tra thuật ngữ kỹ thuật trước khi gửi)
                <textarea
                  rows={3}
                  value={voice.draftTranscript}
                  onChange={(e) => {
                    if (handsFree?.autoSendCountdown > 0) handsFree.setEnabled(false);
                    voice.setDraftTranscript(e.target.value);
                  }}
                />
              </label>
              {handsFree?.autoSendCountdown > 0 && !isEmployer && (
                <p className="evi-muted">
                  Tự gửi sau {handsFree.autoSendCountdown}s…{" "}
                  <button type="button" className="btn-ghost btn-xs" onClick={handsFree.cancelAutoSend}>
                    Hủy tự gửi để sửa
                  </button>
                </p>
              )}
              <div className="evi-voice-row">
                <button
                  type="button"
                  className="btn-next"
                  disabled={busy || !voice.draftTranscript.trim()}
                  onClick={async () => {
                    const text = voice.draftTranscript.trim();
                    if (!text || !onSubmitVoiceText) return;
                    const ok = await onSubmitVoiceText(text);
                    if (ok !== false) voice.clearDraft();
                  }}
                >
                  {isEmployer ? "Gửi ghi chú đã duyệt →" : "Xác nhận & gửi (Giọng nói) →"}
                </button>
                <button type="button" className="btn-ghost btn-xs" disabled={busy} onClick={voice.startListening}>
                  Thu lại
                </button>
                <button type="button" className="btn-ghost btn-xs" disabled={busy} onClick={voice.clearDraft}>
                  Hủy nháp
                </button>
              </div>
            </div>
          )}
        </div>
      )}

      {handsFree?.echoWarning && <p className="evi-alert evi-alert--warn evi-voice-msg" role="alert">{handsFree.echoWarning}</p>}
      {voice.voiceNotice && <p className="evi-muted evi-voice-msg" role="status">{voice.voiceNotice}</p>}
      {voice.voiceError && !voice.speechProblem && <p className="field-error evi-voice-msg" role="alert">{voice.voiceError}</p>}
    </section>
  );
}
