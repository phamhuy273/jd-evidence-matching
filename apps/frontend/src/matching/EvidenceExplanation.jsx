import { useState } from "react";
import { recruiting } from "../api/recruiting.js";

export function EvidenceExplanation({ evaluationId, skillIndex }) {
  const [explanation, setExplanation] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [expanded, setExpanded] = useState(false);

  async function toggle() {
    if (expanded) { setExpanded(false); return; }
    setExpanded(true);
    if (explanation) return;
    setBusy(true);
    setError("");
    try { setExplanation(await recruiting.explain(evaluationId, skillIndex)); }
    catch (failure) { setError(failure.message); }
    finally { setBusy(false); }
  }

  return <div className="evidence-explanation">
    <button type="button" className="btn-ghost" disabled={busy} aria-expanded={expanded} onClick={toggle}>
      {expanded ? "Thu gọn giải thích" : "Xem giải thích có trích dẫn"}
    </button>
    {expanded && <>
      {busy && <p role="status">Đang đối chiếu đoạn mã…</p>}
      {error && <p role="alert" className="field-error">{error}</p>}
      {explanation?.status === "REVIEW_REQUIRED" && <p>Cần rà soát thủ công.</p>}
      {explanation?.claims.map((claim, index) => <div key={index}>
        <p>{claim.text}</p>
        <ul>{claim.citations.map((citation) => <li key={citation.source_url}>
          <a className="source-link" href={citation.source_url} target="_blank" rel="noopener noreferrer">
            {citation.file_path} · dòng {citation.start_line}–{citation.end_line}
          </a>
        </li>)}</ul>
      </div>)}
    </>}
  </div>;
}
