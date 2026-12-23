import { ReviewEvidence } from "./ReviewEvidence.jsx";

const levelMeta = {
  UNDERSTOOD: { cls: "understood", icon: "✓", fallbackLabel: "Đã hiểu" },
  PARTIAL: { cls: "partial", icon: "◐", fallbackLabel: "Cần hiểu thêm" },
  MISCONCEPTION: { cls: "misconception", icon: "!", fallbackLabel: "Đang hiểu sai" },
  INSUFFICIENT: { cls: "insufficient", icon: "○", fallbackLabel: "Chưa đủ dữ liệu" },
};

export function ConceptReview({ concept, showJourney = false, onSelectSource }) {
  if (!concept) return null;
  const meta = levelMeta[concept.level] || levelMeta.INSUFFICIENT;
  const label = concept.displayLabel || meta.fallbackLabel;

  return (
    <article className={`evi-concept-card evi-concept-card--${meta.cls}`}>
      <div className="evi-concept-head">
        <div>
          {concept.skillName && <span className="evi-concept-skill">{concept.skillName} · </span>}
          <strong className="evi-concept-title">{concept.title}</strong>
        </div>
        <span className={`evi-concept-badge evi-concept-badge--${meta.cls}`}>
          <span aria-hidden="true">{meta.icon}</span>
          <span>{label}</span>
        </span>
      </div>

      {showJourney && concept.journey?.includes("→") && (
        <p className="evi-concept-journey">
          <strong>Diễn biến:</strong> {concept.journey}
        </p>
      )}

      {concept.correctPart && (
        <p className="evi-concept-point">
          <strong>Điểm đúng:</strong> {concept.correctPart}
        </p>
      )}
      {concept.contradiction && (
        <p className="evi-concept-contradiction">
          <strong>Điểm cần đính chính:</strong> {concept.contradiction}
        </p>
      )}
      {!concept.contradiction && concept.possibleContradiction && (
        <p className="evi-concept-contradiction">
          <strong>Có thể chưa đúng, nên xem lại:</strong> {concept.possibleContradiction}
        </p>
      )}
      {concept.earlierContradiction && (
        <p className="evi-concept-contradiction">
          <strong>Ở câu trước bạn nói chưa đúng:</strong> {concept.earlierContradiction}
        </p>
      )}
      {concept.missingPart && (
        <p className="evi-concept-point">
          <strong>Cần bổ sung:</strong> {concept.missingPart}
        </p>
      )}
      {concept.nextQuestion && (
        <p className="evi-concept-next">
          <strong>Gợi ý luyện lại:</strong> {concept.nextQuestion}
        </p>
      )}

      <ReviewEvidence
        question={concept.question}
        answerExcerpt={concept.answerExcerpt || concept.answerEvidence}
        sourceKeys={concept.sourceKeys}
        supportLabel={concept.supportLabel}
        evidenceLevel={concept.evidenceLevel}
        onSelectSource={onSelectSource}
      />
    </article>
  );
}
