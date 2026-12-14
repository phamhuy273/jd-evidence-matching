import { useCallback, useEffect, useRef, useState } from "react";
import {
  cancelStudentPracticeSession,
  deleteStudentPracticeSession,
  fetchStudentSpeech,
  finishStudentPracticeSession,
  getEviCapabilities,
  getStudentPracticeSession,
  getStudentSource,
  recordStudentConsent,
  submitStudentTurn,
  transcribeStudentAudio,
} from "../../api/evi.js";
import { EviAvatar, resolveAvatarState } from "../shared/EviAvatar.jsx";
import { EvidenceViewer } from "../shared/EvidenceViewer.jsx";
import { ToolTimeline } from "../shared/ToolTimeline.jsx";
import { useEviSession, nextDraftIdempotencyKey } from "../shared/useEviSession.js";
import { useHandsFreeVoice } from "../shared/useHandsFreeVoice.js";
import { useLiveTranscription } from "../shared/useLiveTranscription.js";
import { useVoiceTurn } from "../shared/useVoiceTurn.js";
import { QuestionHost, PracticeAnswer } from "./PracticeAnswer.jsx";
import { PracticeSummary } from "./PracticeSummary.jsx";
import { ConceptReview } from "./ConceptReview.jsx";
import { NativeInterview } from "./NativeInterview.jsx";
import { MockInterview } from "./MockInterview.jsx";

const levelBadges = {
  intent_match: { label: "Đủ bằng chứng", cls: "success" },
  technology_only: { label: "Chỉ có dấu hiệu công nghệ", cls: "partial" },
  none: { label: "Thiếu bằng chứng", cls: "missing" },
};

const sessionStatusText = {
  CREATED: "Đang khởi tạo",
  PREPARING: "Evi đang xem mã nguồn…",
  READY: "Sẵn sàng trả lời",
  ACTIVE: "Đang luyện tập",
  PARTIAL: "Sẵn sàng (có phần thiếu nguồn)",
  COMPLETED: "Đã hoàn tất",
  CANCELLED: "Đã dừng phiên",
  STALE: "JD đã thay đổi, cần tạo phiên mới",
  EXPIRED: "Phiên đã hết hạn",
  FAILED: "Gặp lỗi xử lý",
};

function formatCountdown(remainingSec) {
  const abs = Math.abs(Math.round(remainingSec));
  const m = String(Math.floor(abs / 60)).padStart(2, "0");
  const s = String(abs % 60).padStart(2, "0");
  return remainingSec < 0 ? `Quá giờ +${m}:${s}` : `Còn ${m}:${s}`;
}

function asList(value) {
  if (Array.isArray(value)) return value.filter(Boolean);
  if (typeof value === "string" && value.trim()) return [value.trim()];
  return [];
}

export function PracticeRoom({
  applicationId,
  sessionId,
  initialSession = null,
  initialCapabilities = null,
  onBack,
  onRestart,
  onDeleted,
}) {
  const hooked = useEviSession({
    storageKey: initialSession ? null : `evi:sv:${applicationId}`,
    fetchSession: getStudentPracticeSession,
    initialSessionId: sessionId || initialSession?.sessionId || null,
  });

  const session = initialSession || hooked.session;
  const loading = initialSession ? false : hooked.loading;
  const error = hooked.error;
  const setError = hooked.setError;
  const offline = hooked.offline;
  const reload = hooked.reload;
  const sessionBusy = initialSession ? false : hooked.busy;

  const [caps, setCaps] = useState(initialCapabilities || { voiceEnabled: false, realtimeEnabled: false });
  const [mobilePane, setMobilePane] = useState("question");
  const [answerDraft, setAnswerDraft] = useState("");
  const [selectedSkillKey, setSelectedSkillKey] = useState("");
  const [extraSourceKey, setExtraSourceKey] = useState(null);
  const [actionBusy, setActionBusy] = useState(false);
  const [actionMessage, setActionMessage] = useState("");
  const [nowMs, setNowMs] = useState(() => Date.now());
  const draftKeyRef = useRef("");
  const submitting = useRef(false);

  const cards = session?.cards || [];
  const activeCard =
    (session?.activeCardId ? cards.find((c) => c.id === session.activeCardId) : null) ||
    (cards.length ? cards[cards.length - 1] : null);
  const skills = Array.isArray(session?.skills) ? session.skills : [];
  const isFinished = ["COMPLETED", "CANCELLED", "STALE", "EXPIRED"].includes(session?.status);
  const isGuided = session?.practiceMode !== "MOCK";

  useEffect(() => {
    if (initialCapabilities) return;
    let active = true;
    getEviCapabilities()
      .then((c) => {
        if (active && c) setCaps(c);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [initialCapabilities]);

  const turnVoice = useVoiceTurn({
    sessionId: session?.sessionId,
    fetchSpeech: fetchStudentSpeech,
    replayKey: activeCard?.id,
    transcribeAudio: transcribeStudentAudio,
    recordConsent: recordStudentConsent,
    initialMicConsent: Boolean(session?.consents?.MIC_TRANSCRIPTION),
    disabled: isFinished,
  });

  const live = useLiveTranscription({
    sessionId: session?.sessionId, cardId: activeCard?.id, version: session?.version, voice: turnVoice,
  });
  const [liveMode, setLiveMode] = useState(false);
  const [manual, setManual] = useState(false);
  const interview = !isGuided && !manual && !isFinished && caps.voiceEnabled &&
    caps.realtimeEnabled && caps.liveTranscribeEnabled && activeCard?.id &&
    ["READY", "ACTIVE", "PARTIAL"].includes(session?.status);
  const liveEnabled = Boolean(caps.liveTranscribeEnabled && caps.voiceEnabled && (liveMode || interview));
  const voice = liveEnabled ? { ...turnVoice, audioLevel: live.level || turnVoice.audioLevel,
    startListening: live.start, stopListeningAndTranscribe: live.finish,
    revokeConsent: () => { live.cancel(); return turnVoice.revokeConsent(); },
  } : turnVoice;

  useEffect(() => {
    if (isFinished || offline || mobilePane === "source") live.cancel();
  }, [isFinished, offline, mobilePane, live.cancel]);

  useEffect(() => {
    setAnswerDraft("");
    setExtraSourceKey(null);
    draftKeyRef.current = "";
    setActionMessage("");
  }, [activeCard?.id]);

  useEffect(() => {
    if (!session?.activeTurn && session?.latestHint?.card_id === activeCard?.id && actionMessage === "Đang xin gợi ý từ mã nguồn…") {
      setActionMessage("");
    }
  }, [session?.activeTurn, session?.latestHint, activeCard?.id, actionMessage]);

  useEffect(() => {
    if (!selectedSkillKey && skills.length > 0) {
      setSelectedSkillKey(skills[0].skillKey);
    }
  }, [skills, selectedSkillKey]);

  useEffect(() => {
    if (!session?.createdAt || !session?.durationMinutes || isFinished) return;
    const id = setInterval(() => setNowMs(Date.now()), 1000);
    return () => clearInterval(id);
  }, [session?.createdAt, session?.durationMinutes, isFinished]);

  const createdMs = session?.createdAt ? Date.parse(session.createdAt) : NaN;
  const totalSec = (session?.durationMinutes || 10) * 60;
  const remainingSec = Number.isFinite(createdMs)
    ? Math.floor((createdMs + totalSec * 1000 - nowMs) / 1000)
    : totalSec;
  const isOvertime = Number.isFinite(createdMs) && remainingSec < 0 && !isFinished;

  const recording = ["REQUESTING_MIC", "LISTENING", "TRANSCRIBING"].includes(voice.voiceState);
  const runAction = useCallback(async (action, extraBody = {}, okMessage = "") => {
    if (!session || sessionBusy || actionBusy || submitting.current) return false;
    submitting.current = true;
    voice.stopSpeaking();
    setActionBusy(true);
    setError("");
    setActionMessage("");
    try {
      const idemKey = nextDraftIdempotencyKey(draftKeyRef.current, `sv-${action.toLowerCase()}`);
      draftKeyRef.current = idemKey;
      await submitStudentTurn(
        session.sessionId,
        {
          version: session.version,
          cardId: activeCard?.id || null,
          action,
          inputMode: extraBody.inputMode || "TEXT",
          ...extraBody,
        },
        idemKey
      );
      draftKeyRef.current = "";
      if (action === "ANSWER") setAnswerDraft("");
      if (okMessage) setActionMessage(okMessage);
      await reload();
      return true;
    } catch (err) {
      setError(err?.message || "Không gửi được thao tác tới Evi.");
      return false;
    } finally {
      submitting.current = false;
      setActionBusy(false);
    }
  }, [session, sessionBusy, actionBusy, activeCard?.id, reload, setError, voice.stopSpeaking]);

  const handleAutoSubmitVoice = useCallback(
    (text) => runAction("ANSWER", { answer: text, inputMode: "VOICE" }, "Đã gửi câu trả lời bằng giọng nói cho Evi."),
    [runAction]
  );

  const handsFree = useHandsFreeVoice({
    enabledByCapability: Boolean(caps.realtimeEnabled && caps.voiceEnabled),
    role: "STUDENT",
    voice: voice.voiceState === "SPEAKING" ? { ...voice, audioLevel: 0 } : voice,
    onAutoSubmitStudent: handleAutoSubmitVoice,
  });

  async function handleFinish() {
    if (!session || sessionBusy || actionBusy) return;
    live.cancel(); voice.stopAll();
    setActionBusy(true);
    setError("");
    try {
      await finishStudentPracticeSession(session.sessionId, session.version);
      await reload();
    } catch (err) {
      setError(err?.message || "Không hoàn tất được phiên luyện.");
    } finally {
      setActionBusy(false);
    }
  }

  async function handleCancel() {
    if (!session || actionBusy) return;
    live.cancel();
    voice.stopAll();
    setActionBusy(true);
    setError("");
    try {
      await cancelStudentPracticeSession(session.sessionId);
      await reload();
      setActionMessage("Đã dừng phiên luyện tập.");
    } catch (err) {
      setError(err?.message || "Không dừng được phiên.");
    } finally {
      setActionBusy(false);
    }
  }

  async function handleDelete() {
    if (!session || actionBusy) return;
    voice.stopAll();
    setActionBusy(true);
    setError("");
    try {
      await deleteStudentPracticeSession(session.sessionId);
      try {
        if (typeof window !== "undefined") {
          window.sessionStorage.removeItem(`evi:sv:${applicationId}`);
        }
      } catch {}
      onDeleted && onDeleted();
    } catch (err) {
      setError(err?.message || "Không xóa được phiên luyện.");
      setActionBusy(false);
    }
  }

  const hintMatchesActive =
    session?.latestHint?.hint_text &&
    (!session?.latestHint?.card_id || session.latestHint.card_id === activeCard?.id);

  const combinedSourceKeys = Array.from(
    new Set([
      ...(extraSourceKey ? [extraSourceKey] : []),
      ...(activeCard?.sourceKeys || []),
      ...(hintMatchesActive && Array.isArray(session?.latestHint?.source_keys) ? session.latestHint.source_keys : []),
    ])
  );

  if (loading && !session) {
    return (
      <div className="panel evi-loading-box" role="status">
        Đang tải phòng luyện phỏng vấn Evi…
      </div>
    );
  }

  const badge = levelBadges[activeCard?.evidenceLevel] || levelBadges.none;
  const clearPoints = asList(session?.latestFeedback?.clear_points);
  const codeVerified = asList(session?.latestFeedback?.code_verified);
  const gaps = asList(session?.latestFeedback?.gaps);
  const tip = session?.latestFeedback?.practice_tip;

  if (interview && caps.nativeUrl) return (
    <NativeInterview key={session.sessionId} session={session} card={activeCard}
      url={caps.nativeUrl} voice={turnVoice} busy={sessionBusy || actionBusy}
      clock={formatCountdown(remainingSec)} offline={offline} error={error}
      onFinish={handleFinish} onManual={() => setManual(true)} />
  );
  if (interview) return (
    <MockInterview key={session.sessionId} session={session} card={activeCard}
      voice={voice} live={live} busy={sessionBusy || actionBusy}
      clock={formatCountdown(remainingSec)} overtime={isOvertime} offline={offline} error={error}
      onAnswer={handleAutoSubmitVoice} onFinish={handleFinish}
      onManual={() => setManual(true)} />
  );

  return (
    <section className="evi-practice-shell" aria-label="Phòng luyện phỏng vấn Evi">
      <div className="evi-topbar">
        <div className="evi-topbar-left">
          <button type="button" className="btn-ghost" onClick={() => { live.cancel(); voice.stopAll(); onBack?.(); }}>
            ← Quay lại đơn đã nộp
          </button>
          <EviAvatar
            state={resolveAvatarState(session, { voiceState: voice.voiceState, offline })}
            variant="room"
            audioLevel={voice.audioLevel}
          />
          <span className="evi-status-pill" data-status={session?.status}>
            {sessionStatusText[session?.status] || session?.status}
          </span>
          <span className="evi-time-pill">
            {isGuided ? "Có hướng dẫn" : "Thi thử"}
          </span>
          {!isFinished && (
            <span className={"evi-timer-pill" + (isOvertime ? " is-overtime" : "")}>
              {formatCountdown(remainingSec)}
            </span>
          )}
        </div>

        <div className="evi-topbar-actions">
          {manual && !isGuided && !isFinished && !recording && !answerDraft && !voice.draftTranscript &&
            <button className="btn-ghost" type="button" disabled={actionBusy || sessionBusy}
              onClick={() => {
                handsFree.setEnabled(false);
                voice.stopAll();
                setMobilePane("question");
                setManual(false);
              }}>Phỏng vấn liên tục</button>}
          {!isFinished && (
            <>
              <button
                type="button"
                className="btn-next"
                disabled={sessionBusy || actionBusy}
                onClick={handleFinish}
              >
                Hoàn tất & xem tổng kết
              </button>
              <button
                type="button"
                className="btn-ghost btn-xs"
                disabled={actionBusy}
                onClick={handleCancel}
              >
                Dừng phiên
              </button>
            </>
          )}
          <button
            type="button"
            className="btn-ghost btn-xs evi-btn-danger"
            disabled={actionBusy}
            onClick={handleDelete}
          >
            Xóa phiên
          </button>
        </div>
      </div>

      {isOvertime && (
        <div className="evi-alert evi-alert--info" role="status">
          Thời lượng dự kiến {session?.durationMinutes} phút đã hết. Bạn vẫn có thể hoàn tất câu trả lời hiện tại rồi bấm <strong>Hoàn tất & xem tổng kết</strong>.
        </div>
      )}

      {offline && (
        <div className="evi-alert evi-alert--warn" role="alert">
          Mất kết nối mạng — vẫn giữ nguyên câu hỏi và câu trả lời nháp của bạn. Khi kết nối lại, bấm gửi lại sẽ không tạo trùng lượt.
        </div>
      )}
      {error && <p className="field-error" role="alert">{error}</p>}
      {actionMessage && <p className="evi-status-banner" role="status">{actionMessage}</p>}

      {session?.status === "COMPLETED" && session?.summary ? (
        <PracticeSummary
          summary={session.summary}
          busy={actionBusy}
          onSelectSource={(key) => {
            setExtraSourceKey(key);
            setMobilePane("source");
          }}
          onRestart={onRestart}
          onDelete={handleDelete}
          onBack={onBack}
        />
      ) : null}

      <div className="evi-mobile-tabs" role="tablist" aria-label="Chuyển vùng xem luyện tập">
        <button
          type="button"
          role="tab"
          aria-selected={mobilePane === "question"}
          className={"evi-mobile-tab" + (mobilePane === "question" ? " is-active" : "")}
          onClick={() => setMobilePane("question")}
        >
          Câu hỏi & Trả lời
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={mobilePane === "source"}
          className={"evi-mobile-tab" + (mobilePane === "source" ? " is-active" : "")}
          onClick={() => setMobilePane("source")}
        >
          Mã nguồn & Nhật ký
        </button>
      </div>

      <div className="evi-practice-grid">
        <div className={"evi-practice-main evi-question-col" + (mobilePane === "question" ? " is-mobile-open" : "")}>
          {activeCard ? (
            <article className="panel evi-question-card">
              <QuestionHost card={activeCard} voice={voice} enabled={caps.voiceEnabled && !isFinished}
                busy={sessionBusy || actionBusy} state={resolveAvatarState(session, { voiceState: voice.voiceState, offline })}>
                <div className="evi-card-meta-row">
                  <span className="evi-skill-pill">{activeCard.skillName}</span>
                  <span className={`evi-level-badge evi-level-badge--${badge.cls}`}>{badge.label}</span>
                  <span className="evi-time-pill">{activeCard.minutes} phút</span>
                </div>

                <h3 className="evi-question-text">{activeCard.question}</h3>
                {activeCard.purpose && <p className="evi-card-purpose">Trọng tâm: {activeCard.purpose}</p>}
              </QuestionHost>
              {activeCard.limitations && (
                <div className="evi-alert evi-alert--info evi-alert--compact">
                  <strong>Phạm vi mã nguồn:</strong> {activeCard.limitations}
                </div>
              )}

              {hintMatchesActive && (
                <div className="evi-hint-box" role="region" aria-label="Gợi ý từ mã nguồn">
                  <strong>Gợi ý từ Evi:</strong>
                  <p>{session.latestHint.hint_text}</p>
                  {Array.isArray(session.latestHint.source_keys) && session.latestHint.source_keys.length > 0 && (
                    <div className="evi-tool-sources">
                      {session.latestHint.source_keys.map((sk) => (
                        <button
                          key={sk}
                          type="button"
                          className="evi-source-chip"
                          onClick={() => {
                            setExtraSourceKey(sk);
                            setMobilePane("source");
                          }}
                        >
                          {sk}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {!isFinished && (
                <>
                <PracticeAnswer card={activeCard} caps={caps} voice={voice} handsFree={handsFree}
                    live={live} liveEnabled={liveEnabled} setLiveMode={setLiveMode}
                  busy={sessionBusy || actionBusy} submitVoice={handleAutoSubmitVoice}>
                  <form
                    className="evi-followup-form"
                    onSubmit={(e) => {
                      e.preventDefault();
                      if (!answerDraft.trim()) return;
                      runAction("ANSWER", { answer: answerDraft.trim() }, "Đã gửi câu trả lời cho Evi.");
                    }}
                  >
                    <label className="evi-note-label">
                      Câu trả lời của bạn
                      <textarea
                        rows={4}
                        value={answerDraft}
                        disabled={sessionBusy || actionBusy}
                        onChange={(e) => setAnswerDraft(e.target.value)}
                        placeholder="Trình bày cách bạn xử lý và giải thích lý do…"
                      />
                    </label>

                    <div className="evi-practice-actions">
                      <button
                        type="submit"
                        className="btn-next"
                        disabled={sessionBusy || actionBusy || !answerDraft.trim()}
                      >
                        {sessionBusy ? "Evi đang đánh giá…" : "Gửi câu trả lời →"}
                      </button>
                    </div>
                  </form>
                </PracticeAnswer>
                <div className="practice-tools">
                    {isGuided && (
                      <button
                        type="button"
                        className="btn-ghost btn-xs"
                        disabled={recording || sessionBusy || actionBusy}
                        onClick={() => runAction("HINT", {}, "Đang xin gợi ý từ mã nguồn…")}
                      >
                        Xin gợi ý
                      </button>
                    )}
                    <button
                      type="button"
                      className="btn-ghost btn-xs"
                      disabled={recording || sessionBusy || actionBusy}
                      onClick={() => runAction("SKIP", {}, "Đang chuyển sang câu hỏi khác…")}
                    >
                      Bỏ qua câu này
                    </button>
                  {skills.length > 1 && (
                    <div className="evi-switch-row">
                      <select
                        aria-label="Chọn kỹ năng để chuyển"
                        value={selectedSkillKey}
                        disabled={recording || sessionBusy || actionBusy}
                        onChange={(e) => setSelectedSkillKey(e.target.value)}
                      >
                        {skills.map((s) => (
                          <option key={s.skillKey} value={s.skillKey}>
                            {s.skillName}
                          </option>
                        ))}
                      </select>
                      <button
                        type="button"
                        className="btn-ghost btn-xs"
                        disabled={recording || sessionBusy || actionBusy || !selectedSkillKey}
                        onClick={() => runAction("SWITCH_SKILL", { skillKey: selectedSkillKey })}
                      >
                        Đổi kỹ năng
                      </button>
                    </div>
                  )}
                </div>
                </>
              )}
            </article>
          ) : (
            <div className="panel evi-empty-box">
              <p>{sessionBusy ? "Evi đang đọc mã nguồn để đặt câu hỏi đầu tiên…" : "Chưa có câu hỏi hoạt động."}</p>
            </div>
          )}



          {isGuided && (session?.latestReview || session?.latestFeedback) ? (
            <details className="panel evi-feedback-card evi-review-disclosure" open>
              <summary className="evi-review-summary">
                <strong>Nhận xét câu vừa trả lời</strong>
                {session.latestReview?.answered_skill_name || session.latestFeedback?.answered_skill_name ? (
                  <span className="evi-muted">
                    {" "}
                    · {session.latestReview?.answered_skill_name || session.latestFeedback?.answered_skill_name}
                  </span>
                ) : null}
              </summary>
              {session.latestReview?.reviewStatus === "UNAVAILABLE" ||
              session.latestFeedback?.status === "UNAVAILABLE" ? (
                <div className="evi-alert evi-alert--warn" role="status">
                  {(session.latestReview?.answered_question || session.latestFeedback?.answered_question) && (
                    <p className="evi-card-purpose">
                      {session.latestReview?.answered_question || session.latestFeedback?.answered_question}
                    </p>
                  )}
                  <strong>Chưa nhận xét được lượt này</strong>
                  <p>
                    {session.latestReview?.message ||
                      session.latestFeedback?.practice_tip ||
                      "Hệ thống tạm gián đoạn khi tạo nhận xét. Bạn có thể thử lại hoặc tiếp tục câu tiếp theo."}
                  </p>
                </div>
              ) : Array.isArray(session.latestReview?.concepts) && session.latestReview.concepts.length > 0 ? (
                <div className="evi-concept-list">
                  {session.latestReview.concepts.map((concept) => (
                    <ConceptReview
                      key={concept.conceptId}
                      concept={{
                        ...concept,
                        question: session.latestReview.answered_question,
                      }}
                      onSelectSource={(sk) => {
                        setExtraSourceKey(sk);
                        setMobilePane("source");
                      }}
                    />
                  ))}
                </div>
              ) : (
                <>
                  {session.latestFeedback?.answered_question && (
                    <p className="evi-card-purpose">{session.latestFeedback.answered_question}</p>
                  )}
                  <div className="evi-feedback-cols">
                    {clearPoints.length > 0 && (
                      <div>
                        <strong>Đã giải thích rõ:</strong>
                        <ul>{clearPoints.map((pt, i) => <li key={i}>{pt}</li>)}</ul>
                      </div>
                    )}
                    {codeVerified.length > 0 && (
                      <div>
                        <strong>Mã nguồn xác nhận:</strong>
                        <ul>{codeVerified.map((pt, i) => <li key={i}>{pt}</li>)}</ul>
                      </div>
                    )}
                    {(gaps.length > 0 || tip) && (
                      <div>
                        <strong>Gợi ý bổ sung:</strong>
                        {gaps.length > 0 && <ul>{gaps.map((pt, i) => <li key={i}>{pt}</li>)}</ul>}
                        {tip && <p>{tip}</p>}
                      </div>
                    )}
                  </div>
                  {Array.isArray(session.latestFeedback?.source_keys) &&
                    session.latestFeedback.source_keys.length > 0 && (
                      <div className="evi-tool-sources">
                        {session.latestFeedback.source_keys.map((sk) => (
                          <button
                            key={sk}
                            type="button"
                            className="evi-source-chip"
                            onClick={() => {
                              setExtraSourceKey(sk);
                              setMobilePane("source");
                            }}
                          >
                            {sk}
                          </button>
                        ))}
                      </div>
                    )}
                </>
              )}
            </details>
          ) : !isGuided && !isFinished ? (
            <p className="evi-privacy-note">
              Chế độ <strong>Thi thử</strong>: Nhận xét từng lượt được ẩn trong lúc trả lời và sẽ tổng hợp đầy đủ khi bạn kết thúc buổi luyện tập.
            </p>
          ) : null}
        </div>

        <aside className={"evi-source-col" + (mobilePane === "source" ? " is-mobile-open" : "")}>
          <EvidenceViewer
            sessionId={session?.sessionId}
            sourceKeys={combinedSourceKeys}
            preferredSourceKey={extraSourceKey}
            fetchSource={getStudentSource}
            emptyText="Câu hỏi này hiện chưa có đoạn mã trích dẫn trực tiếp."
          />

          <ToolTimeline
            events={session?.events || []}
            onSelectSource={(key) => {
              setExtraSourceKey(key);
              setMobilePane("source");
            }}
          />
        </aside>
      </div>
    </section>
  );
}
