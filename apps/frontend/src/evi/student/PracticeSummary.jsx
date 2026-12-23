import { useEffect, useRef, useState } from "react";
import { getStudentSource } from "../../api/evi.js";
import evi from "../../assets/evi/evi-hero.webp";
import { EvidenceViewer } from "../shared/EvidenceViewer.jsx";
import { ToolTimeline } from "../shared/ToolTimeline.jsx";
import "./practiceSummary.css";
import { ConceptReview } from "./ConceptReview.jsx";
import { LearningPath } from "./LearningPath.jsx";

function LearningProgress({ item }) {
  const date = item.previous_date?.split("-").reverse().join("/");
  return <>
    {item.previous_status && <p className="evi-muted">
      Lần đánh giá gần nhất{date && " · " + date} · {item.previous_status}
    </p>}
    {item.transferred && <p className="report-task">Đã vận dụng trên ví dụ khác</p>}
    {item.review_in_days && <p className="evi-muted">
      {item.needsIndependentRetry ? "Thử lại độc lập" : "Gợi ý ôn lại"} sau {item.review_in_days} ngày
    </p>}
  </>;
}

export function PracticeSummary({ summary, sessionId, applicationId, events, error, busy, onSelectSource: externalSelect, onRestart, onDelete, onBack }) {
  const concepts = Array.isArray(summary?.concepts) ? summary.concepts : [];
  const nextPractice = Array.isArray(summary?.next_practice) ? summary.next_practice : [];
  const items = Array.isArray(summary?.items) ? summary.items : [];
  const unverifiedNotes = Array.isArray(summary?.unverified_notes) ? summary.unverified_notes : [];

  const groupedBySkill = concepts.reduce((acc, c) => {
    const skill = c.skillName || "Kỹ năng";
    if (!acc[skill]) acc[skill] = [];
    acc[skill].push(c);
    return acc;
  }, {});
  const skillNames = Object.keys(groupedBySkill);

  const dialogue = summary?.dialogue || [];
  const hasReview = concepts.length > 0 || items.length > 0;
  const noAnswers = !hasReview && !nextPractice.length && !dialogue.some(line => line.role === "student")
    && /chưa có dữ liệu trả lời|chưa gửi câu trả lời/i.test([summary?.headline, ...unverifiedNotes].join(" "));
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
        <div className="report-message">
          <p className="report-kicker">Phỏng vấn thử đã kết thúc</p>
          <h2 id="evi-sv-summary-title">{noAnswers ? "Chưa ghi nhận câu trả lời" :
            summary?.headline || "Tổng kết phỏng vấn"}</h2>
          {noAnswers ? <p>Evi cần ít nhất một câu trả lời để nhận xét. Ở buổi tiếp theo, hãy trả lời bằng giọng nói hoặc nhập chữ trước khi kết thúc.</p>
            : !hasReview && !nextPractice.length && <p>Hiện chưa có nhận xét theo kỹ năng cho phiên này.</p>}
          {items.length > 0 && !concepts.length && <div className="report-counts">
            {Object.entries(items.reduce((counts, item) => {
              const label = item.status_label || "Chưa đủ dữ liệu";
              counts[label] = (counts[label] || 0) + 1;
              return counts;
            }, Object.create(null))).map(([label, count]) =>
              <span key={label} data-level={label}><b>{count}</b> {label}</span>)}
          </div>}
          <button type="button" className="report-restart" disabled={busy} onClick={() => onRestart?.(null)}>
            Luyện lại (phiên mới)
          </button>
        </div>
        <div className="report-art" aria-hidden="true"><img src={evi} alt="" /></div>
      </div>
      {hasReview && <h3>Nhận xét theo kỹ năng</h3>}
      {concepts.length > 0 ? (
        <div className="evi-summary-groups">
          {skillNames.map((skill) => (
            <div key={skill} className="evi-summary-skill-group">
              <h4 className="evi-summary-skill-title">{skill}</h4>
              <div className="evi-concept-list">
                {groupedBySkill[skill].map((concept) => (
                  <div key={concept.conceptId}>
                    <ConceptReview
                      concept={concept}
                      showJourney
                      onSelectSource={onSelectSource}
                    />
                    <LearningProgress item={concept} />
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      ) : items.length > 0 ? (
        <div className="evi-summary-items">
          {items.map((item, idx) => (
            <article key={idx} className="evi-summary-item">
              <div className="evi-summary-item-head">
                <strong>{item.skill_name}</strong>
                <span data-level={item.status_label}>{item.status_label}</span>
              </div>
              <LearningProgress item={item} />
              {item.takeaway && <p>{item.takeaway}</p>}
              {item.next_step && <p className="report-task"><strong>Gợi ý luyện tập</strong> {item.next_step}</p>}
              {item.quotes?.length > 0 && <details>
                <summary>Câu trả lời của bạn</summary>
                {item.quotes.map((quote,i) => <blockquote key={i}>{quote}</blockquote>)}
              </details>}
              {Array.isArray(item.source_keys) && item.source_keys.length > 0 && (
                <div className="evi-tool-sources">
                  {item.source_keys.map((sk) => (
                    <button
                      key={sk}
                      type="button"
                      className="evi-source-chip"
                      onClick={() => onSelectSource && onSelectSource(sk)}
                    >
                      Xem mã
                    </button>
                  ))}
                </div>
              )}
            </article>
          ))}
        </div>
      ) : null}

      {nextPractice.length > 0 && (
        <div className="evi-next-practice-box">
          <strong>Nên luyện tiếp ({nextPractice.length} ý ưu tiên)</strong>
          <div className="evi-next-practice-grid">
            {nextPractice.map((np) => (
              <div key={np.skillKey + "/" + np.conceptId} className="evi-next-practice-item">
                <div>
                  <strong>{np.title}</strong>
                  <span className="evi-muted"> · {np.displayLabel}</span>
                  {np.prompt && <p className="evi-next-prompt">{np.prompt}</p>}
                </div>
                {np.skillKey && onRestart && (
                  <button
                    type="button"
                    className="btn-ghost btn-xs"
                    disabled={busy}
                    onClick={() => onRestart({ skillKey: np.skillKey, title: np.title })}
                  >
                    Luyện lại ý này
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {applicationId && <LearningPath applicationId={applicationId} />}

      {!noAnswers && unverifiedNotes.length > 0 && (
        <div className="evi-alert evi-alert--info">
          <strong>Lưu ý khi xem kết quả</strong>
          <ul>
            {unverifiedNotes.map((note, idx) => (
              <li key={idx}>{note}</li>
            ))}
          </ul>
        </div>
      )}

      {dialogue.length > 0 && <details className="report-history">
        <summary>Xem lại hội thoại</summary>
        {dialogue.map((line,i) => <p key={i}><strong>{line.role==="student"?"Bạn":"Evi"}</strong> {line.text}</p>)}
      </details>}
      {hasReview && events?.length > 0 && <ToolTimeline events={events} onSelectSource={onSelectSource} />}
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
