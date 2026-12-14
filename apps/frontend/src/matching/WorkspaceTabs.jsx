const tabs = [
  { id: "jd", step: "01", label: "Mô tả công việc" },
  { id: "skills", step: "02", label: "Kỹ năng" },
  { id: "candidates", step: "03", label: "Ứng viên" },
  { id: "results", step: "04", label: "Kết quả" },
];

export function WorkspaceTabs({ activeTab, onSelect, counts = {}, completed = {}, busy }) {
  function handleKey(event, index) {
    let next;
    switch (event.key) {
      case "ArrowLeft": next = (index + tabs.length - 1) % tabs.length; break;
      case "ArrowRight": next = (index + 1) % tabs.length; break;
      case "Home": next = 0; break;
      case "End": next = tabs.length - 1; break;
      default: return;
    }
    event.preventDefault();
    onSelect(tabs[next].id);
  }

  return (
    <div className="workspace-tabs" role="tablist" aria-label="Các bước đối sánh">
      {tabs.map(({ id, step, label }, index) => {
        const isDone = Boolean(completed[id]);
        const isSelected = id === activeTab;
        return (
          <button
            key={id}
            type="button"
            role="tab"
            id={"workspace-tab-" + id}
            aria-controls={"workspace-panel-" + id}
            aria-selected={isSelected}
            data-done={isDone ? "true" : "false"}
            tabIndex={isSelected ? 0 : -1}
            onClick={() => onSelect(id)}
            onKeyDown={(event) => handleKey(event, index)}
          >
            <span className={"tab-step" + (isDone ? " is-done" : "")} aria-hidden="true">
              {isDone ? (
                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
                  <polyline points="20 6 9 17 4 12" />
                </svg>
              ) : step}
            </span>
            <span className="tab-label">{label}</span>
            {id === "results" && busy
              ? <span className="tab-running" aria-label="đang đối sánh" />
              : counts[id] > 0 && <span className="tab-count">{counts[id]}</span>}
          </button>
        );
      })}
    </div>
  );
}

export function WorkspacePanel({ id, activeTab, children }) {
  return (
    <section role="tabpanel" id={"workspace-panel-" + id} aria-labelledby={"workspace-tab-" + id}
      tabIndex={0} hidden={id !== activeTab}>
      {children}
    </section>
  );
}
