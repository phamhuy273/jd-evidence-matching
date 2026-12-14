import { Pipeline, usePipeline } from "./Pipeline.jsx";
import { CommitLanes, EvidenceLens, StepStack, CodeTree } from "./SectionArt.jsx";
import { useEffect, useState } from "react";
import { BrandLogo, BrandWordmark } from "../ui/BrandLogo.jsx";

import { SiteTheme } from "../ui/theme.jsx";
import { HeroDemo } from "./HeroDemo.jsx";
import { WorkflowStage } from "./WorkflowStage.jsx";
import { TechMarquee } from "./TechMarquee.jsx";
import { EviShowcase } from "./EviShowcase.jsx";
import { useAutoAdvance } from "./useAutoAdvance.js";
import "../styles/landing.css";
import "../styles/landing-motion.css";

const VERIFICATION_STATES = [
  {
    id: "declared",
    label: "Chỉ khai báo thư viện",
    hint: "build.gradle · Ngữ cảnh",
    tone: "partial",
    file: "build.gradle",
    lines: "L24–26",
    code: [
      { ln: 24, tokens: [{ t: "kw", v: "dependencies " }, { t: "", v: "{" }] },
      { ln: 25, hl: true, tokens: [{ t: "", v: "  implementation(" }, { t: "str", v: '"io.jsonwebtoken:jjwt-api:0.12.6"' }, { t: "", v: ")" }] },
      { ln: 26, tokens: [{ t: "", v: "}" }] },
    ],
    verdictTitle: "Đã khai báo thư viện JWT.",
    verdictBody: "Dùng làm ngữ cảnh công nghệ — chưa đủ xác nhận ứng viên đã viết thao tác ký hoặc xác thực token.",
  },
  {
    id: "implemented",
    label: "Đã triển khai thao tác",
    hint: "JwtService.java · Đủ điều kiện chấm",
    tone: "success",
    file: "JwtService.java",
    lines: "L16–19",
    code: [
      { ln: 16, hl: true, tokens: [{ t: "kw", v: "return " }, { t: "", v: "Jwts.builder()" }] },
      { ln: 17, hl: true, tokens: [{ t: "", v: "    .subject(username)" }] },
      { ln: 18, hl: true, tokens: [{ t: "", v: "    .signWith(signingKey, SignatureAlgorithm.HS256)" }] },
      { ln: 19, hl: true, tokens: [{ t: "", v: "    .compact();" }] },
    ],
    verdictTitle: "Đã tìm thấy thao tác ký token.",
    verdictBody: "Đủ điều kiện làm bằng chứng trực tiếp cho yêu cầu phát hành JWT trong JD.",
  },
  {
    id: "missing",
    label: "Chưa tìm thấy bằng chứng",
    hint: "0 đoạn khớp · Không đoán mò",
    tone: "missing",
    file: "Toàn bộ repository đã xét",
    lines: "0 đoạn khớp",
    code: null,
    verdictTitle: "Chưa tìm thấy bằng chứng trong repository đã xét.",
    verdictBody: "Hệ thống báo rõ trạng thái thiếu thay vì chấm điểm suy đoán theo từ khóa trên CV.",
  },
];

const WORKFLOW_STEPS = [
  {
    id: "jd",
    num: "01",
    title: "Nhập JD",
    desc: "Dán mô tả công việc hoặc tải tệp PDF, DOCX để trích xuất yêu cầu.",
    icon: (
      <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9">
        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
        <polyline points="14 2 14 8 20 8" /><line x1="16" y1="13" x2="8" y2="13" /><line x1="16" y1="17" x2="8" y2="17" />
      </svg>
    ),
  },
  {
    id: "skills",
    num: "02",
    title: "Duyệt kỹ năng",
    desc: "Rà soát kỹ năng AI bóc tách, phân loại Bắt buộc và Ưu tiên.",
    icon: (
      <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9">
        <polyline points="9 11 12 14 22 4" /><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11" />
      </svg>
    ),
  },
  {
    id: "github",
    num: "03",
    title: "Thêm GitHub",
    desc: "Tải CV PDF tự quét link GitHub hoặc dán URL repository công khai.",
    icon: (
      <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9">
        <circle cx="12" cy="12" r="3" /><line x1="3" y1="12" x2="9" y2="12" /><line x1="15" y1="12" x2="21" y2="12" />
      </svg>
    ),
  },
  {
    id: "results",
    num: "04",
    title: "Xem kết quả",
    desc: "So sánh độ phủ, đọc từng đoạn code và mở thẳng commit gốc.",
    icon: (
      <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9">
        <polyline points="16 18 22 12 16 6" /><polyline points="8 6 2 12 8 18" />
      </svg>
    ),
  },
];

const TECH_HIGHLIGHTS = [
  {
    title: "Tách mã theo hàm và lớp",
    tag: "Phân tích cú pháp",
    desc: "Tree-sitter xác định ranh giới hàm và lớp. Hệ thống giữ lại khai báo và cấu hình liên quan để người đọc hiểu đoạn mã.",
    icon: (
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9">
        <polyline points="16 18 22 12 16 6" /><polyline points="8 6 2 12 8 18" />
      </svg>
    ),
  },
  {
    title: "Tìm theo ngữ nghĩa",
    tag: "BGE-M3",
    desc: "BGE-M3 biến yêu cầu tiếng Việt và mã nguồn thành vector để so sánh ngay cả khi tên hàm được viết bằng tiếng Anh.",
    icon: (
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9">
        <circle cx="11" cy="11" r="8" /><line x1="21" y1="21" x2="16.65" y2="16.65" />
      </svg>
    ),
  },
  {
    title: "Phân biệt từng thao tác",
    tag: "Bộ lọc công nghệ",
    desc: "Phân biệt rõ cài đặt REST server với gọi client, ký JWT với cấu hình JWT, tránh cộng điểm ảo khi repo chỉ khai báo thư viện.",
    icon: (
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9">
        <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" /><polyline points="9 12 11 14 15 10" />
      </svg>
    ),
  },
  {
    title: "Tái sử dụng chỉ mục và vector",
    tag: "Tốc độ lập chỉ mục",
    desc: "Dùng lại chỉ mục của cùng commit. Khi commit thay đổi, hệ thống dùng lại vector của đoạn có mã, header và cấu hình model giống nhau.",
    icon: (
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9">
        <ellipse cx="12" cy="5" rx="9" ry="3" /><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3" /><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5" />
      </svg>
    ),
  },
  {
    title: "Tìm liên kết GitHub trong CV",
    tag: "CV PDF",
    desc: "Đọc đồng thời lớp văn bản và liên kết ẩn dưới chữ “Portfolio / GitHub” bên trong CV PDF để tự điền hồ sơ và danh sách kho công khai.",
    icon: (
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9">
        <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" /><polyline points="14 2 14 8 20 8" />
      </svg>
    ),
  },
  {
    title: "Trích dẫn theo commit GitHub",
    tag: "Kiểm tra tại nguồn",
    desc: "Mỗi đoạn trích mở đúng tệp và khoảng dòng ở commit đã đánh giá, giúp người xem đối chiếu bằng chứng kể cả khi repo đã cập nhật.",
    icon: (
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9">
        <circle cx="12" cy="12" r="3" /><line x1="3" y1="12" x2="9" y2="12" /><line x1="15" y1="12" x2="21" y2="12" />
      </svg>
    ),
  },
];

const VERIFICATION_STEP_MS = 2400;
const WORKFLOW_STEP_MS = 2900;

export function Landing() {
  const [pathRoot, setPathRoot] = useState(null);
  const [mapRoot, setMapRoot] = useState(null);
  const [signedIn, setSignedIn] = useState(false);
  useEffect(() => {
    let active = true;
    async function refreshSession() {
      try {
        const response = await fetch("/api/v1/auth/me", { cache: "no-store" });
        if (active) setSignedIn(response.ok);
      } catch {
        if (active) setSignedIn(false);
      }
    }
    refreshSession();
    const refreshOnReturn = (event) => { if (event.persisted) refreshSession(); };
    window.addEventListener("pageshow", refreshOnReturn);
    return () => {
      active = false;
      window.removeEventListener("pageshow", refreshOnReturn);
    };
  }, []);
  const [scrolled, setScrolled] = useState(false);
  const [replaySignal, setReplaySignal] = useState(0);
  const verification = useAutoAdvance(VERIFICATION_STATES.length, VERIFICATION_STEP_MS, 1);
  const workflow = useAutoAdvance(WORKFLOW_STEPS.length, WORKFLOW_STEP_MS);
  const verifyIndex = verification.index;
  const workflowIndex = workflow.index;
  const pipeline = usePipeline();

  useEffect(() => {
    const links = Array.from(document.querySelectorAll(".nav-item"));
    const sections = links.map(link => document.querySelector(link.hash));
    function onScroll() {
      const current = sections.findIndex(section => {
        const { top, bottom } = section.getBoundingClientRect();
        return top <= innerHeight * .38 && bottom > innerHeight * .38;
      });
      links.forEach((link, i) => {
        if (i === current) link.setAttribute("aria-current", "location");
        else link.removeAttribute("aria-current");
      });
      setScrolled(window.scrollY > 12);
    }
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return undefined;
    if (typeof IntersectionObserver === "undefined") return undefined;
    const selector = ".section-intro, .verify-grid, .workflow-layout, .pipe-stage, .arch-accordion, .evi-showcase-grid, .final-cta-inner";
    const nodes = Array.from(document.querySelectorAll(selector));
    const io = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (!entry.isIntersecting) return;
        const el = entry.target;
        el.classList.remove("reveal-pending");
        el.classList.add("reveal-in");
        io.unobserve(el);
      });
    }, { threshold: 0.12, rootMargin: "0px 0px -6% 0px" });
    nodes.forEach((el) => {
      const rect = el.getBoundingClientRect();
      if (rect.bottom < 0) return;
      if (rect.top < window.innerHeight * 0.9) return;
      const siblings = el.parentElement ? Array.from(el.parentElement.children).filter((c) => c.classList.contains("tech-card")) : [];
      const idx = siblings.indexOf(el);
      if (idx > 0) el.style.setProperty("--reveal-delay", (idx % 3) * 90 + "ms");
      el.classList.add("reveal-pending");
      io.observe(el);
    });
    return () => io.disconnect();
  }, []);

  function jumpToDemo() {
    document.getElementById("hero-demo")?.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth", block: "center" });
    setReplaySignal((n) => n + 1);
  }

  function chooseVerificationTab(event, index) {
    const last = VERIFICATION_STATES.length - 1;
    const destinations = {
      ArrowUp: index === 0 ? last : index - 1,
      ArrowDown: index === last ? 0 : index + 1,
      Home: 0,
      End: last,
    };
    const next = destinations[event.key];
    if (typeof next !== "number") return;
    event.preventDefault();
    verification.select(next);
    event.currentTarget.parentElement.querySelectorAll('[role="tab"]')[next]?.focus();
  }

  const verifyState = VERIFICATION_STATES[verifyIndex];
  const activeStep = WORKFLOW_STEPS[workflowIndex];


  return (
    <>
      <a className="skip-link" href="#main">Chuyển tới nội dung chính</a>

      {/* 5.1 Sticky Adaptive Navigation */}
      <header className={"site-header" + (scrolled ? " is-scrolled" : "")}>
        <nav className="container nav-bar" aria-label="Điều hướng chính">
          <a className="brand" href="/">
            <BrandLogo size={36} />
            <BrandWordmark className="brand-wordmark brand-text" />
          </a>

          <div className="nav-links">
            <a className="nav-item" href="#verification">Tính năng</a>
            <a className="nav-item" href="#workflow">Quy trình</a>
            <a className="nav-item" href="#technology">Công nghệ</a>
            <a className="nav-item" href="#evi-assistant">Trợ lý Evi</a>
          </div>

          <div className="nav-actions">
            <SiteTheme />
            <a className="nav-cta" href="/workspace.html">
              <span>{signedIn ? "Vào làm việc" : "Đăng nhập"}</span>
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.3" aria-hidden="true">
                <path d="M7 17 17 7" /><path d="M7 7h10v10" />
              </svg>
            </a>
          </div>
        </nav>
      </header>

      <main id="main">
        {/* 5.2 Hero + 5.3 Rich Evidence Connection Network + 5.4 Dark-Code Interactive Product Demo */}
        <section className="hero-section" aria-labelledby="headline">
          <CommitLanes />


          <div className="container hero-inner">
            <div className="hero-copy">
              <div ref={setPathRoot} className="path-slot" aria-hidden="true"/>
              <h1 id="headline" data-enter="">
                <span>Từ yêu cầu JD</span>
                <span>đến dòng <em>code.</em></span>
              </h1>
              <p className="hero-lead hero-reveal" style={{ "--d": "180ms" }}>
                Đối chiếu kỹ năng trong mô tả công việc với mã nguồn trên GitHub. Mở đúng tệp, đúng dòng tại commit đã phân tích.
              </p>
              <div className="hero-cta-row hero-reveal" style={{ "--d": "160ms" }}>
                <a className="btn-primary" href="/workspace.html">
                  <span>Bắt đầu đối sánh</span>
                  <svg className="arrow" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <path d="M5 12h14" /><path d="m12 5 7 7-7 7" />
                  </svg>
                </a>
                <button type="button" className="btn-secondary" onClick={jumpToDemo}>
                  <svg width="16" height="16" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><path d="M4 2.8q0-1 1-.5l9 5.2q.8.5 0 1l-9 5.2q-1 .5-1-.5Z"/></svg> Xem demo
                </button>
              </div>
            </div>

            <div className="repo-map" aria-hidden="true" ref={setMapRoot} />
            <div className="hero-demo-wrap hero-reveal" style={{ "--d": "220ms" }}>
              <HeroDemo replaySignal={replaySignal} mapRoot={mapRoot} pathRoot={pathRoot} />
            </div>
          </div>
        </section>

        {/* 5.5 Technology Strip */}
        <TechMarquee />

        {/* 5.6 Interactive Visual Comparison — High-Contrast Dark Code Editor */}
        <section className="section section-atmospheric" id="verification" aria-labelledby="verify-heading">
          <div className="container">
            <header className="section-intro">
              <EvidenceLens index={verifyIndex}/>
              <h2 id="verify-heading">Có thư viện JWT. Mã ký token ở đâu?</h2>
              <p>Chọn từng ví dụ để xem đoạn mã nào thực sự cho thấy thao tác ký token.</p>
            </header>

            <div className="verify-grid" {...verification.containerProps}>
              <div className="evidence-browser">
                <div className="browser-heading">
                  <span>Đối chiếu JWT</span>
                  <span aria-hidden="true">0{verifyIndex + 1} / 03</span>
                </div>
                <div className="verify-selector" role="tablist" aria-label="Chọn mức độ bằng chứng" aria-orientation="vertical">
                  {VERIFICATION_STATES.map((item, i) => (
                    <button
                      key={item.id}
                      type="button"
                      role="tab"
                      id={"verify-tab-" + item.id}
                      aria-controls="verify-panel"
                      tabIndex={i === verifyIndex ? 0 : -1}
                      className={"verify-tab verify-tab--" + item.tone + (i === verifyIndex ? " is-active" : "")}
                      aria-selected={i === verifyIndex}
                      onClick={() => verification.select(i)}
                      onKeyDown={(event) => chooseVerificationTab(event, i)}
                    >
                      <span className="verify-tab-icon" aria-hidden="true">
                        {item.tone === "success" && (
                          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"><polyline points="20 6 9 17 4 12" /></svg>
                        )}
                        {item.tone === "partial" && (
                          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4"><circle cx="12" cy="12" r="8.5" /><path d="M12 3.5A8.5 8.5 0 0 1 12 20.5Z" fill="currentColor" stroke="none" /></svg>
                        )}
                        {item.tone === "missing" && (
                          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4"><circle cx="12" cy="12" r="8.5" /></svg>
                        )}
                      </span>
                      <span className="verify-tab-copy">
                        <strong>{item.label}</strong>
                        <span className="verify-tab-meta">
                          <code>{item.hint.split(" · ")[0]}</code>
                          <em>{item.hint.split(" · ")[1]}</em>
                        </span>
                      </span>
                      <svg className="verify-tab-chev" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m9 6 6 6-6 6" /></svg>
                    </button>
                  ))}
                </div>
                {!verification.reducedMotion && (
                  <button type="button" className="demo-playback" data-auto={verification.auto} onClick={verification.toggle}>
                    {verification.auto ? "Tạm dừng ví dụ" : "Tự động chuyển ví dụ"}
                  </button>
                )}
              </div>

              <div className="verify-panel" key={verifyState.id} id="verify-panel" role="tabpanel"
                tabIndex={0} aria-labelledby={"verify-tab-" + verifyState.id}>
                <div className="verify-code-box">
                  <div className="verify-code-head">
                    <span className="verify-file-label">
                      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
                        <polyline points="16 18 22 12 16 6" /><polyline points="8 6 2 12 8 18" />
                      </svg>
                      {verifyState.file}
                    </span>
                    <code>{verifyState.lines}</code>
                  </div>
                  {verifyState.code ? (
                    <pre className="verify-code-pre"><code>
                      {verifyState.code.map((row, i) => (
                        <span key={row.ln} style={{ "--row": i }} className={"verify-code-line" + (row.hl ? " is-hl" : "")}>
                          <span className="demo-ln">{row.ln}</span>
                          <span>
                            {row.tokens.map((tok, ti) =>
                              tok.t ? <span key={ti} className={"tok-" + tok.t}>{tok.v}</span> : tok.v
                            )}
                          </span>
                        </span>
                      ))}
                    </code></pre>
                  ) : (
                    <div className="verify-code-empty">
                      <span>// Không có đoạn mã khớp trong các tệp đã lập chỉ mục</span>
                    </div>
                  )}
                </div>

                <div className={"verify-conclusion verify-conclusion--" + verifyState.tone}>
                  <span className={"verify-verdict-dot verify-dot--" + verifyState.tone} aria-hidden="true" />
                  <div>
                    <strong>{verifyState.verdictTitle}</strong>
                    <p>{verifyState.verdictBody}</p>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* 5.7 Interactive Workflow — Animated Progress Rail + Rich Dark/Light Preview Stage */}
        <section className="section" id="workflow" aria-labelledby="workflow-heading">
          <div className="container">
            <header className="section-intro">
              <h2 id="workflow-heading">Bốn bước đối sánh hồ sơ</h2>
              <p>Xem ví dụ một vị trí Java từ lúc nhập JD đến khi mở mã nguồn.</p>
            </header>

            <div
              className="workflow-layout"
              {...workflow.containerProps}
            >
              <div className="wf-stepper-wrap">
                <ol className="wf-stepper">
                  {WORKFLOW_STEPS.map((step, i) => {
                    const active = i === workflowIndex;
                    return (
                      <li key={step.id}>
                        <button
                          type="button"
                          className={"wf-step-btn" + (active ? " is-active" : "")}
                          aria-current={active ? "step" : undefined}
                          onClick={() => workflow.select(i)}
                        >
                          <span className="wf-step-copy">
                            <strong>
                              <span className="wf-step-num" aria-hidden="true">{step.num}</span>
                              {step.title}
                            </strong>
                          </span>
                          {active && workflow.running && (
                            <span key={workflow.cycle} className="wf-step-timer" style={{ "--wf-ms": WORKFLOW_STEP_MS + "ms" }} aria-hidden="true" />
                          )}
                        </button>
                      </li>
                    );
                  })}
                </ol>
              </div>
              <div className="workflow-caption">
                <StepStack index={workflowIndex}/>
                <div key={activeStep.id}>
                  <h3>{activeStep.icon} {activeStep.title}</h3>
                  <p>{activeStep.desc}</p>
                </div>
                {!workflow.reducedMotion && (
                  <button type="button" className="demo-playback" data-auto={workflow.auto} onClick={workflow.toggle}>
                    {workflow.auto ? "Tạm dừng các bước" : "Tự động chuyển bước"}
                  </button>
                )}
              </div>

              <div className="wf-stage" aria-live={workflow.running ? "off" : "polite"}>
                <WorkflowStage key={workflow.cycle} stepId={activeStep.id} visible={workflow.visible} />
              </div>
            </div>
          </div>
        </section>

        {/* 5.8 Interactive Animated Pipeline + 6 Real Engineering Highlights */}
        <section className="section section-atmospheric" id="technology" aria-labelledby="tech-heading">
          <div className="container">
            <header className="section-intro">
              <CodeTree index={pipeline.index}/>
              <h2 id="tech-heading">Tìm bằng chứng trong mã nguồn</h2>
              <p>Yêu cầu trong JD: “Phát hành JWT khi người dùng đăng nhập”.</p>
            </header>

            <Pipeline player={pipeline} />

            <details className="arch-accordion">
              <summary>
                <span>Xem công nghệ và kiến trúc hệ thống</span>
                <svg className="arch-chev" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
                  <path d="m6 9 6 6 6-6" />
                </svg>
              </summary>
            <div className="tech-cards-grid">
              {TECH_HIGHLIGHTS.map((item) => (
                <article className="tech-card" key={item.title}>
                  <div className="tech-card-top">
                    <span className="tech-card-icon" aria-hidden="true">{item.icon}</span>
                    <span className="tech-card-tag">{item.tag}</span>
                  </div>
                  <h3>{item.title}</h3>
                  <p>{item.desc}</p>
                </article>
              ))}
            </div>

              <div className="arch-details-grid">
                <div>
                  <strong>Spring Boot 3 (Java 17)</strong>
                  <p>Điều phối vòng đời JD, phê duyệt tiêu chí chấm điểm, tiếp nhận CV PDF và cung cấp API chuẩn OpenAPI kèm metric Actuator.</p>
                </div>
                <div>
                  <strong>FastAPI · Celery · Redis</strong>
                  <p>Hàng đợi bất đồng bộ tách tác vụ tải snapshot GitHub, lập chỉ mục AST và chấm điểm sang worker nền có theo dõi phần trăm.</p>
                </div>
                <div>
                  <strong>Tree-sitter · BGE-M3 (Ollama)</strong>
                  <p>Phân tích cú pháp đa ngôn ngữ, gán nhãn hành vi framework và nhúng vector 1024 chiều để tìm các đoạn mã liên quan.</p>
                </div>
                <div>
                  <strong>PostgreSQL 16 · pgvector · Prometheus</strong>
                  <p>Lưu vector, nhãn và dữ liệu trích dẫn theo commit. Có thể bật Prometheus và Grafana để theo dõi vận hành.</p>
                </div>
              </div>
            </details>
          </div>
        </section>

        {/* Evi 3D Interactive Showcase */}
        <EviShowcase />

        {/* 5.9 Final CTA */}
        <section className="final-cta" aria-labelledby="cta-heading">
          <CommitLanes />

          <div className="container final-cta-inner">
            <h2 id="cta-heading">Khám phá kỹ năng từ mã nguồn.</h2>
            <a className="btn-primary btn-primary--lg" href="/workspace.html">
              <span>Bắt đầu đối sánh</span>
              <svg className="arrow" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M5 12h14" /><path d="m12 5 7 7-7 7" />
              </svg>
            </a>
          </div>
        </section>
      </main>

      <footer className="site-footer">
        <div className="container footer-inner">
          <div className="footer-brand">
            <BrandLogo size={28} />
            <BrandWordmark />
          </div>
          <div className="footer-links">
            <a href="#workflow">Quy trình</a>
            <a href="#technology">Công nghệ</a>
            <a href="#evi-assistant">Trợ lý Evi</a>
            <a href="/swagger-ui.html">OpenAPI</a>
            <a href="/workspace.html">Không gian làm việc</a>
          </div>
        </div>
      </footer>
    </>
  );
}
