import { useEffect, useState } from "react";
import { EviAvatar } from "../shared/EviAvatar.jsx";
import { EvidenceViewer } from "../shared/EvidenceViewer.jsx";

export function PresenterView({ sessionId, cards = [], initialCardId = null, fetchSource, onExit }) {
  const visibleCards = cards.filter((c) => !c.skipped);
  const pool = visibleCards.length ? visibleCards : cards;
  const [index, setIndex] = useState(() => {
    const found = pool.findIndex((c) => c.id === initialCardId);
    return found >= 0 ? found : 0;
  });

  useEffect(() => {
    if (typeof window === "undefined") return;
    const onKey = (ev) => {
      if (ev.key === "Escape") onExit?.();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onExit]);

  const safeIdx = Math.min(index, Math.max(0, pool.length - 1));
  const card = pool[safeIdx];

  return (
    <section className="evi-presenter-shell" aria-label="Chế độ trình chiếu phỏng vấn">
      <header className="evi-presenter-bar">
        <div className="evi-presenter-title">
          <EviAvatar state="idle" label="Trợ lý Evi" />
          <span className="evi-presenter-badge">Chế độ trình chiếu · Đã ẩn ghi chú nội bộ</span>
          {card && <span className="evi-presenter-counter">Câu {safeIdx + 1} / {pool.length} · {card.skillName}</span>}
        </div>
        <div className="evi-presenter-actions">
          <button
            type="button"
            className="btn-ghost btn-xs"
            disabled={safeIdx === 0}
            onClick={() => setIndex((i) => Math.max(0, i - 1))}
          >
            ← Câu trước
          </button>
          <button
            type="button"
            className="btn-ghost btn-xs"
            disabled={safeIdx >= pool.length - 1}
            onClick={() => setIndex((i) => Math.min(pool.length - 1, i + 1))}
          >
            Câu tiếp →
          </button>
          <button type="button" className="btn-next" onClick={onExit}>
            Thoát trình chiếu
          </button>
        </div>
      </header>

      {card ? (
        <div className="evi-presenter-body">
          <article className="panel evi-presenter-question-card">
            <div className="evi-card-meta-row">
              <span className="evi-skill-pill">{card.skillName}</span>
              <span className="evi-time-pill">{card.minutes} phút</span>
            </div>
            <h2 className="evi-presenter-question">{card.question}</h2>
            {card.purpose && <p className="evi-card-purpose">Mục tiêu: {card.purpose}</p>}
            {card.limitations && (
              <div className="evi-alert evi-alert--info">
                <strong>Phạm vi bằng chứng:</strong> {card.limitations}
              </div>
            )}
          </article>

          <EvidenceViewer
            sessionId={sessionId}
            sourceKeys={card.sourceKeys || []}
            fetchSource={fetchSource}
            emptyText="Câu hỏi này không đính kèm đoạn mã trực tiếp."
          />
        </div>
      ) : (
        <div className="panel evi-empty-box">
          <p>Chưa có câu hỏi nào để trình chiếu.</p>
        </div>
      )}
    </section>
  );
}
