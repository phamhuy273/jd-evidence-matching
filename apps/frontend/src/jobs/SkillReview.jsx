import { useEffect, useRef, useState } from "react";
import { jobs } from "../api/recruiting.js";
import { ExcludedSkills } from "./ExcludedSkills.jsx";
import { groupRequirements } from "./requirements.js";

const newSkill = () => ({ skill_name: "", category: "OTHER", importance: "MANDATORY", original_context: "" });

export function SkillReview({ job, onChange, disabled, dirty, onDirtyChange }) {
  const [skills, setSkills] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [options, setOptions] = useState([]);
  const [optionsError, setOptionsError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const latestRequest = useRef(0);
  useEffect(() => {
    setSkills(job.skills);
    setError("");
    setBusy(false);
    return () => { latestRequest.current += 1; };
  }, [job]);
  useEffect(() => {
    let active = true;
    setOptionsError("");
    jobs.capabilities()
      .then(({ skills: names }) => { if (active) setOptions(names); })
      .catch((failure) => { if (active) setOptionsError(failure.message); });
    return () => { active = false; };
  }, [attempt]);
  const excluded = job.excluded_skills ?? [];
  const warnings = job.review_warnings ?? [];

  function edit(next) {
    setSkills(next);
    onDirtyChange(true);
  }

  async function run(action) {
    const request = ++latestRequest.current;
    setBusy(true);
    setError("");
    try {
      const result = await action();
      if (request !== latestRequest.current) return;
      onChange(result);
      onDirtyChange(false);
    } catch (failure) {
      if (request !== latestRequest.current) return;
      setError(failure.message);
      try {
        const latest = await jobs.get(job.id);
        if (request === latestRequest.current && latest.revision !== job.revision && latest.status === "MANUAL_REVIEW_REQUIRED") {
          onChange(latest);
          onDirtyChange(false);
        }
      } catch { /* The action error remains visible. */ }
    } finally { if (request === latestRequest.current) setBusy(false); }
  }

  function update(index, field, value) {
    edit(skills.map((skill, position) => position === index ? { ...skill, [field]: value } : skill));
  }

  return <section aria-labelledby="skills-heading" className="recruit-section">
    <h2 id="skills-heading" className="sub-legend">Trích xuất và duyệt kỹ năng</h2>
    <fieldset disabled={busy || disabled} className="recruit-fields">
      <button type="button" className="btn-ghost" disabled={dirty}
        onClick={() => run(() => jobs.extract(job.id, job.status === "APPROVED"))}>
        {job.status === "APPROVED" ? "Phân tích lại để duyệt" :
          job.status === "PENDING_REVIEW" ? "Tải lại đề xuất" : "Trích xuất bằng Gemini"}
      </button>
      {busy && <p role="status">Đang xử lý kỹ năng…</p>}
      {job.status === "MANUAL_REVIEW_REQUIRED" && <p role="status">{excluded.length > 0 && !skills.length
        ? "Chưa tìm được yêu cầu có thể đối chiếu với mã nguồn trong JD này."
        : "Cần nhập hoặc kiểm tra kỹ năng thủ công."}</p>}
      {job.status === "APPROVED" && <p role="status">Danh sách kỹ năng đã được xác nhận.</p>}
      <p className="field-hint">Chọn công nghệ được nêu trong JD và có thể đối chiếu với mã nguồn. Yêu cầu phiên bản nằm trong trích đoạn gốc.</p>
      <ExcludedSkills items={excluded} />
      {warnings.length > 0 && <section className="recruit-card" aria-label="Yêu cầu cần kiểm tra">
        <h3>Yêu cầu cần kiểm tra</h3>
        <ul>{warnings.map((warning) => <li key={warning.skill_name + warning.reason}>
          <strong>{warning.skill_name}</strong> · {warning.reason}
          {warning.original_context && <blockquote className="review-source">{warning.original_context}</blockquote>}
        </li>)}</ul>
      </section>}
      {optionsError && <div className="recruit-fields">
        <p role="alert" className="field-error">{optionsError}</p>
        <button type="button" className="btn-ghost" onClick={() => setAttempt((value) => value + 1)}>Tải lại danh sách kỹ năng</button>
      </div>}
      {groupRequirements(skills).map(({ key, members }) => <div className="recruit-card recruit-fields" key={key}>
        {members.length > 1 && <h3>{members.map(({ skill }) => skill.skill_name).join(" hoặc ")}
          <span className="field-hint requirement-note">Chỉ cần một công nghệ trong nhóm này.</span>
        </h3>}
        {members.map(({ skill, index }, position) => <div className="recruit-fields" key={index}>
        <div className="recruit-columns">
          <label>Tên kỹ năng<select value={skill.skill_name} disabled={!options.length}
            onChange={(e) => update(index, "skill_name", e.target.value)}>
            <option value="">Chọn công nghệ trong JD</option>
            {skill.skill_name && !options.includes(skill.skill_name) &&
              <option value={skill.skill_name}>{skill.skill_name} · đã lưu, cần kiểm tra khi duyệt</option>}
            {options.map((name) => <option key={name} value={name}>{name}</option>)}
          </select></label>
          {position === 0 && <label>{members.length > 1 ? "Mức ưu tiên của nhóm" : "Mức ưu tiên"}<select value={skill.importance}
            onChange={(e) => {
              const indexes = new Set(members.map((member) => member.index));
              edit(skills.map((item, i) => indexes.has(i) ? { ...item, importance: e.target.value } : item));
            }}>
            <option value="MANDATORY">Bắt buộc</option><option value="PREFERRED">Ưu tiên</option>
          </select></label>}
        </div>
        <label>Danh mục<input type="text" value={skill.category} onChange={(e) => update(index, "category", e.target.value)} /></label>
        <label>Trích đoạn trong JD<textarea rows={2} value={skill.original_context ?? ""} onChange={(e) => update(index, "original_context", e.target.value)} /></label>
        <button type="button" className="btn-ghost" aria-label={"Xóa kỹ năng " + (skill.skill_name || (index + 1))}
          onClick={() => edit(skills.filter((_, position) => position !== index))}>Xóa kỹ năng</button>
        </div>)}
      </div>)}
      {error && <p role="alert" className="field-error">{error}</p>}
      <div className="recruit-actions">
        <button type="button" className="btn-ghost" disabled={!options.length || skills.length >= 20} onClick={() => edit([...skills, newSkill()])}>Thêm kỹ năng</button>
        <button type="button" className="btn-submit" disabled={!skills.length || skills.some((s) => !s.skill_name)} onClick={() => run(() => jobs.approve(job.id, job.revision, skills))}>Xác nhận kỹ năng</button>
      </div>
    </fieldset>
  </section>;
}
