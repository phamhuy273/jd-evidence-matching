const day = (iso) => (iso ? iso.split("-").reverse().join("/") : "");
const labelTone = { "Đã hiểu": "good", "Cần hiểu thêm": "gap", "Đang hiểu sai": "wrong" };
const levelTone = { UNDERSTOOD: "good", PARTIAL: "gap", MISCONCEPTION: "wrong" };
const order = { wrong: 0, gap: 1, good: 2, none: 3 };

/** Typed and spoken sessions store their reviews differently. The report shows both the same way. */
export function toReviews({ concepts = [], items = [], next_practice: next = [] }) {
  const rows = concepts.length
    ? concepts.map((c) => ({
        key: `${c.skillName}/${c.conceptId}`, title: c.title, skill: c.skillName, label: c.displayLabel,
        tone: c.possibleContradiction ? "gap" : levelTone[c.level] || "none",
        journey: c.journey?.includes("→") ? c.journey : "",
        wrong: c.contradiction || c.possibleContradiction, unsure: !c.contradiction, earlier: c.earlierContradiction,
        right: c.correctPart, missing: c.missingPart, practice: c.nextQuestion,
        question: c.question, quotes: [c.answerExcerpt || c.answerEvidence].filter(Boolean), sources: c.sourceKeys || [],
        retry: next.find((n) => n.conceptId === c.conceptId && n.skillName === c.skillName), history: c,
      }))
    : items.map((item, index) => ({
        key: `${item.skill_name}/${index}`, title: item.skill_name,
        skill: item.topic_title && !item.topic_title.startsWith(item.skill_name) ? item.topic_title : "",
        label: item.conflict ? "Có điểm cần xem lại" : item.status_label,
        tone: labelTone[item.status_label] || "none",
        text: item.conflict ? item.takeaway?.replace(/^Có điểm cần xem lại so với mã\.\s*/, "") : item.takeaway,
        practice: item.next_step, quotes: item.quotes || [], sources: item.source_keys || [], history: item,
      }));
  return rows.sort((a, b) => order[a.tone] - order[b.tone]);
}

function Point({ name, children }) {
  return children ? <p><strong>{name}</strong> {children}</p> : null;
}

export function ReviewCard({ review, open, busy, onSelectSource, onRetry }) {
  const { history: h } = review;
  const past = [
    h.previous_status && `Lần trước${h.previous_date ? ` (${day(h.previous_date)})` : ""}: ${h.previous_status}`,
    h.transferred && "Đã vận dụng trên ví dụ khác",
    h.review_in_days && `${h.needsIndependentRetry ? "Thử lại độc lập" : "Nên ôn lại"} sau ${h.review_in_days} ngày`,
  ].filter(Boolean).join(" · ");
  return (
    <details className="review-card" data-tone={review.tone} open={open}>
      <summary>
        <span className="review-name"><strong>{review.title}</strong>{review.skill && <small>{review.skill}</small>}</span>
        <span className="review-badge">{review.label || "Chưa đủ dữ liệu"}</span>
      </summary>
      <div className="review-body">
        {review.text && <p>{review.text}</p>}
        <Point name={review.unsure ? "Có thể chưa đúng:" : "Chưa đúng:"}>{review.wrong}</Point>
        <Point name="Ở câu trước bạn nói chưa đúng:">{review.earlier}</Point>
        <Point name="Điểm đúng:">{review.right}</Point>
        <Point name="Cần bổ sung:">{review.missing}</Point>
        <Point name="Diễn biến:">{review.journey}</Point>
        {review.practice && <p className="review-practice"><strong>Gợi ý luyện tập</strong> {review.practice}</p>}
        {(review.question || review.quotes.length > 0) && <details className="review-answer">
          <summary>Câu trả lời của bạn</summary>
          {review.question && <p className="evi-muted">{review.question}</p>}
          {review.quotes.map((quote, i) => <blockquote key={i}>{quote}</blockquote>)}
        </details>}
        <div className="review-foot">
          {review.sources.map((key, i) => <button key={key} type="button" className="btn-ghost btn-xs"
            onClick={() => onSelectSource?.(key)}>Xem mã{review.sources.length > 1 ? ` ${i + 1}` : ""}</button>)}
          {review.retry?.skillKey && onRetry && <button type="button" className="btn-ghost btn-xs" disabled={busy}
            onClick={() => onRetry({ skillKey: review.retry.skillKey, title: review.title })}>Luyện lại ý này</button>}
          {past && <span className="evi-muted">{past}</span>}
        </div>
      </div>
    </details>
  );
}
