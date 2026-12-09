import { useEffect, useRef, useState } from "react";
import { SiteTheme, trackSpotlight } from "../ui/theme.jsx";
import { SignalBackdrop } from "../ui/SignalBackdrop.jsx";
import "../styles/landing.css";

const examples = {
  java: {
    repo: "spring-guides/gs-rest-service",
    cosine: 0.892,
    requirement: "X\u00e2y d\u1ef1ng REST API b\u1eb1ng Spring Boot v\u1edbi \u0111\u1ecbnh tuy\u1ebfn endpoint r\u00f5 r\u00e0ng.",
    file: "GreetingController.java",
    metadata: "AST_METHOD \u00b7 d\u00f2ng 15\u201319",
    href: "https://github.com/spring-guides/gs-rest-service/blob/e15fec6773dc1eb6028055630e3e68cbd8653240/complete/src/main/java/com/example/restservice/GreetingController.java#L15-L18",
  },
  ts: {
    repo: "phamhuy273/jd-evidence-matching",
    cosine: 0.864,
    requirement: "Qu\u1ea3n l\u00fd tr\u1ea1ng th\u00e1i b\u1ea5t \u0111\u1ed3ng b\u1ed9 v\u00e0 t\u1ea3i d\u1eef li\u1ec7u x\u1ebfp h\u1ea1ng b\u1eb1ng React Hooks v\u00e0 TypeScript.",
    file: "useEvidence.ts",
    metadata: "AST_FUNCTION \u00b7 d\u00f2ng 28\u201332",
    href: "https://github.com/phamhuy273/jd-evidence-matching",
  },
};

export function Landing() {
  const [active, setActive] = useState("java");
  const example = examples[active];
  const main = useRef(null);

  useEffect(() => {
    const sections = [...main.current.querySelectorAll(".reveal")];
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches || !("IntersectionObserver" in window)) {
      sections.forEach((section) => section.classList.add("is-visible"));
      return;
    }
    const observer = new IntersectionObserver((entries) => {
      for (const entry of entries) {
        if (entry.isIntersecting) {
          entry.target.classList.add("is-visible");
          observer.unobserve(entry.target);
        }
      }
    }, { threshold: 0.08 });
    sections.forEach((section) => observer.observe(section));
    return () => observer.disconnect();
  }, []);

  return (
    <>
      <a className="skip-link" href="#main">Chuyển tới nội dung chính</a>

        <SignalBackdrop variant="landing" />

        <header className="site-header">
          <nav className="container nav-bar" aria-label="Điều hướng chính">
            <a className="brand" href="landing.html">
              <span className="brand-mark" aria-hidden="true">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round"><polyline points="16 18 22 12 16 6"></polyline><polyline points="8 6 2 12 8 18"></polyline></svg>
              </span>
              <span className="brand-text">Code Evidence</span>
            </a>
            <div className="nav-links">
              <a className="nav-item" href="#workflow">Quy trình</a>
              <a className="nav-item" href="#architecture">Kiến trúc</a>
              <SiteTheme />
              <a className="nav-cta" href="index.html">
                <span>Mở ứng dụng</span>
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M7 17 17 7"></path><path d="M7 7h10v10"></path></svg>
              </a>
            </div>
          </nav>
        </header>

        <main ref={main} onPointerMove={trackSpotlight} id="main">
          <section className="hero container" aria-labelledby="headline">
            <div className="hero-copy">
              <p className="eyebrow hero-in" style={{ "--d": "0ms" }}>Đối chiếu công nghệ trong JD với mã nguồn</p>
              <h1 id="headline" className="hero-in" style={{ "--d": "70ms" }}>Từ yêu cầu tuyển dụng đến <span className="accent-word">dòng mã xác thực.</span></h1>
              <p className="lead hero-in" style={{ "--d": "140ms" }}>Tải lên CV PDF hoặc dán liên kết GitHub công khai. Hệ thống tự động trích xuất kho nguồn, phân đoạn cú pháp theo hàm và lớp bằng Tree-sitter AST, rồi chỉ ra đúng tệp, dòng mã minh chứng từng kỹ năng trong JD.</p>

              <div className="hero-actions hero-in" style={{ "--d": "210ms" }}>
                <a className="btn-primary" href="index.html">
                  <span>Bắt đầu đối sánh</span>
                  <svg className="arrow" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M5 12h14"></path><path d="m12 5 7 7-7 7"></path></svg>
                </a>
                <a className="btn-secondary" href="#workflow">Xem cách hoạt động</a>
              </div>

              <dl className="hero-metrics hero-in" style={{ "--d": "280ms" }} aria-label="Năng lực cốt lõi">
                <div className="metric-tile spotlight">
                  <dt>Phân đoạn cú pháp</dt>
                  <dd>Tree-sitter AST</dd>
                </div>
                <div className="metric-tile spotlight">
                  <dt>Truy hồi ngữ nghĩa</dt>
                  <dd>BGE-M3 · 1024 chiều</dd>
                </div>
                <div className="metric-tile spotlight">
                  <dt>Bóc tách CV PDF</dt>
                  <dd>Văn bản &amp; Liên kết</dd>
                </div>
              </dl>
            </div>

            <figure className="proof-card spotlight hero-in" style={{ "--d": "150ms" }} aria-label="Minh họa bằng chứng mã nguồn">
              <figcaption className="proof-head">
                <div className="proof-title-wrap">
                  <span className="proof-title">Bằng chứng đối sánh</span>
                  <span className="proof-sub">Truy xuất trực tiếp tại commit</span>
                </div>
                <div className="seg-tabs" role="tablist" aria-label="Chọn ngôn ngữ minh họa" data-active-index={active === "java" ? 0 : 1}>
                  <span className="seg-thumb" aria-hidden="true"></span>
                  <button type="button" role="tab" className="seg-btn" onClick={() => setActive("java")} aria-selected={active === "java"}>Java · Spring</button>
                  <button type="button" role="tab" className="seg-btn" onClick={() => setActive("ts")} aria-selected={active === "ts"}>React · TS</button>
                </div>
              </figcaption>

              <div className="proof-meta-grid">
                <div className="meta-cell">
                  <span className="meta-label">Kho trích từ CV PDF</span>
                  <div className="meta-value-row">
                    <span className="mono-val" id="demo-repo">{example.repo}</span>
                    <span className="tag tag-subtle">Hyperlink</span>
                  </div>
                </div>
                <div className="meta-cell">
                  <div className="score-head">
                    <span className="meta-label">Độ tương đồng</span>
                    <span className="tag tag-accent">Top 1</span>
                  </div>
                  <div className="score-row">
                    <span className="score-num" id="demo-cosine">{example.cosine.toFixed(3)}</span>
                    <div className="score-track" aria-hidden="true">
                      <div className="score-fill" id="demo-score-fill" style={{ "--pct": example.cosine * 100 + "%" }}></div>
                    </div>
                  </div>
                </div>
              </div>

              <div className="proof-quote">
                <span className="meta-label">Yêu cầu kỹ năng trong JD</span>
                <blockquote id="demo-req">{example.requirement}</blockquote>
              </div>

              <div className="code-frame">
                <div className="code-head">
                  <span className="code-file" id="demo-file">{example.file}</span>
                  <span className="code-loc" id="demo-meta">{example.metadata}</span>
                </div>

                <div className={active === "java" ? "code-pane is-active" : "code-pane"} hidden={active !== "java"}>
                  <pre aria-label="Đoạn mã Java minh họa"><code><span className="code-row" style={{ "--i": "0" }}><span className="ln">15</span><span className="tok-ann">@RestController</span></span>
      <span className="code-row" style={{ "--i": "1" }}><span className="ln">16</span><span className="tok-kw">public class</span> GreetingController &#123;</span>
      <span className="code-row is-hl" style={{ "--i": "2" }}><span className="ln">17</span>  <span className="tok-ann">@GetMapping</span>(<span className="tok-str">"/greeting"</span>)</span>
      <span className="code-row is-hl" style={{ "--i": "3" }}><span className="ln">18</span>  <span className="tok-kw">public</span> String greeting() &#123; <span className="tok-kw">return</span> <span className="tok-str">"Hello"</span>; &#125;</span>
      <span className="code-row" style={{ "--i": "4" }}><span className="ln">19</span>&#125;</span></code></pre>
                </div>

                <div className={active === "ts" ? "code-pane is-active" : "code-pane"} hidden={active !== "ts"}>
                  <pre aria-label="Đoạn mã TypeScript React minh họa"><code><span className="code-row" style={{ "--i": "0" }}><span className="ln">28</span><span className="tok-kw">export function</span> useEvidence(jobId: string) &#123;</span>
      <span className="code-row is-hl" style={{ "--i": "1" }}><span className="ln">29</span>  <span className="tok-kw">const</span> [items, setItems] = useState&lt;Match[]&gt;([]);</span>
      <span className="code-row is-hl" style={{ "--i": "2" }}><span className="ln">30</span>  useEffect(() =&gt; &#123; loadRanks(jobId, setItems); &#125;, [jobId]);</span>
      <span className="code-row" style={{ "--i": "3" }}><span className="ln">31</span>  <span className="tok-kw">return</span> &#123; items &#125;;</span>
      <span className="code-row" style={{ "--i": "4" }}><span className="ln">32</span>&#125;</span></code></pre>
                </div>

                <a className="code-footer-link" id="demo-source-link" href={example.href} target="_blank" rel="noopener noreferrer">
                  <span>Mở tệp nguồn tại đúng commit trên GitHub</span>
                  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"></path><polyline points="15 3 21 3 21 9"></polyline><line x1="10" y1="14" x2="21" y2="3"></line></svg>
                </a>
              </div>
            </figure>
          </section>

          <section className="workflow" id="workflow" aria-labelledby="flow-title">
            <div className="container">
              <div className="section-head reveal">
                <p className="section-kicker">Quy trình tự động 4 bước</p>
                <h2 id="flow-title">Từ tệp CV và bản mô tả công việc đến bằng chứng kiểm chứng được</h2>
                <p>Xem công nghệ nào trong JD có dấu hiệu sử dụng trong kho đã xét. Mở từng đoạn mã tại commit gốc để kiểm tra bằng chứng.</p>
              </div>

              <ol className="steps">
                <li className="step-card spotlight reveal" style={{ "--delay": "0ms" }}>
                  <div className="step-top">
                    <span className="step-index">01</span>
                    <span className="step-icon" aria-hidden="true">
                      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline><line x1="12" y1="18" x2="12" y2="12"></line><polyline points="9 15 12 12 15 15"></polyline></svg>
                    </span>
                  </div>
                  <h3>Tải CV PDF hoặc dán repo</h3>
                  <p>Đọc đồng thời văn bản trực tiếp và siêu liên kết ẩn trong tệp PDF để tự động điền tên ứng viên cùng danh sách kho GitHub công khai.</p>
                </li>

                <li className="step-card spotlight reveal" style={{ "--delay": "70ms" }}>
                  <div className="step-top">
                    <span className="step-index">02</span>
                    <span className="step-icon" aria-hidden="true">
                      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><line x1="8" y1="6" x2="21" y2="6"></line><line x1="8" y1="12" x2="21" y2="12"></line><line x1="8" y1="18" x2="21" y2="18"></line><line x1="3" y1="6" x2="3.01" y2="6"></line><line x1="3" y1="12" x2="3.01" y2="12"></line><line x1="3" y1="18" x2="3.01" y2="18"></line></svg>
                    </span>
                  </div>
                  <h3>Bóc tách kỹ năng từ JD</h3>
                  <p>Phân tích yêu cầu tuyển dụng thành danh sách kỹ năng kỹ thuật chuẩn hóa, phân tách kỹ năng bắt buộc, ưu tiên và trọng số tương ứng.</p>
                </li>

                <li className="step-card spotlight reveal" style={{ "--delay": "140ms" }}>
                  <div className="step-top">
                    <span className="step-index">03</span>
                    <span className="step-icon" aria-hidden="true">
                      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><polyline points="16 18 22 12 16 6"></polyline><polyline points="8 6 2 12 8 18"></polyline></svg>
                    </span>
                  </div>
                  <h3>Phân đoạn AST và nhúng BGE-M3</h3>
                  <p>Tree-sitter tách mã nguồn theo đúng ranh giới hàm, lớp (Java, TypeScript, React) kèm ngữ cảnh tệp để truy hồi Top 5 đoạn mã sát nhất.</p>
                </li>

                <li className="step-card spotlight reveal" style={{ "--delay": "210ms" }}>
                  <div className="step-top">
                    <span className="step-index">04</span>
                    <span className="step-icon" aria-hidden="true">
                      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round"><circle cx="12" cy="12" r="3"></circle><line x1="3" y1="12" x2="9" y2="12"></line><line x1="15" y1="12" x2="21" y2="12"></line></svg>
                    </span>
                  </div>
                  <h3>Đối chiếu tại đúng commit</h3>
                  <p>Xem mã nguồn có đánh số dòng, điểm tương đồng cosine từng kỹ năng và mở thẳng tệp gốc tại đúng commit trên GitHub.</p>
                </li>
              </ol>
            </div>
          </section>

          <section className="architecture container" id="architecture" aria-labelledby="arch-title">
            <div className="section-head reveal">
              <p className="section-kicker">Kiến trúc hệ thống</p>
              <h2 id="arch-title">Ba tầng tách biệt, nhanh và dễ tái kiểm chứng</h2>
            </div>

            <div className="bento-grid">
              <article className="arch-card spotlight reveal" style={{ "--delay": "0ms" }}>
                <div className="arch-top">
                  <span className="arch-role">Tầng điều phối</span>
                  <span className="arch-tech">Java 21 · Spring Boot 3</span>
                </div>
                <h3>Spring Boot Gateway</h3>
                <p>Quản lý JD, lưu danh sách kỹ năng, tiếp nhận tệp CV PDF dung lượng tới 10 MB và điều phối tác vụ đối sánh bất đồng bộ không chặn trình duyệt.</p>
              </article>

              <article className="arch-card spotlight reveal" style={{ "--delay": "80ms" }}>
                <div className="arch-top">
                  <span className="arch-role">Tầng phân tích</span>
                  <span className="arch-tech">FastAPI · Tree-sitter</span>
                </div>
                <h3>FastAPI AI Engine</h3>
                <p>Bóc tách hồ sơ PDF bằng pypdf, đọc toàn bộ snapshot repo ở commit cụ thể, phân tích cú pháp AST và tạo vector 1024 chiều qua BGE-M3.</p>
              </article>

              <article className="arch-card spotlight reveal" style={{ "--delay": "160ms" }}>
                <div className="arch-top">
                  <span className="arch-role">Tầng lưu trữ vector</span>
                  <span className="arch-tech">PostgreSQL 16 · pgvector</span>
                </div>
                <h3>PostgreSQL + pgvector</h3>
                <p>Lập chỉ mục HNSW cosine cho từng đoạn mã nguồn và lưu đệm theo mã băm commit để trả kết quả tức thì cho các lần truy vấn lặp lại.</p>
              </article>
            </div>
          </section>
        </main>

        <footer className="site-footer">
          <div className="container footer-inner">
            <p>Code Evidence · Đối chiếu yêu cầu tuyển dụng với mã nguồn</p>
            <div className="footer-links">
              <a href="index.html">Mở không gian đối sánh</a>
              <a href="/swagger-ui.html">Tài liệu OpenAPI</a>
            </div>
          </div>
        </footer>
    </>
  );
}
