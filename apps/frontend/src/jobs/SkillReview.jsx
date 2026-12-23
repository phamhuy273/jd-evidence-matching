import { useEffect, useRef, useState } from "react";
import { jobs } from "../api/recruiting.js";
import { TechIcon } from "../ui/TechIcon.jsx";
import { ExcludedSkills } from "./ExcludedSkills.jsx";
import { WaitState } from "../ui/WaitState.jsx";
import { groupRequirements } from "./requirements.js";

const newSkill = () => ({ skill_name: "", category: "OTHER", importance: "MANDATORY", original_context: "" });

function findMatchRange(content, excerpt) {
  if (!content || !excerpt) return null;
  const hay = String(content);
  const needle = String(excerpt).trim();
  if (needle.length < 4) return null;
  const lowerHay = hay.toLowerCase();
  const lowerNeedle = needle.toLowerCase();
  const idx = lowerHay.indexOf(lowerNeedle);
  if (idx >= 0) return [idx, idx + needle.length];

  // Fallback: match the first meaningful 36-char slice if minor whitespace differs
  const collapsed = needle.replace(/\s+/g, " ");
  const probe = collapsed.slice(0, Math.min(36, collapsed.length)).toLowerCase();
  const probeIdx = lowerHay.indexOf(probe);
  if (probeIdx >= 0) {
    const end = Math.min(hay.length, probeIdx + needle.length);
    return [probeIdx, end];
  }
  return null;
}

function JdReferencePanel({ title, level, content, highlightContext, onHide }) {
  const scrollRef = useRef(null);
  const markRef = useRef(null);
  const range = findMatchRange(content, highlightContext);

  useEffect(() => {
    const box = scrollRef.current;
    const mark = markRef.current;
    if (!box || !mark) return;
    // Scroll ONLY inside the JD panel — never shift the main window scroll position
    const targetTop = mark.offsetTop - box.clientHeight * 0.35;
    box.scrollTo({ top: Math.max(0, targetTop), behavior: "smooth" });
  }, [highlightContext]);

  return (
    <aside className="sr-jd-pane" aria-label="Nội dung JD gốc">
      <div className="sr-jd-head">
        <div>
          <span className="sr-jd-title">{title || "Nội dung JD gốc"}</span>
          {level && <span className="sr-jd-level">{level}</span>}
        </div>
        <button type="button" className="btn-ghost btn-xs" onClick={onHide}>
          Ẩn JD
        </button>
      </div>
      <div ref={scrollRef} className="sr-jd-body">
        {range ? (
          <>
            {content.slice(0, range[0])}
            <mark ref={markRef} className="sr-jd-mark">{content.slice(range[0], range[1])}</mark>
            {content.slice(range[1])}
          </>
        ) : (
          content || "Chưa có nội dung JD."
        )}
      </div>
    </aside>
  );
}

export function SkillReview({ job, onChange, disabled, dirty, onDirtyChange }) {
  const [skills, setSkills] = useState([]);
  const [excludedIndexes, setExcludedIndexes] = useState(() => new Set());
  const [expandedIndex, setExpandedIndex] = useState(null);
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [showJd, setShowJd] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [options, setOptions] = useState([]);
  const [optionsError, setOptionsError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const latestRequest = useRef(0);

  useEffect(() => {
    setSkills(job.skills ?? []);
    setExcludedIndexes(new Set());
    setExpandedIndex(null);
    setSelectedIndex(0);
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
  const extractIsPrimary = !skills.length && job.status !== "APPROVED";

  const activeSkills = skills.filter((_, idx) => !excludedIndexes.has(idx));
  const groupedAll = groupRequirements(skills);
  const groupedActive = groupRequirements(activeSkills);
  const mandatoryCriteria = groupedActive.filter((g) => g.members[0].skill.importance === "MANDATORY").length;
  const preferredCriteria = groupedActive.filter((g) => g.members[0].skill.importance !== "MANDATORY").length;
  const alternativeGroups = groupedActive.filter((g) => g.members.length > 1).length;

  const summaryParts = [
    `${activeSkills.length} kỹ năng`,
    `${mandatoryCriteria} bắt buộc`,
    `${preferredCriteria} ưu tiên`,
  ];
  if (alternativeGroups > 0) summaryParts.push(`${alternativeGroups} nhóm lựa chọn`);

  function edit(next) {
    setSkills(next);
    onDirtyChange?.(true);
  }

  function toggleChecked(index) {
    setExcludedIndexes((prev) => {
      const next = new Set(prev);
      if (next.has(index)) next.delete(index);
      else next.add(index);
      return next;
    });
    onDirtyChange?.(true);
  }

  async function run(action) {
    const request = ++latestRequest.current;
    setBusy(true);
    setError("");
    try {
      const result = await action();
      if (request !== latestRequest.current) return;
      onChange?.(result);
      onDirtyChange?.(false);
    } catch (failure) {
      if (request !== latestRequest.current) return;
      setError(failure.message);
      try {
        const latest = await jobs.get(job.id);
        if (request === latestRequest.current && latest.revision !== job.revision && latest.status === "MANUAL_REVIEW_REQUIRED") {
          onChange?.(latest);
          onDirtyChange?.(false);
        }
      } catch { /* keep visible error */ }
    } finally {
      if (request === latestRequest.current) setBusy(false);
    }
  }

  function update(index, field, value) {
    edit(skills.map((skill, position) => position === index ? { ...skill, [field]: value } : skill));
  }

  function removeSkill(index) {
    const next = skills.filter((_, pos) => pos !== index);
    const nextExcluded = new Set();
    excludedIndexes.forEach((i) => {
      if (i < index) nextExcluded.add(i);
      else if (i > index) nextExcluded.add(i - 1);
    });
    setExcludedIndexes(nextExcluded);
    if (expandedIndex === index) setExpandedIndex(null);
    else if (expandedIndex !== null && expandedIndex > index) setExpandedIndex(expandedIndex - 1);
    edit(next);
  }

  function addSkillRow() {
    const nextIndex = skills.length;
    edit([...skills, newSkill()]);
    setSelectedIndex(nextIndex);
    setExpandedIndex(nextIndex);
  }

  const activeSkillForJd = skills[expandedIndex ?? selectedIndex];

  return (
    <section aria-labelledby="skills-heading" className="sr-shell">
      <div className="sr-header">
        <div>
          <h2 id="skills-heading" className="sr-title">Duyệt kỹ năng</h2>
          <p className="sr-summary-line">
            {skills.length > 0 ? summaryParts.join(", ") : "Chưa trích xuất kỹ năng từ mô tả công việc."}
          </p>
        </div>

        <div className="sr-header-actions">
          {job.content && !showJd && (
            <button type="button" className="btn-ghost btn-xs" onClick={() => setShowJd(true)}>
              Hiện JD gốc
            </button>
          )}
          {job.status === "APPROVED" && (
            <span className="sr-approved-tag">✓ Đã xác nhận</span>
          )}
        </div>
      </div>

      <div className={"sr-split" + (showJd && job.content ? "" : " is-single")}>
        {showJd && job.content && (
          <JdReferencePanel
            title={job.title}
            level={job.level}
            content={job.content}
            highlightContext={activeSkillForJd?.original_context}
            onHide={() => setShowJd(false)}
          />
        )}

        <fieldset disabled={busy || disabled} className="sr-list-pane">
          {busy && <WaitState title="Đang xử lý kỹ năng…">Hệ thống đang đọc JD và đối chiếu danh mục công nghệ. Bước này có thể mất vài chục giây.</WaitState>}

          {job.status === "MANUAL_REVIEW_REQUIRED" && (
            <p role="status" className="status-banner status-banner--warn">
              {excluded.length > 0 && !skills.length
                ? "Chưa tìm được yêu cầu có thể đối chiếu với mã nguồn trong JD này."
                : "Cần rà soát hoặc bổ sung kỹ năng thủ công trước khi xác nhận."}
            </p>
          )}

          {warnings.length > 0 && (
            <details className="sr-accordion sr-accordion--warn" open>
              <summary>
                <span>Yêu cầu cần kiểm tra thủ công</span>
                <span className="sr-acc-count">{warnings.length}</span>
              </summary>
              <ul>
                {warnings.map((warning) => (
                  <li key={warning.skill_name + warning.reason}>
                    <strong>{warning.skill_name}</strong> — {warning.reason}
                    {warning.original_context && <blockquote className="review-source">{warning.original_context}</blockquote>}
                  </li>
                ))}
              </ul>
            </details>
          )}

          <ExcludedSkills items={excluded} />

          {optionsError && (
            <div className="recruit-actions">
              <p role="alert" className="field-error">{optionsError}</p>
              <button type="button" className="btn-ghost btn-xs" onClick={() => setAttempt((v) => v + 1)}>
                Tải lại danh sách công nghệ
              </button>
            </div>
          )}

          {/* Compact Editable Table / List */}
          {skills.length > 0 ? (
            <div className="sr-table">
              <div className="sr-table-head" aria-hidden="true">
                <span />
                <span>Kỹ năng</span>
                <span>Mức ưu tiên</span>
                <span className="col-right">Sửa</span>
              </div>

              {groupedAll.map(({ key, members }) => {
                const isGroup = members.length > 1;
                return (
                  <div key={key} className={"sr-group" + (isGroup ? " is-alt-group" : "")}>
                    {isGroup && (
                      <div className="sr-alt-header">
                        <strong>{members.map(({ skill }) => skill.skill_name).join(" hoặc ")}</strong>
                        <span>{members.length === 2 ? "Chọn một trong hai" : `Chọn một trong ${members.length}`}</span>
                      </div>
                    )}

                    {members.map(({ skill, index }, position) => {
                      const checked = !excludedIndexes.has(index);
                      const isOpen = expandedIndex === index;
                      const isSelected = selectedIndex === index;
                      return (
                        <div
                          key={index}
                          className={"sr-row-wrap" + (isOpen ? " is-open" : "") + (!checked ? " is-unchecked" : "") + (isSelected ? " is-selected" : "")}
                        >
                          <div
                            className="sr-row"
                            onClick={() => setSelectedIndex(index)}
                          >
                            <input
                              type="checkbox"
                              className="sr-check"
                              checked={checked}
                              aria-label={"Chọn kỹ năng " + (skill.skill_name || (index + 1))}
                              onChange={() => toggleChecked(index)}
                              onClick={(e) => e.stopPropagation()}
                            />
                            <button
                              type="button"
                              className="sr-name-btn"
                              onClick={() => {
                                setSelectedIndex(index);
                                setExpandedIndex(isOpen ? null : index);
                              }}
                            >
                              <TechIcon name={skill.skill_name} size={16} badge />
                              <span className="sr-skill-name">{skill.skill_name || "Chưa chọn công nghệ"}</span>
                            </button>
                            <span className={"sr-priority-tag" + (skill.importance === "MANDATORY" ? " is-mandatory" : "")}>
                              {skill.importance === "MANDATORY" ? "Bắt buộc" : "Ưu tiên"}
                            </span>
                            <button
                              type="button"
                              className={"sr-edit-btn" + (isOpen ? " is-open" : "")}
                              aria-expanded={isOpen}
                              aria-label={"Chỉnh sửa " + (skill.skill_name || (index + 1))}
                              onClick={(e) => {
                                e.stopPropagation();
                                setSelectedIndex(index);
                                setExpandedIndex(isOpen ? null : index);
                              }}
                            >
                              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
                                <path d="M12 20h9" /><path d="M16.5 3.5a2.121 2.121 0 1 1 3 3L7 19l-4 1 1-4 12.5-12.5z" />
                              </svg>
                            </button>
                          </div>

                          {isOpen && (
                            <div className="sr-inline-editor">
                              <div className="sr-editor-grid">
                                <label>Tên kỹ năng
                                  <select
                                    value={skill.skill_name}
                                    disabled={!options.length}
                                    onChange={(e) => update(index, "skill_name", e.target.value)}
                                  >
                                    <option value="">Chọn công nghệ trong JD</option>
                                    {skill.skill_name && !options.includes(skill.skill_name) && (
                                      <option value={skill.skill_name}>{skill.skill_name} · cần kiểm tra</option>
                                    )}
                                    {options.map((name) => <option key={name} value={name}>{name}</option>)}
                                  </select>
                                </label>

                                {position === 0 && (
                                  <label>{isGroup ? "Mức ưu tiên nhóm" : "Mức ưu tiên"}
                                    <select
                                      value={skill.importance}
                                      onChange={(e) => {
                                        const idxs = new Set(members.map((m) => m.index));
                                        edit(skills.map((item, i) => idxs.has(i) ? { ...item, importance: e.target.value } : item));
                                      }}
                                    >
                                      <option value="MANDATORY">Bắt buộc</option>
                                      <option value="PREFERRED">Ưu tiên</option>
                                    </select>
                                  </label>
                                )}

                                <label>Danh mục
                                  <input
                                    type="text"
                                    value={skill.category}
                                    onChange={(e) => update(index, "category", e.target.value)}
                                  />
                                </label>
                              </div>

                              <label className="sr-editor-context">Trích đoạn JD gốc
                                <textarea
                                  rows={2}
                                  value={skill.original_context ?? ""}
                                  onChange={(e) => update(index, "original_context", e.target.value)}
                                />
                              </label>

                              <div className="sr-editor-foot">
                                <button
                                  type="button"
                                  className="btn-danger-ghost btn-xs"
                                  onClick={() => removeSkill(index)}
                                >
                                  Xóa kỹ năng
                                </button>
                                <button
                                  type="button"
                                  className="btn-ghost btn-xs"
                                  onClick={() => setExpandedIndex(null)}
                                >
                                  Đóng
                                </button>
                              </div>
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="sr-empty-state">
              <p>Chưa có kỹ năng nào được trích xuất. Bấm trích xuất bằng AI hoặc thêm kỹ năng thủ công.</p>
            </div>
          )}

          {error && <p role="alert" className="field-error">{error}</p>}

          {/* Clean Footer Action Bar — preserves exact label for skill-review-refresh.test.mjs */}
          <div className="sr-footer-bar">
            <div className="sr-footer-left">
              <button
                type="button"
                className="btn-ghost"
                disabled={!options.length || skills.length >= 20}
                onClick={addSkillRow}
              >
                + Thêm kỹ năng
              </button>
              <button
                type="button"
                className={extractIsPrimary ? "btn-action-primary" : "btn-ghost"}
                disabled={dirty}
                onClick={() => run(() => jobs.extract(job.id, job.status === "APPROVED"))}
              >
                {job.status === "APPROVED" ? "Phân tích lại để duyệt" :
                  job.status === "PENDING_REVIEW" ? "Tải lại đề xuất" : "Trích xuất bằng AI"}
              </button>
            </div>

            <button
              type="button"
              className="btn-submit"
              disabled={!activeSkills.length || activeSkills.some((s) => !s.skill_name)}
              onClick={() => run(() => jobs.approve(job.id, job.revision, activeSkills))}
            >
              Xác nhận kỹ năng
            </button>
          </div>
        </fieldset>
      </div>
    </section>
  );
}
