const tabs = [
  { id: "jd", label: "JD" },
  { id: "skills", label: "Kỹ năng" },
  { id: "candidates", label: "Ứng viên" },
  { id: "results", label: "Kết quả" },
];

export function WorkspaceTabs({ activeTab, onSelect, counts, busy }) {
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
      {tabs.map(({ id, label }, index) => (
        <button key={id} type="button" role="tab" id={"workspace-tab-" + id}
          aria-controls={"workspace-panel-" + id} aria-selected={id === activeTab}
          tabIndex={id === activeTab ? 0 : -1} onClick={() => onSelect(id)}
          onKeyDown={(event) => handleKey(event, index)}>
          {label}
          {id === "results" && busy
            ? <span className="tab-running" aria-label="đang đối sánh" />
            : counts[id] > 0 && <span className="tab-count">{counts[id]}</span>}
        </button>
      ))}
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
