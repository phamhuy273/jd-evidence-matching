import { useEffect, useRef, useState } from "react";
import { getStudentSource } from "../../api/evi.js";
import evi from "../../assets/evi/evi-hero.webp";
import { EvidenceViewer } from "../shared/EvidenceViewer.jsx";
import { ToolTimeline } from "../shared/ToolTimeline.jsx";
import "./practiceSummary.css";
import { ReviewCard, toReviews } from "./ReviewCard.jsx";
import { LearningPath } from "./LearningPath.jsx";

const tabNames = { reviews: "Nhận xét", path: "Lộ trình", replay: "Xem lại buổi" };

export function PracticeSummary({ summary, sessionId, applicationId, events, error, busy, onSelectSource: externalSelect, onRestart, onDelete, onBack }) {
  const reviews = toReviews(summary || {});
  const unverifiedNotes = Array.isArray(summary?.unverified_notes) ? summary.unverified_notes : [];
  const dialogue = summary?.dialogue || [];
  const hasReview = reviews.length > 0;
  const noAnswers = !hasReview && !dialogue.some(line => line.role === "student")
    && /chưa có dữ liệu trả lời|chưa gửi câu trả lời/i.test([summary?.headline, ...unverifiedNotes].join(" "));
  const replay = dialogue.length > 0 || (hasReview && events?.length > 0);
  const tabs = ["reviews", applicationId && "path", replay && "replay"].filter(Boolean);
  const [tab, setTab] = useState("reviews");
  const counts = Object.entries(reviews.reduce((all, r) => ({ ...all, [r.label]: [r.tone, (all[r.label]?.[1] || 0) + 1] }), {}));
  const firstGaps = reviews.filter((r) => ["wrong", "gap"].includes(r.tone)).slice(0, 2);
  function moveTab(event) {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (!step) return;
    event.preventDefault();
    const next = tabs[(tabs.indexOf(tab) + step + tabs.length) % tabs.length];
    setTab(next);
    document.getElementById(`report-tab-${next}`)?.focus();
  }
  const [source, setSource] = useState(null);
  const viewer = useRef(null);
  const confirm = useRef(null);
  useEffect(() => { window.scrollTo(0, 0); }, []);
  function onSelectSource(key) {
    if (externalSelect) return externalSelect(key);
    setSource(key);
    viewer.current.showModal();
  }

  return (
    <section className="practice-report" aria-labelledby="evi-sv-summary-title">
      <div className="report-nav">
        <button type="button" disabled={busy} onClick={onBack}>← Quay lại đơn đã nộp</button>
        <button type="button" className="report-delete" disabled={busy} onClick={() => confirm.current.showModal()}>
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
            <path d="M3 6h18M9 6V3h6v3M5 6l1.5 15h11L19 6M10 10v7m4-7v7"/>
          </svg>Xóa phiên
        </button>
      </div>
      {error && <p className="field-error" role="alert">{error}</p>}
      <div className="report-intro">
        <img className="report-art" src={evi} alt="" />
        <div className="report-message">
          <h2 id="evi-sv-summary-title">{noAnswers ? "Chưa ghi nhận câu trả lời" : "Tổng kết buổi luyện"}</h2>
          {noAnswers ? <p>Evi cần ít nhất một câu trả lời để nhận xét. Ở buổi tiếp theo, hãy trả lời bằng giọng nói hoặc nhập chữ trước khi kết thúc.</p>
            : summary?.headline && !/^Tổng kết phỏng vấn cùng Evi$/.test(summary.headline) && <p>{summary.headline}</p>}
          {!noAnswers && !hasReview && <p>Hiện chưa có nhận xét theo kỹ năng cho phiên này.</p>}
          {counts.length > 0 && <div className="report-counts">
            {counts.map(([label, [tone, count]]) => <span key={label} className="review-badge" data-tone={tone}>{count} {label}</span>)}
          </div>}
        </div>
        <button type="button" className="report-restart" disabled={busy} onClick={() => onRestart?.(null)}>
          Luyện lại (phiên mới)
        </button>
      </div>

      {tabs.length > 1 && <div className="report-tabs" role="tablist" aria-label="Nội dung tổng kết" onKeyDown={moveTab}>
        {tabs.map((id) => <button key={id} id={`report-tab-${id}`} type="button" role="tab" aria-selected={tab === id}
          aria-controls={`report-panel-${id}`} tabIndex={tab === id ? 0 : -1} onClick={() => setTab(id)}>
          {tabNames[id]}{id === "reviews" && hasReview ? ` (${reviews.length})` : ""}</button>)}
      </div>}

      <div id="report-panel-reviews" className="report-panel" hidden={tab !== "reviews"}
        {...(tabs.length > 1 && { role: "tabpanel", "aria-labelledby": "report-tab-reviews" })}>
        {reviews.map((review) => <ReviewCard key={review.key} review={review} busy={busy}
          open={firstGaps.includes(review) || reviews.length === 1} onSelectSource={onSelectSource} onRetry={onRestart} />)}
        {!noAnswers && unverifiedNotes.length > 0 && <details className="report-notes">
          <summary>Lưu ý khi xem kết quả ({unverifiedNotes.length})</summary>
          <ul>{unverifiedNotes.map((note, idx) => <li key={idx}>{note}</li>)}</ul>
        </details>}
      </div>
      {applicationId && <div id="report-panel-path" className="report-panel" role="tabpanel" aria-labelledby="report-tab-path" hidden={tab !== "path"}>
        <LearningPath applicationId={applicationId} />
      </div>}
      {replay && <div id="report-panel-replay" className="report-panel" role="tabpanel" aria-labelledby="report-tab-replay" hidden={tab !== "replay"}>
        {dialogue.length > 0 && <div className="report-history">
          {dialogue.map((line, i) => <p key={i} data-role={line.role}><strong>{line.role === "student" ? "Bạn" : "Evi"}</strong> {line.text}</p>)}
        </div>}
        {hasReview && events?.length > 0 && <ToolTimeline events={events} onSelectSource={onSelectSource} />}
      </div>}
      <dialog ref={viewer} className="report-dialog" aria-label="Mã nguồn đối chiếu" onClose={() => setSource(null)}>
        <button type="button" className="btn-ghost" onClick={() => viewer.current.close()}>Đóng ×</button>
        {source && <EvidenceViewer sessionId={sessionId} sourceKeys={[source]} fetchSource={getStudentSource} />}
      </dialog>
      <dialog ref={confirm} className="report-dialog report-confirm" aria-label="Xác nhận xóa phiên">
        <h3>Xóa phiên phỏng vấn này?</h3>
        <p>Bạn sẽ không còn xem được kết quả và hội thoại của phiên này.</p>
        <div className="evi-practice-actions">
          <button type="button" className="btn-ghost" onClick={() => confirm.current.close()}>Hủy</button>
          <button type="button" className="btn-ghost report-delete" disabled={busy}
            onClick={() => { confirm.current.close(); onDelete?.(); }}>Xác nhận xóa</button>
        </div>
      </dialog>
    </section>
  );
}
