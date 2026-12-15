import { buildStylizedEvi } from "./eviOwl.js";
/**
 * Interactive 3D Evi Mascot Engine (Cách 2: GLB-first with studio-sculpted Three.js Evi fallback).
 * Lazily imports Three.js + RoomEnvironment so WebGL rendering is smooth, non-plastic, and code-split.
 */

const BUSY_STATES = new Set(["preparing", "researching", "thinking", "transcribing"]);
const SPEAKING_STATES = new Set(["speaking"]);
const LISTENING_STATES = new Set(["listening"]);
const HAPPY_STATES = new Set(["greeting", "completed", "ready"]);

async function fetchValidGlbBuffer(modelUrl) {
  if (!modelUrl || typeof fetch !== "function") return null;
  try {
    const res = await fetch(modelUrl, { method: "GET" });
    if (!res.ok) return null;
    const ctype = (res.headers.get("content-type") || "").toLowerCase();
    if (ctype.includes("text/html")) return null;
    const buf = await res.arrayBuffer();
    if (!buf || buf.byteLength < 12) return null;
    const view = new DataView(buf, 0, 4);
    if (view.getUint32(0, true) !== 0x46546c67) return null;
    return buf;
  } catch {
    return null;
  }
}

export async function mountEvi3D(container, initialOpts = {}) {
  let disposed = false;
  const THREE = await import("three");
  const { RoomEnvironment } = await import("three/examples/jsm/environments/RoomEnvironment.js");
  if (initialOpts.signal?.aborted) return { update() {}, triggerWave() {}, dispose() {} };

  let currentState = initialOpts.state || "idle";
  let audioLevel = Number(initialOpts.audioLevel) || 0;
  let interactive = initialOpts.interactive !== false;
  let sourceKind = "procedural";

  let lastW = Math.max(container.clientWidth || 148, 80);
  let lastH = Math.max(container.clientHeight || 148, 80);

  const renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true, powerPreference: "high-performance" });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setSize(lastW, lastH, false);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = .93;
  renderer.domElement.className = "evi-3d-canvas";
  container.innerHTML = "";
  container.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  const pmrem = new THREE.PMREMGenerator(renderer);
  const roomEnv = new RoomEnvironment();
  const envRT = pmrem.fromScene(roomEnv, 0.04);
  scene.environment = envRT.texture;
  scene.environmentIntensity = .46;
  roomEnv.dispose();
  pmrem.dispose();

  const camera = new THREE.OrthographicCamera(-1.36,1.36,1.36,-1.36,.1,30);
  camera.position.set(0, .069, 4.65);

  function syncRendererSize() {
    const cw = Math.round(container.clientWidth);
    const ch = Math.round(container.clientHeight);
    if (!cw || !ch || (cw === lastW && ch === lastH)) return;
    lastW = cw;
    lastH = ch;
    camera.left = -1.36 * cw / ch; camera.right = -camera.left;
    camera.updateProjectionMatrix();
    renderer.setSize(cw, ch, false);
    renderer.render(scene, camera);
  }

  const hemi = new THREE.HemisphereLight(0xf0f9ff, 0x94a3b8, 0.9);
  const key = new THREE.DirectionalLight(0xffffff, 1.35);
  key.position.set(2.4, 3.6, 3.8);
  const fillBlue = new THREE.DirectionalLight(0x60a5fa, 0.65);
  fillBlue.position.set(-3.2, 1.2, 1.8);
  const rimViolet = new THREE.DirectionalLight(0xa78bfa, 0.55);
  rimViolet.position.set(1.8, 2.2, -3.0);
  scene.add(hemi, key, fillBlue, rimViolet);

  const shadowCanvas = document.createElement("canvas");
  shadowCanvas.width = 64;
  shadowCanvas.height = 64;
  const sctx = shadowCanvas.getContext("2d");
  const grad = sctx.createRadialGradient(32, 32, 4, 32, 32, 30);
  grad.addColorStop(0, "rgba(15, 23, 42, 0.22)");
  grad.addColorStop(1, "rgba(15, 23, 42, 0)");
  sctx.fillStyle = grad;
  sctx.fillRect(0, 0, 64, 64);
  const shadowTex = new THREE.CanvasTexture(shadowCanvas);
  const shadowDisc = new THREE.Mesh(
    new THREE.PlaneGeometry(1.8, 1.8),
    new THREE.MeshBasicMaterial({ map: shadowTex, transparent: true, depthWrite: false })
  );
  shadowDisc.scale.y = .119;
  shadowDisc.position.y = -1.09;
  scene.add(shadowDisc);

  const mascot = buildStylizedEvi(THREE);
  scene.add(mascot.root);

  let glbRoot = null;
  let glbMixer = null;
  const glbActions = {};
  let playing;
  function animateClip(name) {
    const clip = glbActions[name] || glbActions.idle || Object.values(glbActions)[0];
    if (!clip || clip === playing) return;
    playing?.fadeOut(.18);
    playing = clip.reset().fadeIn(.18).play();
  }
  function disposeModel(model){
    const assets=new Set();
    model?.traverse(node=>{
      if(node.geometry) assets.add(node.geometry);
      for(const mat of [node.material].flat()){
        if(!mat) continue;
        assets.add(mat);
        for(const value of Object.values(mat)) if(value?.isTexture) assets.add(value);
      }
    });
    assets.forEach(asset=>asset.dispose());
  }

  fetchValidGlbBuffer(initialOpts.modelUrl).then(async (buf) => {
    if (disposed || !buf) return;
    let draco;
    try {
      const [{ GLTFLoader }, { DRACOLoader }] = await Promise.all([
        import("three/examples/jsm/loaders/GLTFLoader.js"),
        import("three/examples/jsm/loaders/DRACOLoader.js"),
      ]);
      if (disposed) return;
      const loader = new GLTFLoader();
      draco = new DRACOLoader();
      draco.setDecoderPath("https://www.gstatic.com/draco/versioned/decoders/1.5.7/");
      loader.setDRACOLoader(draco);
      const gltf = await loader.parseAsync(buf, "");
      if (disposed || !gltf?.scene) {
        disposeModel(gltf?.scene);
        return;
      }

      const box = new THREE.Box3().setFromObject(gltf.scene);
      const sizeVec = new THREE.Vector3();
      const centerVec = new THREE.Vector3();
      box.getSize(sizeVec);
      box.getCenter(centerVec);
      const maxDim = Math.max(sizeVec.x, sizeVec.y, sizeVec.z) || 1;
      const scale = 2.05 / maxDim;
      gltf.scene.scale.setScalar(scale);
      gltf.scene.position.set(-centerVec.x * scale, -box.min.y * scale - 1.06, -centerVec.z * scale);

      glbRoot = new THREE.Group();
      glbRoot.add(gltf.scene);

      if (Array.isArray(gltf.animations) && gltf.animations.length > 0) {
        glbMixer = new THREE.AnimationMixer(gltf.scene);
        for (const clip of gltf.animations) {
          glbActions[clip.name.toLowerCase()] = glbMixer.clipAction(clip);
        }
        animateClip("idle");
      }

      scene.remove(mascot.root);
      mascot.dispose();
      scene.add(glbRoot);
      sourceKind = "glb";

    } catch {
      // Continue with the built-in owl.
    } finally {
      draco?.dispose();
    }
  });

  let displayed = null;
  function lost(event) {
    event.preventDefault();
    displayed = null;
    initialOpts.onFallback?.();
  }
  renderer.domElement.addEventListener("webglcontextlost", lost);

  let pointerX = 0;
  let pointerY = 0;
  let dragging = false;
  let heldPointer;
  let holdPose = 0;
  let dragStartX = 0;
  let dragStartY = 0;
  let dragYaw = 0;
  let dragPitch = 0;
  let movedDistance = 0;
  let wavePulse = currentState === "greeting" ? 1.5 : 0;
  let blinkTimer = 2.6;
  let blinkAmount = 0;
  let clockPrev = performance.now();
  let tElapsed = 0;
  let rafId = 0;

  function onGlobalPointerMove(ev) {
    if (!interactive || dragging || holdPose > 0) return;
    const rect = renderer.domElement.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const cx = rect.left + rect.width / 2;
    const cy = rect.top + rect.height / 2;
    pointerX = Math.max(-1, Math.min(1, (ev.clientX - cx) / Math.max(window.innerWidth * 0.45, 240)));
    pointerY = Math.max(-1, Math.min(1, (ev.clientY - cy) / Math.max(window.innerHeight * 0.45, 220)));
  }

  function onCanvasPointerDown(ev) {
    if (!interactive) return;
    if (dragging || ev.button !== 0) return;
    heldPointer = ev.pointerId;
    dragging = true;
    movedDistance = 0;
    dragStartX = ev.clientX;
    dragStartY = ev.clientY;
    renderer.domElement.setPointerCapture?.(ev.pointerId);
  }

  function onCanvasPointerMove(ev) {
    if (!dragging || heldPointer !== ev.pointerId || !interactive) return;
    const dx = ev.clientX - dragStartX;
    const dy = ev.clientY - dragStartY;
    dragStartX = ev.clientX;
    dragStartY = ev.clientY;
    movedDistance += Math.hypot(dx, dy);
    dragYaw += dx * 0.015;
    dragPitch = Math.max(-0.45, Math.min(0.45, dragPitch + dy * 0.01));
  }

  function onCanvasPointerUp(ev) {
    if (!dragging || heldPointer !== ev.pointerId) return;
    heldPointer = undefined;
    holdPose = 1.6;
    dragging = false;
    renderer.domElement.releasePointerCapture?.(ev.pointerId);
    if (ev.type === "pointerup" && movedDistance < 8) {
      wavePulse = 1.65;
    }
  }

  window.addEventListener("pointermove", onGlobalPointerMove, { passive: true });
  renderer.domElement.addEventListener("pointerdown", onCanvasPointerDown);
  renderer.domElement.addEventListener("pointermove", onCanvasPointerMove);
  window.addEventListener("pointerup", onCanvasPointerUp);
  window.addEventListener("pointercancel", onCanvasPointerUp);

  const resizeObserver =
    typeof ResizeObserver !== "undefined"
      ? new ResizeObserver(() => {
          if (disposed) return;
          requestAnimationFrame(() => {
            if (!disposed) syncRendererSize();
          });
        })
      : null;
  resizeObserver?.observe(container);

  function frame(now) {
    if (disposed) return;
    rafId = requestAnimationFrame(frame);
    const rect = container.getBoundingClientRect();
    const inViewport = rect.width > 0 && rect.height > 0 && rect.bottom > -160 && rect.top < (window.innerHeight || 900) + 160;
    if (document.hidden || !inViewport) {
      clockPrev = now;
      return;
    }

    const dt = Math.min(0.05, Math.max(0.001, (now - clockPrev) / 1000));
    clockPrev = now;
    tElapsed += dt;
    syncRendererSize();

    holdPose = Math.max(0, holdPose-dt);
    if (!dragging && holdPose === 0) {
      dragYaw *= Math.pow(0.06, dt);
      dragPitch *= Math.pow(0.06, dt);
    }
    if (wavePulse > 0) wavePulse = Math.max(0, wavePulse - dt);

    const activeTarget = glbRoot || mascot.root;
    const isBusy = BUSY_STATES.has(currentState);
    const isSpeaking = SPEAKING_STATES.has(currentState);
    const isListening = LISTENING_STATES.has(currentState);
    const isHappy = HAPPY_STATES.has(currentState) || wavePulse > 0;

    const hop = wavePulse > 0 ? Math.abs(Math.sin(wavePulse * Math.PI * 2.2)) * 0.048 : 0;
    activeTarget.position.y = Math.sin(tElapsed * 2.2) * 0.009 + hop;
    activeTarget.rotation.y += ((dragYaw + pointerX * 0.24) - activeTarget.rotation.y) * Math.min(1, dt * 8);
    activeTarget.rotation.x += ((dragPitch + pointerY * 0.12) - activeTarget.rotation.x) * Math.min(1, dt * 8);

    if (glbRoot) {
      animateClip(currentState === "completed" ? "complete" : wavePulse > 0 || currentState === "greeting" ? "wave" :
        isBusy ? "think" : isSpeaking ? "talk" : isListening ? "listen" : "idle");
      glbMixer?.update(dt);
    } else {
      const thinkTilt = isBusy ? .13 + .048*Math.sin(tElapsed*2) : isListening ? -.12 : isHappy ? .045 : 0;
      mascot.headGroup.rotation.y += (pointerX * 0.19 + (isBusy ? .19*Math.sin(tElapsed*2.4) : 0) - mascot.headGroup.rotation.y) * Math.min(1, dt * 10);
      mascot.headGroup.rotation.x += (pointerY * 0.13 + (isListening ? .07*Math.sin(tElapsed*3.4) : isBusy ? .12 : 0) - mascot.headGroup.rotation.x) * Math.min(1, dt * 10);
      mascot.headGroup.rotation.z += (thinkTilt - mascot.headGroup.rotation.z) * Math.min(1, dt * 6);

      blinkTimer -= dt;
      if (blinkTimer <= 0) {
        blinkAmount = 1;
        blinkTimer = 2.6 + (Math.sin(tElapsed * 1.7) + 1) * 1.2;
      }
      if (blinkAmount > 0) blinkAmount = Math.max(0, blinkAmount - dt * 5.2);
      const blinkScaleY = 1 - Math.sin(blinkAmount * Math.PI) * 0.88;
      mascot.leftEye.eyeSocket.scale.y = blinkScaleY;
      mascot.rightEye.eyeSocket.scale.y = blinkScaleY;

      const eyeOffsetX = pointerX * 0.013;
      const eyeOffsetY = -pointerY * 0.01;
      mascot.leftEye.pupilGroup.position.set(eyeOffsetX, eyeOffsetY, 0);
      mascot.rightEye.pupilGroup.position.set(eyeOffsetX, eyeOffsetY, 0);

      // Subtle winged ear-tuft tilt on curious / happy expressions
      const tuftLift = isHappy ? 0.03 : (isBusy ? 0.04 * Math.sin(tElapsed * 3.0) : 0);
      mascot.earTufts[0].rotation.z = tuftLift;
      mascot.earTufts[1].rotation.z = tuftLift;

      mascot.antennaGroup.rotation.z = Math.sin(tElapsed * (isBusy ? 7.0 : 2.5)) * (isBusy ? 0.14 : 0.05);
      mascot.violetMat.emissiveIntensity = isBusy ? 0.9 + Math.sin(tElapsed * 6) * 0.45 : 0.28;
      mascot.cyanIrisMat.emissiveIntensity = isListening || isSpeaking ? 0.95 + audioLevel * 0.8 : 0.6;

      const blend = 1 - Math.exp(-10 * dt);
      const jawOpen = isSpeaking ? .20 + .55 * audioLevel + .14 * Math.sin(tElapsed * 16) : 0;
      mascot.lowerBeak.rotation.x += (jawOpen - mascot.lowerBeak.rotation.x) * blend;
      const wave = wavePulse > 0 || currentState === "greeting";
      const right = wave ? 1.81 + (wavePulse > 0 ? .28*Math.sin(tElapsed*8) : .07*Math.sin(tElapsed*3))
        : currentState === "completed" ? 1.54 : isSpeaking ? .48 + .12*Math.sin(tElapsed*4) : .03;
      const left = currentState === "completed" ? -1.43 : -.035*Math.sin(tElapsed*2);
      mascot.rightWing.rotation.z += (right - mascot.rightWing.rotation.z) * blend;
      mascot.leftWing.rotation.z += (left - mascot.leftWing.rotation.z) * blend;
      const earScale = isListening ? 1 + audioLevel * 0.18 : 1;
      for (const cup of mascot.earCups) cup.scale.setScalar(earScale);

      const checkTarget = currentState === "completed" ? 1.0 : 0.001;
      const curScale = mascot.checkGroup.scale.x;
      const nextScale = curScale + (checkTarget - curScale) * Math.min(1, dt * 10);
      mascot.checkGroup.scale.setScalar(Math.max(0.001, nextScale));
      mascot.checkGroup.position.y = 0.32 + Math.sin(tElapsed * 3.2) * 0.032;
    }

    if (renderer.getContext().isContextLost()) return;
    renderer.render(scene, camera);
    if (displayed !== sourceKind) {
      displayed = sourceKind;
      initialOpts.onReady?.(sourceKind);
    }
  }

  rafId = requestAnimationFrame(frame);

  return {
    update(nextOpts = {}) {
      if (nextOpts.state && nextOpts.state !== currentState) {
        currentState = nextOpts.state;
        wavePulse = currentState === "greeting" ? 1.4 : 0;
      }
      if (nextOpts.audioLevel !== undefined) {
        audioLevel = Math.max(0, Math.min(1, Number(nextOpts.audioLevel) || 0));
      }
      if (nextOpts.interactive !== undefined) {
        interactive = Boolean(nextOpts.interactive);
      }
    },
    rotate(direction) {
      dragYaw = direction ? dragYaw + direction * Math.PI / 4 : 0;
      holdPose = 2;
    },
    triggerWave() {
      wavePulse = 1.65;
    },
    dispose() {
      disposed = true;
      renderer.domElement.removeEventListener("webglcontextlost", lost);
      cancelAnimationFrame(rafId);
      window.removeEventListener("pointermove", onGlobalPointerMove);
      renderer.domElement.removeEventListener("pointerdown", onCanvasPointerDown);
      renderer.domElement.removeEventListener("pointermove", onCanvasPointerMove);
      window.removeEventListener("pointerup", onCanvasPointerUp);
      window.removeEventListener("pointercancel", onCanvasPointerUp);
      resizeObserver?.disconnect();
      glbMixer?.stopAllAction();
      if (glbRoot) disposeModel(glbRoot);
      else mascot.dispose();
      renderer.domElement.remove();
      shadowDisc.geometry.dispose();
      shadowDisc.material.dispose();
      shadowTex.dispose();
      envRT.dispose();
      renderer.dispose();
    },
  };
}


