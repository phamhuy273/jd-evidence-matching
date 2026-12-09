import { useRef, useState } from "react";
import { uploadCvApi } from "../api/matching.js";

const maxPdfBytes = 10 * 1024 * 1024;

export function CvUpload({ onExtract, onClear, selectedRepo, disabled }) {
  const input = useRef(null);
  const requestId = useRef(0);
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [status, setStatus] = useState(null);
  const [dragging, setDragging] = useState(false);

  function clear() {
    requestId.current += 1;
    if (input.current) input.current.value = "";
    setFile(null);
    setPreview(null);
    setStatus(null);
    onClear();
  }

  async function extract(nextFile) {
    if (!nextFile || disabled) return;
    const id = ++requestId.current;
    setFile(nextFile);
    setPreview(null);
    onClear();
    if (!/\.pdf$/i.test(nextFile.name) || nextFile.size > maxPdfBytes) {
      setStatus({ state: "error", message: "Chọn tệp PDF có dung lượng tối đa 10 MB." });
      if (input.current) input.current.value = "";
      return;
    }

    setStatus({ state: "busy", message: "Đang đọc CV và quét liên kết GitHub…" });
    try {
      const data = await uploadCvApi(nextFile);
      if (id !== requestId.current) return;
      const repos = data.github_repos ?? [];
      const candidate = data.candidate_name?.trim();
      setPreview({ repos, candidate });
      onExtract({ candidate, repo: repos[0]?.url });
      setStatus({ state: "done", message: "Đã đọc xong CV PDF." });
    } catch (error) {
      if (id !== requestId.current) return;
      setStatus({ state: "error", message: error.message, retry: true });
    }
  }

  return (
    <>
      <div id="cv-dropzone" className={"cv-uploader" + (dragging ? " is-dragover" : "")} aria-describedby="cv-help"
        onDragOver={(event) => { event.preventDefault(); if (!disabled) setDragging(true); }}
        onDragLeave={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) setDragging(false); }}
        onDrop={(event) => { event.preventDefault(); setDragging(false); extract(event.dataTransfer.files[0]); }}>
        <input ref={input} id="cv-file" type="file" accept=".pdf,application/pdf" hidden
          onChange={(event) => extract(event.target.files[0])} />
        <div className="cv-drop-inner">
          <div className="cv-drop-icon" aria-hidden="true">
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
              <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M12 3v12m-5-7 5-5 5 5" />
            </svg>
          </div>
          <div className="cv-drop-copy">
            <p className="cv-drop-title">Tải CV PDF để tự điền tên và kho GitHub</p>
            <p className="cv-drop-sub" id="cv-help">Kéo thả hoặc chọn tệp PDF tối đa 10 MB.</p>
          </div>
          <button type="button" className="btn-upload" onClick={() => input.current.click()}>Chọn tệp PDF</button>
        </div>
      </div>
      {status && (
        <div className="cv-status" data-state={status.state} role="status">
          <span>{status.message}</span>
          {status.retry && <button type="button" className="btn-ghost" onClick={() => extract(file)}>Thử lại</button>}
          {status.state === "busy" && <button type="button" className="btn-ghost" onClick={clear}>Hủy</button>}
        </div>
      )}
      {preview && (
        <div className="cv-card">
          <div className="cv-card-top">
            <div className="cv-file-text">
              <strong>{file.name}</strong>
              <span>{[preview.candidate, preview.repos.length + " kho GitHub"].filter(Boolean).join(" · ")}</span>
            </div>
            <button type="button" className="btn-icon-clear" onClick={clear}>Xóa CV</button>
          </div>
          {preview.repos.length > 0 ? (
            <div className="cv-repos-wrap">
              <p className="cv-repos-label">Chọn kho GitHub để đối sánh</p>
              <div className="chip-list" role="group" aria-label="Kho GitHub trong CV">
                {preview.repos.map((repo) => (
                  <button type="button" className="repo-chip" key={repo.url} title={repo.url}
                    aria-pressed={selectedRepo === repo.url} onClick={() => onExtract({ repo: repo.url })}>
                    <span className="repo-chip-name">{repo.owner}/{repo.repo_name}</span>
                    <span className="repo-source-tag" data-source={repo.source}>
                      {repo.source === "annotation" ? "Hyperlink" : "Văn bản"}
                    </span>
                  </button>
                ))}
              </div>
            </div>
          ) : <p className="cv-warning">Không tìm thấy kho GitHub trong CV. Bạn có thể nhập URL thủ công.</p>}
        </div>
      )}
    </>
  );
}
