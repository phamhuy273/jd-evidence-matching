import { useState } from "react";
import { recruiting } from "../api/recruiting.js";

const stages = {
  SUBMITTED: "Đã nộp", REVIEWING: "Đang xem xét", SHORTLISTED: "Vào vòng tiếp theo",
  INTERVIEW: "Phỏng vấn", ACCEPTED: "Được nhận", REJECTED: "Không được chọn", WITHDRAWN: "Đã rút",
};
const next = { SUBMITTED: "REVIEWING", REVIEWING: "SHORTLISTED", SHORTLISTED: "INTERVIEW", INTERVIEW: "ACCEPTED" };
const runLabels = {
  QUEUED: "Đang chờ đối sánh", RUNNING: "Đang đối sánh", SUCCEEDED: "Đã đối sánh",
  FAILED: "Đối sánh lỗi", STALE: "Cần đối sánh lại", CANCELLED: "Đã hủy lượt",
};
export const running = c => ["QUEUED", "RUNNING"].includes(c.run?.status);
export const eligible = c => !running(c) && c.status !== "WITHDRAWN" && c.repositories.length > 0
  && c.repositories.every(r => r.status === "COMPLETED");

export function ApplicationActions({ candidate: c, refresh }) {
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  async function submit(status) {
    if (saving || !window.confirm(status ? "Chuyển hồ sơ " + c.name + " sang “" + stages[status] + "”?" : "Hủy lượt đối sánh này?")) return;
    setSaving(true);
    setError("");
    try {
      if (status) await recruiting.transition(c.id, c.version, status);
      else await recruiting.cancel(c.run.id);
    } catch (e) { setError(e.message); }
    finally { setSaving(false); refresh(); }
  }
  return <div className="candidate-stage">
    <strong>{stages[c.status]}</strong>
    {next[c.status] && <>
      <button type="button" disabled={saving} className="btn-ghost btn-xs" onClick={() => submit(next[c.status])}>
        <span className="stage-long">Chuyển sang</span><span className="stage-short" aria-hidden="true">→</span> {stages[next[c.status]]}
      </button>
      <button type="button" disabled={saving} className="btn-ghost btn-xs" onClick={() => submit("REJECTED")}>Từ chối</button>
    </>}
    {c.run && <span title={c.run.id}>{runLabels[c.run.status]}{running(c) ? " " + c.run.progress + "%" : ""}
      {c.run.partial && " · Thiếu kho, không xếp hạng"}
      {c.run.error_code && " · " + c.run.error_code}
    </span>}
    {running(c) && <button type="button" className="btn-ghost btn-xs" disabled={saving} onClick={() => submit(null)}>Hủy lượt</button>}
    {error && <span role="alert">{error}</span>}
  </div>;
}

export function InboxControls({ candidates, selected, setSelected, filter, setFilter, page, setPage,
  pages, canEvaluate, jobId, revision, refresh }) {
  const [sending, setSending] = useState(false);
  const [summary, setSummary] = useState("");
  const ids = candidates.filter(eligible).map(c => c.id);
  const chosen = ids.filter(id => selected.includes(id));
  async function send() {
    setSending(true);
    try {
      const {accepted, skipped, batchId} = await recruiting.batch(jobId, revision, chosen);
      const reasons = skipped.map(s => (candidates.find(c => c.id === s.id)?.name || "Hồ sơ") + " — " + s.reason);
      setSummary(["Lô " + batchId.slice(0,8) + " · Đã nhận " + accepted.length + ", bỏ qua " + skipped.length, ...reasons].join(" · "));
      setSelected([]);
      refresh();
    } catch (e) { setSummary(e.message); }
    finally { setSending(false); }
  }
  return <>
    <div className="inbox-bar">
      <select aria-label="Lọc vòng tuyển dụng" value={filter} onChange={e => {setFilter(e.target.value); setPage(0); setSelected([]);}}>
        <option value="">Tất cả vòng tuyển dụng</option>
        {Object.entries(stages).map(([key,label]) => <option key={key} value={key}>{label}</option>)}
      </select>
      <button type="button" className="btn-ghost btn-xs" disabled={!ids.length || sending}
        onClick={() => setSelected(chosen.length === ids.length ? [] : ids)}>
        {ids.length && chosen.length === ids.length ? "Bỏ chọn" : "Chọn tất cả đủ kho (" + ids.length + ")"}
      </button>
      <button type="button" className="btn-evaluate" disabled={!canEvaluate || !chosen.length || sending || chosen.length > 100}
        onClick={send}>Đối sánh đã chọn ({chosen.length})</button>
      {pages > 1 && <div className="inbox-pages">
        <button className="btn-ghost btn-xs" disabled={!page} onClick={() => setPage(page-1)}>Trước</button>
        <span>{page+1}/{pages}</span>
        <button className="btn-ghost btn-xs" disabled={page+1>=pages} onClick={() => setPage(page+1)}>Sau</button>
      </div>}
    </div>
    {chosen.length > 100 && <p>Chọn tối đa 100 hồ sơ mỗi lượt.</p>}
    {summary && <p role="status">{summary}</p>}
  </>;
}

