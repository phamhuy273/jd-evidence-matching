import { useState } from "react";
import { recruiting } from "../api/recruiting.js";

export function EvidenceExplanation({ evaluationId, skillIndex }) {
  const [explanation, setExplanation] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [expanded, setExpanded] = useState(false);

  async function toggle() {
    if (expanded) {
      setExpanded(false);
      return;
    }
    setExpanded(true);
    if (explanation) return;
    setBusy(true);
    setError("");
    try {
      setExplanation(await recruiting.explain(evaluationId, skillIndex));
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="ai-disclosure">
      <button
        type="button"
        className={"ai-disclosure-trigger" + (expanded ? " is-open" : "")}
        disabled={busy}
        aria-expanded={expanded}
        onClick={toggle}
      >
        <span className="ai-disclosure-left">
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" aria-hidden="true">
            <path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3z" />
          </svg>
          <span>Giải thích bằng AI</span>
        </span>
        <svg className="ai-disclosure-chev" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
          <path d="m6 9 6 6 6-6" />
        </svg>
      </button>

      {expanded && (
        <div className="ai-disclosure-body">
          {busy && (
            <div className="ai-skeleton" role="status" aria-label="Đang đối chiếu đoạn mã">
              <span className="sk-line sk-line--long" />
              <span className="sk-line sk-line--mid" />
              <span className="sk-line sk-line--short" />
            </div>
          )}
          {error && <p role="alert" className="field-error">{error}</p>}
          {explanation?.status === "REVIEW_REQUIRED" && (
            <p className="explanation-warn">Cần rà soát thủ công thêm trên mã nguồn gốc.</p>
          )}
          {explanation?.claims?.map((claim, index) => (
            <div className="explanation-claim" key={index}>
              <p>{claim.text}</p>
              {claim.citations?.length > 0 && (
                <ul className="citation-list">
                  {claim.citations.map((citation) => (
                    <li key={citation.source_url}>
                      <a className="citation-link" href={citation.source_url} target="_blank" rel="noopener noreferrer">
                        {citation.file_path.split("/").pop()} · L{citation.start_line}–{citation.end_line} ↗
                      </a>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
