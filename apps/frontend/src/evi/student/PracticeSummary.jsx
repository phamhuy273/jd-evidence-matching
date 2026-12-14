import { ConceptReview } from "./ConceptReview.jsx";

export function PracticeSummary({ summary, busy, onSelectSource, onRestart, onDelete, onBack }) {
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

  return (
    <section className="panel evi-summary-panel" aria-labelledby="evi-sv-summary-title">
      <div className="evi-card-meta-row">
        <span className="evi-approved-pill">✓ Hoàn tất buổi luyện tập</span>
      </div>
      <h3 id="evi-sv-summary-title">{summary?.headline || "Tổng kết buổi luyện phỏng vấn với Evi"}</h3>

      {summary?.dialogue?.length > 0 && <details><summary>Xem lại hội thoại</summary>
        {summary.dialogue.map((line,i) => <p key={i}><strong>{line.role==="student"?"Bạn":"Evi"}</strong> · {line.text}</p>)}
      </details>}
      {concepts.length > 0 ? (
        <div className="evi-summary-groups">
          {skillNames.map((skill) => (
            <div key={skill} className="evi-summary-skill-group">
              <h4 className="evi-summary-skill-title">{skill}</h4>
              <div className="evi-concept-list">
                {groupedBySkill[skill].map((concept) => (
                  <ConceptReview
                    key={concept.conceptId}
                    concept={concept}
                    showJourney
                    onSelectSource={onSelectSource}
                  />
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
                <span>{item.status_label}</span>
              </div>
              {item.previous_status && <p className="evi-muted">Buổi trước · {item.previous_status}</p>}
              {item.takeaway && <p>{item.takeaway}</p>}
              {item.quotes?.map((quote,i) => <blockquote key={i}>{quote}</blockquote>)}
              {item.next_step && <p className="evi-muted">{item.next_step}</p>}
              {Array.isArray(item.source_keys) && item.source_keys.length > 0 && (
                <div className="evi-tool-sources">
                  {item.source_keys.map((sk) => (
                    <button
                      key={sk}
                      type="button"
                      className="evi-source-chip"
                      onClick={() => onSelectSource && onSelectSource(sk)}
                    >
                      {sk}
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
                    Luyện lại ý này →
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      {unverifiedNotes.length > 0 && (
        <div className="evi-alert evi-alert--info">
          <strong>Phần còn thiếu hoặc chưa xác nhận trong mã nguồn:</strong>
          <ul>
            {unverifiedNotes.map((note, idx) => (
              <li key={idx}>{note}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="evi-practice-actions">
        <button type="button" className="btn-next" disabled={busy} onClick={() => onRestart && onRestart(null)}>
          Luyện lại (phiên mới) →
        </button>
        <button type="button" className="btn-ghost" disabled={busy} onClick={onBack}>
          Quay lại đơn đã nộp
        </button>
        <button type="button" className="btn-ghost evi-btn-danger" disabled={busy} onClick={onDelete}>
          Xóa phiên
        </button>
      </div>
    </section>
  );
}
