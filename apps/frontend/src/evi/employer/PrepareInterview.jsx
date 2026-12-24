import { useEffect, useState } from "react";
import { createEmployerInterview, listEmployerInterviews } from "../../api/evi.js";
import { EviAvatar } from "../shared/EviAvatar.jsx";

const levelLabels = {
  intent_match: { text: "Đủ bằng chứng thao tác", tone: "success" },
  technology_only: { text: "Có dấu hiệu công nghệ", tone: "partial" },
  none: { text: "Chưa thấy bằng chứng", tone: "missing" },
};

const sessionStatusLabels = {
  PREPARING: "Đang chuẩn bị",
  READY: "Sẵn sàng",
  ACTIVE: "Đang phỏng vấn",
  PARTIAL: "Thiếu một phần nguồn",
  COMPLETED: "Đã hoàn tất",
  CANCELLED: "Đã hủy",
  STALE: "Cần tạo lại",
  EXPIRED: "Hết hạn",
  FAILED: "Gặp lỗi",
};

export function PrepareInterview({ candidate, onSessionReady, onBack }) {
  const skills = Array.isArray(candidate?.skills_assessment) ? candidate.skills_assessment : [];
  const partialRepo =
    Number.isFinite(candidate?.total_repositories) &&
    candidate.indexed_repositories < candidate.total_repositories;

  const [selectedSkills, setSelectedSkills] = useState(() =>
    skills.map((s) => s.skill_name).filter(Boolean)
  );
  const [durationMinutes, setDurationMinutes] = useState(10);
  const [language, setLanguage] = useState("vi");
  const [allowPartial, setAllowPartial] = useState(false);
  const [recentSessions, setRecentSessions] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!candidate?.id) return;
    let active = true;
    listEmployerInterviews(candidate.id)
      .then((rows) => {
        if (active && Array.isArray(rows)) setRecentSessions(rows);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [candidate?.id]);

  function toggleSkill(name) {
    setSelectedSkills((prev) =>
      prev.includes(name) ? prev.filter((item) => item !== name) : [...prev, name]
    );
  }

  async function handleStart(event) {
    event.preventDefault();
    if (!selectedSkills.length) {
      setError("Hãy chọn ít nhất một kỹ năng để Evi chuẩn bị câu hỏi.");
      return;
    }
    if (partialRepo && !allowPartial) {
      setError("Ứng viên còn kho chưa hoàn tất lập chỉ mục. Hãy xác nhận phỏng vấn theo phạm vi sẵn sàng.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const created = await createEmployerInterview(candidate.id, {
        durationMinutes,
        language,
        allowPartial: partialRepo ? allowPartial : false,
        skillKeys: selectedSkills,
      });
      onSessionReady(created.sessionId);
    } catch (err) {
      setError(err?.message || "Không khởi tạo được phiên chuẩn bị phỏng vấn.");
    } finally {
      setBusy(false);
    }
  }

  const canStart = selectedSkills.length > 0 && (!partialRepo || allowPartial) && !busy;

  return (
    <section className="evi-setup-shell" aria-labelledby="evi-hr-prepare-title">
      <div className="evi-topbar">
        <button type="button" className="ev-back-btn" onClick={onBack}>
          ← Quay lại bằng chứng
        </button>
        <EviAvatar state="greeting" variant="hero" label="Sẵn sàng lập dàn ý từ mã nguồn" />
      </div>

      <div className="evi-setup-grid">
        <form className="panel evi-setup-card" onSubmit={handleStart}>
          <header className="evi-setup-head">
            <h2 id="evi-hr-prepare-title">Chuẩn bị phỏng vấn với Evi</h2>
            <p className="evi-setup-sub">
              Ứng viên: <strong>{candidate?.candidate_name || "Ứng viên"}</strong>
              {Number.isFinite(candidate?.indexed_repositories) && (
                <> · Kho sẵn sàng: <strong>{candidate.indexed_repositories}/{candidate.total_repositories}</strong></>
              )}
            </p>
          </header>

          {partialRepo && (
            <div className="evi-alert evi-alert--warn" role="alert">
              <p>
                Ứng viên mới hoàn tất <strong>{candidate.indexed_repositories}/{candidate.total_repositories}</strong> kho mã nguồn. Evi chỉ được phép đọc trong phạm vi kho đã lập chỉ mục thành công.
              </p>
              <label className="evi-checkbox-row">
                <input
                  type="checkbox"
                  checked={allowPartial}
                  onChange={(e) => setAllowPartial(e.target.checked)}
                />
                <span>Tôi xác nhận chuẩn bị câu hỏi trên phần kho hiện sẵn sàng</span>
              </label>
            </div>
          )}

          <div className="evi-field-group">
            <div className="evi-field-label">Chọn kỹ năng trọng tâm ({selectedSkills.length}/{skills.length})</div>
            <div className="evi-skill-checklist">
              {skills.map((skill, idx) => {
                const name = skill.skill_name;
                const checked = selectedSkills.includes(name);
                const lvl = levelLabels[skill.evidence_level] || levelLabels.none;
                return (
                  <label key={`${name}-${idx}`} className={"evi-skill-check" + (checked ? " is-checked" : "")}>
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => toggleSkill(name)}
                    />
                    <span className="evi-skill-check-main">
                      <strong>{name}</strong>
                      <span className="evi-skill-check-meta">
                        <span>{skill.importance === "MANDATORY" ? "Bắt buộc" : "Ưu tiên"}</span>
                        {skill.evidence_level === "intent_match" ? <span className="evi-skill-proof">Đủ bằng chứng</span>
                          : <span className={`evi-level-badge evi-level-badge--${lvl.tone}`}>{lvl.text}</span>}
                      </span>
                    </span>
                  </label>
                );
              })}
            </div>
          </div>

          <div className="evi-options-row">
            <div className="evi-field-group">
              <span className="evi-field-label">Thời lượng dự kiến</span>
              <div className="evi-pill-group" role="radiogroup" aria-label="Thời lượng phỏng vấn">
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
              <div className="evi-pill-group" role="radiogroup" aria-label="Ngôn ngữ phỏng vấn">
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
            <strong>Phạm vi dữ liệu gửi mô hình AI:</strong> Chỉ gửi yêu cầu kỹ năng JD đã chọn và các đoạn mã đã qua lọc bí mật tại commit SHA cố định. Không gửi CV, email cá nhân hay khóa bí mật. Evi không chấm điểm hay thay đổi thứ hạng tuyển dụng.
          </div>

          {error && <p className="field-error" role="alert">{error}</p>}

          <div className="evi-setup-actions">
            <button type="submit" className="btn-next btn-evi" disabled={!canStart}>
              {busy ? "Đang khởi tạo phiên…" : "Bắt đầu chuẩn bị với Evi"}
            </button>
          </div>
        </form>

        <aside className="panel evi-recent-card">
          <h3>Phiên chuẩn bị gần đây</h3>
          {recentSessions.length === 0 ? (
            <p className="evi-muted">Chưa có phiên nào cho lượt đánh giá này.</p>
          ) : (
            <ul className="evi-recent-list">
              {recentSessions.map((item) => (
                <li key={item.sessionId} className="evi-recent-item">
                  <div>
                    <span className="evi-recent-status">{sessionStatusLabels[item.status] || item.status}</span>
                    <div className="evi-recent-meta">
                      {item.durationMinutes} phút · {item.language === "en" ? "English" : "Tiếng Việt"}
                    </div>
                  </div>
                  <button type="button" className="btn-ghost btn-xs" onClick={() => onSessionReady(item.sessionId)}>
                    Mở lại
                  </button>
                </li>
              ))}
            </ul>
          )}
        </aside>
      </div>
    </section>
  );
}
