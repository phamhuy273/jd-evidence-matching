import { useEffect, useState } from "react";
import { jobs } from "../api/recruiting.js";

const blank = { title: "", content: "", level: "INTERN", deadline: "" };
const countWords = (text) => text.trim().split(/\s+/u).filter(Boolean).length;

export function JobForm({ job, onChange, disabled, onDirtyChange }) {
  const [form, setForm] = useState(blank);
  const [catalog, setCatalog] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  useEffect(() => {
    setForm(job ? { title: job.title, content: job.content, level: job.level || "INTERN", deadline: job.deadline || "" } : blank);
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

  return <section aria-labelledby="job-heading" className="recruit-section">
    <h2 id="job-heading" className="sub-legend">Quản lý JD</h2>
    <form onSubmit={(event) => { event.preventDefault(); save(); }}>
      <fieldset disabled={busy || disabled} className="recruit-fields">
        <label>JD đã lưu
          <select value={job?.id ?? ""} onChange={(event) => {
            const id = event.target.value;
            operate(async () => { onChange(id ? await jobs.get(id) : null); setForm(blank); onDirtyChange(false); });
          }}>
            <option value="">JD mới</option>
            {catalog.map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}
          </select>
        </label>
        <label>Tiêu đề vị trí<input required type="text" maxLength={255} value={form.title} onChange={(e) => update("title", e.target.value)} /></label>
        <div className="recruit-columns">
          <label>Cấp bậc<select value={form.level} onChange={(e) => update("level", e.target.value)}>
            <option value="INTERN">Intern</option><option value="FRESHER">Fresher</option>
          </select></label>
          <label>Hạn tiếp nhận<input type="date" value={form.deadline} onChange={(e) => update("deadline", e.target.value)} /></label>
        </div>
        <label>Tệp JD <span className="field-hint">TXT, Markdown, PDF hoặc DOCX · tối đa 5 MB</span>
          <input type="file" accept=".txt,.md,.pdf,.docx" onChange={(event) => {
            const file = event.target.files[0];
            event.target.value = "";
            if (file) operate(async () => {
              if (file.size > 5 * 1024 * 1024) throw new Error("Tệp JD vượt quá 5 MB.");
              update("content", (await jobs.upload(file)).content);
            });
          }} />
        </label>
        <label>Nội dung JD <span className="field-hint">{countWords(form.content)} từ · cần 100 từ để phân tích</span>
          <textarea required value={form.content} onChange={(e) => update("content", e.target.value)} rows={6} />
        </label>
        {error && <p role="alert" className="field-error">{error.message}</p>}
        {error?.code === "DUPLICATE_JOB_TITLE" && <button type="button" className="btn-ghost" onClick={() => save(true)}>Lưu với tiêu đề trùng</button>}
        <button type="submit" className="btn-submit">{busy ? "Đang xử lý…" : "Lưu JD"}</button>
      </fieldset>
    </form>
  </section>;
}
