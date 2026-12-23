import { useCallback, useEffect, useRef, useState } from "react";
import { Evi3DStage } from "../shared/Evi3DStage.jsx";
import { EviThinking } from "../shared/EviThinking.jsx";
import { EvidenceViewer } from "../shared/EvidenceViewer.jsx";
import { getStudentSource } from "../../api/evi.js";
import "./mockInterview.css";

const phases = {
  consent: ["greeting", "Chào bạn, mình là Evi"],
  starting: ["preparing", "Đang chuẩn bị phòng phỏng vấn…"],
  greeting: ["speaking", "Xin chào, mình là Evi"],
  read: ["thinking", "Đang chuẩn bị câu hỏi…"],
  speaking: ["speaking", "Evi đang hỏi"],
  open: ["listening", "Đang kết nối micro…"],
  listen: ["listening", "Đến lượt bạn nói"],
  review: ["transcribing", "Đang chép lời…"],
  wait: ["thinking", "Evi đang xem câu trả lời…"],
  paused: ["idle", "Đã tạm dừng"],
};

export function MockInterview({ session, card, voice, live, busy, offline, error,
  clock, overtime, onStart, onAnswer, onFinish, onManual }) {
  const [phase, setPhase] = useState("consent");
  const [accepted, setAccepted] = useState(false);
  const [started, setStarted] = useState(false);
  const [issue, setIssue] = useState("");
  const [source, setSource] = useState(false);
  const [count, setCount] = useState(0);
  const generation = useRef(0);
  const sent = useRef(null);
  const latest = useRef({});
  latest.current = { voice, live, onAnswer, onFinish, busy, offline, card };
  const [pose, caption] = phases[phase];
  const draft = voice.draftTranscript.trim();

  const stop = useCallback(() => {
    generation.current++;
    latest.current.live.cancel();
    latest.current.voice.stopAll();
  }, []);
  const pause = useCallback((message = "") => {
    stop();
    setIssue(message);
    setPhase("paused");
  }, [stop]);

  useEffect(() => {
    const hide = () => { if (document.hidden) pause("Bạn đã rời màn hình phỏng vấn."); };
    document.addEventListener("visibilitychange", hide);
    return () => {
      document.removeEventListener("visibilitychange", hide);
      stop();
    };
  }, [pause, stop]);
  useEffect(() => {
    if (offline || error) pause(offline ? "Mất kết nối mạng." : error);
  }, [offline, error, pause]);

  async function begin() {
    const id = ++generation.current;
    setIssue("");
    setPhase("starting");
    const ok = voice.micConsented || await voice.grantConsent();
    if (id !== generation.current) return;
    if (!ok) { setPhase("consent"); return; }
    onStart();
    setStarted(true);
    const local = window.speechSynthesis?.getVoices().find(v => v.localService && /^vi(-|$)/i.test(v.lang));
    if (local && session.status === "READY") {
      setPhase("greeting");
      voice.speakLocal("Chào bạn, mình là Evi. Chúng ta bắt đầu buổi phỏng vấn nhé.", local, () => {
        if (id === generation.current) setPhase("read");
      });
    } else setPhase("read");
  }

  // A successful POST only queues a turn. Wait for the agent's next card.
  useEffect(() => {
    if (phase !== "wait" || busy) return;
    if (sent.current !== card.id && overtime) {
      pause("Đã hết thời gian. Evi đang tổng kết buổi phỏng vấn.");
      latest.current.onFinish();
    } else if (sent.current !== card.id) setPhase("read");
    else {
      const timer = setTimeout(() => pause("Chưa có câu hỏi mới. Hãy kiểm tra phiên ở chế độ nhập chữ."), 8000);
      return () => clearTimeout(timer);
    }
  }, [phase, busy, card.id, pause, overtime]);

  useEffect(() => {
    if (!started || busy || offline || !voice.micConsented || document.hidden) return;
    const id = generation.current;
    if (phase === "read") {
      setPhase("speaking");
      voice.speakCard(card.id, () => {
        if (id === generation.current) setPhase("open");
      }).then(ok => {
        if (!ok && id === generation.current) pause("Chưa phát được câu hỏi. Bạn có thể đọc phụ đề và trả lời.");
      });
    }
    if (phase === "open") {
      const timer = setTimeout(() => {
        if (id !== generation.current || document.hidden) return;
        latest.current.live.start();
        setPhase("listen");
      }, 280);
      return () => clearTimeout(timer);
    }
  }, [phase, started, busy, offline, voice.micConsented, voice.speakCard, card.id, pause]);

  useEffect(() => {
    if (!["listen", "speaking", "review", "greeting"].includes(phase)) return;
    if (voice.voiceError || ["ERROR", "STOPPED"].includes(voice.voiceState)) {
      pause(voice.voiceError || "Đã dừng âm thanh.");
    } else if (phase === "listen" && ["TRANSCRIBING", "REVIEW_TRANSCRIPT"].includes(voice.voiceState)) {
      setPhase("review");
    }
  }, [phase, voice.voiceState, voice.voiceError, pause]);

  // Poll even when the input level stays exactly zero.
  useEffect(() => {
    if (phase !== "listen" || voice.voiceState !== "LISTENING") return;
    let lastSpeech = 0;
    let frames = 0;
    const timer = setInterval(() => {
      const input = latest.current.live;
      if (input.level >= 0.065) {
        lastSpeech = Date.now();
        frames++;
      } else if (frames >= 3 && Date.now() - lastSpeech >= 1800) {
        clearInterval(timer);
        input.finish();
      }
    }, 80);
    return () => clearInterval(timer);
  }, [phase, voice.voiceState]);

  const send = useCallback(async () => {
    const { voice, onAnswer, card, busy, offline } = latest.current;
    const text = voice.draftTranscript.trim();
    if (!text || busy || offline || document.hidden || sent.current === card.id) return;
    sent.current = card.id;
    setPhase("wait");
    const ok = await onAnswer(text);
    if (ok) voice.clearDraft();
    else {
      sent.current = null;
      pause("Chưa gửi được câu trả lời. Bạn có thể thử lại.");
    }
  }, [pause]);

  useEffect(() => {
    if (phase !== "review" || !draft || voice.voiceError || voice.voiceState !== "REVIEW_TRANSCRIPT") return;
    let seconds = 3;
    setCount(seconds);
    const timer = setInterval(() => {
      setCount(--seconds);
      if (!seconds) {
        clearInterval(timer);
        send();
      }
    }, 1000);
    return () => clearInterval(timer);
  }, [phase, voice.voiceState, voice.voiceError, draft, send]);

  const consent = !started || !voice.micConsented;
  const paused = phase === "paused";
  const locked = busy || offline;
  function resume(next) {
    setIssue("");
    voice.setVoiceError("");
    voice.clearDraft();
    setPhase(next);
  }
  return <section className="mock-room" aria-label="Phỏng vấn liên tục cùng Evi">
    <header><strong>Evi <span>Thi thử</span></strong><time>{clock}</time>
      <button type="button" disabled={busy} onClick={() => { stop(); onManual(); }}>Nhập chữ</button>
    </header>
    <main>
      <div className="room-evi">
      <div className="mock-stage" data-state={pose}>
        <Evi3DStage size={330} state={pose} audioLevel={voice.audioLevel}/>
      </div>
      <div className="mock-status" role="status">{phase === "listen" && voice.voiceState !== "LISTENING"
        ? phases.open[1] : count && phase === "review" ? "Tự gửi sau " + count + " giây" : caption}</div>
      {["wait","read","starting"].includes(phase) && <EviThinking {...(phase === "wait" ? {} : { note: "Bạn chưa cần nói. Evi sẽ báo khi đến lượt." })}/>}
      {!consent && <div className="mock-meter" aria-hidden="true">
          {Array.from({length: 19}, (_, i) => <i key={i} style={{height: 4 + voice.audioLevel * (35 - Math.abs(i-9)*2) * (i%2 ? .55 : 1)}}/>)}
        </div>}
      </div>
      <div className="room-side">
      {consent ? <div className="mock-consent">
        <h2>Phỏng vấn bằng giọng nói</h2>
        <p>Mình sẽ hỏi về mã nguồn của bạn và nhận xét vào cuối buổi. Sau mỗi câu hỏi, hãy chờ tín hiệu “Đến lượt bạn nói”.</p>
        <label><input type="checkbox" checked={accepted} onChange={e => setAccepted(e.target.checked)}/>
          Tôi đồng ý cho Evi tự mở micro từng lượt và gửi âm thanh tới Gemini để chép lời. Sau khoảng 1,8 giây im lặng hoặc 60 giây thu, bản chép lời sẽ tự gửi sau 3 giây. Tôi có thể tạm dừng để sửa.</label>
        <button className="primary" disabled={!accepted || locked || phase === "starting"} onClick={begin}>Bắt đầu phỏng vấn</button>
      </div> : <>
        <small>{card.skillName}</small>
        <h2>{card.question}</h2>
        {paused && draft ? <textarea aria-label="Sửa câu trả lời" value={voice.draftTranscript}
          onChange={e => voice.setDraftTranscript(e.target.value)}/> :
          <p className="mock-transcript">{draft || [live.finalText,live.interim].join(" ")}</p>}
        <div className="mock-actions">
          {paused ? <>
            {draft && <button className="primary" disabled={locked} onClick={send}>Gửi câu trả lời</button>}
            <button disabled={locked} onClick={() => resume("read")}>{draft ? "Bỏ nháp và nghe lại" : "Nghe lại câu hỏi"}</button>
            <button disabled={locked} className={draft ? "" : "primary"} onClick={() => resume("open")}>{draft ? "Thu lại" : "Trả lời ngay"}</button>
          </> : <>
            {phase === "speaking" && <button onClick={() => { stop(); resume("open"); }}>Ngắt lời để trả lời</button>}
            {voice.voiceState === "LISTENING" && <button className="primary" onClick={live.finish}>Nói xong</button>}
            <button onClick={() => pause()}>{phase === "review" && draft ? "Dừng để sửa" : "Tạm dừng"}</button>
          </>}
          <button type="button" aria-expanded={source} onClick={() => setSource(!source)}>{source ? "Ẩn mã nguồn" : "Mã nguồn"}</button>
        </div>
      </>}
      {source && <EvidenceViewer sessionId={session.sessionId} sourceKeys={Array.from(new Set([...(card.sourceKeys || []), ...(session?.cards || []).flatMap(c => c?.sourceKeys || [])].filter(Boolean)))} preferredSourceKey={card.sourceKeys?.[0] || null} fetchSource={getStudentSource} emptyText="Phiên này chưa có đoạn mã nguồn nào được lập chỉ mục để hiển thị."/>}
      </div>
      {(issue || voice.voiceError || error) && <p role="alert">{issue || voice.voiceError || error}</p>}
    </main>
    <footer>
      {voice.micConsented && <button onClick={() => { pause(); setStarted(false); setAccepted(false); voice.revokeConsent(); setPhase("consent"); }}>Thu hồi quyền micro</button>}
      <button disabled={locked} onClick={() => { pause(); onFinish(); }}>Kết thúc và xem tổng kết</button>
    </footer>
  </section>;
}
