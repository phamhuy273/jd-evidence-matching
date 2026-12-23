import { PortalHeading, Icon } from "./PortalUI.jsx";

import { useEffect, useState } from "react";
import { getEviCapabilities } from "../api/evi.js";
import { api } from "../api/matching.js";
import { WaitState } from "../ui/WaitState.jsx";

const statusLabels = {
  SUBMITTED: "Đã nộp", REVIEWING: "Đang xem xét", SHORTLISTED: "Vào vòng tiếp theo",
  INTERVIEW: "Phỏng vấn", ACCEPTED: "Được nhận", REJECTED: "Không được chọn", WITHDRAWN: "Đã rút",
  PENDING: "Chờ lập chỉ mục", PROCESSING: "Đang lập chỉ mục", COMPLETED: "Sẵn sàng", FAILED: "Lỗi lập chỉ mục", CANCELLED: "Đã dừng",
};
const isFinal = (state) => ["ACCEPTED", "REJECTED", "WITHDRAWN"].includes(state);

export function ApplicationList({ onBrowse, onPractice }) {
  const [items, setItems] = useState(null);
  const [page, setPage] = useState(0);
  const [refresh, setRefresh] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [eviCaps, setEviCaps] = useState({ enabled: false, studentEnabled: false });

  useEffect(() => {
    let active = true;
    getEviCapabilities()
      .then((caps) => {
        if (active && caps) setEviCaps(caps);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    let timer;
    async function load() {
      try {
        if (document.visibilityState === "visible") {
          const applications = await api("student/applications?page=" + page);
          if (active) { setItems(applications); setError(""); }
        }
      } catch (failure) {
        if (active) setError(failure.message);
      } finally {
        if (active) timer = setTimeout(load, 4000);
      }
    }
    load();
    return () => { active = false; clearTimeout(timer); };
  }, [page, refresh]);

  async function withdraw(item) {
    if (!window.confirm("Rút hồ sơ ứng tuyển cho " + item.title + "?")) return;
    setBusy(true);
    try {
      const result = await api("student/applications/" + item.applicationId + "/withdraw", {});
      setItems((previous) => previous.map((application) => application.applicationId === result.applicationId ? result : application));
      setRefresh((value) => value + 1);
    } catch (failure) { setError(failure.message); }
    finally { setBusy(false); }
  }

  return <section>
    <PortalHeading title="Đơn đã nộp">Theo dõi trạng thái ứng tuyển và kiểm tra lại hồ sơ bạn đã gửi.</PortalHeading>
    {error && <p role="alert" className="field-error">{error}</p>}
    {!items && !error && <WaitState title="Đang tải đơn đã nộp…" />}
    {items?.length === 0 && <div className="panel student-empty"><Icon name="applications" size={32}/><h2>Bạn chưa nộp đơn nào</h2><p>Chọn một tin tuyển dụng và nộp bằng dự án GitHub của bạn.</p><button className="btn-next" onClick={onBrowse}>Khám phá việc làm</button></div>}
    {items?.map((application) => <article className="panel portal-application" key={application.applicationId}>
      <div className="student-row"><h2>{application.title}</h2><span className="student-state" data-state={application.status}>{statusLabels[application.status]}</span></div>
      <p>{application.company}</p>
      <p className="student-date"><Icon name="calendar" size={16}/>Nộp ngày {new Date(application.submittedAt).toLocaleDateString("vi-VN")}</p>
      <details>
        <summary>Hồ sơ đã gửi</summary>
        <p>{application.name} · {application.email}</p>
        {application.cvId && <a href={"/api/v1/student/cvs/" + application.cvId}>Tải bản CV đã nộp</a>}
        <ul>{application.repositories.map((repo) => <li key={repo.url}>
          {repo.url.replace("https://github.com/", "")} · <code title={repo.sha}>{repo.sha.slice(0, 8)}</code> · {statusLabels[repo.status]}
          {repo.error && <p className="field-error">{repo.error}</p>}
        </li>)}</ul>
        <details><summary>Mô tả công việc</summary><p className="portal-jd">{application.content}</p></details>
      </details>
      <div className="portal-actions">
        {eviCaps.enabled && eviCaps.studentEnabled && onPractice && application.status !== "WITHDRAWN" && (
          <button type="button" className="btn-next btn-evi" onClick={() => onPractice(application)}>
            Luyện phỏng vấn với Evi
          </button>
        )}
        {!isFinal(application.status) && (
          <button type="button" className="btn-ghost" disabled={busy} onClick={() => withdraw(application)}>
            Rút hồ sơ
          </button>
        )}
      </div>
    </article>)}
    {(page > 0 || items?.length === 20) && <nav className="portal-actions" aria-label="Phân trang hồ sơ">
      <button className="btn-ghost" disabled={page === 0} onClick={() => setPage(page - 1)}>Trang trước</button>
      <button className="btn-ghost" disabled={items?.length !== 20} onClick={() => setPage(page + 1)}>Trang sau</button>
    </nav>}
  </section>;
}
