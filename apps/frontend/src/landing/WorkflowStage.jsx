const JD_TOKENS = [
  { t: "Xây" }, { t: "dựng" }, { t: "dịch" }, { t: "vụ" },
  { t: "REST API", k: true }, { t: "bằng" },
  { t: "Spring Boot", k: true, comma: true },
  { t: "phát" }, { t: "hành" },
  { t: "JWT", k: true },
  { t: "khi" }, { t: "đăng" }, { t: "nhập" }, { t: "và" }, { t: "lưu" }, { t: "trữ" }, { t: "trên" },
  { t: "PostgreSQL", k: true, dot: true },
];

const SKILL_ROWS = [
  { name: "Spring Boot", tag: "Bắt buộc", strong: true },
  { name: "JWT", tag: "Bắt buộc", strong: true },
  { name: "PostgreSQL", tag: "Bắt buộc", strong: true },
  { name: "REST API", tag: "Bắt buộc", strong: true },
];

const REPO_STAGES = [
  { label: "Tải snapshot tại commit cố định", at: 260 },
  { label: "Lọc vendor, build, tệp minified", at: 540 },
  { label: "Tree-sitter AST tách hàm và lớp", at: 820 },
  { label: "BGE-M3 tạo vector cho đoạn mã", at: 1100 },
];

const CODE_LINES = [
  { ln: 15, hl: false, parts: [["kw", "public class "], ["", "JwtService {"]] },
  { ln: 16, hl: true, parts: [["", "  "], ["kw", "public "], ["", "String generateToken(User u) {"]] },
  { ln: 17, hl: true, parts: [["", "    "], ["kw", "return "], ["", "Jwts.builder().subject(u.id())"]] },
  { ln: 18, hl: true, parts: [["", "      .signWith(signingKey).compact();"]] },
  { ln: 19, hl: false, parts: [["", "  }"]] },
];

function Check({ size = 12 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <polyline className="wfx-check-path" points="20 6 9 17 4 12" />
    </svg>
  );
}

function StageHead({ title, chip, chipDelay = 0, dark = false, mono = false }) {
  return (
    <div className={"wfx-head" + (dark ? " is-dark" : "")}>
      <span className={"wfx-title" + (mono ? " is-mono" : "")}>{title}</span>
      {chip && (
        <span className="wfx-chip" style={{ "--d": chipDelay + "ms" }}>
          <Check size={11} />
          {chip}
        </span>
      )}
    </div>
  );
}

function SceneJd() {
  return (
    <>
      <StageHead title="Backend Developer · Java / Spring Boot" chip="Đã nạp JD" chipDelay={700} />
      <div className="wfx-body">
        <p className="wfx-jd">
          {JD_TOKENS.map((w, i) => {
            const d = 50 + i * 24;
            const word = (
              <span className="wfx-word" style={{ "--d": d + "ms" }}>
                {w.t}
              </span>
            );
            return (
              <span key={i}>
                {w.k ? (
                  <mark className="wfx-mark" style={{ "--d": d + "ms", "--md": d + 180 + "ms" }}>
                    {w.t}
                  </mark>
                ) : (
                  word
                )}
                {w.comma ? "," : ""}
                {w.dot ? "." : ""}{" "}
              </span>
            );
          })}
          <span className="wfx-caret" aria-hidden="true" />
        </p>
        <div className="wfx-drop">
          <span className="wfx-file" style={{ "--d": "520ms" }}>
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
              <polyline points="14 2 14 8 20 8" />
            </svg>
            JD_Backend.pdf
          </span>
          <span className="wfx-drop-note">Kéo thả PDF, DOCX, TXT hoặc dán trực tiếp</span>
        </div>
      </div>
    </>
  );
}

function SceneSkills() {
  return (
    <>
      <StageHead title="AI trích xuất 4 tiêu chí" chip="Đã duyệt 4/4" chipDelay={730} />
      <div className="wfx-body wfx-body--flush">
        <ul className="wfx-skills">
          {SKILL_ROWS.map((row, i) => (
            <li
              key={row.name}
              className={"wfx-skill" + (row.group ? " is-group" : "")}
              style={{ "--d": 70 + i * 120 + "ms" }}
            >
              <span className="wfx-box" style={{ "--cd": 180 + i * 120 + "ms" }}>
                <Check size={11} />
              </span>
              <span className="wfx-skill-name">
                {row.name}
                {row.alt && (
                  <>
                    <i> hoặc </i>
                    {row.alt}
                  </>
                )}
              </span>
              <span className={"wfx-skill-tag" + (row.strong ? " is-strong" : "")}>{row.tag}</span>
            </li>
          ))}
        </ul>
        <div className="wfx-foot">
          <span className="wfx-foot-note">Kỹ năng đã khóa làm tiêu chí chấm điểm</span>
          <span className="wfx-cta" style={{ "--d": "660ms" }}>
            Xác nhận kỹ năng →
          </span>
        </div>
      </div>
    </>
  );
}

function SceneGithub() {
  return (
    <>
      <StageHead title="Trích xuất từ CV_UngVien.pdf" chip="Tìm thấy link GitHub ẩn" chipDelay={160} />
      <div className="wfx-body">
        <div className="wfx-repo">
          <span className="wfx-repo-name">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <circle cx="12" cy="12" r="3" />
              <line x1="3" y1="12" x2="9" y2="12" />
              <line x1="15" y1="12" x2="21" y2="12" />
            </svg>
            owner/order-service
          </span>
          <span className="wfx-sha">e15fec67</span>
        </div>

        <div className="wfx-progress">
          <div className="wfx-bar">
            <span className="wfx-bar-fill" />
          </div>
          <span className="wfx-pct" aria-label="Tiến độ lập chỉ mục" />
        </div>

        <ul className="wfx-stages">
          {REPO_STAGES.map((s) => (
            <li key={s.label} className="wfx-stage" style={{ "--t": s.at + "ms" }}>
              <span className="wfx-stage-ico">
                <span className="wfx-spin" />
                <span className="wfx-stage-tick">
                  <Check size={10} />
                </span>
              </span>
              <span className="wfx-stage-label">{s.label}</span>
            </li>
          ))}
        </ul>
      </div>
    </>
  );
}

function SceneResults() {
  return (
    <>
      <StageHead title="JwtService.java" chip="Đã xác nhận thao tác" chipDelay={720} dark mono />
      <div className="wfx-body wfx-body--code">
        <pre className="wfx-code">
          <code>
            {CODE_LINES.map((line, i) => (
              <span
                key={line.ln}
                className={"wfx-line" + (line.hl ? " is-hl" : "")}
                style={{ "--d": 50 + i * 60 + "ms", "--hd": 420 + i * 55 + "ms" }}
              >
                <span className="wfx-ln">{line.ln}</span>
                {line.parts.map(([cls, text], j) => (
                  <span key={j} className={cls ? "tok-" + cls : undefined}>
                    {text}
                  </span>
                ))}
              </span>
            ))}
          </code>
        </pre>
        <div className="wfx-foot is-dark">
          <span className="wfx-foot-mono">L16–19 · commit e15fec67</span>
          <span className="wfx-link" style={{ "--d": "680ms" }}>
            Mở trên GitHub ↗
          </span>
        </div>
      </div>
    </>
  );
}

const SCENES = { jd: SceneJd, skills: SceneSkills, github: SceneGithub, results: SceneResults };

export function WorkflowStage({ stepId, visible }) {
  const Scene = SCENES[stepId] || SceneJd;
  return (
    <div className={"wfx-window" + (stepId === "results" ? " is-dark" : "")}
      style={{ "--wfx-play-state": visible ? "running" : "paused" }} key={stepId}>
      <Scene />
    </div>
  );
}
