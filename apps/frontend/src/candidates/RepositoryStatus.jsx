const captions = { PENDING: "Chờ xử lý", PROCESSING: "Đang lập chỉ mục", COMPLETED: "Sẵn sàng", FAILED: "Lỗi" };

export function RepositoryStatus({ candidates, canEvaluate, busy, onEvaluate, onRetry }) {
  return <section className="recruit-section recruit-fields" aria-labelledby="index-heading">
    <h2 className="sub-legend" id="index-heading">Trạng thái và đối sánh</h2>
    {!candidates.length && <p className="workspace-empty-copy">Hồ sơ đã nạp và tiến độ lập chỉ mục sẽ xuất hiện tại đây.</p>}
    {candidates.map((candidate) => <article className="recruit-card" key={candidate.id}>
      <h3>{candidate.name}</h3>
      <ul className="repo-status-list">
        {candidate.repositories.map((repo) => <li key={repo.id}>
          <span>{repo.url.replace("https://github.com/", "")}</span>
          {repo.commit_hash && <code title={repo.commit_hash}>{repo.commit_hash.slice(0, 8)}</code>}
          <strong>{captions[repo.status] ?? repo.status}</strong>
          {repo.error && <p className="field-error">{repo.error}</p>}
          {repo.status === "FAILED" && <button type="button" className="btn-ghost" disabled={busy} onClick={() => onRetry(repo)}>Thử lại</button>}
        </li>)}
      </ul>
      <button type="button" className="btn-ghost" disabled={busy || !canEvaluate ||
        candidate.repositories.some((repo) => ["PENDING", "PROCESSING"].includes(repo.status)) ||
        !candidate.repositories.some((repo) => repo.status === "COMPLETED")}
        onClick={() => onEvaluate(candidate)}>Đối sánh {candidate.name}</button>
    </article>)}
  </section>;
}
