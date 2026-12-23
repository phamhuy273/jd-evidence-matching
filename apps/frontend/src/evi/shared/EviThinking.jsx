import { useEffect, useState } from "react";

// Evi can take 10 to 26 seconds. Say what was received, how long it has been, and when to act.
export function thinkingNote(seconds) {
  if (seconds < 5) return "Evi đã nhận câu trả lời của bạn.";
  if (seconds < 16) return "Evi đang chuẩn bị phản hồi, thường mất 10 đến 25 giây.";
  return "Vẫn đang xử lý. Bạn không cần nói lại.";
}

export function EviThinking({ note = thinkingNote }) {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const start = Date.now();
    const timer = setInterval(() => setSeconds(Math.floor((Date.now() - start) / 1000)), 500);
    return () => clearInterval(timer);
  }, []);
  return <div className="evi-thinking">
    <span className="evi-thinking-track" aria-hidden="true"><i /></span>
    <p aria-live="polite">{typeof note === "function" ? note(seconds) : note}</p>
    <span className="evi-thinking-time" aria-hidden="true">{seconds} giây</span>
  </div>;
}
