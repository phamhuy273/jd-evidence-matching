import { useState } from "react";
import { jobs } from "../api/recruiting.js";
import { WaitState } from "../ui/WaitState.jsx";
import { rankingScore } from "./evidenceCoverage.js";

const statusBadgeMap = {
  APPROVED: { label: "Đã duyệt", tone: "success" },
  PENDING_REVIEW: { label: "Chờ duyệt", tone: "warn" },
  MANUAL_REVIEW_REQUIRED: { label: "Cần rà soát", tone: "warn" },
  DRAFT: { label: "Bản nháp", tone: "neutral" },
};

const repoCaptionMap = {
  WITHDRAWN: { label: "Đã rút", tone: "neutral" },
  COMPLETED: { label: "Sẵn sàng", tone: "success" },
  PROCESSING: { label: "Đang lập chỉ mục", tone: "periwinkle" },
  PENDING: { label: "Chờ xử lý", tone: "neutral" },
  FAILED: { label: "Lỗi kho", tone: "danger" },
};

function initials(name) {
  const parts = String(name || "UV").trim().split(/\s+/);
  return ((parts[0]?.[0] || "") + (parts[parts.length - 1]?.[0] || "")).toUpperCase() || "UV";
}

const levelNames = { INTERN: "Intern", FRESHER: "Fresher" };

export function OverviewDashboard({
  catalog,
  catalogState = { status: "ready" },
  onRetryCatalog,
  activeJob,
  candidates,
  ranking,
  busy,
  onSelectJob,
  onCreateNewJob,
  onNavigate,
}) {
  const [loadingId, setLoadingId] = useState(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [filterStatus, setFilterStatus] = useState("ALL");
  const [showAll, setShowAll] = useState(false);

  const known = catalogState.status === "ready";
  const readyRepos = candidates.reduce(
    (sum, c) => sum + c.repositories.filter((r) => r.status === "COMPLETED").length,
    0
  );
  const totalRepos = candidates.reduce((sum, c) => sum + c.repositories.length, 0);
  const approvedSkillsCount = activeJob?.skills?.length ?? 0;
  const approvedJobsCount = catalog.filter((j) => j.status === "APPROVED").length;

  const filteredCatalog = catalog.filter((item) => {
    const matchesStatus = filterStatus === "ALL" || item.status === filterStatus;
    const matchesQuery = !query.trim() || item.title.toLowerCase().includes(query.trim().toLowerCase());
    return matchesStatus && matchesQuery;
  });

  const visibleJobs = showAll ? filteredCatalog : filteredCatalog.slice(0, 8);

  async function openJob(item, targetTab = "jd") {
    if (busy) return;
    setLoadingId(item.id);
    setError("");
    try {
      const full = await jobs.get(item.id);
      onSelectJob(full, targetTab);
    } catch (failure) {
      setError(failure.message);
    } finally {
      setLoadingId(null);
    }
  }

  return (
    <div className="overview-screen">
      {/* 4 Crisp KPI Cards */}
      <dl className="kpi-strip kpi-strip--overview" aria-label="Chỉ số tổng quan">
        <div className="kpi-tile kpi-tile--frost">
          <div className="kpi-tile-top">
            <dt>Vị trí đang quản lý</dt>
            <span className="kpi-icon kpi-icon--frost" aria-hidden="true">
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <rect x="2" y="7" width="20" height="14" rx="2" /><path d="M16 7V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v2" />
              </svg>
            </span>
          </div>
          <dd>{known ? catalog.length : "–"}</dd>
          <span className="kpi-foot">{known ? `${approvedJobsCount} vị trí đã duyệt kỹ năng` : "Chưa có dữ liệu"}</span>
        </div>

        <div className="kpi-tile kpi-tile--periwinkle">
          <div className="kpi-tile-top">
            <dt>Ứng viên (JD đang mở)</dt>
            <span className="kpi-icon kpi-icon--periwinkle" aria-hidden="true">
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" /><circle cx="9" cy="7" r="4" /><path d="M23 21v-2a4 4 0 0 0-3-3.87" /><path d="M16 3.13a4 4 0 0 1 0 7.75" />
              </svg>
            </span>
          </div>
          <dd>{known ? candidates.length : "–"}</dd>
          <span className="kpi-foot">{!known ? "Chưa có dữ liệu" : totalRepos > 0 ? `${readyRepos}/${totalRepos} kho sẵn sàng` : candidates.length ? "Chưa có kho mã nguồn" : "Chưa nạp hồ sơ"}</span>
        </div>

        <div className="kpi-tile kpi-tile--lavender">
          <div className="kpi-tile-top">
            <dt>Đã đối sánh</dt>
            <span className="kpi-icon kpi-icon--lavender" aria-hidden="true">
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <polyline points="22 7 13.5 15.5 8.5 10.5 2 17" /><polyline points="16 7 22 7 22 13" />
              </svg>
            </span>
          </div>
          <dd>{known ? ranking.length : "–"}</dd>
          <span className="kpi-foot">{!known ? "Chưa có dữ liệu" : ranking.length > 0 ? "Đã có bảng xếp hạng" : "Sẵn sàng đánh giá"}</span>
        </div>

        <div className="kpi-tile kpi-tile--frost">
          <div className="kpi-tile-top">
            <dt>Kỹ năng tiêu chí</dt>
            <span className="kpi-icon kpi-icon--frost" aria-hidden="true">
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <polyline points="16 18 22 12 16 6" /><polyline points="8 6 2 12 8 18" />
              </svg>
            </span>
          </div>
          <dd>{known ? approvedSkillsCount : "–"}</dd>
          <span className="kpi-foot">{!known ? "Chưa có dữ liệu" : activeJob?.status === "APPROVED" ? "Đã khóa phê duyệt" : "Đang chờ duyệt"}</span>
        </div>
      </dl>

      {error && <p role="alert" className="field-error">{error}</p>}

      {/* 2-Column Structured Dashboard Body with Distinct Card Header Bars */}
      <div className="overview-grid">
        <section className="panel panel--flush overview-card" aria-labelledby="overview-jobs-heading">
          <div className="panel-header-bar">
            <div>
              <h2 id="overview-jobs-heading" className="sub-legend">Danh sách vị trí tuyển dụng</h2>
              <p className="section-sub">Chọn JD để mở nhanh bảng ứng viên, kỹ năng hoặc kết quả đối sánh.</p>
            </div>
            <button type="button" className="btn-ghost btn-xs" onClick={() => onNavigate("jd")}>
              Soạn JD
            </button>
          </div>

          <div className="overview-filter-bar">
            <input
              type="text"
              className="overview-search-input"
              placeholder="Tìm theo tên vị trí…"
              aria-label="Tìm vị trí tuyển dụng"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
            <div className="filter-seg" role="group" aria-label="Lọc trạng thái JD">
              {[
                { id: "ALL", label: "Tất cả" },
                { id: "APPROVED", label: "Đã duyệt" },
                { id: "DRAFT", label: "Bản nháp" },
              ].map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  className={"filter-seg-btn" + (filterStatus === opt.id ? " is-active" : "")}
                  onClick={() => setFilterStatus(opt.id)}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>

          {catalogState.status === "loading" ? (
            <div className="panel-body-pad"><WaitState title="Đang tải danh sách vị trí…" /></div>
          ) : catalogState.status === "error" ? (
            <div className="panel-body-pad">
              <div className="repo-empty-box" role="alert">
                <strong>Chưa tải được danh sách vị trí</strong>
                <p className="workspace-empty-copy">{catalogState.message}</p>
                <button type="button" className="btn-next" onClick={onRetryCatalog}>Tải lại danh sách</button>
              </div>
            </div>
          ) : filteredCatalog.length === 0 ? (
            <div className="panel-body-pad">
              <div className="repo-empty-box">
                <p className="workspace-empty-copy">
                  {catalog.length === 0
                    ? "Chưa có mô tả công việc nào. Tạo JD đầu tiên để bắt đầu trích xuất kỹ năng."
                    : "Không có vị trí nào khớp bộ lọc hiện tại."}
                </p>
                {catalog.length === 0 && (
                  <button type="button" className="btn-next" onClick={onCreateNewJob}>Tạo JD đầu tiên</button>
                )}
              </div>
            </div>
          ) : (
            <div className="table-scroll">
              <table className="ce-table">
                <thead>
                  <tr>
                    <th>Vị trí</th>
                    <th>Trạng thái</th>
                    <th>Cấp bậc</th>
                    <th className="col-right">Thao tác</th>
                  </tr>
                </thead>
                <tbody>
                  {visibleJobs.map((item) => {
                    const isSelected = activeJob?.id === item.id;
                    const meta = statusBadgeMap[item.status] ?? { label: item.status || "Bản nháp", tone: "neutral" };
                    return (
                      <tr key={item.id} className={isSelected ? "is-selected" : ""}>
                        <td>
                          <div className="table-title-cell">
                            <strong>{item.title}</strong>
                            {isSelected && <span className="mini-active-tag">Đang mở</span>}
                          </div>
                        </td>
                        <td>
                          <span className={"context-badge context-badge--" + meta.tone}>{meta.label}</span>
                        </td>
                        <td>
                          <span className="table-level-pill">{levelNames[item.level] || item.level || "Intern"}</span>
                        </td>
                        <td className="col-right">
                          <div className="table-actions">
                            <button
                              type="button"
                              className="btn-ghost btn-xs"
                              disabled={busy || loadingId === item.id}
                              onClick={() => openJob(item, item.status === "APPROVED" ? "results" : "skills")}
                            >
                              {loadingId === item.id ? "Đang mở…" : "Mở"}
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              {filteredCatalog.length > 8 && <button type="button" className="btn-ghost btn-xs table-more" aria-expanded={showAll}
                onClick={() => setShowAll(!showAll)}>{showAll ? "Thu gọn" : `Xem thêm ${filteredCatalog.length - 8} vị trí`}</button>}
            </div>
          )}
        </section>

        <section className="panel panel--flush overview-card" aria-labelledby="overview-activity-heading">
          <div className="panel-header-bar">
            <div className="panel-header-copy">
              <h2 id="overview-activity-heading" className="sub-legend">Hoạt động ứng viên</h2>
              <p className="section-sub">{activeJob ? activeJob.title : "Chưa chọn vị trí"}</p>
            </div>
            {activeJob && (
              <button type="button" className="btn-ghost btn-xs" onClick={() => onNavigate("candidates")}>
                Quản lý
              </button>
            )}
          </div>

          <div className="panel-body-pad">
            {!activeJob ? (
              <div className="repo-empty-box">
                <p className="workspace-empty-copy">Chọn một JD ở bảng bên trái để xem hồ sơ ứng viên và tiến độ lập chỉ mục GitHub.</p>
              </div>
            ) : candidates.length === 0 ? (
              <div className="repo-empty-box">
                <p className="workspace-empty-copy">Vị trí này chưa có ứng viên nào được nạp.</p>
                <button type="button" className="btn-next" onClick={() => onNavigate("candidates")}>Nạp ứng viên ngay</button>
              </div>
            ) : (
              <ul className="activity-list">
                {candidates.slice(0, 6).map((candidate) => {
                  const topStatus = candidate.status === "WITHDRAWN" ? "WITHDRAWN"
                    : candidate.repositories.some((r) => r.status === "PROCESSING")
                    ? "PROCESSING"
                    : candidate.repositories.some((r) => r.status === "PENDING")
                      ? "PENDING"
                      : candidate.repositories.some((r) => r.status === "COMPLETED")
                        ? "COMPLETED"
                        : "FAILED";
                  const badge = repoCaptionMap[topStatus] ?? { label: topStatus, tone: "neutral" };
                  const matchedRank = ranking.find((r) => r.candidate_id === candidate.id);

                  return (
                    <li className="activity-item" key={candidate.id}>
                      <span className="avatar-badge" aria-hidden="true">{initials(candidate.name)}</span>
                      <div className="activity-copy">
                        <strong>{candidate.name}</strong>
                        <span>
                          {candidate.repositories.length} kho GitHub
                          {matchedRank && Number.isFinite(rankingScore(matchedRank))
                            ? `, điểm ${rankingScore(matchedRank)}%${matchedRank.mandatory_missing ? ", thiếu toàn bộ kỹ năng bắt buộc" : ""}`
                            : ""}
                        </span>
                      </div>
                      <span className={"context-badge context-badge--" + badge.tone}>{badge.label}</span>
                    </li>
                  );
                })}
              </ul>
            )}

            {ranking.length > 0 && (
              <div className="overview-card-foot">
                <button type="button" className="btn-next btn-next--full" onClick={() => onNavigate("results")}>
                  <span>Xem xếp hạng và bằng chứng</span>
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" aria-hidden="true">
                    <path d="M5 12h14" /><path d="m12 5 7 7-7 7" />
                  </svg>
                </button>
              </div>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
