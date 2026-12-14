import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../../api/matching.js";
import workletUrl from "./audioWorklet.js?url";

function releaseMic(capture) {
  clearTimeout(capture.recordTimer);
  if (capture.worklet) {
    capture.worklet.port.onmessage = null;
    capture.worklet.disconnect();
  }
  capture.stream?.getTracks().forEach(track => track.stop());
  if (capture.context && capture.context.state !== "closed") capture.context.close().catch(() => {});
}

export function useLiveTranscription({ sessionId, cardId, version, voice }) {
  const current = useRef(null);
  const [interim, setInterim] = useState("");
  const [finalText, setFinalText] = useState("");
  const [level, setLevel] = useState(0);

  const cleanup = useCallback(() => {
    const capture = current.current;
    if (!capture) return;
    current.current = null;
    releaseMic(capture);
    clearTimeout(capture.connectTimer);
    clearTimeout(capture.finishTimer);
    if (capture.socket && capture.socket.readyState < WebSocket.CLOSING) capture.socket.close();
  }, []);

  const cancel = useCallback(() => {
    const wasActive = Boolean(current.current);
    cleanup();
    setLevel(0);
    setInterim("");
    setFinalText("");
    if (wasActive) voice.setVoiceState("IDLE");
  }, [cleanup, voice.setVoiceState]);

  useEffect(() => {
    const onHidden = () => { if (document.hidden) cancel(); };
    document.addEventListener("visibilitychange", onHidden);
    window.addEventListener("pagehide", cancel);
    return () => {
      cleanup();
      setLevel(0);
      setInterim("");
      setFinalText("");
      document.removeEventListener("visibilitychange", onHidden);
      window.removeEventListener("pagehide", cancel);
    };
  }, [sessionId, cardId, version, cleanup, cancel]);

  function finish() {
    const capture = current.current;
    if (!capture || capture.finishing || capture.socket?.readyState !== WebSocket.OPEN) return;
    capture.finishing = true;
    releaseMic(capture);
    setLevel(0);
    voice.setVoiceState("TRANSCRIBING");
    capture.socket.send("finish");
    capture.finishTimer = setTimeout(() => complete(capture, "Chờ chép lời quá lâu. Hãy kiểm tra phần đã nhận."), 7000);
  }

  function complete(capture, problem = "") {
    if (current.current !== capture) return;
    cleanup();
    setLevel(0);
    setInterim("");
    setFinalText("");
    voice.setVoiceError(problem || (capture.text ? "" : "Chưa nhận được lời nói. Hãy thử lại."));
    voice.setDraftTranscript(capture.text);
    // Interrupted captures require manual review even with the hands-free option.
    voice.setVoiceState(capture.text ? "REVIEW_TRANSCRIPT" : problem ? "ERROR" : "IDLE");
  }

  async function start() {
    if (!voice.micConsented || !sessionId || !cardId || current.current) return;
    const capture = { text: "" };
    current.current = capture;
    voice.stopSpeaking();
    voice.setVoiceError("");
    voice.setVoiceNotice("");
    voice.setDraftTranscript("");
    setFinalText("");
    setInterim("");
    voice.setVoiceState("REQUESTING_MIC");
    try {
      capture.context = new AudioContext();
      await capture.context.resume();
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      if (current.current !== capture) {
        stream.getTracks().forEach(track => track.stop());
        return;
      }
      capture.stream = stream;
      await capture.context.audioWorklet.addModule(workletUrl);
      if (current.current !== capture) return;
      const { ticket } = await api(`student/practice-sessions/${sessionId}/live-ticket`, { cardId, version });
      if (current.current !== capture) return;

      const url = new URL("/api/v1/student/evi-live", window.location.origin);
      url.protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
      const socket = new WebSocket(url);
      capture.socket = socket;
      socket.onopen = () => socket.send(ticket);
      socket.onclose = () => complete(capture, "Kết nối chép lời đã ngắt. Bạn có thể sửa bản nháp hoặc thu theo lượt.");
      socket.onerror = () => complete(capture, "Không kết nối được chép lời trực tiếp.");
      capture.connectTimer = setTimeout(() => complete(capture, "Chờ kết nối giọng nói quá lâu."), 14000);
      socket.onmessage = ({ data }) => {
        if (current.current !== capture) return;
        const event = JSON.parse(data);
        switch (event.type) {
          case "ready": {
            clearTimeout(capture.connectTimer);
            const source = capture.context.createMediaStreamSource(stream);
            const worklet = new AudioWorkletNode(capture.context, "evi-pcm-capture", { numberOfOutputs: 0 });
            capture.worklet = worklet;
            worklet.port.onmessage = ({ data: frame }) => {
              if (current.current !== capture || capture.finishing || socket.readyState !== WebSocket.OPEN) return;
              if (socket.bufferedAmount > 16000) {
                complete(capture, "Mạng chậm. Hãy kiểm tra phần chép lời đã nhận.");
                return;
              }
              socket.send(frame);
              const samples = new Int16Array(frame);
              setLevel(Math.min(1, 4 * Math.sqrt(samples.reduce((sum, value) => sum + (value / 32768) ** 2, 0) / samples.length)));
            };
            source.connect(worklet);
            voice.setVoiceState("LISTENING");
            capture.recordTimer = setTimeout(finish, 60000);
            break;
          }
          case "interim":
            setInterim(event.text);
            break;
          case "final":
            capture.text = (capture.text + (capture.text && !/^[.,!?;:]/.test(event.text) ? " " : "") + event.text).slice(0, 8000);
            setFinalText(capture.text);
            setInterim("");
            break;
          case "finished":
            complete(capture);
            break;
          case "error":
            complete(capture, event.code === "LIVE_RATE_LIMIT"
              ? "Gemini đang giới hạn lượt chép lời. Hãy thử lại sau hoặc dùng nhập chữ."
              : "Chép lời trực tiếp bị gián đoạn. Hãy kiểm tra phần đã nhận.");
            break;
        }
      };
    } catch (error) {
      complete(capture, error?.message || "Không mở được micro cho chép lời trực tiếp.");
    }
  }
  return { start, finish, cancel, finalText, interim, level };
}
