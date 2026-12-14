export function ReviewEvidence({
  question,
  answerExcerpt,
  sourceKeys = [],
  supportLabel,
  evidenceLevel,
  onSelectSource,
}) {
  const evidenceLabels = {
    intent_match: "Có mã đối chiếu",
    technology_only: "Mới thấy dấu hiệu công nghệ",
    none: "Trao đổi khái niệm",
  };
  const validSources = Array.isArray(sourceKeys) ? sourceKeys.filter(Boolean) : [];
  const hasContent = Boolean(question || answerExcerpt || validSources.length || supportLabel || evidenceLevel);
  if (!hasContent) return null;

  return (
    <details className="evi-review-evidence">
      <summary className="evi-review-evidence-summary">
        Xem lại căn cứ · Câu đã trả lời{validSources.length > 0 ? ` (${validSources.length} nguồn)` : ""}
      </summary>
      <div className="evi-review-evidence-body">
        <div className="evi-review-tags">
          {supportLabel && <span className="evi-support-badge">{supportLabel}</span>}
          {evidenceLevel && (
            <span className="evi-grounding-badge">{evidenceLabels[evidenceLevel] || evidenceLevel}</span>
          )}
        </div>
        {question && (
          <p className="evi-review-line">
            <strong>Câu đã hỏi:</strong> {question}
          </p>
        )}
        {answerExcerpt && (
          <p className="evi-review-line">
            <strong>Ý bạn đã nêu:</strong> “{answerExcerpt}”
          </p>
        )}
        {validSources.length > 0 && (
          <div className="evi-tool-sources">
            {validSources.map((sk) => (
              <button
                key={sk}
                type="button"
                className="evi-source-chip"
                onClick={() => onSelectSource && onSelectSource(sk)}
              >
                Mở nguồn {sk}
              </button>
            ))}
          </div>
        )}
      </div>
    </details>
  );
}
