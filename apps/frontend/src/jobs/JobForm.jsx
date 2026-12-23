import { useEffect, useRef, useState } from "react";
import { jobs } from "../api/recruiting.js";
import { MIN_JD_WORDS, countWords } from "./jdLength.js";

const blank = { title: "", content: "", level: "INTERN", deadline: "", location: "", workMode: "" };

export function JobForm({ job, onChange, disabled, onDirtyChange }) {
  const [form, setForm] = useState(blank);
  const [catalog, setCatalog] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [uploadedName, setUploadedName] = useState("");
  const fileInput = useRef(null);

  useEffect(() => {
    setForm(job ? { title: job.title, content: job.content, level: job.level || "INTERN", deadline: job.deadline || "", location: job.location || "", workMode: job.workMode || "" } : blank);
    setUploadedName("");
  }, [job]);

  useEffect(() => { jobs.list().then(setCatalog).catch(setError); }, [job?.id, job?.title]);

  function update(field, value) {
    setForm((previous) => ({ ...previous, [field]: value }));
    setError(null);
    onDirtyChange(true);
  }

  async function operate(action) {
    setBusy(true);
    setError(null);
    try { await action(); } catch (failure) { setError(failure); } finally { setBusy(false); }
  }

  async function save(confirmDuplicate = false) {
    await operate(async () => {
      const saved = await jobs.save(job?.id, { ...form, deadline: form.deadline || null, confirmDuplicate });
      onChange(saved);
      onDirtyChange(false);
    });
  }

  const locked = job && job.publicationStatus !== "DRAFT";
  const words = countWords(form.content);
  const wordReady = words >= MIN_JD_WORDS;

  return <section aria-labelledby="job-heading" className="recruit-section">
    <div className="section-row">
      <div>
        <h2 id="job-heading" className="sub-legend">Quản lý JD</h2>
        <p className="section-sub">Chọn một JD đã lưu hoặc tạo mới bằng cách dán nội dung hay tải tệp lên.</p>
      </div>
      {job?.id && (
        <button type="button" className="btn-ghost" disabled={busy || disabled}
          onClick={() => { onChange(null); setForm(blank); onDirtyChange(false); }}>
          + JD mới
        </button>
      )}
    </div>

    <form onSubmit={(event) => { event.preventDefault(); save(); }}>
      <fieldset disabled={busy || disabled} className="recruit-fields">
        <label>JD đã lưu
          <select value={job?.id ?? ""} onChange={(event) => {
            const id = event.target.value;
            operate(async () => { onChange(id ? await jobs.get(id) : null); setForm(blank); onDirtyChange(false); });
          }}>
            <option value="">Tạo JD mới…</option>
            {catalog.map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}
          </select>
        </label>

      </fieldset>
      {locked && <p className="field-hint">Nội dung của tin đã đăng được khóa.</p>}
      <fieldset disabled={busy || disabled || locked} className="recruit-fields">
        <label>Tiêu đề vị trí
          <input required type="text" maxLength={255} placeholder="Ví dụ: Backend Developer Intern (Java Spring Boot)"
            value={form.title} onChange={(e) => update("title", e.target.value)} />
        </label>

        <div className="recruit-columns">
          <label>Cấp bậc
            <select value={form.level} onChange={(e) => update("level", e.target.value)}>
              <option value="INTERN">Intern</option>
              <option value="FRESHER">Fresher</option>
            </select>
          </label>
          <label>Hạn tiếp nhận
            <input type="date" value={form.deadline} onChange={(e) => update("deadline", e.target.value)} />
          </label>
        </div>

        <div className="recruit-columns">
          <label>Địa điểm<input maxLength={120} value={form.location} onChange={(e) => update("location", e.target.value)} /></label>
          <label>Hình thức làm việc<select value={form.workMode} onChange={(e) => update("workMode", e.target.value)}>
            <option value="">Chọn hình thức</option>
            <option value="ONSITE">Tại văn phòng</option><option value="HYBRID">Kết hợp</option><option value="REMOTE">Từ xa</option>
          </select></label>
        </div>
        <div className="jd-upload-field">
          <div className="label-row">
            <span className="field-label-text">Tải lên mô tả công việc</span>
            <span className="field-hint">TXT, Markdown, PDF hoặc DOCX · tối đa 5 MB</span>
          </div>
          <div className="file-upload-dropzone">
            <input
              ref={fileInput}
              type="file"
              accept=".txt,.md,.pdf,.docx"
              hidden
              aria-label="Chọn tệp JD"
              onChange={(event) => {
                const file = event.target.files[0];
                event.target.value = "";
                if (file) operate(async () => {
                  if (file.size > 5 * 1024 * 1024) throw new Error("Tệp JD vượt quá 5 MB.");
                  update("content", (await jobs.upload(file)).content);
                  setUploadedName(file.name);
                });
              }}
            />
            <span className="dropzone-icon" aria-hidden="true">
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M12 3v12m-5-7 5-5 5 5" />
              </svg>
            </span>
            <div className="dropzone-copy">
              <strong>{uploadedName ? `Đã nạp tệp: ${uploadedName}` : "Kéo thả hoặc chọn tệp JD để tự điền"}</strong>
              <span>Hỗ trợ PDF, DOCX, TXT, Markdown — hoặc dán trực tiếp nội dung bên dưới</span>
            </div>
            <button type="button" className="btn-upload" onClick={() => fileInput.current?.click()}>
              Chọn tệp JD
            </button>
          </div>
        </div>

        <label>
          <span className="label-row">
            <span>Nội dung JD</span>
            <span className={"word-meter" + (wordReady ? " is-ready" : words > 0 ? " is-short" : "")}>
              {wordReady ? `✓ ${words} từ · Đủ độ dài phân tích` : `${words} / ${MIN_JD_WORDS} từ tối thiểu`}
            </span>
          </span>
          <textarea required value={form.content} onChange={(e) => update("content", e.target.value)} rows={7}
            placeholder="Dán mô tả công việc chi tiết tại đây (yêu cầu kỹ thuật, công nghệ, nhiệm vụ chính…)" />
        </label>

        {error && <p role="alert" className="field-error">{error.message}</p>}
        <div className="recruit-actions">
          {error?.code === "DUPLICATE_JOB_TITLE" && (
            <button type="button" className="btn-ghost" onClick={() => save(true)}>Lưu với tiêu đề trùng</button>
          )}
          <button type="submit" className="btn-submit">{busy ? "Đang xử lý…" : !wordReady ? "Lưu bản nháp" : job?.id ? "Cập nhật JD" : "Lưu JD"}</button>
        </div>
      </fieldset>
    </form>
  </section>;
}
