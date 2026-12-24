import { useEffect, useState } from "react";
import { getEviCapabilities } from "../api/evi.js";
import { InterviewGuide } from "../evi/employer/InterviewGuide.jsx";
import { PrepareInterview } from "../evi/employer/PrepareInterview.jsx";
import { EvidenceExplanation } from "./EvidenceExplanation.jsx";
import { evidenceCoverage, hitsFor, rankingScore } from "./evidenceCoverage.js";
import { ExcludedSkills } from "../jobs/ExcludedSkills.jsx";
import { groupRequirements } from "../jobs/requirements.js";
import { TechIcon } from "../ui/TechIcon.jsx";

const tokenPattern = /(\/\/[^\n]*|\/\*[\s\S]*?\*\/|#[^\n]*|@[A-Za-z_]\w*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\b(?:public|private|protected|class|interface|record|enum|extends|implements|static|final|void|return|new|if|else|for|while|try|catch|finally|throw|throws|import|package|async|await|function|const|let|var|export|default|from|type|def|SELECT|INSERT|INTO|VALUES|ON|CONFLICT|DO|NOTHING|CREATE|TABLE|UPDATE|DELETE|FROM|WHERE)\b|\b\d+(?:\.\d+)?\b)/g;
const coverageFormat = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 2 });

const sourceKindLabels = {
  application: "Mã ứng dụng", test: "Mã kiểm thử", configuration: "Cấu hình",
  test_configuration: "Cấu hình kiểm thử",
};
const roleLabels = {
  implementation: "Đoạn xử lý", mapping: "Ánh xạ dữ liệu", configuration: "Khai báo cấu hình",
  declaration: "Khai báo", query_definition: "Khai báo truy vấn", test: "Thao tác kiểm thử",
  startup: "Khởi chạy", connection: "Kết nối", publish: "Gửi thông điệp", subscribe: "Nhận thông điệp",
  create: "Tạo dữ liệu", read: "Đọc dữ liệu", update: "Cập nhật dữ liệu", delete: "Xóa dữ liệu",
  usage: "Dấu hiệu sử dụng", auxiliary: "Mã phụ trợ",
  http_server: "Xử lý HTTP phía máy chủ", http_client: "Gọi HTTP phía client",
  security_test: "Kiểm thử xác thực hoặc quyền truy cập", auth_configuration: "Cấu hình xác thực hoặc quyền truy cập",
  request_contract: "Kiểu dữ liệu yêu cầu", response_contract: "Kiểu dữ liệu phản hồi", api_contracts: "Kiểu yêu cầu và phản hồi",
  idempotent_insert: "Bỏ qua bản ghi trùng khi chèn", login_form: "Biểu mẫu đăng nhập",
  jsonb_mapping: "Ánh xạ cột PostgreSQL kiểu JSONB",
};
const requestedActions = {
  implementation: "phần triển khai", optimization: "việc tối ưu truy vấn", mapping: "việc ánh xạ dữ liệu",
  configuration: "phần cấu hình", testing: "thao tác kiểm thử", startup: "cách khởi chạy",
  connection: "thao tác kết nối", publish: "thao tác gửi thông điệp", subscribe: "thao tác nhận thông điệp",
  create: "thao tác tạo dữ liệu", read: "thao tác đọc dữ liệu", update: "thao tác cập nhật", delete: "thao tác xóa",
  http_server: "việc triển khai HTTP server", http_client: "thao tác gọi HTTP phía client",
  security_test: "kiểm thử xác thực hoặc quyền truy cập", auth_configuration: "cấu hình xác thực hoặc quyền truy cập",
  request_contract: "khai báo kiểu dữ liệu yêu cầu", response_contract: "khai báo kiểu dữ liệu phản hồi",
  api_contracts: "khai báo kiểu dữ liệu cho yêu cầu và phản hồi",
  idempotent_insert: "việc bỏ qua bản ghi trùng khi chèn", login_form: "biểu mẫu đăng nhập",
  jsonb_mapping: "việc ánh xạ cột PostgreSQL kiểu JSONB",
  jsonb_write: "việc ghi dữ liệu ứng dụng vào cột JSONB",
};

function initials(name) {
  const parts = String(name || "UV").trim().split(/\s+/);
  return ((parts[0]?.[0] || "") + (parts[parts.length - 1]?.[0] || "")).toUpperCase() || "UV";
}

function basename(filePath) {
  if (!filePath) return "Mã nguồn";
  return String(filePath).split("/").pop() || filePath;
}

function parseGithubMeta(url) {
  if (!url || !url.startsWith("https://github.com/")) return { repo: null, sha: null };
  const match = url.match(/^https:\/\/github\.com\/([^/]+\/[^/]+)\/blob\/([0-9a-fA-F]{7,40})\//);
  return match ? { repo: match[1], sha: match[2] } : { repo: null, sha: null };
}

export function purposeLabel(skill) {
  if (skill.evidence_level === "technology_only") {
    const action = requestedActions[skill.query_intent];
    return action ? `Có dấu hiệu công nghệ · chưa xác nhận ${action}` : "Có dấu hiệu công nghệ";
  }
  if (skill.evidence_level === "intent_match" && requestedActions[skill.query_intent]) {
    return "Có bằng chứng cho " + requestedActions[skill.query_intent];
  }
  return null;
}

function skillStatus(skill, hits, technologyOnly) {
  if (!hits.length) return "missing";
  if (technologyOnly || skill.evidence_level === "technology_only") return "partial";
  return "verified";
}

function EvidenceCounts({ candidate, layout }) {
  const { technologyCovered, technologyTotal, actionCovered, actionTotal } = evidenceCoverage(candidate);
  if (!technologyTotal) return null;

  return (
    <dl className={`evidence-counts evidence-counts--${layout}`}>
      <div>
        <dt>Bằng chứng công nghệ</dt>
        <dd><strong>{technologyCovered}/{technologyTotal}</strong> tiêu chí</dd>
      </div>
      <div className="evidence-counts-action">
        <dt>Bằng chứng đúng thao tác</dt>
        <dd>{actionTotal ? <><strong>{actionCovered}/{actionTotal}</strong> tiêu chí</> : "JD chưa nêu thao tác cụ thể"}</dd>
      </div>
    </dl>
  );
}

function MissingMandatoryWarning({ candidate }) {
  if (!candidate.mandatory_missing) return null;
  return (
    <p className="missing-mandatory" role="note">
      <strong>Thiếu toàn bộ kỹ năng bắt buộc.</strong>{" "}
      Điểm đã giảm 50%, từ {coverageFormat.format(candidate.coverage_score)}% còn {coverageFormat.format(rankingScore(candidate))}%.
    </p>
  );
}

function SkillStateGlyph({ state }) {
  if (state === "verified") {
    return (
      <span className="ev-glyph ev-glyph--verified" aria-hidden="true">
        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round">
          <polyline points="20 6 9 17 4 12" />
        </svg>
      </span>
    );
  }
  if (state === "partial") {
    return (
      <span className="ev-glyph ev-glyph--partial" aria-hidden="true">
        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2">
          <circle cx="12" cy="12" r="8.5" />
          <path d="M12 3.5A8.5 8.5 0 0 1 12 20.5Z" fill="currentColor" stroke="none" />
        </svg>
      </span>
    );
  }
  return (
    <span className="ev-glyph ev-glyph--missing" aria-hidden="true">
      <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
        <circle cx="12" cy="12" r="8" />
      </svg>
    </span>
  );
}

function tokenClass(token) {
  if (/^(\/\/|\/\*|#)/.test(token)) return "tok-cmt";
  if (token.startsWith("@")) return "tok-ann";
  if (/^["']/.test(token)) return "tok-str";
  if (/^\d/.test(token)) return "tok-num";
  return "tok-kw";
}

function escapeRegex(value) {
  return String(value).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function HighlightedJdContext({ text, skillName }) {
  if (!text) return null;
  const terms = String(skillName || "")
    .split(/[/|()]+/)
    .map((t) => t.trim())
    .filter((t) => t.length >= 2);
  if (!terms.length) return <p className="jd-excerpt-text">{text}</p>;

  const pattern = new RegExp(`(${terms.map(escapeRegex).join("|")})`, "gi");
  const parts = String(text).split(pattern);
  return (
    <p className="jd-excerpt-text">
      {parts.map((part, i) =>
        i % 2 === 1 ? <mark className="jd-excerpt-mark" key={i}>{part}</mark> : part
      )}
    </p>
  );
}

function CodeLines({ snippet, startLine, wrap }) {
  return (
    <pre className={"ev-code-pre" + (wrap ? " is-wrapped" : "")}><code>
      {String(snippet ?? "").split("\n").map((text, index) => (
        <span className="ev-code-line" key={index}>
          <span className="ev-ln">{(startLine || 1) + index}</span>
          <span className="ev-line-text">
            {text.split(tokenPattern).map((part, pos) =>
              pos % 2 ? <span className={tokenClass(part)} key={pos}>{part}</span> : part
            )}
          </span>
        </span>
      ))}
    </code></pre>
  );
}

/* Kept exported for SSR unit test compatibility (tests/evidence-source-kind.test.mjs) */
export function Evidence({ hit, initiallyOpen }) {
  const [open, setOpen] = useState(initiallyOpen);
  const [copyLabel, setCopyLabel] = useState("Sao chép");

  async function copy() {
    try {
      await navigator.clipboard.writeText(hit.code_snippet || "");
      setCopyLabel("Đã sao chép ✓");
      setTimeout(() => setCopyLabel("Sao chép"), 2000);
    } catch {
      setCopyLabel("Không thể sao chép");
    }
  }

  const range = hit.start_line && hit.end_line ? " · L" + hit.start_line + "–" + hit.end_line : "";

  return (
    <details className="evidence-item" open={open}>
      <summary onClick={(event) => { event.preventDefault(); setOpen(!open); }}>
        <span className="summary-left">
          <span className="file-path">{hit.file_path || "Mã nguồn"}{range}</span>
        </span>
        <span className="summary-meta">
          {(sourceKindLabels[hit.source_kind] || hit.chunk_type) && (
            <span className="meta-pill">{sourceKindLabels[hit.source_kind] || hit.chunk_type}</span>
          )}
        </span>
      </summary>
      {open && (
        <div className="evidence-body">
          <div className="evidence-context-notes">
            {roleLabels[hit.evidence_role] && <span className="role-chip">{roleLabels[hit.evidence_role]}</span>}
            {hit.framework_anchor?.source_url?.startsWith("https://github.com/") && (
              <p className="field-hint anchor-note">
                Bằng chứng Spring Boot của module này nằm ở{" "}
                <a className="source-link" href={hit.framework_anchor.source_url} target="_blank" rel="noopener noreferrer">
                  {basename(hit.framework_anchor.file_path)} · dòng {hit.framework_anchor.start_line}
                </a>.
              </p>
            )}
          </div>
          <div className="ev-code-toolbar">
            <span className="ev-toolbar-file">{basename(hit.file_path)}{range}</span>
            <div className="ev-toolbar-actions">
              <button type="button" className="ev-tool-btn" onClick={copy}>{copyLabel}</button>
              {hit.source_url?.startsWith("https://github.com/") && (
                <a className="ev-tool-btn ev-tool-link" href={hit.source_url} target="_blank" rel="noopener noreferrer">
                  GitHub ↗
                </a>
              )}
            </div>
          </div>
          <CodeLines snippet={hit.code_snippet} startLine={hit.start_line} wrap={false} />
        </div>
      )}
    </details>
  );
}

/* ---------- Code reader: file, lines, repository and commit stay visible ---------- */
function FocusedCodeViewer({ hit, focusMode, onToggleFocus }) {
  const [wrap, setWrap] = useState(false);
  const [copied, setCopied] = useState(false);

  async function copyCode() {
    try {
      await navigator.clipboard.writeText(hit.code_snippet || "");
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch { /* ignore clipboard refusal */ }
  }

  const file = basename(hit.file_path);
  const { repo, sha } = parseGithubMeta(hit.source_url);
  const lineRange = hit.start_line && hit.end_line ? (hit.start_line === hit.end_line ? `Dòng ${hit.start_line}` : `Dòng ${hit.start_line}–${hit.end_line}`) : "";

  return (
    <div className="ev-code-card">
      <div className="ev-code-toolbar">
        <div className="ev-toolbar-left">
          <svg className="ev-file-svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" aria-hidden="true">
            <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
            <polyline points="14 2 14 8 20 8" />
          </svg>
          <span className="ev-toolbar-file" title={hit.file_path}>{file}</span>
          {lineRange && <span className="ev-toolbar-range">{lineRange}</span>}
        </div>

        <div className="ev-toolbar-actions">
          <button type="button" className={"ev-tool-btn" + (copied ? " is-done" : "")} onClick={copyCode}>
            {copied ? "Đã chép ✓" : "Sao chép"}
          </button>
          <button
            type="button"
            className={"ev-tool-btn" + (wrap ? " is-active" : "")}
            aria-pressed={wrap}
            onClick={() => setWrap((v) => !v)}
          >
            Ngắt dòng
          </button>
          <button
            type="button"
            className={"ev-tool-btn" + (focusMode ? " is-active" : "")}
            aria-pressed={focusMode}
            onClick={onToggleFocus}
            title={focusMode ? "Hiện danh sách kỹ năng" : "Mở rộng vùng đọc mã"}
          >
            {focusMode ? "Thu gọn" : "Mở rộng"}
          </button>
          {hit.source_url?.startsWith("https://github.com/") && (
            <a className="ev-tool-btn ev-tool-link" href={hit.source_url} target="_blank" rel="noopener noreferrer">
              Mở trên GitHub ↗
            </a>
          )}
        </div>
      </div>

      {(repo || hit.file_path) && (
        <dl className="ev-source-line">
          {repo && <div><dt>Kho</dt><dd>{repo}</dd></div>}
          {hit.file_path && <div><dt>Tệp</dt><dd>{hit.file_path}</dd></div>}
          {sha && <div><dt>Commit</dt><dd title={sha}>{sha.slice(0, 8)}</dd></div>}
        </dl>
      )}

      <CodeLines snippet={hit.code_snippet} startLine={hit.start_line} wrap={wrap} />
    </div>
  );
}

/* ---------- 2-Pane Minimalist Evidence Inspector (Sections 6.2 – 6.8) ---------- */
function EvidenceInspectorView({ candidate, onBack }) {
  const skills = candidate.skills_assessment ?? [];
  const excluded = candidate.excluded_skills ?? [];
  const defaultIndex = Math.max(0, skills.findIndex((s) => hitsFor(s).length > 0));

  const [selectedIndex, setSelectedIndex] = useState(defaultIndex);
  const [hitIndex, setHitIndex] = useState(0);
  const [focusMode, setFocusMode] = useState(false);
  const [eviEnabled, setEviEnabled] = useState(false);
  const [eviView, setEviView] = useState(null);
  const [eviSessionId, setEviSessionId] = useState(null);

  useEffect(() => {
    let active = true;
    getEviCapabilities()
      .then((cap) => { if (active) setEviEnabled(Boolean(cap?.enabled)); })
      .catch(() => {});
    return () => { active = false; };
  }, []);

  if (eviEnabled && eviView === "guide" && eviSessionId) {
    return (
      <InterviewGuide
        evaluationId={candidate.id}
        sessionId={eviSessionId}
        onBack={() => setEviView(null)}
        onDeleted={() => {
          try { window.sessionStorage.removeItem(`evi:hr:${candidate.id}`); } catch {}
          setEviSessionId(null);
          setEviView("prepare");
        }}
      />
    );
  }

  if (eviEnabled && eviView === "prepare") {
    return (
      <PrepareInterview
        candidate={candidate}
        onBack={() => setEviView(null)}
        onSessionReady={(sid) => {
          setEviSessionId(sid);
          setEviView("guide");
        }}
      />
    );
  }

  const safeIndex = selectedIndex < skills.length ? selectedIndex : 0;
  const activeSkill = skills[safeIndex];
  const activeHits = activeSkill ? hitsFor(activeSkill) : [];
  const safeHitIndex = hitIndex < activeHits.length ? hitIndex : 0;
  const activeHit = activeHits[safeHitIndex] ?? null;

  const technologyOnly = activeHits.length > 0 && activeHits.every((h) => h.technology_only === true);
  const activeState = activeSkill ? skillStatus(activeSkill, activeHits, technologyOnly) : "missing";
  const githubMeta = parseGithubMeta(activeHit?.source_url);

  const allGroups = groupRequirements(skills);
  const mandatoryGroups = allGroups.filter((g) => g.members[0].skill.importance === "MANDATORY");
  const preferredGroups = allGroups.filter((g) => g.members[0].skill.importance !== "MANDATORY");
  const activeGroup = allGroups.find((g) => g.members.some((m) => m.index === safeIndex));
  const isAlternative = (activeGroup?.members?.length ?? 0) > 1;

  function chooseSkill(idx) {
    setSelectedIndex(idx);
    setHitIndex(0);
  }

  function renderVerdict() {
    if (!activeSkill) return null;
    if (activeState === "verified") {
      const action = requestedActions[activeSkill.query_intent];
      return (
        <div className="ev-verdict ev-verdict--verified">
          <SkillStateGlyph state="verified" />
          <div>
            <strong>{action ? `Đã xác nhận ${action}.` : "Đã tìm thấy bằng chứng phù hợp."}</strong>
          </div>
        </div>
      );
    }
    if (activeState === "partial") {
      const action = requestedActions[activeSkill.query_intent];
      return (
        <div className="ev-verdict ev-verdict--partial">
          <SkillStateGlyph state="partial" />
          <div>
            <strong>Có sử dụng {activeSkill.skill_name}.</strong>
            <span>
              {technologyOnly
                ? "Độ tương đồng nằm dưới ngưỡng truy xuất — hãy đối chiếu trực tiếp đoạn mã."
                : action
                  ? `Chưa xác nhận ${action}.`
                  : "Chưa xác nhận thao tác triển khai trực tiếp."}
            </span>
          </div>
        </div>
      );
    }
    return (
      <div className="ev-verdict ev-verdict--missing">
        <SkillStateGlyph state="missing" />
        <div>
          <strong>
            {isAlternative
              ? "Chưa tìm thấy bằng chứng cho lựa chọn này."
              : activeSkill.match_basis === "unsupported"
                ? "Hệ thống chưa hỗ trợ kiểm chứng công nghệ này."
                : "Chưa tìm thấy bằng chứng phù hợp trong các kho đã xét."}
          </strong>
        </div>
      </div>
    );
  }

  function renderSkillGroupBlock(title, groups) {
    if (!groups.length) return null;
    return (
      <div className="ev-nav-section">
        <div className="ev-nav-group-title">{title}</div>
        {groups.map(({ key, members }) => {
          const isAlt = members.length > 1;
          return (
            <div key={key} className={isAlt ? "ev-nav-alt-group" : ""}>
              {isAlt && <div className="ev-nav-alt-note">Chọn 1 trong {members.length}</div>}
              {members.map(({ skill, index }) => {
                const hits = hitsFor(skill);
                const techOnly = hits.length > 0 && hits.every((h) => h.technology_only === true);
                const st = skillStatus(skill, hits, techOnly);
                const selected = index === safeIndex;
                return (
                  <button
                    key={skill.skill_name + "-" + index}
                    type="button"
                    className={"ev-nav-item" + (selected ? " is-selected" : "")}
                    aria-current={selected ? "true" : undefined}
                    onClick={() => chooseSkill(index)}
                  >
                    <SkillStateGlyph state={st} />
                    <TechIcon name={skill.skill_name} size={15} className="ev-nav-tech" />
                    <span className="ev-nav-name">{skill.skill_name}</span>
                    {hits.length > 0 && <span className="ev-nav-count">{hits.length}</span>}
                  </button>
                );
              })}
            </div>
          );
        })}
      </div>
    );
  }

  const score = rankingScore(candidate);
  const partialRepo = candidate.indexed_repositories < candidate.total_repositories;

  return (
    <div className="ev-detail-shell">
      {/* Clean Single Top Header Bar */}
      <div className="ev-detail-topbar">
        <div className="ev-detail-top-left">
          <button type="button" className="ev-back-btn" onClick={onBack}>
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" aria-hidden="true">
              <path d="M19 12H5" /><path d="m12 19-7-7 7-7" />
            </svg>
            <span>Kết quả</span>
          </button>
          <span className="ev-top-divider" aria-hidden="true" />
          <h2 className="ev-candidate-title">{candidate.candidate_name || "Ứng viên"}</h2>
          {partialRepo && (
            <span className="ev-partial-note">{candidate.indexed_repositories}/{candidate.total_repositories} kho</span>
          )}
        </div>

        <div className="ev-detail-top-right">
          <span className="ev-coverage-readout">
            Điểm xếp hạng{" "}
            <strong>{Number.isFinite(score) ? coverageFormat.format(score) + "%" : "—"}</strong>
          </span>
          {eviEnabled && candidate?.id && (
            <button
              type="button"
              className="btn-next btn-evi"
              onClick={() => setEviView(eviSessionId ? "guide" : "prepare")}
            >
              {eviSessionId ? "Mở phỏng vấn Evi" : "Chuẩn bị phỏng vấn với Evi"}
            </button>
          )}
        </div>
      </div>

      <MissingMandatoryWarning candidate={candidate} />
      <EvidenceCounts candidate={candidate} layout="detail" />

      {/* Mobile Skill Switcher (Dropdown when screen < 820px) */}
      {skills.length > 0 && (
        <div className="ev-mobile-skill-bar">
          <label className="ev-mobile-skill-label">
            <span>Kỹ năng ({skills.length})</span>
            <select
              value={safeIndex}
              onChange={(e) => chooseSkill(Number(e.target.value))}
            >
              {skills.map((skill, idx) => {
                const hits = hitsFor(skill);
                const mark = !hits.length ? "○" : (skill.evidence_level === "technology_only" || hits.every((h) => h.technology_only)) ? "◐" : "✓";
                return (
                  <option key={skill.skill_name + "-" + idx} value={idx}>
                    {mark} {skill.skill_name} ({skill.importance === "MANDATORY" ? "Bắt buộc" : "Ưu tiên"}{hits.length ? ` · ${hits.length}` : ""})
                  </option>
                );
              })}
            </select>
          </label>
        </div>
      )}

      {/* 2-Pane Focused Workspace */}
      <div className={"ev-workspace" + (focusMode ? " is-focus" : "")}>
        {!focusMode && (
          <aside className="ev-skill-rail" aria-label="Danh sách kỹ năng">
            <div className="ev-rail-head">Kỹ năng ({skills.length})</div>
            <div className="ev-rail-scroll">
              {renderSkillGroupBlock("Bắt buộc", mandatoryGroups)}
              {renderSkillGroupBlock("Ưu tiên", preferredGroups)}
            </div>
          </aside>
        )}

        <div className="ev-main-stage" key={safeIndex}>
          {activeSkill ? (
            <>
              {/* 1. Skill Heading + Single Priority Tag */}
              <div className="ev-stage-head">
                <div className="ev-stage-title">
                  <TechIcon name={activeSkill.skill_name} size={22} badge className="ev-stage-tech" />
                  <h3>{activeSkill.skill_name}</h3>
                </div>
                <span className={"ev-priority-label" + (activeSkill.importance === "MANDATORY" ? " is-mandatory" : "")}>
                  {activeSkill.importance === "MANDATORY" ? "Bắt buộc" : "Ưu tiên"}
                </span>
              </div>

              {/* 2. The trace: JD sentence, verdict, code */}
              <div className="ev-trace" data-state={activeState}>
              {activeSkill.original_context && (
                <div className="ev-trace-step ev-jd-block">
                  <span className="ev-block-caption">Yêu cầu trong JD</span>
                  <HighlightedJdContext text={activeSkill.original_context} skillName={activeSkill.skill_name} />
                </div>
              )}

              {/* 3. Verdict */}
              <div className="ev-trace-step ev-trace-step--verdict">{renderVerdict()}</div>

              {/* 4. Code reader */}
              {activeHit && (
                <div className="ev-trace-step ev-trace-step--code">
                  <FocusedCodeViewer
                    key={`${safeIndex}-${safeHitIndex}`}
                    hit={activeHit}
                    focusMode={focusMode}
                    onToggleFocus={() => setFocusMode((v) => !v)}
                  />

                  {/* Clean Pagination when multiple snippets exist */}
                  {activeHits.length > 1 && (
                    <div className="ev-pagination" aria-label="Chuyển đoạn bằng chứng">
                      <button
                        type="button"
                        className="ev-page-btn"
                        disabled={safeHitIndex === 0}
                        onClick={() => setHitIndex((i) => Math.max(0, i - 1))}
                        aria-label="Bằng chứng trước"
                      >
                        ‹
                      </button>
                      <span className="ev-page-status">
                        Bằng chứng <strong>{safeHitIndex + 1} / {activeHits.length}</strong>
                        <span className="ev-page-file">{basename(activeHit.file_path)}</span>
                      </span>
                      <button
                        type="button"
                        className="ev-page-btn"
                        disabled={safeHitIndex >= activeHits.length - 1}
                        onClick={() => setHitIndex((i) => Math.min(activeHits.length - 1, i + 1))}
                        aria-label="Bằng chứng tiếp theo"
                      >
                        ›
                      </button>
                    </div>
                  )}
                </div>
              )}
              </div>

              {/* 5 & 6. Progressive Disclosure: AI Explanation (collapsed) & Technical Details (collapsed) */}
              <div className="ev-disclosures">
                {candidate.id && activeHits.length > 0 && (
                  <EvidenceExplanation
                    key={`${candidate.id}-${safeIndex}`}
                    evaluationId={candidate.id}
                    skillIndex={safeIndex}
                  />
                )}

                <details className="ev-tech-details">
                  <summary>
                    <span>Chi tiết kỹ thuật</span>
                    <svg className="ev-details-chev" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
                      <path d="m6 9 6 6 6-6" />
                    </svg>
                  </summary>
                  <dl className="ev-tech-grid">
                    {Number.isFinite(activeHit?.similarity) && (
                      <div><dt>Cosine đoạn đang xem</dt><dd className="mono">{activeHit.similarity.toFixed(4)}</dd></div>
                    )}
                    {!technologyOnly && activeHits.length > 0 && Number.isFinite(activeSkill.score) && (
                      <div><dt>Độ tương đồng trung bình</dt><dd className="mono">{(activeSkill.score / 100).toFixed(4)}</dd></div>
                    )}
                    {githubMeta.sha && (
                      <div><dt>Commit SHA</dt><dd className="mono">{githubMeta.sha.slice(0, 12)}</dd></div>
                    )}
                    {githubMeta.repo && (
                      <div><dt>Repository</dt><dd className="mono">{githubMeta.repo}</dd></div>
                    )}
                    {activeHit?.file_path && (
                      <div className="ev-tech-wide"><dt>Đường dẫn tệp</dt><dd className="mono">{activeHit.file_path}</dd></div>
                    )}
                    {activeSkill.query_intent && (
                      <div><dt>Query intent</dt><dd className="mono">{activeSkill.query_intent}</dd></div>
                    )}
                    {activeHit?.evidence_role && (
                      <div><dt>Vai trò bằng chứng</dt><dd>{roleLabels[activeHit.evidence_role] || activeHit.evidence_role}</dd></div>
                    )}
                    {activeSkill.evidence_level && (
                      <div><dt>Mức bằng chứng</dt><dd className="mono">{activeSkill.evidence_level}</dd></div>
                    )}
                    {(sourceKindLabels[activeHit?.source_kind] || activeHit?.chunk_type) && (
                      <div><dt>Loại đoạn mã</dt><dd>{sourceKindLabels[activeHit?.source_kind] || activeHit?.chunk_type}</dd></div>
                    )}
                    {activeSkill.match_basis && (
                      <div><dt>Cơ sở truy xuất</dt><dd className="mono">{activeSkill.match_basis}</dd></div>
                    )}
                    {activeHit?.framework_anchor?.source_url?.startsWith("https://github.com/") && (
                      <div className="ev-tech-wide">
                        <dt>Framework anchor</dt>
                        <dd>
                          <a className="citation-link" href={activeHit.framework_anchor.source_url} target="_blank" rel="noopener noreferrer">
                            {activeHit.framework_anchor.file_path} · L{activeHit.framework_anchor.start_line} ↗
                          </a>
                        </dd>
                      </div>
                    )}
                  </dl>
                </details>

                <ExcludedSkills items={excluded} />
              </div>
            </>
          ) : (
            <p className="no-evidence">Chưa có kết quả theo kỹ năng.</p>
          )}
        </div>
      </div>
    </div>
  );
}

/* One cell per JD skill, so proof can be compared across candidates at a glance. */
const stateNames = { verified: "có bằng chứng", partial: "chỉ có dấu hiệu công nghệ", missing: "chưa tìm thấy" };
function SkillStrip({ skills }) {
  if (!skills?.length) return null;
  const cells = skills.map((skill) => {
    const hits = hitsFor(skill);
    const state = skillStatus(skill, hits, hits.length > 0 && hits.every((h) => h.technology_only === true));
    return { name: skill.skill_name, state };
  });
  const proven = cells.filter((cell) => cell.state === "verified").length;
  return (
    <span className="skill-strip" role="img" aria-label={`${proven}/${cells.length} kỹ năng có bằng chứng`}>
      {cells.map((cell, index) => (
        <span key={cell.name + index} className="skill-cell" data-state={cell.state} title={cell.name + ": " + stateNames[cell.state]} />
      ))}
    </span>
  );
}

/* ---------- Master Ranking List (Section 6.1) ---------- */
function RankingMasterList({ ranking, skillsCount, totalCandidates, jobTitle, search, onSearchChange, onOpenCandidate }) {
  const filtered = ranking.filter((c) =>
    !search.trim() || String(c.candidate_name || "").toLowerCase().includes(search.trim().toLowerCase())
  );

  return (
    <div id="results" className="rank-master">
      <div className="rank-summary-strip" aria-label="Tóm tắt đối sánh">
        <div className="rank-summary-metrics">
          <span><strong>{totalCandidates || ranking.length}</strong> ứng viên</span>
          <span className="summary-sep" aria-hidden="true">/</span>
          <span><strong>{ranking.length}</strong> đã đối sánh</span>
          {skillsCount > 0 && (
            <>
              <span className="summary-sep" aria-hidden="true">/</span>
              <span><strong>{skillsCount}</strong> tiêu chí JD</span>
            </>
          )}
        </div>
        {ranking.length > 3 && (
          <input
            type="text"
            className="rank-search-input"
            placeholder="Tìm ứng viên…"
            aria-label="Tìm ứng viên trong bảng xếp hạng"
            value={search}
            onChange={(e) => onSearchChange(e.target.value)}
          />
        )}
      </div>

      {jobTitle && <p className="rank-job-subtitle">Vị trí: <strong>{jobTitle}</strong></p>}

      <div className="rank-table-wrap">
        <table className="rank-table">
          <thead>
            <tr>
              <th>Hạng</th>
              <th>Ứng viên</th>
              <th>Điểm xếp hạng</th>
              <th>Bằng chứng trong mã</th>
              <th>Bắt buộc</th>
              <th>Ưu tiên</th>
              <th>Kho nguồn</th>
              <th className="col-right"><span className="sr-only">Chi tiết</span></th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((candidate, index) => {
              const score = rankingScore(candidate);
              const partial = candidate.indexed_repositories < candidate.total_repositories;
              const ranked = Number.isFinite(score) && Number.isInteger(candidate.rank) && !partial;
              const isTop = ranked && candidate.rank === 1;
              return (
                <tr key={candidate.id ?? index} className="rank-row" onClick={() => onOpenCandidate(candidate.id ?? index)}>
                  <td className="rank-cell-num">
                    <span className={"rank-num" + (isTop ? " is-top" : "")}>
                      {ranked ? `#${candidate.rank}` : "—"}
                    </span>
                  </td>
                  <td>
                    <div className="rank-person">
                      <span className="avatar-badge avatar-badge--sm" aria-hidden="true">{initials(candidate.candidate_name)}</span>
                      <span className="rank-person-name">{candidate.candidate_name || "Ứng viên"}</span>
                    </div>
                  </td>
                  <td className="rank-cell-score">
                    <div className="rank-cov-cell">
                      <span className="rank-cov-val">{Number.isFinite(score) ? coverageFormat.format(score) + "%" : "—"}</span>
                      {Number.isFinite(score) && (
                        <span className="rank-cov-track" aria-hidden="true">
                          <span className="rank-cov-fill" style={{ width: Math.max(0, Math.min(100, score)) + "%" }} />
                        </span>
                      )}
                    </div>
                  </td>
                  <td className="rank-cell-proof">
                    <SkillStrip skills={candidate.skills_assessment} />
                    <EvidenceCounts candidate={candidate} layout="ranking" />
                    <MissingMandatoryWarning candidate={candidate} />
                  </td>
                  <td className="mono-cell" data-label="Bắt buộc">
                    {candidate.mandatory_total > 0 ? `${candidate.mandatory_covered}/${candidate.mandatory_total}` : "—"}
                  </td>
                  <td className="mono-cell" data-label="Ưu tiên">
                    {candidate.preferred_total > 0 ? `${candidate.preferred_covered}/${candidate.preferred_total}` : "—"}
                  </td>
                  <td className="mono-cell" data-label="Kho nguồn">
                    {candidate.indexed_repositories ?? 1}/{candidate.total_repositories ?? 1}
                  </td>
                  <td className="col-right rank-cell-open">
                    <button
                      type="button"
                      className="btn-ghost btn-xs"
                      onClick={(e) => { e.stopPropagation(); onOpenCandidate(candidate.id ?? index); }}
                    >
                      Xem<span className="rank-open-long"> chi tiết</span>
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {!filtered.length && <p className="workspace-empty-copy">Không có ứng viên nào khớp “{search.trim()}”.</p>}
      <div className="skill-legend" aria-label="Chú thích ô kỹ năng">
        <span>Mỗi ô là một kỹ năng trong JD:</span>
        <span><i className="skill-cell" data-state="verified" />Có bằng chứng</span>
        <span><i className="skill-cell" data-state="partial" />Chỉ có dấu hiệu công nghệ</span>
        <span><i className="skill-cell" data-state="missing" />Chưa tìm thấy</span>
      </div>
    </div>
  );
}

export function EvidenceResults({ run, jobTitle, totalCandidates = 0, onOpenCandidates }) {
  const { status, progress, message, skills, ranking, outdatedCount } = run;
  const [selectedCandidateKey, setSelectedCandidateKey] = useState(run.openId ?? null);
  const [search, setSearch] = useState("");

  const activeCandidate = selectedCandidateKey !== null
    ? ranking.find((c, idx) => (c.id ?? idx) === selectedCandidateKey) ?? null
    : null;

  if (activeCandidate) {
    return (
      <section className="ev-container" id="review" aria-label="Chi tiết bằng chứng mã nguồn">
        <EvidenceInspectorView
          candidate={activeCandidate}
          onBack={() => setSelectedCandidateKey(null)}
        />
      </section>
    );
  }

  return (
    <section className="panel review" id="review" aria-labelledby="result-title">
      <header className="review-head">
        <div>
          <h2 id="result-title">Xếp hạng ứng viên</h2>
          <details className="score-help">
          <summary>Cách tính điểm</summary>
          <p className="section-sub">Điểm xếp hạng là độ phủ công nghệ, nhóm bắt buộc chiếm 70% và nhóm ưu tiên chiếm 30%. Hồ sơ thiếu toàn bộ kỹ năng bắt buộc bị trừ 50% điểm. Bằng chứng công nghệ tính trên toàn bộ tiêu chí. Bằng chứng đúng thao tác tính trên các tiêu chí có nêu thao tác cụ thể trong JD.</p>
          </details>
        </div>
      </header>

      {(message || status === "busy") && (
        <div className="status-wrap">
          {message && <p role="status" aria-atomic="true" id="status" data-state={status}>{message}</p>}
          {status === "busy" && (
            <div className="progress-row">
              <progress aria-label="Tiến độ phân tích" max={100} value={progress ?? undefined} />
              <span className="progress-label">{progress === null ? "…" : progress + "%"}</span>
            </div>
          )}
        </div>
      )}

      {outdatedCount > 0 && (
        <div className="workspace-hint workspace-hint--warn">
          <p>{outdatedCount} hồ sơ cần đối sánh lại do tiêu chí hoặc danh sách kho đã thay đổi.</p>
          <button type="button" className="btn-ghost btn-xs" onClick={onOpenCandidates}>Đến mục Ứng viên</button>
        </div>
      )}

      {ranking.length > 0 ? (
        <RankingMasterList
          ranking={ranking}
          skillsCount={skills.length}
          totalCandidates={totalCandidates}
          jobTitle={jobTitle}
          search={search}
          onSearchChange={setSearch}
          onOpenCandidate={setSelectedCandidateKey}
        />
      ) : !outdatedCount && status !== "busy" && (
        <div id="empty-state">
          <div className="empty-icon" aria-hidden="true">
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
              <polyline points="16 18 22 12 16 6" /><polyline points="8 6 2 12 8 18" />
            </svg>
          </div>
          <h3>Chưa có kết quả đối sánh</h3>
          <p>Chọn ứng viên có kho GitHub đã lập chỉ mục để bắt đầu đối chiếu và xem bằng chứng mã nguồn.</p>
          <button type="button" className="btn-next" onClick={onOpenCandidates}>Đến mục Ứng viên</button>
        </div>
      )}
    </section>
  );
}
