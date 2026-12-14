import { useAutoAdvance } from "./useAutoAdvance.js";
import "../styles/pipeline.css";

const stages = [
  {
    label: "Chọn phiên bản mã", tool: "GitHub · Commit SHA",
    title: "Cố định phiên bản mã nguồn",
    body: "Hệ thống tải mã tại một commit để bạn có thể mở lại đúng phiên bản đã xét.",
    file: "auth-service / src", rows: ["auth/", "  ├─ LoginController.java", "  ├─ JwtService.java", "  └─ SecurityConfig.java"], focus: 2,
  },
  {
    label: "Tách hàm và lớp", tool: "Tree-sitter AST",
    title: "Giữ trọn hàm tạo token",
    body: "Tree-sitter giữ lời gọi signWith cùng phần thân hàm tạo token.",
    file: "JwtService.java", rows: ["String generateToken(User user) {", "  return Jwts.builder().subject(user.getName())", "      .signWith(signingKey).compact();", "}"], focus: 2,
  },
  {
    label: "Nhận diện thao tác", tool: "Bộ lọc công nghệ",
    title: "Phân biệt ký và xác thực JWT",
    body: "Yêu cầu là phát hành token, vì vậy hàm ký được ưu tiên hơn hàm xác thực chữ ký.",
    file: "JWT / Dấu hiệu trong mã", rows: ["JWT dependency     · Khai báo thư viện", "verifyWith(key)    · Xác thực chữ ký", "signWith(key)      · Ký token"], focus: 2,
  },
  {
    label: "So sánh ngữ nghĩa", tool: "BGE-M3 · pgvector",
    title: "Đối chiếu yêu cầu với mã",
    body: "BGE-M3 chuyển yêu cầu và mã thành vector. pgvector so sánh chúng bằng độ tương đồng cosine.",
    file: "BGE-M3 / 1.024 chiều", rows: ["JD    →  Phát hành JWT khi đăng nhập", "Java  →  generateToken(User user)", "cosine = 1 − khoảng cách cosine"], focus: 2,
  },
  {
    label: "Trích dẫn bằng chứng", tool: "Top 5 · GitHub",
    title: "Mở đúng dòng ký token",
    body: "Trong tối đa 5 đoạn được chọn, dòng 18 cho thấy lệnh ký token.",
    file: "JwtService.java · L16–19", rows: ["16   return Jwts.builder()", "17       .subject(user.getName())", "18       .signWith(signingKey)", "19       .compact();"], focus: 2,
  },
];

const STEP_MS = 2500;

export function usePipeline() {
  return useAutoAdvance(stages.length, STEP_MS);
}

export function Pipeline({ player }) {
  const { index, select, running, auto, toggle, reducedMotion, containerProps, cycle } = player;
  const stage = stages[index];
  return (
    <div className="pipe-stage" data-playing={running} {...containerProps}>
      <div className="pipe-flow" style={{ "--step": index }} role="group" aria-label="Các bước xử lý">
        {stages.map(({ label, tool }, i) => (
          <button type="button" key={label} className="pipe-node" aria-pressed={i === index}
            aria-controls="pipeline-example" onClick={() => select(i)}>
            <span className="pipe-number">0{i + 1}</span>
            <span><strong>{label}</strong><small>{tool}</small></span>
            {running && i === index && (
              <i aria-hidden="true" key={cycle} style={{ animationDuration: STEP_MS + "ms" }} />
            )}
          </button>
        ))}
      </div>
      <div className="pipe-reader">
        <div className="pipe-toolbar">
          <span><b aria-hidden="true">&lt;/&gt;</b> {stage.file}</span>
          {!reducedMotion && (
            <button type="button" onClick={toggle} aria-label={auto ? "Tạm dừng minh họa" : "Tiếp tục minh họa"}>
              <svg width="14" height="14" viewBox="0 0 14 14" fill="currentColor" aria-hidden="true">
                <path d={auto ? "M3 2h3v10H3zM8 2h3v10H8z" : "M3 1l10 6-10 6z"} />
              </svg>
              {auto ? "Tạm dừng" : "Tiếp tục"}
            </button>
          )}
        </div>
        <div id="pipeline-example" aria-live={running ? "off" : "polite"} aria-atomic="true">
          <div className="pipe-story" key={stage.label}>
            <div className="pipe-sample">
              <pre><code>{stage.rows.map((line, i) => (
                <span key={i} data-match={i === stage.focus} style={{ "--row": i }}>{line}</span>
              ))}</code></pre>
            </div>
            <h3>{stage.title}</h3>
            <p>{stage.body}</p>
          </div>
        </div>
      </div>
    </div>
  );
}
