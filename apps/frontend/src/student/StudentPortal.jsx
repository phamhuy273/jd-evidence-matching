import { Icon, PortalHeading } from "./PortalUI.jsx";

import { useEffect, useState } from "react";
import { api, upload } from "../api/matching.js";
import { BrandLogo, BrandWordmark } from "../ui/BrandLogo.jsx";
import { SiteTheme } from "../ui/theme.jsx";
import { OpeningList, ApplyForm } from "./Openings.jsx";
import { ApplicationList } from "./ApplicationList.jsx";
import { PracticeRoom } from "../evi/student/PracticeRoom.jsx";
import { PracticeSetup } from "../evi/student/PracticeSetup.jsx";

const SV_PRACTICE_ACTIVE_KEY = "evi:sv:active";

function readSavedPractice() {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.sessionStorage.getItem(SV_PRACTICE_ACTIVE_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function StudentPortal({ account, onSignOut }) {
  const [practiceState, setPracticeState] = useState(readSavedPractice);
  const [tab, setTab] = useState(() => (readSavedPractice()?.application ? "applications" : "jobs"));
  const [profile, setProfile] = useState(null);
  const [opening, setOpening] = useState(null);
  const [error, setError] = useState("");

  function updatePractice(next) {
    setPracticeState(next);
    if (typeof window !== "undefined") {
      try {
        if (next) window.sessionStorage.setItem(SV_PRACTICE_ACTIVE_KEY, JSON.stringify(next));
        else window.sessionStorage.removeItem(SV_PRACTICE_ACTIVE_KEY);
      } catch {}
    }
  }

  useEffect(() => {
    let active = true;
    api("student/profile").then((data) => { if (active) setProfile(data); })
      .catch((failure) => { if (active) setError(failure.message); });
    return () => { active = false; };
  }, []);

  function navigate(next) {
    window.scrollTo(0, 0);
    setTab(next);
    setOpening(null);
    updatePractice(null);
  }

  return <div className="portal-shell">
    <header className="portal-nav"><div className="student-bar">
      <a className="brand" href="/"><BrandLogo size={32} /><BrandWordmark /></a>
      <nav aria-label="Không gian sinh viên">
        {[["jobs", "Việc làm"], ["profile", "Hồ sơ"], ["applications", "Đơn đã nộp"]].map(([id, label]) =>
          <button type="button" className="btn-ghost" key={id} aria-current={tab === id ? "page" : undefined}
            onClick={() => navigate(id)}><Icon name={id}/>{label}</button>)}
      </nav>
      <div className="portal-account">
        <span title={account.email}>{account.email}</span>
        <SiteTheme />
        <button className="btn-ghost" onClick={() => { updatePractice(null); onSignOut(); }} aria-label="Đăng xuất"><Icon name="exit"/><span>Đăng xuất</span></button>
      </div></div>
    </header>
    <main>
      {error && <p role="alert" className="field-error">{error}</p>}
      {tab === "jobs" && (opening
        ? <ApplyForm opening={opening} profile={profile} onBack={() => setOpening(null)}
            onProfile={() => navigate("profile")} onSubmitted={() => navigate("applications")} />
        : <OpeningList onOpen={setOpening} />)}
      {tab === "profile" && (profile
        ? <ProfileForm profile={profile} onSaved={setProfile} />
        : <button className="btn-ghost" onClick={() => api("student/profile").then(setProfile)
            .catch((failure) => setError(failure.message))}>Tải lại hồ sơ</button>)}
      {tab === "applications" && (
        practiceState?.application && practiceState?.sessionId ? (
          <PracticeRoom
            applicationId={practiceState.application.applicationId}
            sessionId={practiceState.sessionId}
            onBack={() => updatePractice(null)}
            onRestart={(focusTarget) => {
              try {
                if (typeof window !== "undefined") {
                  window.sessionStorage.removeItem(`evi:sv:${practiceState.application.applicationId}`);
                }
              } catch {}
              updatePractice({
                application: practiceState.application,
                sessionId: null,
                focusSkillKey: focusTarget?.skillKey || null,
                focusConceptTitle: focusTarget?.title || null,
              });
            }}
            onDeleted={() => updatePractice(null)}
          />
        ) : practiceState?.application ? (
          <PracticeSetup
            application={practiceState.application}
            initialSkillKey={practiceState.focusSkillKey || null}
            initialConceptTitle={practiceState.focusConceptTitle || null}
            onSessionReady={(sid) => updatePractice({ application: practiceState.application, sessionId: sid })}
            onBack={() => updatePractice(null)}
          />
        ) : (
          <ApplicationList
            onBrowse={() => navigate("jobs")}
            onPractice={(app) => updatePractice({ application: app, sessionId: null })}
          />
        )
      )}
    </main>
  </div>;
}

function ProfileForm({ profile, onSaved }) {
  const [name, setName] = useState(profile.name);
  const [email, setEmail] = useState(profile.email);
  const [urls, setUrls] = useState(profile.repositories.join("\n"));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  async function save(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const result = await api("student/profile", { name, email, version: profile.version,
        repositories: urls.split(/\r?\n/).map((url) => url.trim()).filter(Boolean) }, "PUT");
      onSaved(result);
      setUrls(result.repositories.join("\n"));
      setMessage("Đã lưu hồ sơ.");
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  async function uploadPdf(event) {
    const file = event.target.files[0];
    event.target.value = "";
    if (!file) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const { cv, extracted } = await upload("student/cvs", file);
      onSaved({ ...profile, cvs: [cv, ...profile.cvs] });
      if (extracted.candidate_name) setName(extracted.candidate_name);
      setUrls([...new Set([...urls.split(/\r?\n/), ...(extracted.github_repos ?? []).map(({ url }) => url)]
        .map((url) => url.trim()).filter(Boolean))].slice(0, 10).join("\n"));
      setMessage("Đã lưu PDF. Kiểm tra tên và GitHub được trích xuất rồi lưu hồ sơ.");
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  return <section>
    <PortalHeading title="Hồ sơ sinh viên">Cập nhật thông tin liên hệ, dự án GitHub và CV để sẵn sàng ứng tuyển.</PortalHeading>
    <div className="student-columns">
      <form className="panel portal-profile" onSubmit={save}>
        <fieldset disabled={busy}>
          <h2><Icon name="profile"/>Thông tin liên hệ</h2>
          <div className="student-fields">
            <label>Họ tên<input type="text" autoComplete="name" value={name} required maxLength={150} onChange={(e) => setName(e.target.value)} /></label>
            <label>Email liên hệ<input type="email" autoComplete="email" value={email} required maxLength={254} onChange={(e) => setEmail(e.target.value)} /></label>
          </div>
          <h2><Icon name="code"/>Dự án GitHub</h2>
          <label>Repository GitHub công khai
            <textarea rows={4} value={urls} placeholder="https://github.com/username/repository" onChange={(e) => setUrls(e.target.value)} /></label>
          <small>Mỗi dòng một đường dẫn, tối đa 10 kho mã nguồn.</small>
          {error && <p className="field-error" role="alert">{error}</p>}
          {message && <p role="status">{message}</p>}
          <button className="btn-primary-action">Lưu hồ sơ</button>
        </fieldset>
      </form>
      <aside className="panel student-cvs">
        <h2><Icon name="applications"/>CV của bạn</h2>
        <p>Tải CV để tự điền họ tên và các đường dẫn GitHub tìm được.</p>
        <label className="student-upload"><Icon name="upload" size={26}/>Chọn CV từ máy
          <small>PDF · Tối đa 10 MB · Không bắt buộc</small>
          <input type="file" disabled={busy} accept=".pdf,application/pdf" onChange={uploadPdf} />
        </label>
        {profile.cvs.map((cv) => <a key={cv.id} href={"/api/v1/student/cvs/" + cv.id}><Icon name="applications"/>{cv.name}</a>)}
      </aside>
    </div>
  </section>;
}
