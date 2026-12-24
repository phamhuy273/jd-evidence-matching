import { useEffect, useState } from "react";
import { createStudentPracticeSession, listStudentPracticeSessions } from "../../api/evi.js";
import { EviAvatar } from "../shared/EviAvatar.jsx";
import { LearningPath } from "./LearningPath.jsx";

const sessionStatusLabels = {
  CREATED: "Đã tạo",
  PREPARING: "Đang chuẩn bị",
  READY: "Sẵn sàng",
  ACTIVE: "Đang luyện tập",
  PARTIAL: "Sẵn sàng (thiếu một phần nguồn)",
  COMPLETED: "Đã hoàn tất",
  CANCELLED: "Đã hủy",
  STALE: "Cần tạo lại",
  EXPIRED: "Đã hết hạn",
  FAILED: "Gặp lỗi",
};

function startedAt(iso) {
  const at = new Date(iso);
  const two = (n) => String(n).padStart(2, "0");
  return `${two(at.getDate())}/${two(at.getMonth() + 1)} lúc ${two(at.getHours())}:${two(at.getMinutes())}`;
}

export function PracticeSetup({
  application,
  initialSkillKey = null,
  initialConceptTitle = null,
  onSessionReady,
  onBack,
}) {
  const repos = Array.isArray(application?.repositories) ? application.repositories : [];
  const completedRepos = repos.filter((r) => r.status === "COMPLETED").length;
  const partialRepo = repos.length > 0 && completedRepos < repos.length;

  const [durationMinutes, setDurationMinutes] = useState(10);
  const [language, setLanguage] = useState("vi");
  const [allowPartial, setAllowPartial] = useState(false);
  const [focusSkillKey, setFocusSkillKey] = useState(initialSkillKey || null);
  const [recentSessions, setRecentSessions] = useState([]);
  const [showAll, setShowAll] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!application?.applicationId) return;
    let active = true;
    listStudentPracticeSessions(application.applicationId)
      .then((rows) => {
        if (active && Array.isArray(rows)) setRecentSessions(rows);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [application?.applicationId]);

  async function handleStart(event) {
    event.preventDefault();
    if (partialRepo && !allowPartial) {
      setError("Một số kho mã nguồn chưa lập chỉ mục xong. Hãy tích xác nhận để luyện tập trên phạm vi đã sẵn sàng.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const created = await createStudentPracticeSession(application.applicationId, {
        durationMinutes,
        language,
        practiceMode: "MOCK",
        skillKeys: focusSkillKey ? [focusSkillKey] : undefined,
        allowPartial: partialRepo ? allowPartial : false,
      });
      onSessionReady(created.sessionId);
    } catch (err) {
      setError(err?.message || "Không khởi tạo được phiên luyện tập với Evi.");
    } finally {
      setBusy(false);
    }
  }

  const canStart = (!partialRepo || allowPartial) && !busy;

  return (
    <section className="evi-setup-shell" aria-labelledby="evi-sv-setup-title">
      <div className="evi-topbar">
        <button type="button" className="btn-ghost" onClick={onBack}>
          ← Quay lại đơn đã nộp
        </button>
        <EviAvatar state="greeting" variant="hero" label="Sẵn sàng cùng bạn luyện phỏng vấn" />
      </div>

      <div className="evi-setup-grid">
        <div className="evi-setup-side">
        <form className="panel evi-setup-card" onSubmit={handleStart}>
          <header className="evi-setup-head">
            <h2 id="evi-sv-setup-title">Phỏng vấn thử với Evi</h2>
            <p className="evi-setup-sub">
              Vị trí: <strong>{application?.title || "Đơn ứng tuyển"}</strong>
              {application?.company ? ` · ${application.company}` : ""} · Kho sẵn sàng: <strong>{completedRepos}/{repos.length}</strong>
            </p>
          </header>

          {partialRepo && (
            <div className="evi-alert evi-alert--warn" role="alert">
              <p>
                <strong>Kho mã nguồn chưa hoàn tất:</strong> Mới lập chỉ mục {completedRepos}/{repos.length} repository. Evi sẽ chỉ hỏi dựa trên các tệp đã lập chỉ mục và nêu rõ giới hạn.
              </p>
              <label className="evi-checkbox-row">
                <input
                  type="checkbox"
                  checked={allowPartial}
                  onChange={(e) => setAllowPartial(e.target.checked)}
                />
                <span>Tôi xác nhận bắt đầu luyện tập với phạm vi kho hiện có</span>
              </label>
            </div>
          )}

          <p className="evi-setup-sub">
            Trả lời bằng giọng nói hoặc nhập chữ. Evi sẽ hỏi dựa trên dự án của bạn và
            chỉ đưa ra <strong>nhận xét cuối buổi</strong>.
          </p>

          <div className="evi-options-row">
            <div className="evi-field-group">
              <span className="evi-field-label">Thời lượng dự kiến</span>
              <div className="evi-pill-group" role="radiogroup" aria-label="Thời lượng luyện tập">
                {[5, 10, 15].map((min) => (
                  <button
                    key={min}
                    type="button"
                    role="radio"
                    aria-checked={durationMinutes === min}
                    className={"evi-choice-pill" + (durationMinutes === min ? " is-active" : "")}
                    onClick={() => setDurationMinutes(min)}
                  >
                    {min} phút
                  </button>
                ))}
              </div>
            </div>

            <div className="evi-field-group">
              <span className="evi-field-label">Ngôn ngữ</span>
              <div className="evi-pill-group" role="radiogroup" aria-label="Ngôn ngữ luyện tập">
                {[["vi", "Tiếng Việt"], ["en", "English"]].map(([code, label]) => (
                  <button
                    key={code}
                    type="button"
                    role="radio"
                    aria-checked={language === code}
                    className={"evi-choice-pill" + (language === code ? " is-active" : "")}
                    onClick={() => setLanguage(code)}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>
          </div>

          <div className="evi-privacy-note">
            <strong>Bản tổng kết riêng tư.</strong> Evi chỉ ra những gì bạn đã hiểu và phần cần ôn thêm,
            không chấm điểm số, phần trăm hay xếp loại. Phiên mặc định hết hạn sau 24 giờ.
            Nhà tuyển dụng không xem được lịch sử luyện tập của bạn.
          </div>

          {focusSkillKey && (
            <div className="evi-alert evi-alert--info" role="status">
              <strong>Phiên mới cho ý cần ôn:</strong> {initialConceptTitle || focusSkillKey}. Bắt đầu phiên sạch mới không mang theo câu trả lời cũ.
              <button
                type="button"
                className="btn-ghost btn-xs"
                onClick={() => setFocusSkillKey(null)}
              >
                Luyện toàn bộ kỹ năng
              </button>
            </div>
          )}

          {error && <p className="field-error" role="alert">{error}</p>}

          <div className="evi-setup-actions">
            <button type="submit" className="btn-next btn-evi" disabled={!canStart}>
              {busy ? "Đang tạo phòng luyện…" : "Bắt đầu phỏng vấn"}
            </button>
          </div>
        </form>
        <LearningPath compact applicationId={application?.applicationId} onPractice={setFocusSkillKey} />
        </div>

        <aside className="panel evi-recent-card">
          <h3>Phiên luyện gần đây</h3>
          {recentSessions.length === 0 ? (
            <p className="evi-muted">Chưa có phiên luyện nào cho đơn ứng tuyển này.</p>
          ) : (
            <ul className="evi-recent-list">
              {(showAll ? recentSessions : recentSessions.slice(0, 5)).map((item) => (
                <li key={item.sessionId} className="evi-recent-item">
                  <div>
                    <span className="evi-recent-status">{sessionStatusLabels[item.status] || item.status}</span>
                    <div className="evi-recent-meta">
                      {item.createdAt && `${startedAt(item.createdAt)} · `}{item.durationMinutes} phút{item.language === "en" ? " · English" : ""}
                    </div>
                  </div>
                  <button type="button" className="btn-ghost btn-xs" onClick={() => onSessionReady(item.sessionId)}>
                    {item.status === "COMPLETED" ? "Xem tổng kết" : "Mở lại"}
                  </button>
                </li>
              ))}
            </ul>
          )}
          {!showAll && recentSessions.length > 5 && <button type="button" className="btn-ghost btn-xs"
            onClick={() => setShowAll(true)}>Xem thêm {recentSessions.length - 5} phiên</button>}
        </aside>
      </div>
    </section>
  );
}
