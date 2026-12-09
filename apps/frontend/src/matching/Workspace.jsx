import { useEffect, useRef, useState } from "react";
import { recruiting, waitForTask } from "../api/recruiting.js";
import { CandidateForm } from "../candidates/CandidateForm.jsx";
import { RepositoryStatus } from "../candidates/RepositoryStatus.jsx";
import { JobForm } from "../jobs/JobForm.jsx";
import { SkillReview } from "../jobs/SkillReview.jsx";
import { SiteTheme, trackSpotlight } from "../ui/theme.jsx";
import { SignalBackdrop } from "../ui/SignalBackdrop.jsx";
import { EvidenceResults } from "./EvidenceResults.jsx";
import { WorkspacePanel, WorkspaceTabs } from "./WorkspaceTabs.jsx";

const emptyRun = { status: "", progress: null, message: "", ranking: [], outdatedCount: 0 };

export function Workspace() {
  const [activeTab, setActiveTab] = useState(() => window.location.hash === "#review" ? "results" : "jd");
  const workspaceStart = useRef(null);
  const [job, setJob] = useState(null);
  const [draftDirty, setDraftDirty] = useState(false);
  const [skillsDirty, setSkillsDirty] = useState(false);
  const [candidates, setCandidates] = useState([]);
  const [refresh, setRefresh] = useState(0);
  const [run, setRun] = useState(emptyRun);
  const [repoError, setRepoError] = useState("");
  const busy = run.status === "busy";
  const jobId = job?.id;
  const revision = job?.revision;
  const skillsApproved = job?.status === "APPROVED" && !draftDirty && !skillsDirty;

  function selectTab(tab) {
    setActiveTab(tab);
    if (workspaceStart.current?.getBoundingClientRect().top < 69) {
      workspaceStart.current.scrollIntoView({ block: "start" });
    }
    document.getElementById("workspace-tab-" + tab)?.focus({ preventScroll: true });
  }

  useEffect(() => {
    setCandidates([]);
    setRepoError("");
  }, [jobId]);

  useEffect(() => {
    if (!jobId) return;
    let active = true;
    let timer;
    async function update() {
      try {
        const list = await recruiting.candidates(jobId);
        if (!active) return;
        setCandidates(list);
        setRepoError("");
        if (list.some((candidate) => candidate.repositories.some((repo) =>
          repo.status === "PENDING" || repo.status === "PROCESSING"))) timer = setTimeout(update, 2000);
      } catch (error) {
        if (active) setRepoError(error.message);
      }
    }
    update();
    return () => { active = false; clearTimeout(timer); };
  }, [jobId, refresh]);

  useEffect(() => {
    setRun(emptyRun);
    if (!jobId) return;
    let active = true;
    recruiting.results(jobId).then(({ ranking, outdated_count }) => {
      if (active) setRun((current) => current.status ? current : { ...emptyRun, ranking, outdatedCount: outdated_count ?? 0 });
    }).catch((error) => {
      if (active) setRun((current) => current.status ? current : { ...emptyRun, status: "error", message: error.message });
    });
    return () => { active = false; };
  }, [jobId, revision]);

  async function evaluate(candidate) {
    if (busy) return;
    selectTab("results");
    setRun((current) => ({ ...current, status: "busy", progress: 0, message: "Đang đối sánh " + candidate.name + "…" }));
    try {
      const { task_id } = await recruiting.evaluate(jobId, candidate.id, revision);
      await waitForTask(task_id, (progress) => setRun((current) => ({ ...current, progress })));
      const { ranking, outdated_count } = await recruiting.results(jobId);
      setRun({ status: "done", progress: 100, message: "Đã cập nhật kết quả đối sánh.", ranking,
        outdatedCount: outdated_count ?? 0 });
    } catch (error) {
      setRun((current) => ({ ...current, status: "error", message: error.message }));
    }
  }

  async function retry(repo) {
    try {
      await recruiting.retry(repo.id);
      setRefresh((value) => value + 1);
    } catch (error) { setRepoError(error.message); }
  }

  return <>
    <a className="skip-link" href="#main">Chuyển tới không gian đối sánh</a>
    <SignalBackdrop variant="workspace" />
    <header className="bar">
      <div className="wrap mast">
        <a className="brand" aria-label="Code Evidence – Trang giới thiệu" href="landing.html">
          <span className="mark" aria-hidden="true">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <polyline points="16 18 22 12 16 6" /><polyline points="8 6 2 12 8 18" />
            </svg>
          </span>
          <span>Code Evidence</span>
        </a>
        <nav aria-label="Điều hướng"><a href="landing.html">Giới thiệu</a><SiteTheme /></nav>
      </div>
    </header>
    <main className="wrap" id="main" onPointerMove={trackSpotlight}>
      <div className="page-head">
        <div className="page-head-copy">
          <h1>Đối sánh JD và GitHub</h1>
          <p className="intro">Quản lý JD, đối sánh ứng viên và kiểm tra mã nguồn tại commit gốc.</p>
        </div>
      </div>
      <div className="workspace-anchor" ref={workspaceStart} />
      <div className="workspace-navigation">
        <WorkspaceTabs activeTab={activeTab} onSelect={selectTab} busy={busy}
          counts={{ skills: job?.skills.length, candidates: candidates.length, results: run.ranking.length }} />
        {jobId && <p className="workspace-context">
          <strong>{job.title}</strong>
          {draftDirty && <span>· Thay đổi JD chưa lưu</span>}
        </p>}
      </div>

      <WorkspacePanel id="jd" activeTab={activeTab}>
        <div className="panel workspace-editor">
          <JobForm job={job} disabled={busy} onChange={(nextJob) => { setJob(nextJob); setSkillsDirty(false); }}
            onDirtyChange={setDraftDirty} />
          {jobId && !draftDirty && <div className="workspace-next">
            <button type="button" className="btn-ghost" onClick={() => selectTab("skills")}>Tiếp tục đến kỹ năng →</button>
          </div>}
        </div>
      </WorkspacePanel>

      <WorkspacePanel id="skills" activeTab={activeTab}>
        {jobId ? <div className="panel workspace-editor">
          {draftDirty && <p className="workspace-hint">Lưu thay đổi trong tab JD trước khi cập nhật kỹ năng.</p>}
          <SkillReview job={job} disabled={busy || draftDirty} dirty={skillsDirty} onChange={setJob} onDirtyChange={setSkillsDirty} />
          {skillsApproved && <div className="workspace-next">
            <button type="button" className="btn-ghost" onClick={() => selectTab("candidates")}>Tiếp tục đến ứng viên →</button>
          </div>}
        </div> : <MissingJob onSelect={selectTab} />}
      </WorkspacePanel>

      <WorkspacePanel id="candidates" activeTab={activeTab}>
        {jobId ? <div className="workspace-candidates">
          <div className="panel">
            <CandidateForm key={jobId} jobId={jobId} disabled={busy} onSaved={() => setRefresh((value) => value + 1)} />
          </div>
          <div className="panel">
            {!skillsApproved && <div className="workspace-hint">
              <p>Xác nhận kỹ năng của JD trước khi đối sánh ứng viên.</p>
              <button type="button" className="btn-ghost" onClick={() => selectTab(draftDirty ? "jd" : "skills")}>
                {draftDirty ? "Về JD để lưu" : "Duyệt kỹ năng"}
              </button>
            </div>}
            {repoError && <div className="recruit-actions">
              <p role="alert" className="field-error">{repoError}</p>
              <button type="button" className="btn-ghost" onClick={() => setRefresh((value) => value + 1)}>Tải lại trạng thái</button>
            </div>}
            <RepositoryStatus candidates={candidates} busy={busy} canEvaluate={skillsApproved}
              onEvaluate={evaluate} onRetry={retry} />
          </div>
        </div> : <MissingJob onSelect={selectTab} />}
      </WorkspacePanel>

      <WorkspacePanel id="results" activeTab={activeTab}>
        {jobId ? <EvidenceResults run={{ ...run, skills: job.status === "APPROVED" ? job.skills : [] }}
          onOpenCandidates={() => selectTab("candidates")} />
          : <MissingJob onSelect={selectTab} />}
      </WorkspacePanel>
    </main>
  </>;
}

function MissingJob({ onSelect }) {
  return (
    <div className="panel workspace-editor workspace-empty">
      <h2 className="sub-legend">Chọn JD để tiếp tục</h2>
      <p>Mở một JD đã lưu hoặc tạo JD mới.</p>
      <button type="button" className="btn-ghost" onClick={() => onSelect("jd")}>Đến tab JD →</button>
    </div>
  );
}
