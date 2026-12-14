import { useEffect, useRef } from "react";
import "../styles/signal-backdrop.css";

const PAIRS = [
  { left: "JWT", right: "JwtService.java", ly: 0.16, ry: 0.15, phase: 0.02, speed: 0.072, color: "blue" },
  { left: "REST API", right: "orders.controller.ts", ly: 0.30, ry: 0.28, phase: 0.28, speed: 0.064, color: "cyan" },
  { left: "PostgreSQL", right: "upsert_order.sql", ly: 0.46, ry: 0.43, phase: 0.56, speed: 0.068, color: "blue" },
  { left: "Spring Boot", right: "SecurityConfig.java", ly: 0.62, ry: 0.58, phase: 0.81, speed: 0.058, color: "cyan" },
  { left: "NestJS", right: "app.module.ts", ly: 0.76, ry: 0.73, phase: 0.15, speed: 0.062, color: "blue" },
  { left: "Docker", right: "Dockerfile", ly: 0.88, ry: 0.86, phase: 0.44, speed: 0.055, color: "cyan" },
];

const GLYPHS = [
  { text: "{}", x: 0.03, y: 0.09, drift: 0.42 },
  { text: "@Post", x: 0.92, y: 0.09, drift: 0.55 },
  { text: "AST", x: 0.12, y: 0.38, drift: 0.48 },
  { text: "1024d", x: 0.85, y: 0.36, drift: 0.52 },
  { text: "=>", x: 0.04, y: 0.55, drift: 0.44 },
  { text: "SHA", x: 0.93, y: 0.52, drift: 0.46 },
  { text: "HNSW", x: 0.11, y: 0.82, drift: 0.5 },
  { text: "</>", x: 0.88, y: 0.79, drift: 0.38 },
];

function cubicPoint(p0, p1, p2, p3, t) {
  const u = 1 - t;
  const tt = t * t;
  const uu = u * u;
  return {
    x: uu * u * p0.x + 3 * uu * t * p1.x + 3 * u * tt * p2.x + tt * t * p3.x,
    y: uu * u * p0.y + 3 * uu * t * p1.y + 3 * u * tt * p2.y + tt * t * p3.y,
  };
}

export function SignalBackdrop({ variant = "workspace" }) {
  const containerRef = useRef(null);
  const canvasRef = useRef(null);

  useEffect(() => {
    if (variant === "workspace") return;
    const container = containerRef.current;
    const canvas = canvasRef.current;
    if (!container || !canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const isCta = variant === "cta";
    let width = 0;
    let height = 0;
    let rafId = 0;
    let visible = true;
    const pointer = { x: -9999, y: -9999, nx: 0, ny: 0, sx: 0, sy: 0 };
    let lastTime = performance.now();
    let elapsed = 0;

    function resize() {
      const rect = container.getBoundingClientRect();
      width = Math.max(1, Math.floor(rect.width));
      height = Math.max(1, Math.floor(rect.height));
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      canvas.style.width = width + "px";
      canvas.style.height = height + "px";
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }

    function readPalette() {
      const dark = document.documentElement.dataset.theme === "dark";
      return dark
        ? {
            gridCross: "rgba(96, 165, 250, 0.14)",
            line: "rgba(96, 165, 250, 0.22)",
            lineHot: "rgba(56, 189, 248, 0.5)",
            nodeFill: "#0e1628",
            nodeStroke: "rgba(96, 165, 250, 0.58)",
            blueCore: "#60a5fa",
            cyanCore: "#38bdf8",
            emerald: "#34d399",
            labelBg: "rgba(15, 23, 42, 0.88)",
            labelBorder: "rgba(96, 165, 250, 0.34)",
            labelText: "rgba(226, 232, 240, 0.86)",
            labelActive: "#7dd3fc",
            glyph: "rgba(148, 163, 184, 0.16)",
            spot: "rgba(56, 189, 248, 0.14)",
          }
        : {
            gridCross: "rgba(37, 99, 235, 0.14)",
            line: "rgba(37, 99, 235, 0.17)",
            lineHot: "rgba(14, 165, 233, 0.44)",
            nodeFill: "#ffffff",
            nodeStroke: "rgba(37, 99, 235, 0.46)",
            blueCore: "#2563eb",
            cyanCore: "#0ea5e9",
            emerald: "#059669",
            labelBg: "rgba(255, 255, 255, 0.92)",
            labelBorder: "rgba(191, 219, 254, 0.95)",
            labelText: "rgba(51, 65, 85, 0.92)",
            labelActive: "#1d4ed8",
            glyph: "rgba(37, 99, 235, 0.14)",
            spot: "rgba(14, 165, 233, 0.11)",
          };
    }

    function drawPill(x, y, text, align, active, palette) {
      ctx.font = '500 11.5px "JetBrains Mono", ui-monospace, monospace';
      const padX = 9;
      const metrics = ctx.measureText(text);
      const w = metrics.width + padX * 2;
      const h = 24;
      const bx = align === "left" ? x + 13 : x - w - 13;
      const by = y - h / 2;

      ctx.save();
      ctx.beginPath();
      ctx.roundRect(bx, by, w, h, 7);
      ctx.fillStyle = palette.labelBg;
      ctx.fill();
      ctx.lineWidth = active ? 1.35 : 1;
      ctx.strokeStyle = active ? palette.blueCore : palette.labelBorder;
      ctx.stroke();

      ctx.fillStyle = active ? palette.labelActive : palette.labelText;
      ctx.textBaseline = "middle";
      ctx.fillText(text, bx + padX, y + 0.5);
      ctx.restore();
    }

    function render(now) {
      const dt = Math.min(0.05, (now - lastTime) / 1000);
      lastTime = now;
      if (!reducedMotion) elapsed += dt;

      pointer.sx += (pointer.nx * 8 - pointer.sx) * 0.06;
      pointer.sy += (pointer.ny * 6 - pointer.sy) * 0.06;

      ctx.clearRect(0, 0, width, height);
      const palette = readPalette();
      const compact = width < 960;
      const mobile = width < 640;
      const activePairs = isCta ? PAIRS.slice(0, 4) : mobile ? PAIRS.slice(0, 3) : PAIRS;
      const alphaScale = isCta ? 0.72 : mobile ? 0.62 : 1;

      ctx.save();
      ctx.globalAlpha = alphaScale;

      // Cursor interactive soft radial spotlight on grid
      if (pointer.x > -1000 && !mobile) {
        const spot = ctx.createRadialGradient(pointer.x, pointer.y, 0, pointer.x, pointer.y, 240);
        spot.addColorStop(0, palette.spot);
        spot.addColorStop(1, "rgba(14, 165, 233, 0)");
        ctx.fillStyle = spot;
        ctx.fillRect(pointer.x - 240, pointer.y - 240, 480, 480);
      }

      // Precision coordinate crosshairs (+) along subtle architectural grid intersections
      if (!mobile) {
        const step = 112;
        ctx.strokeStyle = palette.gridCross;
        ctx.lineWidth = 1;
        for (let x = step; x < width; x += step) {
          for (let y = step; y < height; y += step) {
            // Keep center headline zone extra airy
            if (!isCta && x > width * 0.28 && x < width * 0.72 && y < height * 0.42) continue;
            ctx.beginPath();
            ctx.moveTo(x - 3.5, y);
            ctx.lineTo(x + 3.5, y);
            ctx.moveTo(x, y - 3.5);
            ctx.lineTo(x, y + 3.5);
            ctx.stroke();
          }
        }
      }

      // Subtle drifting syntax glyphs strictly on margins
      if (!mobile) {
        ctx.font = '600 12px "JetBrains Mono", ui-monospace, monospace';
        ctx.fillStyle = palette.glyph;
        for (const g of GLYPHS) {
          const gx = g.x * width + pointer.sx * 0.8;
          const gy = g.y * height + Math.sin(elapsed * g.drift + g.x * 12) * 7 + pointer.sy * 0.8;
          ctx.fillText(g.text, gx, gy);
        }
      }

      // Convergence focus sits toward lower-center behind product demo
      const hubY = isCta ? height * 0.54 : height * 0.70;
      const relayLeft = { x: width * 0.26 + pointer.sx * 0.5, y: hubY * 0.78 + pointer.sy * 0.4 };
      const relayRight = { x: width * 0.74 + pointer.sx * 0.5, y: hubY * 0.78 + pointer.sy * 0.4 };

      activePairs.forEach((pair, idx) => {
        const marginX = compact ? 16 : Math.min(72, width * 0.048);
        const startX = marginX + pointer.sx;
        const endX = width - marginX + pointer.sx;
        const wave = Math.sin(elapsed * 0.52 + idx * 1.15) * 6;
        const startY = pair.ly * height + wave + pointer.sy;
        const endY = pair.ry * height - wave * 0.75 + pointer.sy;

        const p0 = { x: startX, y: startY };
        const p3 = { x: endX, y: endY };
        const p1 = { x: relayLeft.x, y: startY * 0.42 + hubY * 0.58 };
        const p2 = { x: relayRight.x, y: endY * 0.42 + hubY * 0.58 };

        const mid = cubicPoint(p0, p1, p2, p3, 0.5);
        const dist = Math.min(
          Math.hypot(pointer.x - p0.x, pointer.y - p0.y),
          Math.hypot(pointer.x - p3.x, pointer.y - p3.y),
          Math.hypot(pointer.x - mid.x, pointer.y - mid.y)
        );
        const hoverBoost = dist < 190 ? 1 - dist / 190 : 0;
        const coreColor = pair.color === "cyan" ? palette.cyanCore : palette.blueCore;

        // Draw primary bezier evidence conduit
        ctx.beginPath();
        ctx.moveTo(p0.x, p0.y);
        ctx.bezierCurveTo(p1.x, p1.y, p2.x, p2.y, p3.x, p3.y);
        ctx.strokeStyle = hoverBoost > 0.18 ? palette.lineHot : palette.line;
        ctx.lineWidth = hoverBoost > 0.18 ? 1.7 : 1.15;
        ctx.stroke();

        // Dual traveling comet pulses along the curve
        const progress = (pair.phase + elapsed * pair.speed) % 1;
        if (!reducedMotion) {
          const tailLen = 0.11;
          const tailPt = cubicPoint(p0, p1, p2, p3, Math.max(0, progress - tailLen));
          const pulsePt = cubicPoint(p0, p1, p2, p3, progress);
          const grad = ctx.createLinearGradient(tailPt.x, tailPt.y, pulsePt.x, pulsePt.y);
          grad.addColorStop(0, "rgba(37, 99, 235, 0)");
          grad.addColorStop(0.65, pair.color === "cyan" ? "rgba(14, 165, 233, 0.55)" : "rgba(37, 99, 235, 0.55)");
          grad.addColorStop(1, coreColor);

          ctx.beginPath();
          ctx.moveTo(tailPt.x, tailPt.y);
          ctx.lineTo(pulsePt.x, pulsePt.y);
          ctx.strokeStyle = grad;
          ctx.lineWidth = 2.6;
          ctx.lineCap = "round";
          ctx.stroke();

          // Soft halo around comet head
          const glow = ctx.createRadialGradient(pulsePt.x, pulsePt.y, 0, pulsePt.x, pulsePt.y, 12);
          glow.addColorStop(0, pair.color === "cyan" ? "rgba(14, 165, 233, 0.45)" : "rgba(37, 99, 235, 0.42)");
          glow.addColorStop(1, "rgba(14, 165, 233, 0)");
          ctx.fillStyle = glow;
          ctx.beginPath();
          ctx.arc(pulsePt.x, pulsePt.y, 12, 0, Math.PI * 2);
          ctx.fill();

          ctx.beginPath();
          ctx.arc(pulsePt.x, pulsePt.y, 3.1, 0, Math.PI * 2);
          ctx.fillStyle = coreColor;
          ctx.fill();
        }

        const arriving = progress > 0.86 ? (progress - 0.86) / 0.14 : progress < 0.08 ? 1 - progress / 0.08 : 0;
        const leftHot = progress < 0.14 || hoverBoost > 0.3;
        const rightHot = arriving > 0.12 || hoverBoost > 0.3;

        // Draw Left (JD) & Right (Source file) anchor nodes + arrival verification ripple
        [
          { pt: p0, hot: leftHot, ring: 0, verified: false },
          { pt: p3, hot: rightHot, ring: arriving, verified: arriving > 0.12 },
        ].forEach(({ pt, hot, ring, verified }) => {
          if (ring > 0.04 && !reducedMotion) {
            ctx.beginPath();
            ctx.arc(pt.x, pt.y, 6 + ring * 14, 0, Math.PI * 2);
            ctx.strokeStyle = `rgba(5, 150, 105, ${(1 - ring) * 0.5})`;
            ctx.lineWidth = 1.4;
            ctx.stroke();
          }
          ctx.beginPath();
          ctx.arc(pt.x, pt.y, hot ? 4.8 : 3.6, 0, Math.PI * 2);
          ctx.fillStyle = palette.nodeFill;
          ctx.fill();
          ctx.lineWidth = 1.8;
          ctx.strokeStyle = verified ? palette.emerald : hot ? coreColor : palette.nodeStroke;
          ctx.stroke();
        });

        if (!compact && !isCta && idx < 5) {
          drawPill(p0.x, p0.y, pair.left, "left", leftHot, palette);
          drawPill(p3.x, p3.y, pair.right, "right", rightHot, palette);
        }
      });

      ctx.restore();
      if (!reducedMotion && visible && !document.hidden) {
        rafId = requestAnimationFrame(render);
      }
    }

    function start() {
      cancelAnimationFrame(rafId);
      lastTime = performance.now();
      render(lastTime);
    }

    function handleMove(e) {
      const rect = container.getBoundingClientRect();
      pointer.x = e.clientX - rect.left;
      pointer.y = e.clientY - rect.top;
      pointer.nx = ((e.clientX - rect.left) / Math.max(1, rect.width) - 0.5) * 2;
      pointer.ny = ((e.clientY - rect.top) / Math.max(1, rect.height) - 0.5) * 2;
    }

    function handleLeave() {
      pointer.x = -9999;
      pointer.y = -9999;
      pointer.nx = 0;
      pointer.ny = 0;
    }

    function handleVisibility() {
      if (document.hidden) cancelAnimationFrame(rafId);
      else if (visible) start();
    }

    resize();
    const ro = new ResizeObserver(() => { resize(); if (reducedMotion) render(performance.now()); });
    ro.observe(container);

    const io = new IntersectionObserver((entries) => {
      visible = entries[0]?.isIntersecting ?? true;
      if (visible && !document.hidden) start();
      else cancelAnimationFrame(rafId);
    }, { threshold: 0.01 });
    io.observe(container);

    window.addEventListener("pointermove", handleMove, { passive: true });
    window.addEventListener("pointerleave", handleLeave, { passive: true });
    document.addEventListener("visibilitychange", handleVisibility);

    start();

    return () => {
      cancelAnimationFrame(rafId);
      ro.disconnect();
      io.disconnect();
      window.removeEventListener("pointermove", handleMove);
      window.removeEventListener("pointerleave", handleLeave);
      document.removeEventListener("visibilitychange", handleVisibility);
    };
  }, [variant]);

  if (variant === "workspace") {
    return <div className="signal-backdrop signal-backdrop--workspace" aria-hidden="true" />;
  }

  return (
    <div ref={containerRef} className={"signal-backdrop signal-backdrop--" + variant} aria-hidden="true">
      <div className="signal-dot-grid" />
      <div className="signal-mesh signal-mesh--left" />
      <div className="signal-mesh signal-mesh--right" />
      <div className="signal-mesh signal-mesh--center" />
      <canvas ref={canvasRef} className="signal-network-canvas" />
      <div className="signal-headline-clear" />
    </div>
  );
}
