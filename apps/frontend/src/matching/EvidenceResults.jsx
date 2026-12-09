import { useId, useState } from "react";
import { EvidenceExplanation } from "./EvidenceExplanation.jsx";
import { ExcludedSkills } from "../jobs/ExcludedSkills.jsx";
import { groupRequirements } from "../jobs/requirements.js";

const tokenPattern = /(\/\/[^\n]*|\/\*[\s\S]*?\*\/|#[^\n]*|@[A-Za-z_]\w*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\b(?:public|private|protected|class|interface|record|enum|extends|implements|static|final|void|return|new|if|else|for|while|try|catch|finally|throw|throws|import|package|async|await|function|const|let|var|export|default|from|type)\b|\b\d+(?:\.\d+)?\b)/g;
const hitsFor = (skill) => skill.evidence ?? (skill.evidence_code_chunk ? [skill.evidence_code_chunk] : []);
const coverageFormat = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 2 });
const sourceKindLabels = { application: "Mã ứng dụng", test: "Mã kiểm thử", configuration: "Cấu hình",
  test_configuration: "Cấu hình kiểm thử" };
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

function tokenClass(token) {
  if (/^(\/\/|\/\*|#)/.test(token)) return "tok-cmt";
  if (token.startsWith("@")) return "tok-ann";
  if (/^["']/.test(token)) return "tok-str";
  if (/^\d/.test(token)) return "tok-num";
  return "tok-kw";
}

function CodeBlock({ snippet, line }) {
  return (
    <pre className="code-block"><code>
      {String(snippet ?? "").split("\n").map((text, index) => (
        <span className="code-line" key={index}>
          <span className="ln">{(line || 1) + index}</span>
          {text.split(tokenPattern).map((part, position) => position % 2
            ? <span className={tokenClass(part)} key={position}>{part}</span> : part)}
        </span>
      ))}
    </code></pre>
  );
}

function Chevron({ className = "disclosure-chevron" }) {
  return <svg className={className} width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="2" aria-hidden="true"><path d="m9 18 6-6-6-6" /></svg>;
}

export function Evidence({ hit, initiallyOpen }) {
  const [open, setOpen] = useState(initiallyOpen);
  const [copyLabel, setCopyLabel] = useState("Sao chép");
  async function copy() {
    try {
      await navigator.clipboard.writeText(hit.code_snippet || "");
      setCopyLabel("Đã sao chép");
    } catch {
      setCopyLabel("Không thể sao chép");
    }
  }
  const range = hit.start_line && hit.end_line ? " · dòng " + hit.start_line + "–" + hit.end_line : "";
  return (
    <details className="evidence-item" open={open}>
      <summary onClick={(event) => { event.preventDefault(); setOpen(!open); }}>
        <span className="summary-left">
          <Chevron className="chev" />
          <span className="file-path">{hit.file_path || "Mã nguồn"}{range}</span>
        </span>
        <span className="summary-meta">
          {(sourceKindLabels[hit.source_kind] || hit.chunk_type) && (
            <span className="meta-pill">{sourceKindLabels[hit.source_kind] || hit.chunk_type}</span>
          )}
          {Number.isFinite(hit.similarity) && <span className="cosine-pill">Cosine truy xuất {hit.similarity.toFixed(3)}</span>}
        </span>
      </summary>
      {open && <div className="evidence-body">
        {roleLabels[hit.evidence_role] && <p className="field-hint">{roleLabels[hit.evidence_role]}</p>}
        {hit.framework_anchor?.source_url?.startsWith("https://github.com/") && <p className="field-hint">
          Bằng chứng Spring Boot của module này nằm ở{" "}
          <a className="source-link" href={hit.framework_anchor.source_url} target="_blank" rel="noopener noreferrer">
            {hit.framework_anchor.file_path.split("/").pop()} · dòng {hit.framework_anchor.start_line}
          </a>.
        </p>}
        <div className="code-toolbar">
          <span className="code-toolbar-left">{hit.file_path || "Mã nguồn"}</span>
          <div className="code-toolbar-actions">
            <button type="button" className="btn-copy" onClick={copy}>{copyLabel}</button>
            {hit.source_url?.startsWith("https://github.com/") && (
              <a className="source-link" href={hit.source_url} target="_blank" rel="noopener noreferrer">Mở trên GitHub</a>
            )}
          </div>
        </div>
        <CodeBlock snippet={hit.code_snippet} line={hit.start_line} />
      </div>}
    </details>
  );
}

function SkillList({ skills, evaluationId }) {
  const [openSkill, setOpenSkill] = useState(null);
  const listId = useId();

  function renderSkill({ skill, index }, isAlternative) {
    const hits = hitsFor(skill);
    const technologyOnly = hits.length > 0 && hits.every((hit) => hit.technology_only === true);
    const expanded = openSkill === index;
    const purpose = purposeLabel(skill);
    const panelId = listId + "-skill-" + index;
    const priority = { MANDATORY: "Bắt buộc", PREFERRED: "Ưu tiên" }[skill.importance];
    return <article className="skill-block" key={skill.skill_name}>
      <h4 className="result-row-heading">
        <button type="button" className="skill-block-head" aria-expanded={expanded} aria-controls={panelId}
          onClick={() => setOpenSkill(expanded ? null : index)}>
          <span className="skill-block-title">
            <span className="skill-name">{skill.skill_name}</span>
            <span className="count-pill">{priority && priority + " · "}{hits.length} đoạn mã</span>
            {purpose && <span className="field-hint">{purpose}</span>}
          </span>
          <Chevron />
        </button>
      </h4>
      <div id={panelId} className="skill-evidence" hidden={!expanded}>
        {expanded && <>
          {skill.original_context && <blockquote className="skill-explanation">{skill.original_context}</blockquote>}
          {skill.llm_explanation && <p className="skill-explanation">{skill.llm_explanation}</p>}
          {technologyOnly && <p className="skill-explanation">Đã tìm thấy dấu hiệu sử dụng công nghệ trong mã nguồn. Độ tương đồng với câu truy vấn nằm dưới ngưỡng truy xuất.</p>}
          {!technologyOnly && hits.length > 0 && Number.isFinite(skill.score) && <p className="skill-explanation">
            Độ tương đồng truy xuất trung bình (cosine) {(skill.score / 100).toFixed(3)}.
          </p>}
          {skill.match_basis === "semantic" && hits.length > 0 && <p className="skill-explanation">
            Các đoạn này được gợi ý theo độ tương đồng với yêu cầu. Hãy đối chiếu nội dung tại dòng trích dẫn.
          </p>}
          {evaluationId && hits.length > 0 && <EvidenceExplanation evaluationId={evaluationId} skillIndex={index} />}
          {!hits.length && <p className="no-evidence">{isAlternative ? "Chưa tìm thấy bằng chứng cho lựa chọn này." : skill.match_basis === "unsupported"
            ? "Hệ thống chưa hỗ trợ kiểm chứng công nghệ này." : skill.missing_mandatory
            ? "Chưa tìm thấy bằng chứng cho kỹ năng bắt buộc này." : "Chưa tìm thấy bằng chứng phù hợp."}</p>}
          {hits.map((hit, position) => <Evidence key={position} hit={hit} initiallyOpen={position === 0} />)}
        </>}
      </div>
    </article>;
  }
  return groupRequirements(skills).map(({ key, members }) => {
    if (members.length === 1) return renderSkill(members[0], false);
    const covered = members.some(({ skill }) => hitsFor(skill).length > 0);
    return <section className="recruit-card recruit-fields" key={key}>
      <h4 className="result-row-heading">{members.map(({ skill }) => skill.skill_name).join(" hoặc ")}</h4>
      <p className="field-hint">{covered ? "Đã có bằng chứng cho 1/1 yêu cầu." : "Chưa có bằng chứng cho yêu cầu này."} Chỉ cần một lựa chọn.</p>
      {members.map((member) => renderSkill(member, true))}
    </section>;
  });
}

function RankedEvidence({ ranking }) {
  const [openCandidate, setOpenCandidate] = useState(null);
  const listId = useId();

  return <div id="results">
    <p className="ranking-guide">Độ phủ công nghệ tính các tiêu chí đã duyệt có dấu hiệu sử dụng trong repo. Mỗi nhóm lựa chọn tính một lần. Nhóm bắt buộc chiếm 70%, nhóm ưu tiên chiếm 30%. Khi chỉ có một mức ưu tiên, mức đó chiếm 100%. Mở từng kỹ năng để xem đoạn mã thể hiện được thao tác nào trong JD.</p>
    {ranking.map((candidate, index) => {
      const key = candidate.id ?? index;
      const expanded = openCandidate === key;
      const panelId = listId + "-candidate-" + index;
      const skills = candidate.skills_assessment ?? [];
      const excluded = candidate.excluded_skills ?? [];
      const count = skills.reduce((total, skill) => total + hitsFor(skill).length, 0);
      const score = candidate.coverage_score;
      const partial = candidate.indexed_repositories < candidate.total_repositories;
      const ranked = Number.isFinite(score) && Number.isInteger(candidate.rank) && !partial;
      const tied = ranked && (ranking[index - 1]?.rank === candidate.rank || ranking[index + 1]?.rank === candidate.rank);
      return <section className="candidate-result" key={key}>
        <h3 className="result-row-heading">
          <button type="button" className="candidate-header" aria-expanded={expanded} aria-controls={panelId}
            onClick={() => setOpenCandidate(expanded ? null : key)}>
            <span className="candidate-id">
              <span className="rank-badge" aria-label={ranked ? `Hạng ${candidate.rank}` : undefined}>{ranked ? `#${candidate.rank}` : "—"}</span>
              <span><span className="candidate-name">{candidate.candidate_name || "Ứng viên"}</span>
                {tied && <span className="candidate-sub">Đồng hạng {candidate.rank}</span>}
                {!ranked && <span className="candidate-sub">Chưa xếp hạng{partial && ` · Đã xét ${candidate.indexed_repositories}/${candidate.total_repositories} kho`}</span>}
                <span className="coverage-counts">
                  {candidate.mandatory_total > 0 && <span>Bắt buộc {candidate.mandatory_covered}/{candidate.mandatory_total}</span>}
                  {candidate.preferred_total > 0 && <span>Ưu tiên {candidate.preferred_covered}/{candidate.preferred_total}</span>}
                </span>
                <span className="candidate-sub">{count} đoạn mã
                  {excluded.length > 0 && ` · ${excluded.length} mục đã loại khỏi tiêu chí chấm`}</span></span>
            </span>
            <span className="score-box">
              <span className="coverage-label">Độ phủ{partial && " tạm tính"}</span>
              <span className="score-value">{Number.isFinite(score) ? coverageFormat.format(score) + "%" : "—"}</span>
              {Number.isFinite(score) && <span className="score-bar" aria-hidden="true"><span className="score-bar-fill" style={{ width: Math.max(0, Math.min(100, score)) + "%" }} /></span>}
            </span>
            <Chevron />
          </button>
        </h3>
        <div id={panelId} className="candidate-skills" hidden={!expanded}>
          {expanded && (skills.length ? <SkillList skills={skills} evaluationId={candidate.id} />
            : <p className="no-evidence">Chưa có kết quả theo kỹ năng.</p>)}
          {expanded && <ExcludedSkills items={excluded} />}
        </div>
      </section>;
    })}
  </div>;
}

export function EvidenceResults({ run, onOpenCandidates }) {
  const { status, progress, message, skills, ranking, outdatedCount } = run;
  return (
    <section className="panel review" id="review" aria-labelledby="result-title">
      <header className="review-head">
        <div className="review-title-group">
          <h2 id="result-title">Kết quả đối sánh</h2><span className="topk">Tối đa 5 đoạn / kỹ năng</span>
        </div>
      </header>
      <div className="status-wrap">
        <p role="status" aria-atomic="true" id="status" data-state={status}>{message}</p>
        {status === "busy" && (
          <div className="progress-row">
            <progress aria-label="Tiến độ phân tích" max={100} value={progress ?? undefined} />
            <span className="progress-label">{progress === null ? "…" : progress + "%"}</span>
          </div>
        )}
      </div>
      {outdatedCount > 0 && <div className="workspace-hint">
        <p>{outdatedCount} hồ sơ cần đối sánh lại do bộ chấm hoặc danh sách kho đã thay đổi.</p>
        <button type="button" className="btn-ghost" onClick={onOpenCandidates}>Đến tab Ứng viên →</button>
      </div>}
      {ranking.length === 0 && skills.length > 0 && (
        <div className="skills-bar" id="skills-bar">
          <div className="skills-bar-head"><span className="skills-bar-title">Kỹ năng trích xuất từ JD</span></div>
          <div className="chip-list">
            {groupRequirements(skills).map(({ key, members }) => <span className="count-pill" key={key}>
              {members.map(({ skill }) => skill.skill_name).join(" hoặc ")}
              {members[0].skill.importance === "MANDATORY" ? " · Bắt buộc" : " · Ưu tiên"}
            </span>)}
          </div>
        </div>
      )}
      {ranking.length > 0 ? <RankedEvidence ranking={ranking} /> : !outdatedCount && status !== "busy" && (
        <div id="empty-state">
          <div className="scan" aria-hidden="true">
            <div className="sheet back" /><div className="sheet front"><b>&lt;/&gt;</b><i /><i /><i /></div><span />
          </div>
          <h3>Chưa có bằng chứng mã nguồn</h3>
          <p>Chạy đối sánh cho một ứng viên có kho đã lập chỉ mục để xem bằng chứng theo kỹ năng.</p>
          <button type="button" className="btn-ghost" onClick={onOpenCandidates}>Đến tab Ứng viên →</button>
        </div>
      )}
    </section>
  );
}
