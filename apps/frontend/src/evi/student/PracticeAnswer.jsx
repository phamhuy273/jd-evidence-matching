import { useEffect, useId, useRef, useState } from "react";
import { Evi3DStage } from "../shared/Evi3DStage.jsx";
import { VoiceControls } from "../shared/VoiceControls.jsx";
import "./practiceAnswer.css";

const paths = {
  speaker: "M11 4 5 9H2v6h3l6 5z M15 8q4 4 0 8 M18 5q7 7 0 14",
  stop: "M6 6h12v12H6z",
  text: "M3 5h18v14H3z M6 9h.1m3 0h.1m3 0h.1m3 0h.1m3 0h.1M6 12h.1m3 0h.1m3 0h.1m3 0h.1m3 0h.1M9 15h6",
  voice: "M9 6a3 3 0 0 1 6 0v5a3 3 0 0 1-6 0z M5 10v1a7 7 0 0 0 14 0v-1 M12 18v3 M9 21h6",
};
function Icon({ name }) {
  return <svg width="18" height="18" viewBox="0 0 24 24" fill={name === "stop" ? "currentColor" : "none"}
    stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d={paths[name]} />
  </svg>;
}

export function QuestionHost({ state, voice, card, busy, enabled, children }) {
  const speaking = voice.voiceState === "SPEAKING";
  const locked = busy || Boolean(voice.draftTranscript) || ["LISTENING","REQUESTING_MIC","TRANSCRIBING","REVIEW_TRANSCRIPT"].includes(voice.voiceState);
  const [local, setLocal] = useState(null);
  const [autoRead, setAutoRead] = useState(false);
  const readCard = useRef(null);
  useEffect(() => {
    if (!enabled || !autoRead || locked || readCard.current === card.id) return;
    readCard.current = card.id;
    voice.speakCard(card.id);
  }, [enabled, autoRead, locked, card.id, voice.speakCard]);
  useEffect(() => {
    const synth = window.speechSynthesis;
    if (!enabled || !synth || !window.SpeechSynthesisUtterance) return;
    const refresh = () => setLocal(synth.getVoices().find(v => v.localService && /^vi(-|$)/i.test(v.lang)));
    refresh();
    synth.addEventListener?.("voiceschanged", refresh);
    return () => synth.removeEventListener?.("voiceschanged", refresh);
  }, [enabled]);
  return <>
    <div className="practice-prompt">
      <div className="practice-prompt-copy">{children}</div>
      <div className="practice-host">
        <Evi3DStage state={state} audioLevel={voice.audioLevel} size={132} />
        {enabled && <button className="practice-speaker" type="button" disabled={!speaking && locked}
          aria-label={speaking ? "Dừng đọc câu hỏi" : "Nghe lại câu hỏi"}
          onClick={() => {
            if (speaking) voice.stopSpeaking();
            else { readCard.current = card.id; voice.speakCard(card.id); }
          }}>
          <Icon name={speaking ? "stop" : "speaker"} />
          {speaking ? "Dừng đọc" : voice.hasReplay ? "Nghe lại" : "Nghe câu hỏi"}
        </button>}
        {enabled && <label className="practice-auto-read">
          <input type="checkbox" checked={autoRead} onChange={event => setAutoRead(event.target.checked)} />
          Tự đọc câu hỏi
        </label>}
      </div>
    </div>
    {enabled && voice.speechProblem && <div className="practice-speech-error" role="status">
      {voice.speechProblem}
      {local && <button type="button" className="btn-ghost btn-xs" disabled={locked}
        onClick={() => voice.speakLocal(card.question, local)}>Dùng giọng tiếng Việt trên máy</button>}
    </div>}
  </>;
}

export function PracticeAnswer({ card, caps, voice, handsFree, busy, submitVoice, live, liveEnabled, setLiveMode, children }) {
  const id = useId();
  const [mode, setMode] = useState("text");
  const current = caps.voiceEnabled ? mode : "text";
  const modes = ["text", "voice"];
  function choose(next) {
    if (current === next) return;
    if (next === "text") {
      handsFree.setEnabled(false);
      live.cancel();
      if (voice.voiceState !== "SPEAKING") voice.stopAll();
    } else if (voice.draftTranscript && voice.voiceState !== "SPEAKING") {
      voice.setVoiceState("REVIEW_TRANSCRIPT");
    }
    setMode(next);
  }
  return <div className="practice-answer">
    {caps.voiceEnabled && <div className="practice-modes" role="tablist" aria-label="Cách trả lời">
      {modes.map(key => <button key={key} type="button" role="tab"
        id={id+key} aria-selected={current === key} aria-controls={id+key+"panel"}
        tabIndex={current === key ? 0 : -1} onClick={() => choose(key)}
        onKeyDown={event => {
          if (!["ArrowLeft","ArrowRight","Home","End"].includes(event.key)) return;
          event.preventDefault();
          const next = event.key === "Home" ? "text" : event.key === "End" ? "voice" : modes.find(m => m !== key);
          choose(next);
          document.getElementById(id+next)?.focus();
        }}>
        <Icon name={key} />{key === "text" ? "Nhập chữ" : "Giọng nói"}
      </button>)}
    </div>}
    <div hidden={current !== "text"} role={caps.voiceEnabled ? "tabpanel" : undefined}
      id={id+"textpanel"} aria-labelledby={caps.voiceEnabled ? id+"text" : undefined}>{children}</div>
    {caps.voiceEnabled && <div role="tabpanel" id={id+"voicepanel"} aria-labelledby={id+"voice"} hidden={current !== "voice"}>
      {caps.liveTranscribeEnabled && <label className="evi-checkbox-row practice-live-option">
        <input type="checkbox" checked={liveEnabled} disabled={busy ||
          ["SPEAKING","LISTENING","REQUESTING_MIC","TRANSCRIBING","REVIEW_TRANSCRIPT"].includes(voice.voiceState)}
          onChange={event => {
            handsFree.setEnabled(false);
            live.cancel();
            setLiveMode(event.target.checked);
          }} />
        Chép lời trực tiếp khi đang nói
      </label>}
      {liveEnabled && (live.finalText || live.interim) && <div className="evi-subtitle-box">
        <strong className="evi-subtitle-label">Phụ đề trực tiếp</strong>
        <p>{live.finalText} {live.interim && <span className="evi-muted">{live.interim}</span>}</p>
      </div>}
      <VoiceControls embedded activeCard={card} voice={voice} handsFree={handsFree}
        realtimeEnabled={Boolean(caps.realtimeEnabled)} busy={busy} onSubmitVoiceText={submitVoice}/>
    </div>}
  </div>;
}
