import { Icon, PortalHeading, JobInfo, Deadline } from "./PortalUI.jsx";

import { useEffect, useState } from "react";
import { api } from "../api/matching.js";
import { WaitState } from "../ui/WaitState.jsx";

const filters = { q: "", level: "", skill: "", location: "" };

export function OpeningList({ onOpen }) {
  const [input, setInput] = useState(filters);
  const [query, setQuery] = useState(filters);
  const [page, setPage] = useState(0);
  const [showAll, setShowAll] = useState(false);
  const [items, setItems] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    setItems(null);
    setShowAll(false);
    setError("");
    api("openings?" + new URLSearchParams({ ...query, page })).then((list) => { if (active) setItems(list); })
      .catch((failure) => { if (active) setError(failure.message); });
    return () => { active = false; };
  }, [page, query]);

  async function open(id) {
    setError("");
    setBusy(true);
    try { onOpen(await api("openings/" + id)); window.scrollTo(0, 0); }
    catch (failure) { setError(failure.message); }
    finally { setBusy(false); }
  }

  const filtered = Object.values(query).some(Boolean);
  function reset() {
    setPage(0);
    setQuery(filters);
    setInput(filters);
  }
  return <section className="student-openings">
    <PortalHeading title="Việc làm đang tuyển">Tìm cơ hội phù hợp với kỹ năng và dự án GitHub của bạn.</PortalHeading>
    <form className="portal-filters panel" onSubmit={(e) => { e.preventDefault(); setPage(0); setQuery({ ...input }); }}>
      {[["q","Chức danh hoặc doanh nghiệp","Ví dụ: Java Developer","search"],["skill","Công nghệ","Spring Boot, React…","code"],["location","Địa điểm","TP.HCM, Hà Nội…","pin"]].map(([key,label,hint,icon]) =>
        <label key={key}>{label}<span className="student-input"><Icon name={icon}/><input type="text" placeholder={hint} value={input[key]} onChange={(e) => setInput({ ...input, [key]: e.target.value })} /></span></label>)}
      <label>Cấp độ<select value={input.level} onChange={(e) => setInput({ ...input, level: e.target.value })}>
        <option value="">Tất cả</option><option value="INTERN">Intern</option><option value="FRESHER">Fresher</option>
      </select></label>
      <button className="btn-primary-action"><Icon name="search"/>Tìm việc</button>
    </form>
    <div className="student-row"><h2>{filtered ? "Kết quả tìm kiếm" : "Danh sách việc làm"}</h2>
      {filtered && <button className="student-link" onClick={reset}>Xóa bộ lọc</button>}</div>
    {error && <p className="field-error" role="alert">{error}</p>}
    {!items && !error && <WaitState title="Đang tải danh sách việc làm…" />}
    {items?.length === 0 && <div className="panel student-empty"><Icon name="search" size={30}/><h2>Chưa có tin phù hợp</h2>
      <p>{filtered ? "Hãy thử bớt một điều kiện tìm kiếm." : "Tin tuyển dụng mới sẽ xuất hiện ở đây."}</p></div>}
    <div className="portal-grid">{(showAll ? items : items?.slice(0, 9))?.map((item) => <article className="panel portal-job" key={item.id}>
      <JobInfo item={item}/>
      <h3>{item.title}</h3>
      <div className="portal-skills">{item.skills.slice(0, 5).map((skill) => <span key={skill}>{skill}</span>)}
        {item.skills.length > 5 && <span title={item.skills.slice(5).join(", ")}>+{item.skills.length - 5}</span>}</div>
      <footer><Deadline date={item.deadline}/>
        <button className="btn-ghost" disabled={busy} onClick={() => open(item.id)}>Xem chi tiết</button>
      </footer>
    </article>)}</div>
    {!showAll && items?.length > 9 && <button type="button" className="btn-ghost portal-more" onClick={() => setShowAll(true)}>
      Xem thêm {items.length - 9} việc làm</button>}
    {(showAll || !(items?.length > 9)) && (page > 0 || items?.length === 20) && <nav className="portal-actions" aria-label="Phân trang việc làm">
      <button className="btn-ghost" disabled={page === 0} onClick={() => setPage(page - 1)}>Trang trước</button>
      <button className="btn-ghost" disabled={items?.length !== 20} onClick={() => setPage(page + 1)}>Trang sau</button>
    </nav>}
  </section>;
}

export function ApplyForm({ opening, profile, onBack, onProfile, onSubmitted }) {
  const [selected, setSelected] = useState([]);
  const [cvId, setCvId] = useState("");
  const [preview, setPreview] = useState(null);
  const [key, setKey] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function prepare(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const result = await api("openings/" + opening.id + "/application-preview",
        { revision: opening.revision, cvId: cvId || null, repositories: selected });
      setKey(crypto.randomUUID());
      setPreview(result);
    } catch (failure) { setError(failure.message); }
    finally { setBusy(false); }
  }

  async function submit() {
    setBusy(true);
    setError("");
    try {
      await api("openings/" + opening.id + "/applications", { previewId: preview.previewId },
        "POST", { "Idempotency-Key": key });
      onSubmitted();
    } catch (failure) { setError(failure.message); }
    finally { setBusy(false); }
  }

  return <section className="portal-detail">
    <button className="btn-ghost" disabled={busy} onClick={onBack}>← Việc làm</button>
    <article className="panel">
      <JobInfo item={opening}/><h1>{opening.title}</h1>

      <Deadline date={opening.deadline}/><h2>Mô tả công việc</h2>
      <div className="portal-jd">{opening.content}</div>
    </article>
    <section className="panel">
      <h2>Ứng tuyển</h2>
      {preview ? <>
        <p>{preview.name} · {preview.email}</p>
        <p>CV {profile.cvs.find((cv) => cv.id === preview.cvId)?.name ?? "không đính kèm"}</p>
        <p>Phiên bản GitHub được xác định lúc {new Date(preview.resolvedAt).toLocaleTimeString("vi-VN")}</p>
        <ul>{preview.repositories.map(({ url, sha }) =>
          <li key={url}><a href={url + "/commit/" + sha} target="_blank" rel="noreferrer">{url.replace("https://github.com/", "")}</a> · <code title={sha}>{sha.slice(0, 8)}</code></li>)}</ul>
        <div className="portal-actions">
          <button disabled={busy} className="btn-ghost" onClick={() => setPreview(null)}>Sửa lựa chọn</button>
          <button disabled={busy} className="btn-primary-action" onClick={submit}>{busy ? "Đang gửi…" : "Xác nhận ứng tuyển"}</button>
        </div>
      </> : profile?.repositories.length ? <form className="recruit-fields" onSubmit={prepare}>
        <p>Doanh nghiệp nhận thông tin liên hệ và CV đã chọn. Hệ thống lập chỉ mục mã nguồn từ những repo bạn chọn.</p>
        <label>CV đính kèm<select value={cvId} disabled={busy} onChange={(e) => setCvId(e.target.value)}>
          <option value="">Không đính kèm</option>
          {profile.cvs.map((cv) => <option value={cv.id} key={cv.id}>{cv.name}</option>)}
        </select></label>
        <fieldset disabled={busy}>
          <legend>Chọn repository</legend>
          {profile.repositories.map((url) => <label className="portal-check" key={url}>
            <input type="checkbox" checked={selected.includes(url)} onChange={(e) => setSelected(
              e.target.checked ? [...selected, url] : selected.filter((item) => item !== url))} />
            {url.replace("https://github.com/", "")}
          </label>)}
        </fieldset>
        <button className="btn-primary-action" disabled={busy || !selected.length}>{busy ? "Đang xác định commit…" : "Xem trước hồ sơ"}</button>
      </form> : <button className="btn-ghost" onClick={onProfile}>Thêm GitHub vào hồ sơ</button>}
      {error && <p role="alert" className="field-error">{error}</p>}
    </section>
  </section>;
}
