import { useState } from "react";
import { ApplicationActions, InboxControls, eligible, running } from "./InboxControls.jsx";
const captions = { PENDING: "Chờ xử lý", PROCESSING: "Đang lập chỉ mục", COMPLETED: "Sẵn sàng", FAILED: "Lỗi" };

function initials(name) {
  const parts = String(name || "UV").trim().split(/\s+/);
  return ((parts[0]?.[0] || "") + (parts[parts.length - 1]?.[0] || "")).toUpperCase() || "UV";
}

/** Finished repositories need no attention, so they stay one line until someone opens them. */
function RepoFold({ folded, count, children }) {
  return folded ? <details className="repo-fold"><summary>{count} kho sẵn sàng</summary>{children}</details> : children;
}

export function RepositoryStatus({ candidates, canEvaluate, busy, onEvaluate, onRetry, refresh, jobId, revision }) {
  const [selected, setSelected] = useState([]);
  const [filter, setFilter] = useState("");
  const [requestedPage, setPage] = useState(0);
  const filtered = candidates.filter(c => !filter || filter === c.status);
  const pages = Math.ceil(filtered.length / 10);
  const page = Math.max(0, Math.min(requestedPage, pages-1));
  return <section className="recruit-section recruit-fields" aria-labelledby="index-heading">
    <div className="section-row">
      <div>
        <h2 className="sub-legend" id="index-heading">Hồ sơ ứng tuyển</h2>
        <p className="section-sub">Khi kho GitHub đã sẵn sàng, bấm đối sánh để xem bằng chứng của từng ứng viên.</p>
      </div>
      {candidates.length > 0 && (
        <span className="field-hint">{candidates.length} ứng viên</span>
      )}
    </div>

    {!candidates.length && (
      <div className="repo-empty-box">
        <p className="workspace-empty-copy">Hồ sơ đã nạp và tiến độ lập chỉ mục kho GitHub sẽ xuất hiện tại đây.</p>
      </div>
    )}

    {candidates.length > 0 && <InboxControls {...{selected, setSelected, filter, setFilter, page, setPage,
      pages, jobId, revision, refresh}} candidates={filtered} canEvaluate={canEvaluate && !busy}/>}
    {candidates.length > 0 && !filtered.length && <p>Không có hồ sơ ở vòng này.</p>}
    {filtered.length > 0 && <div className="candidate-list">{filtered.slice(page * 10, page * 10 + 10).map((candidate) => {
      const hasInFlight = candidate.repositories.some((repo) => ["PENDING", "PROCESSING"].includes(repo.status));
      const hasCompleted = candidate.repositories.some((repo) => repo.status === "COMPLETED");
      const withdrawn = candidate.status === "WITHDRAWN";
      const incomplete = candidate.repositories.some((repo) => repo.status === "FAILED");
      const evaluateDisabled = busy || !canEvaluate || hasInFlight || !hasCompleted || withdrawn || running(candidate);
      const doneCount = candidate.repositories.filter((r) => r.status === "COMPLETED").length;
      const allReady = doneCount > 0 && doneCount === candidate.repositories.length;
      const ratio = candidate.repositories.length ? Math.round((doneCount / candidate.repositories.length) * 100) : 0;

      return (
        <article className="recruit-card candidate-queue-card" key={candidate.id}>
          <div className="candidate-queue-head">
            <div className="candidate-queue-identity">
              {eligible(candidate) && <input type="checkbox" aria-label={"Chọn " + candidate.name}
                checked={selected.includes(candidate.id)}
                onChange={e => setSelected(e.target.checked ? [...selected, candidate.id] : selected.filter(id => id !== candidate.id))}/>}
              <span className="avatar-badge" aria-hidden="true">{initials(candidate.name)}</span>
              <div>
                <h3>{candidate.name}</h3>
                <div className="candidate-queue-meta">
                <span>{withdrawn ? "Đã rút" : candidate.source === "STUDENT" ? "Sinh viên tự nộp" : "Thêm thủ công"}</span>
                {candidate.has_cv && <a href={"/api/v1/enterprise/applications/" + candidate.id + "/cv"}>Tải CV</a>}
                {candidate.email && <span>{candidate.email}</span>}
                </div>
              </div>
            </div>
            {!withdrawn && <button
              type="button"
              className="btn-evaluate"
              disabled={evaluateDisabled}
              onClick={() => { if (!incomplete || window.confirm("Chỉ đối sánh " + doneCount + "/" + candidate.repositories.length + " kho? Kết quả thiếu kho sẽ không được xếp hạng.")) onEvaluate(candidate, null, incomplete); }}
            >
              {incomplete && hasCompleted && !hasInFlight ? "Đối sánh một phần" : candidate.run?.status === "SUCCEEDED" ? "Mở kết quả" : "Đối sánh"}<span className="sr-only"> {candidate.name}</span>
            </button>}
          </div>

          {!withdrawn && <ApplicationActions candidate={candidate} refresh={refresh}/>}
          {!withdrawn && !allReady && <div className="repo-progress-strip" aria-label={`Tiến độ kho: ${doneCount}/${candidate.repositories.length}`}>
            <div className="repo-progress-track">
              <span className={"repo-progress-fill" + (hasInFlight ? " is-active" : "")} style={{ width: `${ratio}%` }} />
            </div>
            <span className="repo-progress-label">{doneCount}/{candidate.repositories.length} kho sẵn sàng</span>
          </div>}

          {candidate.repositories.length > 0 && <RepoFold folded={allReady} count={doneCount}><ul className="repo-status-list">
            {candidate.repositories.map((repo) => (
              <li className="repo-row" key={repo.id}>
                <div className="repo-row-main">
                  <svg className="repo-icon" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" aria-hidden="true">
                    <path d="M15 22v-4a4.8 4.8 0 0 0-1-3.5c3 0 6-2 6-5.5.08-1.25-.27-2.48-1-3.5.28-1.15.28-2.35 0-3.5 0 0-1 0-3 1.5-2.64-.5-5.36-.5-8 0C6 2 5 2 5 2c-.3 1.15-.3 2.35 0 3.5A5.403 5.403 0 0 0 4 9c0 3.5 3 5.5 6 5.5-.39.49-.68 1.05-.85 1.65-.17.6-.22 1.23-.15 1.85v4" />
                    <path d="M9 18c-4.51 2-5-2-7-2" />
                  </svg>
                  <span className="repo-slug">{repo.url.replace("https://github.com/", "")}</span>
                  {repo.commit_hash && <code className="repo-sha" title={repo.commit_hash}>{repo.commit_hash.slice(0, 8)}</code>}
                </div>
                <div className="repo-row-meta">
                  <span className="repo-badge" data-status={repo.status}>
                    {captions[repo.status] ?? repo.status}
                  </span>
                  {repo.status === "FAILED" && (
                    <button type="button" className="btn-ghost btn-xs" disabled={busy || running(candidate)} onClick={() => onRetry(repo)}>
                      Thử lại
                    </button>
                  )}
                </div>
                {repo.error && <p className="field-error repo-error">{repo.error}</p>}
              </li>
            ))}
          </ul></RepoFold>}
        </article>
      );
    })}</div>}
  </section>;
}
