import { useEffect, useRef } from "react";
import { startSignalField } from "./signal-field.js";
import "../styles/signal-backdrop.css";

export function SignalBackdrop({ variant }) {
  const canvas = useRef(null);
  useEffect(() => startSignalField(canvas.current, variant === "workspace"), [variant]);

  return (
    <div className={"signal-backdrop signal-backdrop--" + variant} aria-hidden="true">
      <div className="signal-grid" />
      <canvas className="signal-canvas" ref={canvas} />
    </div>
  );
}
