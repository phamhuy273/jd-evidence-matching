
import { useState } from "react";
import { api } from "../api/matching.js";

const labels = { DRAFT: "Tin nháp", PUBLISHED: "Đã đăng", PAUSED: "Tạm dừng", CLOSED: "Đã đóng" };

export function PublicationPanel({ job, dirty, onChange }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function transition(action) {
    if (action === "close" && !window.confirm("Đóng tin và ngừng nhận hồ sơ mới?")) return;
    setBusy(true);
    setError("");
    try {
      onChange(await api("jobs/" + job.id + "/" + action, { version: job.version }));
    } catch (failure) { setError(failure.message); }
    finally { setBusy(false); }
  }
  const tone = { PUBLISHED: "success", PAUSED: "warn" }[job.publicationStatus] ?? "neutral";
  return <section className="publication">
    <div className="publication-head">
    <h2 className="sub-legend">Tin tuyển dụng</h2>
    <span className={"context-badge context-badge--" + tone}>{labels[job.publicationStatus]}</span>
    {job.publicationStatus === "DRAFT" && <div className="portal-actions"><button className="btn-primary-action"
      disabled={busy || dirty || job.status !== "APPROVED" || !job.deadline}
      onClick={() => transition("publish")}>Đăng tuyển</button></div>}
    {["PUBLISHED", "PAUSED"].includes(job.publicationStatus) && <div className="portal-actions">
      <button className="btn-ghost" disabled={busy}
        onClick={() => transition(job.publicationStatus === "PUBLISHED" ? "pause" : "resume")}>
        {job.publicationStatus === "PUBLISHED" ? "Tạm dừng" : "Mở tuyển lại"}
      </button>
      <button className="btn-ghost" disabled={busy} onClick={() => transition("close")}>Đóng tin</button>
    </div>}
    </div>
    <details className="publication-preview"><summary>Xem trước tin</summary>
      <h3>{job.title}</h3>
      <p>{[job.level, job.deadline, job.location, job.workMode].filter(Boolean).join(", ")}</p>
      <p className="portal-jd">{job.content}</p>
    </details>
    {job.publicationStatus === "DRAFT" && (!job.deadline || job.status !== "APPROVED") &&
      <p className="field-hint">Đặt hạn ứng tuyển và duyệt kỹ năng để đăng tin.</p>}
    {error && <p role="alert" className="field-error">{error}</p>}
  </section>;
}
