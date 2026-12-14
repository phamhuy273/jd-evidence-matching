import { SourcePath } from "./SectionArt.jsx";
import { createPortal } from "react-dom";
import { TraceField } from "./TraceField.jsx";
import { useEffect, useRef, useState } from "react";

const SCENARIOS = [
  {
    id: "spring",
    label: "Spring Boot",
    jdBefore: "Phát hành ",
    jdHighlight1: "JWT",
    jdMid: " ký số khi người dùng ",
    jdHighlight2: "đăng nhập",
    jdAfter: " vào hệ thống.",
    file: "JwtService.java",
    path: "src/main/java/com/acme/auth/JwtService.java",
    lines: "L16–19",

    verdictSub: "Hàm generateToken ký JWT bằng signWith().",
    code: [
      { ln: 14, tokens: [{ t: "ann", v: "@Service" }] },
      { ln: 15, tokens: [{ t: "kw", v: "public class " }, { t: "", v: "JwtService {" }] },
      { ln: 16, hl: true, tokens: [{ t: "", v: "  " }, { t: "kw", v: "public " }, { t: "", v: "String generateToken(UserDetails user) {" }] },
      { ln: 17, hl: true, tokens: [{ t: "", v: "    " }, { t: "kw", v: "return " }, { t: "", v: "Jwts.builder().subject(user.getUsername())" }] },
      { ln: 18, hl: true, tokens: [{ t: "", v: "      .signWith(signingKey)" }] },
      { ln: 19, hl: true, tokens: [{ t: "", v: "      .compact();" }] },
      { ln: 20, tokens: [{ t: "", v: "  }" }] },
      { ln: 21, tokens: [{ t: "", v: "}" }] },
    ],
  },
  {
    id: "nestjs",
    label: "NestJS",
    jdBefore: "Xây dựng ",
    jdHighlight1: "REST API",
    jdMid: " tiếp nhận yêu cầu ",
    jdHighlight2: "tạo đơn hàng",
    jdAfter: " bằng NestJS.",
    file: "orders.controller.ts",
    path: "src/orders/orders.controller.ts",
    lines: "L11–18",

    verdictSub: "Hàm create nhận đơn hàng qua POST /orders.",
    code: [
      { ln: 11, hl: true, tokens: [{ t: "ann", v: "@Controller" }, { t: "", v: "(" }, { t: "str", v: "'orders'" }, { t: "", v: ")" }] },
      { ln: 12, tokens: [{ t: "kw", v: "export class " }, { t: "", v: "OrdersController {" }] },
      { ln: 13, tokens: [{ t: "", v: "  " }, { t: "kw", v: "constructor" }, { t: "", v: "(" }, { t: "kw", v: "private readonly " }, { t: "", v: "orders: OrdersService) {}" }] },
      { ln: 14, tokens: [{ t: "", v: "" }] },
      { ln: 15, hl: true, tokens: [{ t: "", v: "  " }, { t: "ann", v: "@Post" }, { t: "", v: "()" }] },
      { ln: 16, hl: true, tokens: [{ t: "", v: "  create(" }, { t: "ann", v: "@Body" }, { t: "", v: "() dto: CreateOrderDto) {" }] },
      { ln: 17, hl: true, tokens: [{ t: "", v: "    " }, { t: "kw", v: "return this" }, { t: "", v: ".orders.create(dto);" }] },
      { ln: 18, hl: true, tokens: [{ t: "", v: "  }" }] },
    ],
  },
  {
    id: "postgres",
    label: "PostgreSQL",
    jdBefore: "Chèn dữ liệu ",
    jdHighlight1: "PostgreSQL",
    jdMid: " an toàn, ",
    jdHighlight2: "bỏ qua bản ghi trùng",
    jdAfter: " khóa.",
    file: "upsert_order.sql",
    path: "db/queries/upsert_order.sql",
    lines: "L4–9",

    verdictSub: "ON CONFLICT DO NOTHING bỏ qua bản ghi trùng.",
    code: [
      { ln: 4, hl: true, tokens: [{ t: "kw", v: "INSERT INTO " }, { t: "", v: "orders (order_code, customer_id, total_amount)" }] },
      { ln: 5, hl: true, tokens: [{ t: "kw", v: "VALUES " }, { t: "", v: "($1, $2, $3)" }] },
      { ln: 6, hl: true, tokens: [{ t: "kw", v: "ON CONFLICT " }, { t: "", v: "(order_code)" }] },
      { ln: 7, hl: true, tokens: [{ t: "kw", v: "DO NOTHING" }, { t: "", v: ";" }] },
      { ln: 8, tokens: [{ t: "", v: "" }] },
      { ln: 9, tokens: [{ t: "cmt", v: "-- Đảm bảo idempotent khi worker chạy lại" }] },
    ],
  },
];

const STEPS = [370, 420, 470, 540, 3300];
const captions = ["Đọc yêu cầu trong JD", "Xác định thao tác", "Tìm mã nguồn liên quan", "Đối chiếu các dòng mã"];

export function HeroDemo({ replaySignal, mapRoot, pathRoot }) {
  const [index, setIndex] = useState(0);
  const [autoPlay, setAutoPlay] = useState(true);
  const [paused, setPaused] = useState(false);
  const [phase, setPhase] = useState(0);
  const [runKey, setRunKey] = useState(0);
  const [visible, setVisible] = useState(false);
  const [reduced, setReduced] = useState(false);
  const frame = useRef(null);

  useEffect(() => {
    const motion = matchMedia("(prefers-reduced-motion: reduce)");
    let onScreen = true;
    const sync = () => {
      setVisible(onScreen && !document.hidden);
      setReduced(motion.matches);
      if (motion.matches) setPhase(4);
    };
    const observer = new IntersectionObserver(([entry]) => { onScreen = entry.isIntersecting; sync(); });
    observer.observe(frame.current);
    motion.addEventListener("change", sync);
    document.addEventListener("visibilitychange", sync);
    sync();
    return () => {
      observer.disconnect();
      motion.removeEventListener("change", sync);
      document.removeEventListener("visibilitychange", sync);
    };
  }, []);

  useEffect(() => {
    if (replaySignal) {
      setPaused(false);
      setPhase(reduced ? 4 : 0);
      setRunKey(k => k + 1);
    }
  }, [replaySignal, reduced]);

  useEffect(() => {
    if (!visible || paused || reduced || (phase === 4 && !autoPlay)) return;
    const timer = setTimeout(() => {
      if (phase === 4) {
        setIndex(i => (i + 1) % SCENARIOS.length);
        setPhase(0);
      } else setPhase(phase + 1);
    }, STEPS[phase]);
    return () => clearTimeout(timer);
  }, [phase, autoPlay, paused, visible, reduced, runKey]);

  const scenario = SCENARIOS[index];
  const stopped = paused || (!autoPlay && phase === 4);

  function selectScenario(nextIndex) {
    setAutoPlay(false);
    setPaused(false);
    setIndex(nextIndex);
    setPhase(reduced ? 4 : 0);
    setRunKey((k) => k + 1);
  }

  function handleReplay() {
    setPaused(false);
    setPhase(reduced ? 4 : 0);
    setRunKey((k) => k + 1);
  }

  function togglePause() {
    if (!autoPlay && phase === 4) {
      setAutoPlay(true);
      setPaused(false);
      return;
    }
    setPaused((prev) => !prev);
  }

  return (
    <div id="hero-demo" ref={frame} className="hero-demo-frame" data-running={visible && !paused && !reduced}>
      {pathRoot && createPortal(<SourcePath path={scenario.path}/>, pathRoot)}
      {mapRoot && createPortal(
        <TraceField scenario={scenario} phase={phase} running={visible && !paused && !reduced} />, mapRoot
      )}
      <div className="hero-demo-bar">
        <div className="hero-demo-tabs" role="group" aria-label="Chọn ví dụ đối sánh">
          {SCENARIOS.map((item, i) => (
            <button
              key={item.id}
              type="button"

              className={"hero-demo-tab" + (i === index ? " is-active" : "")}
              aria-pressed={i === index}
              onClick={() => selectScenario(i)}
            >
              {item.label}
            </button>
          ))}
        </div>

        <div className="hero-demo-controls">
          
          <button
            type="button"
            className="demo-ctrl-btn"
            onClick={togglePause}
            aria-label={stopped ? "Tiếp tục chạy demo" : "Tạm dừng demo"}
            title={stopped ? "Tiếp tục" : "Tạm dừng"}
          >
            {stopped ? (
              <svg width="13" height="13" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><polygon points="6 4 20 12 6 20 6 4" /></svg>
            ) : (
              <svg width="13" height="13" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><rect x="6" y="4" width="4" height="16" rx="1" /><rect x="14" y="4" width="4" height="16" rx="1" /></svg>
            )}
          </button>
          <button
            type="button"
            className="demo-ctrl-btn"
            onClick={handleReplay}
            aria-label="Chạy lại demo"
            title="Chạy lại"
          >
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M3 12a9 9 0 1 0 3-6.7L3 8" /><polyline points="3 3 3 8 8 8" />
            </svg>
          </button>
        </div>
      </div>

      <div className="hero-demo-stage" data-phase={phase}>
        {/* JD requirement */}
        <div className="demo-jd-pane">
          <span className="demo-pane-label">Ví dụ yêu cầu trong JD</span>
          <p className="demo-jd-quote" key={scenario.id + "-" + runKey}>
            {scenario.jdBefore}
            <mark className={"demo-kw" + (phase >= 1 ? " is-lit" : "")}>{scenario.jdHighlight1}</mark>
            {scenario.jdMid}
            <mark className={"demo-kw" + (phase >= 1 ? " is-lit" : "")}>{scenario.jdHighlight2}</mark>
            {scenario.jdAfter}
          </p>

        </div>
        <div className="trace-meter" aria-hidden="true"><i style={{ transform: "scaleX(" + (phase+1)/5 + ")" }}/></div>
        <div className="demo-code-pane">
          <div className="demo-code-head">
            <div className="demo-file-info" title={scenario.path}>
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
                <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
                <polyline points="14 2 14 8 20 8" />
              </svg>
              <span className="demo-filename">{scenario.file}</span>
            </div>
            <span className="demo-lines-range">{scenario.lines}</span>
          </div>

          <pre key={scenario.id + runKey} className="demo-code-pre" aria-label={`Đoạn mã minh họa ${scenario.file}`}><code>
            {scenario.code.map((row, i) => (
              <span
                key={row.ln} style={{ "--row": i }}
                className={"demo-code-row" + (row.hl && phase >= 3 ? " is-hl" : "")}
              >
                <span className="demo-ln">{row.ln}</span>
                <span className="demo-code-text">
                  {row.tokens.map((tok, ti) =>
                    tok.t ? <span key={ti} className={"tok-" + tok.t}>{tok.v}</span> : tok.v
                  )}
                </span>
              </span>
            ))}
          </code></pre>

          <div className="demo-code-foot">
            <span className="demo-foot-path">{scenario.path}</span>
            <a className="demo-foot-cta" href="/workspace.html">
              <span>Thử với repo của bạn</span>
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" aria-hidden="true">
                <path d="M7 17 17 7" /><path d="M7 7h10v10" />
              </svg>
            </a>
          </div>
        </div>
        <div className="trace-status" data-complete={phase === 4}>
          <span key={phase}>
            {phase === 4 ? <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><circle cx="12" cy="12" r="10"/><path d="m7 12 3 3 7-7"/></svg> : <i aria-hidden="true"/>}
            {phase === 4 ? scenario.verdictSub : captions[phase]}
          </span>
        </div>
      </div>
    </div>
  );
}
