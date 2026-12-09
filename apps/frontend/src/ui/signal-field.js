const TAU = 2 * Math.PI;

const palettes = {
  light: ["#3265d4", "#1a51cf", "#1672c2", "#0e879b", "#bd602f"],
  dark: ["#779cff", "#5b87ff", "#68baff", "#54d5de", "#ffb06b"],
};

function spectrum(context, width, height, colors) {
  const gradient = context.createLinearGradient(0, height * 0.82, width, height * 0.2);
  const stops = [0, 0.29, 0.57, 0.79, 1];
  colors.forEach((color, index) => gradient.addColorStop(stops[index], color));
  return gradient;
}

function makeRibbon(width, height, time, pointer, workspace) {
  const narrow = width <= 640;
  const overhead = workspace ? -0.12 : 0;
  const sway = Math.sin(time * 0.24);
  const breathe = Math.sin(time * 0.36);

  return (t, strand, branch) => {
    const bell = Math.sin(Math.PI * t);
    const twist = t * 5.4 - 0.7 + sway * 0.19;
    const separation = branch ? 0.19 * bell * bell * (0.75 + 0.25 * breathe) : 0;
    const ribbonWidth = (branch ? 0.108 : 0.175) * (0.38 + bell * 0.62);
    const x = -0.15 + 1.32 * t
      + strand * ribbonWidth * Math.sin(twist) * 0.4
      + pointer.x * 0.026 * bell;
    const y = (narrow ? 0.76 : 0.95) + overhead - t * (narrow ? 0.62 : 0.86)
      + 0.16 * Math.sin(TAU * (t - 0.13) + time * 0.17)
      + strand * ribbonWidth * Math.cos(twist)
      - separation
      + pointer.y * 0.048 * bell;
    return [x * width, y * height];
  };
}

function trace(context, pointAt, steps, strand, branch, reversed = false) {
  for (let step = 0; step <= steps; step += 1) {
    const progress = step / steps;
    const [x, y] = pointAt(reversed ? 1 - progress : progress, strand, branch);
    if (step === 0 && !reversed) context.moveTo(x, y);
    else context.lineTo(x, y);
  }
}

function drawRibbon(context, pointAt, steps, branch, strands) {
  context.beginPath();
  trace(context, pointAt, steps, -1, branch);
  trace(context, pointAt, steps, 1, branch, true);
  context.closePath();
  context.globalAlpha = branch ? 0.075 : 0.13;
  context.fill();

  for (let index = 0; index < strands; index += 1) {
    const strand = index * 2 / (strands - 1) - 1;
    const edge = index === 0 || index === strands - 1;
    context.globalAlpha = edge ? 0.64 : branch ? 0.29 : 0.39;
    context.lineWidth = edge ? 1.35 : 0.8;
    context.beginPath();
    trace(context, pointAt, steps, strand, branch);
    context.stroke();
  }
}

function drawSignals(context, pointAt, time, colors, count) {
  for (let index = 0; index < count; index += 1) {
    const t = (index * 0.271 + time * (0.036 + index % 4 * 0.009)) % 1;
    const strand = ((index * 17) % 23 / 22) * 1.8 - 0.9;
    const [x, y] = pointAt(t, strand, index % 3 === 0);
    const color = colors[Math.min(4, Math.floor(t * colors.length))];
    const beacon = index % 7 === 0;
    context.globalAlpha = Math.min(1, t * 5, (1 - t) * 5) * (beacon ? 0.94 : 0.78);
    context.fillStyle = color;
    context.beginPath();
    context.arc(x, y, beacon ? 2.8 : 1.5, 0, TAU);
    context.fill();
    if (beacon) {
      context.globalAlpha *= 0.55;
      context.strokeStyle = color;
      context.lineWidth = 0.8;
      context.beginPath();
      context.arc(x, y, 6, 0, TAU);
      context.stroke();
    }
  }
}

export function startSignalField(canvas, workspace) {
  const context = canvas.getContext("2d");
  if (!context) return () => {};

  const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
  const pointer = { x: 0, y: 0 };
  const target = { x: 0, y: 0 };
  let width = 0;
  let height = 0;
  let gradient;
  let colors;
  let frame = null;
  let renderedAt = null;
  let time = 0;

  function draw() {
    if (!width || !height) return;
    const compact = width <= 640;
    const steps = compact ? 38 : 64;
    const pointAt = makeRibbon(width, height, time, pointer, workspace);
    context.clearRect(0, 0, width, height);
    context.fillStyle = gradient;
    context.strokeStyle = gradient;
    drawRibbon(context, pointAt, steps, true, compact ? 14 : 22);
    drawRibbon(context, pointAt, steps, false, compact ? 24 : 36);
    drawSignals(context, pointAt, time, colors, compact ? 16 : 31);
    context.globalAlpha = 1;
  }

  function configure() {
    width = canvas.clientWidth;
    height = canvas.clientHeight;
    if (!width || !height) return;
    const density = Math.min(window.devicePixelRatio || 1, 1.5, 2000 / Math.max(width, height));
    canvas.width = Math.round(width * density);
    canvas.height = Math.round(height * density);
    context.setTransform(density, 0, 0, density, 0, 0);
    colors = palettes[document.documentElement.dataset.theme === "dark" ? "dark" : "light"];
    gradient = spectrum(context, width, height, colors);
    draw();
  }

  function tick(timestamp) {
    if (renderedAt === null) renderedAt = timestamp;
    const delta = timestamp - renderedAt;
    if (delta >= 32) {
      time += Math.min(delta, 70) / 1000;
      renderedAt = timestamp;
      pointer.x += (target.x - pointer.x) * 0.062;
      pointer.y += (target.y - pointer.y) * 0.062;
      draw();
    }
    frame = requestAnimationFrame(tick);
  }

  function updateMotion() {
    if (frame !== null) cancelAnimationFrame(frame);
    frame = null;
    renderedAt = null;
    if (motion.matches) {
      time = 0;
      pointer.x = 0;
      pointer.y = 0;
      draw();
    } else if (!document.hidden) {
      frame = requestAnimationFrame(tick);
    }
  }

  function onPointerMove(event) {
    if (workspace || motion.matches || event.pointerType !== "mouse") return;
    target.x = event.clientX / window.innerWidth * 2 - 1;
    target.y = event.clientY / window.innerHeight * 2 - 1;
  }

  const resize = new ResizeObserver(configure);
  resize.observe(canvas);
  const theme = new MutationObserver(configure);
  theme.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  motion.addEventListener("change", updateMotion);
  document.addEventListener("visibilitychange", updateMotion);
  if (!workspace) window.addEventListener("pointermove", onPointerMove, { passive: true });

  configure();
  updateMotion();
  return () => {
    if (frame !== null) cancelAnimationFrame(frame);
    resize.disconnect();
    theme.disconnect();
    motion.removeEventListener("change", updateMotion);
    document.removeEventListener("visibilitychange", updateMotion);
    window.removeEventListener("pointermove", onPointerMove);
  };
}
