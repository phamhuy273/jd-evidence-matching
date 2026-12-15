import { useEffect, useRef, useState } from "react";
import eviHeroUrl from "../../assets/evi/evi-hero.webp";

export function Evi3DStage({
  state = "idle",
  audioLevel = 0,
  size = 148,
  modelUrl = null,
  interactive = true,
  showHint = false,
  fallbackSrc = eviHeroUrl,
  label = "Trợ lý phỏng vấn Evi 3D",
}) {
  const hostRef = useRef(null);
  const controllerRef = useRef(null);
  const latest = useRef({ state, audioLevel, interactive });
  const [renderMode, setRenderMode] = useState("fallback");
  const [sourceKind, setSourceKind] = useState("webp");

  useEffect(() => {
    if (typeof window === "undefined" || !hostRef.current) return;
    setRenderMode("fallback");
    setSourceKind("webp");
    const reducedMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)");
    if (reducedMotion?.matches) return;
    const abort = new AbortController();

    let active = true;
    import("./evi3dScene.js")
      .then(({ mountEvi3D }) => {
        if (!active || !hostRef.current) return null;
        return mountEvi3D(hostRef.current, {
          ...latest.current,
          signal: abort.signal,
          modelUrl,
          onFallback: () => {
            if (active) {
              setRenderMode("fallback");
              setSourceKind("webp");
            }
          },
          onReady: (src) => {
            if (!active) return;
            setSourceKind(src || "procedural");
            setRenderMode("ready");
          },
        });
      })
      .then((ctrl) => {
        if (!ctrl) return;
        if (!active) {
          ctrl.dispose();
          return;
        }
        controllerRef.current = ctrl;
        ctrl.update(latest.current);
      })
      .catch(() => {
        if (active) setRenderMode("fallback");
      });

    return () => {
      active = false;
      abort.abort();
      controllerRef.current?.dispose();
      controllerRef.current = null;
    };
  }, [modelUrl]);

  useEffect(() => {
    latest.current = { state, audioLevel, interactive };
    controllerRef.current?.update(latest.current);
  }, [state, audioLevel, interactive]);

  const enabled = interactive && renderMode === "ready";
  function onKeyDown(event) {
    if (!enabled) return;
    if (event.key === "Enter" || event.key === " ") controllerRef.current?.triggerWave();
    else if (event.key === "ArrowLeft") controllerRef.current?.rotate(-1);
    else if (event.key === "ArrowRight") controllerRef.current?.rotate(1);
    else if (event.key === "Home") controllerRef.current?.rotate(0);
    else return;
    event.preventDefault();
  }

  return (
    <div
      className={"evi-3d-wrap" + (renderMode === "ready" ? " is-3d-ready" : "")}
      data-evi-3d={renderMode}
      data-evi-3d-source={sourceKind}
      aria-label={label}
    >
      <div
        className={"evi-3d-stage" + (renderMode === "ready" ? " is-3d-ready" : "")}
        style={{ "--evi-stage-size": `${size}px` }}
      >
        <div
          ref={hostRef}
          className="evi-3d-canvas-host"
          role={enabled ? "button" : "img"}
          onKeyDown={onKeyDown}
          tabIndex={enabled ? 0 : undefined}
          aria-hidden={renderMode !== "ready"}
          aria-label={enabled ? label + ". Nhấn Enter để chào, mũi tên trái hoặc phải để xoay, Home để quay về." : label}
        />
        {renderMode !== "ready" && (
          <img src={fallbackSrc} alt={label} className="evi-3d-fallback-img" />
        )}
      </div>
      {showHint && (
        <span className="evi-3d-hint" hidden={!enabled}>Kéo xoay 360° · Bấm để chào</span>
      )}
    </div>
  );
}

