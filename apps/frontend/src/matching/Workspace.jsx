import { useEffect, useRef, useState } from "react";
import { PublicationPanel } from "../employer/PublicationPanel.jsx";
import { jobs, recruiting, waitForTask } from "../api/recruiting.js";
import { CandidateForm } from "../candidates/CandidateForm.jsx";
import { RepositoryStatus } from "../candidates/RepositoryStatus.jsx";
import { JobForm } from "../jobs/JobForm.jsx";
import { SkillReview } from "../jobs/SkillReview.jsx";
import { BrandLogo, BrandWordmark } from "../ui/BrandLogo.jsx";
import { SiteTheme } from "../ui/theme.jsx";
import { EvidenceResults } from "./EvidenceResults.jsx";
import { OverviewDashboard } from "./OverviewDashboard.jsx";
import { WorkspacePanel } from "./WorkspaceTabs.jsx";
import { readPlace, startTab } from "./place.js";
import { MIN_JD_WORDS, countWords } from "../jobs/jdLength.js";

const emptyRun = { status: "", progress: null, message: "", ranking: [], outdatedCount: 0 };

const jobStatusMeta = {
  APPROVED: { label: "Đã duyệt kỹ năng", tone: "success" },
  PENDING_REVIEW: { label: "Chờ duyệt kỹ năng", tone: "warn" },
  MANUAL_REVIEW_REQUIRED: { label: "Cần rà soát thủ công", tone: "warn" },
  DRAFT: { label: "Bản nháp", tone: "neutral" },
};

const navMeta = {
  overview: { title: "Tổng quan", subtitle: "Quản lý vị trí tuyển dụng và trạng thái đối sánh" },
  jd: { title: "Mô tả công việc", subtitle: "Tạo hoặc cập nhật JD để AI trích xuất kỹ năng" },
  skills: { title: "Duyệt kỹ năng", subtitle: "Rà soát và khóa tiêu chí đánh giá nguồn" },
  candidates: { title: "Ứng viên & Repo", subtitle: "Nạp CV PDF, kho GitHub và theo dõi lập chỉ mục" },
  results: { title: "Kết quả đối sánh", subtitle: "Bảng xếp hạng độ phủ và trình xem bằng chứng mã nguồn" },
};

export function Workspace({ accountId, onSignOut }) {
  const taskKey = "ce:pending:" + accountId;
  function pendingTask() {
    try { return JSON.parse(sessionStorage.getItem(taskKey)); }
    catch { return null; }
  }
  const placeKey = "ce:place:" + accountId;
  const [savedPlace] = useState(() => readPlace(placeKey));
  const [activeTab, setActiveTab] = useState(() => startTab(window.location.hash, savedPlace));
  const workspaceStart = useRef(null);
  const [catalog, setCatalog] = useState([]);
  const [catalogState, setCatalogState] = useState({ status: "loading", attempt: 0 });
  const [job, setJob] = useState(null);
  const [draftDirty, setDraftDirty] = useState(false);
  const [skillsDirty, setSkillsDirty] = useState(false);
  const [candidates, setCandidates] = useState([]);
  const [serverResults, setServerResults] = useState("");
  const [refresh, setRefresh] = useState(0);
  const [storedRun, setRun] = useState(emptyRun);
  const evaluationScope = useRef(0);
  const hidden = new Set(candidates.filter(c => c.status === "WITHDRAWN" || c.run?.status === "STALE"
    || c.repositories.some(r => ["PENDING","PROCESSING"].includes(r.status))).map(c => c.id));
  const run = hidden.size ? {
    ...storedRun,
    ranking: storedRun.ranking.filter(entry => !hidden.has(entry.candidate_id)),
  } : storedRun;
  const [repoError, setRepoError] = useState("");
  const busy = run.status === "busy";

  const jobId = job?.id;
  const revision = job?.revision;
  const skillsApproved = job?.status === "APPROVED" && !draftDirty && !skillsDirty;
  const hasReadyCandidate = candidates.some((candidate) =>
    candidate.repositories.some((repo) => repo.status === "COMPLETED")
  );
  const jdTooShort = job?.publicationStatus === "DRAFT" && countWords(job?.content ?? "") < MIN_JD_WORDS;
  const statusInfo = jobStatusMeta[job?.status] ?? { label: "Bản nháp", tone: "neutral" };
  const pageInfo = navMeta[activeTab] ?? navMeta.overview;

  function selectTab(tab) {
    setActiveTab(tab);
    if (workspaceStart.current?.getBoundingClientRect().top < 64) {
      workspaceStart.current.scrollIntoView({ block: "start" });
    }
    if (tab !== "overview") {
      document.getElementById("workspace-tab-" + tab)?.focus({ preventScroll: true });
    }
  }

  const autoSelectInitialJob = useRef(true);

  // A link from the landing page picks the tab once. After that a reload returns to the last tab.
  useEffect(() => {
    if (["#review", "#jd"].includes(window.location.hash)) {
      window.history.replaceState(null, "", window.location.pathname + window.location.search);
    }
  }, []);

  useEffect(() => {
    if (!jobId && autoSelectInitialJob.current) return;
    try { sessionStorage.setItem(placeKey, JSON.stringify({ tab: activeTab, jobId: jobId ?? null })); }
    catch { /* Storage can be unavailable in private browsing. */ }
  }, [placeKey, activeTab, jobId]);

  useEffect(() => {
    let active = true;
    jobs.list().then((items) => {
      if (!active) return;
      setCatalog(items);
      setCatalogState(current => ({ ...current, status: "ready", message: "" }));
      if (autoSelectInitialJob.current && !jobId && items.length > 0) {
        const pending = pendingTask();
        const preferred = items.find(item => item.id === pending?.jobId)
          ?? items.find(item => item.id === savedPlace?.jobId)
          ?? items.find((item) => item.status === "APPROVED") ?? items[0];
        jobs.get(preferred.id).then((firstJob) => {
          if (active && autoSelectInitialJob.current) {
            autoSelectInitialJob.current = false;
            setJob((current) => current ?? firstJob);
          }
        }).catch(() => {});
      }
    }).catch((error) => {
      // A list that is already on screen stays useful, so only the first load reports a failure.
      if (active) setCatalogState(current => current.status === "ready" ? current : { ...current, status: "error", message: error.message });
    });
    return () => { active = false; };
  }, [job?.title, job?.status, job?.revision, catalogState.attempt]);

  useEffect(() => {
    setCandidates([]);
    setServerResults("");
    setRepoError("");
  }, [jobId]);

  useEffect(() => {
    if (!jobId) return;
    let active = true;
    let timer;
    async function update() {
      try {
        if (document.visibilityState !== "visible") return;
        const list = await recruiting.candidates(jobId);
        if (!active) return;
        setCandidates(list);
        setServerResults(jobId + ":" + list.map(c => [c.id, c.run?.id, c.run?.status, ...c.repositories.map(r=>r.status)].join(":")).join("|"));
        setRepoError("");
      } catch (error) {
        if (active) setRepoError(error.message);
      } finally {
        if (active && ["candidates", "results", "overview"].includes(activeTab)) timer = setTimeout(update, 4000);
      }
    }
    update();
    return () => { active = false; clearTimeout(timer); };
  }, [jobId, refresh, activeTab]);

  useEffect(() => {
    evaluationScope.current++;
    setRun(emptyRun);
    if (!jobId) return;
    const pending = pendingTask();
    if (pending?.jobId === jobId && pending.revision === revision && pending.taskId) {
      evaluate(null, pending.taskId);
      return () => { evaluationScope.current++; };
    }
    return () => { evaluationScope.current++; };
  }, [jobId, revision]);

  useEffect(() => {
    if (!jobId || busy || !serverResults.startsWith(jobId + ":")) return;
    let active = true;
    recruiting.results(jobId).then(({ ranking, outdated_count }) => {
      if (active) setRun(current => ({ ...current, ranking, outdatedCount: outdated_count ?? 0 }));
    }).catch(error => { if (active) setRun(current => ({...current, ranking: [], status: "error", message: error.message})); });
    return () => { active = false; };
  }, [jobId, revision, serverResults, busy]);

  async function evaluate(candidate, resumeId, allowPartial = false) {
    if (busy && !resumeId) return;
    const scope = ++evaluationScope.current;
    selectTab("results");
    setRun((current) => ({ ...current, status: "busy", progress: 0,
      message: resumeId ? "Đang khôi phục lượt đối sánh…" : "Đang đối sánh " + candidate.name + "…" }));
    let taskId = resumeId;
    function clearPending() {
      if (taskId && pendingTask()?.taskId === taskId) sessionStorage.removeItem(taskKey);
    }
    try {
      if (!resumeId) {
        taskId = (await recruiting.evaluate(jobId, candidate.id, revision, allowPartial)).task_id;
        if (scope !== evaluationScope.current) return;
        try { sessionStorage.setItem(taskKey, JSON.stringify({ jobId, revision, taskId })); }
        catch { /* Storage can be unavailable in private browsing. */ }
      }
      const completed = await waitForTask(taskId, (progress) => {
        if (scope === evaluationScope.current) setRun((current) => ({ ...current, progress }));
      }, () => scope === evaluationScope.current);
      if (scope !== evaluationScope.current) return;
      const { ranking, outdated_count } = await recruiting.results(jobId);
      if (scope !== evaluationScope.current) return;
      clearPending();
      setRun({
        status: "done", progress: 100, openId: completed?.evaluation_id, message: "Đã cập nhật kết quả đối sánh.", ranking,
        outdatedCount: outdated_count ?? 0,
      });
    } catch (error) {
      if (scope !== evaluationScope.current) return;
      if (error.terminal || error.httpStatus === 404) clearPending();
      if (resumeId) {
        try {
          const { ranking, outdated_count } = await recruiting.results(jobId);
          if (scope !== evaluationScope.current) return;
          setRun({ ...emptyRun, ranking, outdatedCount: outdated_count ?? 0 });
        } catch { /* Keep the original task error. */ }
      }
      if (scope !== evaluationScope.current) return;
      setRun((current) => ({ ...current, status: "error", message: error.message }));
    }
  }

  async function retry(repo) {
    try {
      await recruiting.retry(repo.id);
      setRefresh((value) => value + 1);
    } catch (error) { setRepoError(error.message); }
  }

  function handleSelectJob(nextJob, targetTab) {
    autoSelectInitialJob.current = false;
    setJob(nextJob);
    setDraftDirty(false);
    setSkillsDirty(false);
    if (targetTab) selectTab(targetTab);
  }

  function handleCreateNewJob() {
    autoSelectInitialJob.current = false;
    setJob(null);
    setDraftDirty(false);
    setSkillsDirty(false);
    selectTab("jd");
  }

  const sidebarItems = [
    {
      id: "overview",
      label: "Tổng quan",
      badge: catalog.length || null,
      icon: (
        <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <rect x="3" y="3" width="7" height="9" rx="1.5" /><rect x="14" y="3" width="7" height="5" rx="1.5" />
          <rect x="14" y="12" width="7" height="9" rx="1.5" /><rect x="3" y="16" width="7" height="5" rx="1.5" />
        </svg>
      ),
    },
    {
      id: "jd",
      label: "Mô tả công việc",
      badge: null,
      icon: (
        <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
          <polyline points="14 2 14 8 20 8" /><line x1="16" y1="13" x2="8" y2="13" /><line x1="16" y1="17" x2="8" y2="17" />
        </svg>
      ),
    },
    {
      id: "skills",
      label: "Duyệt kỹ năng",
      badge: job?.skills?.length || null,
      icon: (
        <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <polyline points="16 18 22 12 16 6" /><polyline points="8 6 2 12 8 18" />
        </svg>
      ),
    },
    {
      id: "candidates",
      label: "Ứng viên & Repo",
      badge: candidates.length || null,
      icon: (
        <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" /><circle cx="9" cy="7" r="4" />
          <path d="M23 21v-2a4 4 0 0 0-3-3.87" /><path d="M16 3.13a4 4 0 0 1 0 7.75" />
        </svg>
      ),
    },
    {
      id: "results",
      label: "Kết quả đối sánh",
      badge: run.ranking.length || null,
      icon: (
        <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" /><polyline points="9 12 11 14 15 10" />
        </svg>
      ),
    },
  ];

  return <>
    <a className="skip-link" href="#main">Chuyển tới không gian đối sánh</a>

    <div className="app-shell">
      {/* Left Enterprise Navigation Sidebar */}
      <aside className="app-sidebar" aria-label="Thanh điều hướng ứng dụng">
        <div className="sidebar-brand">
          <a className="brand" aria-label="Code Evidence – Trang giới thiệu" href="/">
            <BrandLogo size={36} />
            <BrandWordmark />
          </a>
        </div>

        <div className="sidebar-section-label">Không gian tuyển dụng</div>
        <nav className="sidebar-nav" aria-label="Chức năng chính">
          {sidebarItems.map((item) => {
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                className={"sidebar-link" + (active ? " is-active" : "")}
                aria-current={active ? "page" : undefined}
                onClick={() => selectTab(item.id)}
              >
                <span className="sidebar-link-icon" aria-hidden="true">{item.icon}</span>
                <span className="sidebar-link-text">{item.label}</span>
                {item.badge !== null && <span className="sidebar-badge">{item.badge}</span>}
              </button>
            );
          })}
        </nav>

        <div className="sidebar-spacer" />

        {jobId && (
          <div className="sidebar-job-card">
            <span className="sidebar-job-kicker">JD đang làm việc</span>
            <strong title={job.title}>{job.title}</strong>
            <div className="sidebar-job-meta">
              <span className={"context-badge context-badge--" + statusInfo.tone}>{statusInfo.label}</span>
              {(draftDirty || skillsDirty) && (
                <span className="context-badge context-badge--warn">Chưa lưu</span>
              )}
            </div>
          </div>
        )}

        <div className="sidebar-footer">
          <a className="sidebar-ext-link" href="/">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
              <path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />
            </svg>
            <span>Trang giới thiệu</span>
          </a>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="app-main-wrap">
        <header className="bar">
          <div className="topbar-inner">
            <div className="topbar-left">
              <a className="brand brand--mobile" aria-label="Code Evidence" href="/">
                <BrandLogo size={30} />
                <BrandWordmark />
              </a>
              <div className="topbar-heading">
                <h1>{pageInfo.title}</h1>
                <span className="topbar-sub">{pageInfo.subtitle}</span>
              </div>
            </div>

            <div className="topbar-right">
              {activeTab === "overview" && (
                <button type="button" className="btn-primary-action btn-topbar-cta" aria-label="Thêm công việc" disabled={busy} onClick={handleCreateNewJob}>
                  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.3" aria-hidden="true">
                    <line x1="12" y1="5" x2="12" y2="19" /><line x1="5" y1="12" x2="19" y2="12" />
                  </svg>
                  <span>Thêm công việc</span>
                </button>
              )}
              <div className="engine-pill" aria-label="Công nghệ phân tích">
                <span>AST / BGE-M3 / pgvector</span>
              </div>
              <SiteTheme />
              <button type="button" className="btn-ghost" onClick={onSignOut}>Đăng xuất</button>
            </div>
          </div>

          {/* Mobile horizontal navigation strip */}
          <nav className="mobile-nav-strip" aria-label="Điều hướng nhanh">
            {sidebarItems.map((item) => (
              <button
                key={item.id}
                type="button"
                className={"mobile-nav-pill" + (activeTab === item.id ? " is-active" : "")}
                aria-current={activeTab === item.id ? "page" : undefined}
                onClick={() => selectTab(item.id)}
              >
                {item.label}
              </button>
            ))}
          </nav>
        </header>

        <main className="app-content" id="main">
          <div className="workspace-anchor" ref={workspaceStart} />

          {activeTab === "overview" && (
            <OverviewDashboard
              catalog={catalog}
              catalogState={catalogState}
              onRetryCatalog={() => setCatalogState(current => ({ status: "loading", attempt: current.attempt + 1 }))}
              activeJob={job}
              candidates={candidates}
              ranking={run.ranking}
              busy={busy}
              onSelectJob={handleSelectJob}
              onCreateNewJob={handleCreateNewJob}
              onNavigate={selectTab}
            />
          )}

          <WorkspacePanel id="jd" activeTab={activeTab}>
            <div className="workspace-jd-layout">
              <div className="panel">
                <JobForm
                  job={job}
                  disabled={busy}
                  onChange={handleSelectJob}
                  onDirtyChange={setDraftDirty}
                />
                {jobId && !draftDirty && (
                  <div className="workspace-next">
                    {jdTooShort && <p className="field-hint">Đã lưu bản nháp. JD cần thêm {MIN_JD_WORDS - countWords(job.content ?? "")} từ để trích xuất kỹ năng.</p>}
                    <button type="button" className="btn-next" disabled={jdTooShort} onClick={() => selectTab("skills")}>
                      <span>Tiếp tục duyệt kỹ năng</span>
                      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" aria-hidden="true">
                        <path d="M5 12h14" /><path d="m12 5 7 7-7 7" />
                      </svg>
                    </button>
                  </div>
                )}
              </div>

              {/* Right Summary & Guide Panel matching Card 03 */}
              <aside className="panel jd-guide-panel" aria-label="Tóm tắt và hướng dẫn JD">
                <h2 className="sub-legend">Chuẩn hóa JD để AI trích xuất chính xác</h2>
                <ul className="guide-list">
                  <li>
                    <span>Mô tả công việc cần tối thiểu <strong>100 từ</strong> và nêu rõ công nghệ, framework hoặc nhiệm vụ kỹ thuật.</span>
                  </li>
                  <li>
                    <span>Hỗ trợ tải tệp <strong>PDF, DOCX, TXT, Markdown</strong> tối đa 5 MB để điền nhanh nội dung.</span>
                  </li>
                  <li>
                    <span>Sau khi lưu JD, chuyển sang bước <strong>Duyệt kỹ năng</strong> để Gemini bóc tách và bạn xác nhận tiêu chí chấm điểm.</span>
                  </li>
                </ul>
                {jobId && (
                  <div className="guide-status-card">
                    <span className="guide-status-label">Trạng thái JD hiện tại</span>
                    <strong>{job.title}</strong>
                    <div className="guide-status-row">
                      <span className={"context-badge context-badge--" + statusInfo.tone}>{statusInfo.label}</span>
                      <span className="field-hint">{job.skills?.length ?? 0} kỹ năng · rev {job.revision}</span>
                    </div>
                  </div>
                )}
              </aside>
            </div>
          </WorkspacePanel>

          <WorkspacePanel id="skills" activeTab={activeTab}>
            {jobId ? (
              <div className="panel panel--skills">
                {draftDirty && <p className="workspace-hint workspace-hint--warn">Lưu thay đổi trong mục Mô tả công việc trước khi cập nhật kỹ năng.</p>}
                <SkillReview job={job} disabled={busy || draftDirty || job.publicationStatus !== "DRAFT"} dirty={skillsDirty} onChange={setJob} onDirtyChange={setSkillsDirty} />
                <PublicationPanel key={jobId} job={job} dirty={draftDirty || skillsDirty} onChange={setJob} />
                {skillsApproved && (
                  <div className="workspace-next">
                    <button type="button" className="btn-next" onClick={() => selectTab("candidates")}>
                      <span>Xem hồ sơ ứng tuyển</span>
                      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" aria-hidden="true">
                        <path d="M5 12h14" /><path d="m12 5 7 7-7 7" />
                      </svg>
                    </button>
                  </div>
                )}
              </div>
            ) : <MissingJob onSelect={selectTab} />}
          </WorkspacePanel>

          <WorkspacePanel id="candidates" activeTab={activeTab}>
            {jobId ? (
              <div className="workspace-candidates">
                <details className="panel add-candidate">
                  <summary>
                    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg>
                    Thêm ứng viên thủ công
                  </summary>
                  <CandidateForm key={jobId} jobId={jobId} disabled={busy} onSaved={() => setRefresh((value) => value + 1)} />
                </details>
                <div className="panel">
                  {!skillsApproved && (
                    <div className="workspace-hint workspace-hint--warn">
                      <p>Xác nhận kỹ năng của JD trước khi đối sánh ứng viên.</p>
                      <button type="button" className="btn-ghost" onClick={() => selectTab(draftDirty ? "jd" : "skills")}>
                        {draftDirty ? "Về JD để lưu" : "Duyệt kỹ năng"}
                      </button>
                    </div>
                  )}
                  {repoError && (
                    <div className="recruit-actions">
                      <p role="alert" className="field-error">{repoError}</p>
                      <button type="button" className="btn-ghost" onClick={() => setRefresh((value) => value + 1)}>Tải lại trạng thái</button>
                    </div>
                  )}
                  <RepositoryStatus key={jobId} jobId={jobId} revision={revision} refresh={() => setRefresh(v=>v+1)}
                    candidates={candidates}
                    busy={busy}
                    canEvaluate={skillsApproved}
                    onEvaluate={evaluate}
                    onRetry={retry}
                  />
                </div>
              </div>
            ) : <MissingJob onSelect={selectTab} />}
          </WorkspacePanel>

          <WorkspacePanel id="results" activeTab={activeTab}>
            {jobId ? (
              <EvidenceResults key={jobId + ":" + (run.openId || "")}
                run={{ ...run, skills: job.status === "APPROVED" ? job.skills : [] }}
                jobTitle={job.title}
                totalCandidates={candidates.length}
                onOpenCandidates={() => selectTab("candidates")}
              />
            ) : <MissingJob onSelect={selectTab} />}
          </WorkspacePanel>
        </main>
      </div>
    </div>
  </>;
}

function MissingJob({ onSelect }) {
  return (
    <div className="panel workspace-editor workspace-empty">
      <h2 className="sub-legend">Chọn JD để tiếp tục</h2>
      <p>Mở một JD đã lưu hoặc tạo JD mới để bắt đầu quy trình đối sánh mã nguồn.</p>
      <button type="button" className="btn-next" onClick={() => onSelect("jd")}>Đến mục Mô tả công việc</button>
    </div>
  );
}
