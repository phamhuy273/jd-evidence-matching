import { useEffect, useState } from "react";
import { WaitState } from "../../ui/WaitState.jsx";

const originLabels = {
  INITIAL_HIT: "Đoạn tìm thấy đầu tiên",
  FIND_SYMBOL: "Tìm định nghĩa",
  READ_CONTEXT: "Ngữ cảnh kề",
  SEARCH_CODE: "Tìm ngữ nghĩa",
  FRAMEWORK_ANCHOR: "Điểm khởi chạy",
};

const tokenPattern = /(\/\/[^\n]*|\/\*[\s\S]*?\*\/|#[^\n]*|@[A-Za-z_]\w*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\b(?:public|private|protected|class|interface|record|enum|extends|implements|static|final|void|return|new|if|else|for|while|try|catch|finally|throw|throws|import|package|async|await|function|const|let|var|export|default|from|type|def|SELECT|INSERT|INTO|VALUES|ON|CONFLICT|DO|NOTHING)\b|\b\d+(?:\.\d+)?\b)/g;

function tokenClass(token) {
  if (/^(\/\/|\/\*|#)/.test(token)) return "tok-cmt";
  if (token.startsWith("@")) return "tok-ann";
  if (/^["']/.test(token)) return "tok-str";
  if (/^\d/.test(token)) return "tok-num";
  return "tok-kw";
}

function basename(filePath) {
  return String(filePath || "Mã nguồn").split("/").pop() || filePath;
}

export function EvidenceViewer({ sessionId, sourceKeys = [], preferredSourceKey = null, fetchSource, emptyText = "Không có đoạn mã dẫn chứng trực tiếp." }) {
  const [selectedKey, setSelectedKey] = useState(preferredSourceKey || sourceKeys[0] || null);
  const [cache, setCache] = useState({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [wrap, setWrap] = useState(false);
  const [copyLabel, setCopyLabel] = useState("Sao chép");

  const activeKey = selectedKey && sourceKeys.includes(selectedKey) ? selectedKey : (sourceKeys[0] || null);
  const source = activeKey ? cache[activeKey] : null;

  useEffect(() => {
    if (preferredSourceKey && sourceKeys.includes(preferredSourceKey)) {
      setSelectedKey(preferredSourceKey);
      return;
    }
    setSelectedKey((prev) => (prev && sourceKeys.includes(prev) ? prev : sourceKeys[0] || null));
  }, [preferredSourceKey, sourceKeys.join(",")]);

  useEffect(() => {
    if (!sessionId || !activeKey || cache[activeKey] || !fetchSource) return;
    let active = true;
    setLoading(true);
    setError("");
    fetchSource(sessionId, activeKey)
      .then((data) => {
        if (!active) return;
        setCache((prev) => ({ ...prev, [activeKey]: data }));
      })
      .catch((err) => {
        if (active) setError(err?.message || "Không tải được đoạn mã nguồn.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [sessionId, activeKey]);

  async function copySnippet() {
    if (!source?.snippet) return;
    try {
      await navigator.clipboard.writeText(source.snippet);
      setCopyLabel("Đã sao chép ✓");
      setTimeout(() => setCopyLabel("Sao chép"), 2000);
    } catch {
      setCopyLabel("Lỗi sao chép");
    }
  }

  if (!sourceKeys.length) {
    return (
      <div className="evi-source-empty">
        <p>{emptyText}</p>
      </div>
    );
  }

  return (
    <div className="evi-viewer">
      {sourceKeys.length > 1 && (
        <div className="evi-source-tabs" role="tablist" aria-label="Danh sách nguồn mã">
          {sourceKeys.map((key) => {
            const item = cache[key];
            return (
              <button
                key={key}
                type="button"
                role="tab"
                aria-selected={key === activeKey}
                className={"evi-source-tab" + (key === activeKey ? " is-active" : "")}
                onClick={() => setSelectedKey(key)}
              >
                <span>{item ? basename(item.filePath) : key}</span>
                {item && <span className="evi-source-tab-range">L{item.lineStart}–{item.lineEnd}</span>}
              </button>
            );
          })}
        </div>
      )}

      {loading && !source && <WaitState title="Đang tải đoạn mã tại commit…" />}
      {error && <p className="field-error" role="alert">{error}</p>}

      {source && (
        <div className="ev-code-card evi-code-window">
          <div className="ev-code-toolbar">
            <div className="ev-toolbar-left">
              <span className="ev-toolbar-file" title={source.filePath}>{basename(source.filePath)}</span>
              <span className="ev-toolbar-range">Dòng {source.lineStart}–{source.lineEnd}</span>
              <span className="evi-origin-pill">{originLabels[source.origin] || source.origin}</span>
              <code className="evi-sha-pill" title={`Commit SHA: ${source.commitSha}`}>{String(source.commitSha || "").slice(0, 8)}</code>
            </div>
            <div className="ev-toolbar-actions">
              <button type="button" className="ev-tool-btn" onClick={copySnippet}>{copyLabel}</button>
              <button type="button" className={"ev-tool-btn" + (wrap ? " is-active" : "")} aria-pressed={wrap} onClick={() => setWrap((v) => !v)}>
                Ngắt dòng
              </button>
              {source.sourceUrl && (
                <a className="ev-tool-btn ev-tool-link" href={source.sourceUrl} target="_blank" rel="noreferrer noopener">
                  Mở trên GitHub ↗
                </a>
              )}
            </div>
          </div>

          <div className="ev-code-scroll">
            <pre className={"ev-code-pre" + (wrap ? " is-wrapped" : "")}>
              <code>
                {String(source.snippet || "").split("\n").map((line, idx) => (
                  <span className="ev-code-line" key={idx}>
                    <span className="ev-ln">{(source.lineStart || 1) + idx}</span>
                    <span className="ev-line-text">
                      {line.split(tokenPattern).map((part, pos) =>
                        pos % 2 ? <span className={tokenClass(part)} key={pos}>{part}</span> : part
                      )}
                    </span>
                  </span>
                ))}
              </code>
            </pre>
          </div>
        </div>
      )}
    </div>
  );
}
