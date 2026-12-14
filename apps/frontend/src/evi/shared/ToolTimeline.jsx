const toolLabels = {
  read_evidence: "Đọc bằng chứng ban đầu",
  find_symbol: "Tìm định nghĩa symbol",
  read_context: "Đọc ngữ cảnh lân cận",
  search_code: "Tìm mã theo ngữ nghĩa",
};

const statusLabels = {
  OK: "Tìm thấy",
  EMPTY: "Trống",
  REJECTED: "Từ chối",
  UNVERIFIED: "Chưa khớp SHA",
};

export function ToolTimeline({ events = [], onSelectSource }) {
  return (
    <details className="evi-timeline-disclosure">
      <summary className="evi-timeline-summary">
        <span>Nhật ký công cụ của Evi ({events.length})</span>
        <span className="evi-timeline-sub">Theo dõi bước tra cứu thực tế trên kho mã</span>
      </summary>
      <div className="evi-timeline-body">
        {events.length === 0 ? (
          <p className="evi-timeline-empty">Chưa có sự kiện công cụ nào.</p>
        ) : (
          <ol className="evi-timeline-list">
            {events.map((ev) => (
              <li key={ev.seq} className="evi-timeline-item" data-status={ev.status}>
                <div className="evi-timeline-row">
                  <span className="evi-seq-badge">#{ev.seq}</span>
                  <strong className="evi-tool-name">{toolLabels[ev.tool] || ev.tool}</strong>
                  <span className={"evi-tool-status evi-tool-status--" + String(ev.status || "").toLowerCase()}>
                    {statusLabels[ev.status] || ev.status}
                  </span>
                  <span className="evi-tool-meta">{ev.resultCount} nguồn · {ev.elapsedMs} ms</span>
                </div>
                {ev.reasonCode && <div className="evi-tool-reason">Mã: <code>{ev.reasonCode}</code></div>}
                {Array.isArray(ev.sourceKeys) && ev.sourceKeys.length > 0 && (
                  <div className="evi-tool-sources">
                    {ev.sourceKeys.map((key) => (
                      <button
                        key={key}
                        type="button"
                        className="evi-source-chip"
                        onClick={() => onSelectSource?.(key)}
                      >
                        {key}
                      </button>
                    ))}
                  </div>
                )}
              </li>
            ))}
          </ol>
        )}
      </div>
    </details>
  );
}
