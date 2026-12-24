import { useEffect, useRef, useState } from "react";
import {
  cancelEmployerInterview,
  deleteEmployerInterview,
  fetchEmployerSpeech,
  finishEmployerInterview,
  getEviCapabilities,
  getEmployerInterview,
  getEmployerSource,
  patchEmployerCard,
  recordEmployerConsent,
  submitEmployerTurn,
  transcribeEmployerAudio,
} from "../../api/evi.js";
import { EviAvatar, resolveAvatarState } from "../shared/EviAvatar.jsx";
import { Evi3DStage } from "../shared/Evi3DStage.jsx";
import { EviThinking } from "../shared/EviThinking.jsx";
import { WaitState } from "../../ui/WaitState.jsx";
import { EvidenceViewer } from "../shared/EvidenceViewer.jsx";
import { ToolTimeline } from "../shared/ToolTimeline.jsx";
import { useEviSession, nextDraftIdempotencyKey } from "../shared/useEviSession.js";
import { useHandsFreeVoice } from "../shared/useHandsFreeVoice.js";
import { useVoiceTurn } from "../shared/useVoiceTurn.js";
import { VoiceControls } from "../shared/VoiceControls.jsx";
import { PresenterView } from "./PresenterView.jsx";

const levelBadges = {
  intent_match: { label: "Đủ bằng chứng", cls: "success" },
  technology_only: { label: "Chỉ có dấu hiệu công nghệ", cls: "partial" },
  none: { label: "Thiếu bằng chứng", cls: "missing" },
};

const sessionStatusText = {
  CREATED: "Đã tạo phiên",
  PREPARING: "Evi đang lập dàn ý…",
  READY: "Dàn ý sẵn sàng",
  ACTIVE: "Đang phỏng vấn",
  PARTIAL: "Sẵn sàng (có phần thiếu nguồn)",
  COMPLETED: "Đã kết thúc",
  CANCELLED: "Đã hủy",
  STALE: "Cần tạo lại phiên",
  EXPIRED: "Đã hết hạn",
  FAILED: "Gặp lỗi xử lý",
};

export function InterviewGuide({ evaluationId, sessionId, initialCapabilities = null, onBack, onDeleted }) {
  const {
    session,
    loading,
    error,
    setError,
    offline,
    reload,
    busy: sessionBusy,
  } = useEviSession({
    storageKey: `evi:hr:${evaluationId}`,
    fetchSession: getEmployerInterview,
    initialSessionId: sessionId,
  });

  const [caps, setCaps] = useState(initialCapabilities || { voiceEnabled: false, realtimeEnabled: false });
  const [selectedCardId, setSelectedCardId] = useState(null);
  const [panelTab, setPanelTab] = useState("notes");
  const [mobilePane, setMobilePane] = useState("question");
  const [presenterMode, setPresenterMode] = useState(false);
  const [extraSourceKey, setExtraSourceKey] = useState(null);
  const [privateNoteDraft, setPrivateNoteDraft] = useState("");
  const [followUpNote, setFollowUpNote] = useState("");
  const [actionBusy, setActionBusy] = useState(false);
  const [actionMessage, setActionMessage] = useState("");
  const draftKeyRef = useRef("");

  const cards = session?.cards || [];
  const activeCard = cards.find((c) => c.id === selectedCardId) || cards[0] || null;
  const isFinished = ["COMPLETED", "CANCELLED", "STALE", "EXPIRED"].includes(session?.status);

  useEffect(() => {
    draftKeyRef.current = "";
    setPanelTab((prev) => (prev === "voice" ? prev : "notes"));
  }, [activeCard?.id]);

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

  const voice = useVoiceTurn({
    sessionId: session?.sessionId,
    fetchSpeech: fetchEmployerSpeech,
    transcribeAudio: transcribeEmployerAudio,
    recordConsent: recordEmployerConsent,
    initialMicConsent: Boolean(session?.consents?.MIC_TRANSCRIPTION),
    disabled: isFinished,
  });

  const handsFree = useHandsFreeVoice({
    enabledByCapability: Boolean(caps.realtimeEnabled && caps.voiceEnabled),
    role: "EMPLOYER",
    voice,
  });

  useEffect(() => {
    if (activeCard) {
      setSelectedCardId(activeCard.id);
      setPrivateNoteDraft(activeCard.interviewerNote || "");
      setExtraSourceKey(null);
    }
  }, [activeCard?.id, activeCard?.interviewerNote]);

  async function updateCard(cardId, patch, feedbackMsg = "Đã cập nhật thẻ câu hỏi.") {
    setActionBusy(true);
    setError("");
    setActionMessage("");
    try {
      await patchEmployerCard(session.sessionId, cardId, patch);
      await reload();
      setActionMessage(feedbackMsg);
    } catch (err) {
      setError(err?.message || "Không cập nhật được thẻ.");
    } finally {
      setActionBusy(false);
    }
  }

  async function moveCard(index, delta) {
    const targetIdx = index + delta;
    if (targetIdx < 0 || targetIdx >= cards.length) return;
    const current = cards[index];
    const swap = cards[targetIdx];
    setActionBusy(true);
    setError("");
    try {
      await patchEmployerCard(session.sessionId, current.id, { displayOrder: swap.displayOrder });
      await patchEmployerCard(session.sessionId, swap.id, { displayOrder: current.displayOrder });
      await reload();
    } catch (err) {
      setError(err?.message || "Không đổi được thứ tự câu.");
    } finally {
      setActionBusy(false);
    }
  }

  async function handleFollowUp(event) {
    event.preventDefault();
    await submitFollowUpText(followUpNote, "TEXT");
  }

  async function submitFollowUpText(text, inputMode = "TEXT") {
    if (!session || !text.trim() || actionBusy || sessionBusy) return false;
    setActionBusy(true);
    setError("");
    setActionMessage("");
    try {
      const idemKey = nextDraftIdempotencyKey(draftKeyRef.current, "hr-turn");
      draftKeyRef.current = idemKey;
      await submitEmployerTurn(
        session.sessionId,
        {
          version: session.version,
          cardId: activeCard?.id || null,
          action: "FOLLOW_UP",
          note: text.trim(),
          skillKey: activeCard?.skillKey || null,
          inputMode,
        },
        idemKey
      );
      draftKeyRef.current = "";
      setFollowUpNote("");
      await reload();
      setActionMessage("Đã gửi ghi chú — Evi đang kiểm chứng nguồn và đề xuất câu tiếp theo.");
      return true;
    } catch (err) {
      setError(err?.message || "Không gửi được yêu cầu hỏi tiếp.");
      return false;
    } finally {
      setActionBusy(false);
    }
  }

  async function handleFinish() {
    if (!session) return;
    voice.stopAll();
    setActionBusy(true);
    setError("");
    try {
      await finishEmployerInterview(session.sessionId, session.version);
      await reload();
    } catch (err) {
      setError(err?.message || "Không thể kết thúc phiên phỏng vấn.");
    } finally {
      setActionBusy(false);
    }
  }

  async function handleCancel() {
    if (!session || !window.confirm("Dừng lượt đang chạy của Evi?")) return;
    voice.stopAll();
    setActionBusy(true);
    try {
      await cancelEmployerInterview(session.sessionId);
      await reload();
    } catch (err) {
      setError(err?.message || "Không hủy được phiên.");
    } finally {
      setActionBusy(false);
    }
  }

  async function handleDelete() {
    if (!session || !window.confirm("Xóa phiên phỏng vấn Evi này? Kết quả đối sánh ứng viên vẫn được giữ nguyên.")) return;
    voice.stopAll();
    setActionBusy(true);
    try {
      await deleteEmployerInterview(session.sessionId);
      onDeleted?.();
    } catch (err) {
      setError(err?.message || "Không xóa được phiên.");
      setActionBusy(false);
    }
  }

  if (loading && !session) {
    return (
      <WaitState tone="evi" title="Đang tải không gian phỏng vấn Evi…" />
    );
  }

  if (presenterMode && session) {
    return (
      <PresenterView
        sessionId={session.sessionId}
        cards={cards}
        initialCardId={activeCard?.id || null}
        fetchSource={getEmployerSource}
        onExit={() => setPresenterMode(false)}
      />
    );
  }

  const cardSources = activeCard?.sourceKeys || [];
  const visibleSources = extraSourceKey && !cardSources.includes(extraSourceKey)
    ? [extraSourceKey, ...cardSources]
    : (extraSourceKey ? [extraSourceKey, ...cardSources.filter((k) => k !== extraSourceKey)] : cardSources);

  return (
    <section className="evi-workspace-shell" aria-label="Phòng điều khiển phỏng vấn của HR">
      <header className="evi-topbar">
        <div className="evi-topbar-left">
          <button type="button" className="ev-back-btn" onClick={() => { voice.stopAll(); onBack?.(); }}>
            ← Bằng chứng
          </button>
          <EviAvatar
            state={resolveAvatarState(session, { voiceState: voice.voiceState, offline })}
            variant="room"
            audioLevel={voice.audioLevel}
          />
          {session && session.status !== "PARTIAL" && (
            <span className="evi-status-pill" data-status={session.status}>
              {sessionStatusText[session.status] || session.status}
            </span>
          )}
        </div>

        <div className="evi-topbar-actions">
          {cards.length > 0 && (
            <button type="button" className="btn-ghost btn-xs" onClick={() => setPresenterMode(true)}>
              Chế độ trình chiếu
            </button>
          )}
          {sessionBusy ? (
            <button type="button" className="btn-ghost btn-xs" disabled={actionBusy} onClick={handleCancel}>
              Dừng xử lý
            </button>
          ) : (
            !isFinished && (
              <button type="button" className="btn-next btn-xs" disabled={actionBusy} onClick={handleFinish}>
                Kết thúc buổi
              </button>
            )
          )}
          <details className="evi-more">
            <summary className="btn-ghost btn-xs">Khác</summary>
            <div>
              <button type="button" className="btn-ghost btn-xs evi-btn-danger" disabled={actionBusy} onClick={handleDelete}>
                Xóa phiên
              </button>
            </div>
          </details>
        </div>
      </header>

      {offline && (
        <div className="evi-alert evi-alert--warn" role="alert">
          Mất kết nối mạng — vẫn giữ nguyên câu hiện tại và ghi chú của bạn. Khi có mạng trở lại, bấm gửi lại sẽ không tạo trùng lượt.
        </div>
      )}
      {error && <p className="field-error" role="alert">{error}</p>}
      {actionMessage && <p className="evi-status-banner" role="status">{actionMessage}</p>}

      {sessionBusy && (
        <div className="evi-waiting-card">
          <strong>{cards.length ? "Evi đang tra cứu mã nguồn và soạn câu tiếp…" : "Evi đang đọc mã nguồn và lập dàn ý…"}</strong>
          <EviThinking note={(s) => s < 30 ? "Bạn có thể tiếp tục xem dàn ý và mã nguồn trong lúc chờ." : "Vẫn đang xử lý. Kết quả sẽ tự hiện, không cần tải lại trang."} />
        </div>
      )}

      {session?.summary && (
        <article className="panel evi-summary-panel">
          <h3>{session.summary.headline || "Tổng kết buổi phỏng vấn"}</h3>
          {Array.isArray(session.summary.items) && session.summary.items.length > 0 && (
            <div className="evi-summary-items">
              {session.summary.items.map((item, idx) => (
                <div key={idx} className="evi-summary-item">
                  <div className="evi-summary-item-head">
                    <strong>{item.skill_name}</strong>
                    <span>{item.status_label}</span>
                  </div>
                  <p>{item.takeaway}</p>
                  {item.next_step && <small>{item.next_step}</small>}
                </div>
              ))}
            </div>
          )}
        </article>
      )}

      {cards.length > 0 && (
        <div className="evi-mobile-tabs" role="tablist">
          {[["outline", `Dàn ý (${cards.length})`], ["question", "Câu hỏi & Ghi chú"], ["source", "Mã nguồn"]].map(([id, label]) => (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={mobilePane === id}
              className={"evi-mobile-tab" + (mobilePane === id ? " is-active" : "")}
              onClick={() => setMobilePane(id)}
            >
              {label}
            </button>
          ))}
        </div>
      )}

      <div className="evi-hr-grid">
        {/* Column 1: Outline */}
        <aside className={"panel evi-outline-col" + (mobilePane === "outline" ? " is-mobile-open" : "")}>
          <div className="evi-col-head">
            <h3>Dàn ý ({cards.length})</h3>
            {session && <span>{session.durationMinutes} phút</span>}
          </div>
          {sessionBusy && cards.length === 0 ? (
            <p className="evi-muted">Các câu hỏi sẽ xuất hiện ở đây.</p>
          ) : (
            <ol className="evi-outline-list">
              {cards.map((card, idx) => {
                const selected = activeCard?.id === card.id;
                const badge = levelBadges[card.evidenceLevel] || levelBadges.none;
                return (
                  <li key={card.id} className={"evi-outline-item" + (selected ? " is-selected" : "") + (card.skipped ? " is-skipped" : "")}>
                    <button
                      type="button"
                      className="evi-outline-btn"
                      onClick={() => {
                        setSelectedCardId(card.id);
                        setMobilePane("question");
                      }}
                    >
                      <div className="evi-outline-row">
                        <span className="evi-outline-num">#{idx + 1}</span>
                        <strong>{card.skillName}</strong>
                        {card.pinned && <span className="evi-pin-flag">Ghim</span>}
                        {card.skipped && <span className="evi-skip-flag">Bỏ qua</span>}
                      </div>
                      <p className="evi-outline-preview">{card.question}</p>
                      <span className={`evi-level-badge evi-level-badge--${badge.cls}`}>{badge.label}</span>
                    </button>
                  </li>
                );
              })}
            </ol>
          )}
        </aside>

        {/* Column 2: Active Card + HR Private Notes + Follow-up */}
        <div className={"evi-question-col" + (mobilePane === "question" ? " is-mobile-open" : "")}>
          {activeCard ? (
            <>
              <article className="panel evi-question-card">
                <div className="evi-card-meta-row">
                  <span className="evi-skill-pill">{activeCard.skillName}</span>
                  <span className={`evi-level-badge evi-level-badge--${(levelBadges[activeCard.evidenceLevel] || levelBadges.none).cls}`}>
                    {(levelBadges[activeCard.evidenceLevel] || levelBadges.none).label}
                  </span>
                  <span className="evi-time-pill">{activeCard.minutes} phút</span>
                  {activeCard.approvedForSpeech && <span className="evi-approved-pill">✓ Đã duyệt đọc</span>}
                </div>

                <h3 className="evi-question-text">{activeCard.question}</h3>
                {activeCard.purpose && <p className="evi-card-purpose">Mục tiêu: {activeCard.purpose}</p>}
                {activeCard.limitations && (
                  <div className="evi-alert evi-alert--info evi-alert--compact">
                    <strong>Giới hạn bằng chứng:</strong> {activeCard.limitations}
                  </div>
                )}

                <div className="evi-card-controls">
                  <button
                    type="button"
                    className={"btn-ghost btn-xs" + (activeCard.pinned ? " is-active" : "")}
                    disabled={actionBusy}
                    onClick={() => updateCard(activeCard.id, { pinned: !activeCard.pinned })}
                  >
                    {activeCard.pinned ? "Bỏ ghim" : "Ghim câu"}
                  </button>
                  <button
                    type="button"
                    className="btn-ghost btn-xs"
                    disabled={actionBusy}
                    onClick={() => updateCard(activeCard.id, { skipped: !activeCard.skipped })}
                  >
                    {activeCard.skipped ? "Khôi phục" : "Bỏ qua"}
                  </button>
                  <button
                    type="button"
                    className="btn-ghost btn-xs"
                    disabled={actionBusy || cards.findIndex((c) => c.id === activeCard.id) === 0}
                    onClick={() => moveCard(cards.findIndex((c) => c.id === activeCard.id), -1)}
                  >
                    ↑ Lên
                  </button>
                  <button
                    type="button"
                    className="btn-ghost btn-xs"
                    disabled={actionBusy || cards.findIndex((c) => c.id === activeCard.id) === cards.length - 1}
                    onClick={() => moveCard(cards.findIndex((c) => c.id === activeCard.id), 1)}
                  >
                    ↓ Xuống
                  </button>
                  <button
                    type="button"
                    className={"btn-ghost btn-xs" + (activeCard.approvedForSpeech ? " is-active" : "")}
                    disabled={actionBusy}
                    onClick={() => updateCard(activeCard.id, { approvedForSpeech: !activeCard.approvedForSpeech }, "Đã cập nhật trạng thái duyệt phát âm.")}
                  >
                    {activeCard.approvedForSpeech ? "Đã duyệt đọc ✓" : "Duyệt câu đọc"}
                  </button>
                </div>
              </article>

              {(() => {
                const effectiveTab =
                  panelTab === "voice" && caps.voiceEnabled && !isFinished
                    ? "voice"
                    : panelTab === "followup" && !isFinished
                      ? "followup"
                      : "notes";
                const voiceBusy = ["REQUESTING_MIC", "LISTENING", "TRANSCRIBING", "REVIEW_TRANSCRIPT", "SPEAKING"].includes(voice.voiceState);
                return (
                  <section className="panel evi-hr-tools-panel" aria-label="Công cụ của HR cho câu hỏi">
                    <div className="evi-subtabs" role="tablist" aria-label="Công cụ HR">
                      <button
                        type="button"
                        role="tab"
                        aria-selected={effectiveTab === "notes"}
                        className={"evi-subtab" + (effectiveTab === "notes" ? " is-active" : "")}
                        onClick={() => setPanelTab("notes")}
                      >
                        <span>Ghi chú HR</span>
                        <span className="evi-subtab-tag">Riêng tư</span>
                      </button>
                      {!isFinished && (
                        <button
                          type="button"
                          role="tab"
                          aria-selected={effectiveTab === "followup"}
                          className={"evi-subtab" + (effectiveTab === "followup" ? " is-active" : "")}
                          onClick={() => setPanelTab("followup")}
                        >
                          <span>Hỏi tiếp với Evi</span>
                        </button>
                      )}
                      {caps.voiceEnabled && !isFinished && (
                        <button
                          type="button"
                          role="tab"
                          aria-selected={effectiveTab === "voice"}
                          className={"evi-subtab" + (effectiveTab === "voice" ? " is-active" : "")}
                          onClick={() => setPanelTab("voice")}
                        >
                          <span>Giọng nói</span>
                          {voiceBusy && <span className="evi-subtab-dot" aria-hidden="true" />}
                        </button>
                      )}
                    </div>

                    {effectiveTab === "notes" && (
                      <div className="evi-private-box evi-private-box--flat" role="tabpanel">
                        <div className="evi-private-head">
                          <strong>Ghi chú riêng của HR</strong>
                          <span>Không hiển thị khi trình chiếu</span>
                        </div>
                        {Array.isArray(activeCard.listeningPoints) && activeCard.listeningPoints.length > 0 && (
                          <div className="evi-private-sub">
                            <span>Ý cần lắng nghe:</span>
                            <ul>
                              {activeCard.listeningPoints.map((pt, i) => <li key={i}>{pt}</li>)}
                            </ul>
                          </div>
                        )}
                        {activeCard.followUpHint && (
                          <p className="evi-private-hint"><strong>Gợi ý hỏi đào sâu:</strong> {activeCard.followUpHint}</p>
                        )}
                        <label className="evi-note-label">
                          Ghi chú của bạn cho câu này
                          <textarea
                            rows={2}
                            value={privateNoteDraft}
                            onChange={(e) => setPrivateNoteDraft(e.target.value)}
                            placeholder="Nhập nhận xét riêng khi ứng viên trả lời..."
                          />
                        </label>
                        <div>
                          <button
                            type="button"
                            className="btn-ghost btn-xs"
                            disabled={actionBusy}
                            onClick={() => updateCard(activeCard.id, { interviewerNote: privateNoteDraft }, "Đã lưu ghi chú riêng của HR.")}
                          >
                            Lưu ghi chú riêng
                          </button>
                        </div>
                      </div>
                    )}

                    {effectiveTab === "followup" && !isFinished && (
                      <form className="evi-followup-form evi-followup-form--flush" role="tabpanel" onSubmit={handleFollowUp}>
                        <label className="evi-note-label">
                          Tóm tắt câu trả lời của ứng viên để Evi đề xuất câu hỏi tiếp theo
                          <textarea
                            rows={3}
                            value={followUpNote}
                            disabled={sessionBusy || actionBusy}
                            onChange={(e) => setFollowUpNote(e.target.value)}
                            placeholder="Ví dụ: Ứng viên nói có viết test thiếu param hoặc muốn đổi sang nhận JSON body..."
                          />
                        </label>
                        <div>
                          <button
                            type="submit"
                            className="btn-next btn-evi"
                            disabled={sessionBusy || actionBusy || !followUpNote.trim()}
                          >
                            {sessionBusy ? "Evi đang tra cứu & soạn câu tiếp…" : "Đề xuất câu hỏi tiếp theo"}
                          </button>
                        </div>
                      </form>
                    )}

                    {effectiveTab === "voice" && caps.voiceEnabled && !isFinished && (
                      <div role="tabpanel">
                        <VoiceControls
                          role="EMPLOYER"
                          activeCard={activeCard}
                          voice={voice}
                          handsFree={handsFree}
                          realtimeEnabled={Boolean(caps.realtimeEnabled)}
                          busy={sessionBusy || actionBusy}
                          disabled={isFinished}
                          onSubmitVoiceText={(text) => submitFollowUpText(text, "VOICE")}
                        />
                      </div>
                    )}
                  </section>
                );
              })()}
            </>
          ) : (
            <div className="panel evi-empty-box">
              <p>{sessionBusy ? "Đang chờ Evi tạo thẻ câu hỏi đầu tiên…" : "Chưa có thẻ câu hỏi nào."}</p>
            </div>
          )}
        </div>

        {/* Column 3: Evidence Viewer & Tool Timeline */}
        <aside className={"evi-source-col" + (mobilePane === "source" ? " is-mobile-open" : "")}>
          <EvidenceViewer
            sessionId={session?.sessionId}
            sourceKeys={visibleSources}
            preferredSourceKey={extraSourceKey}
            fetchSource={getEmployerSource}
            emptyText="Chưa có đoạn mã liên kết cho câu hỏi này."
          />
          <div className="panel evi-3d-companion">
            <Evi3DStage
              state={resolveAvatarState(session, { voiceState: voice.voiceState, offline })}
              audioLevel={voice.audioLevel}
              size={140}
              showHint={true}
            />
          </div>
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
