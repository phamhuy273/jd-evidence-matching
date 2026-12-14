import { useState } from "react";
import { recruiting } from "../api/recruiting.js";
import { CvUpload } from "../matching/CvUpload.jsx";

export function CandidateForm({ jobId, onSaved, disabled }) {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [urls, setUrls] = useState("");
  const [cv, setCv] = useState({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const repositories = urls.split(/\s+/).filter(Boolean).map((url) => ({ url, ref: "HEAD" }));
      if (!repositories.length || repositories.length > 10) throw new Error("Nhập từ 1 đến 10 URL GitHub.");
      await recruiting.addCandidate(jobId, { name, email: email || null, repositories });
      setName(""); setEmail(""); setUrls(""); setCv({});
      onSaved();
    } catch (failure) { setError(failure.message); } finally { setBusy(false); }
  }

  function applyCv(data) {
    setCv((previous) => ({ ...previous, ...data }));
    if (data.candidate) setName(data.candidate);
    if (data.repo) setUrls((previous) => [...new Set([...previous.split(/\s+/).filter(Boolean), data.repo])].join("\n"));
  }

  return <section aria-labelledby="candidates-heading" className="recruit-section">
    <h2 id="candidates-heading" className="sub-legend">Nạp ứng viên và kho GitHub</h2>
    <p className="section-sub">Tải CV PDF để tự điền thông tin hoặc nhập trực tiếp kho GitHub công khai.</p>
    <form onSubmit={submit}>
      <fieldset disabled={busy || disabled} className="recruit-fields">
        <CvUpload key={jobId} onExtract={applyCv} onClear={() => {
          if (cv.candidate === name) setName("");
          if (cv.repo) setUrls((previous) => previous.split(/\s+/).filter((url) => url && url !== cv.repo).join("\n"));
          setCv({});
        }} selectedRepo={cv.repo} disabled={busy || disabled} />
        <label>Họ tên
          <input required type="text" placeholder="Nguyễn Văn A" value={name} maxLength={150} onChange={(e) => setName(e.target.value)} />
        </label>
        <label>Email <span className="field-hint">Tùy chọn</span>
          <input type="email" placeholder="ungvien@email.com" value={email} maxLength={254} onChange={(e) => setEmail(e.target.value)} />
        </label>
        <label>Kho GitHub công khai <span className="field-hint">Mỗi URL một dòng</span>
          <textarea required rows={3} value={urls} onChange={(e) => setUrls(e.target.value)} placeholder="https://github.com/owner/repo" />
        </label>
        {error && <p role="alert" className="field-error">{error}</p>}
        <button type="submit" className="btn-submit">{busy ? "Đang gửi…" : "Nạp hồ sơ và lập chỉ mục"}</button>
      </fieldset>
    </form>
  </section>;
}
