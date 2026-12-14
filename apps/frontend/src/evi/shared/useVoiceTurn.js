import { useCallback, useEffect, useRef, useState } from "react";

export const MAX_VOICE_BYTES = 8 * 1024 * 1024;
export const MAX_RECORD_MS = 60_000;

export const VOICE_STATES = {
  IDLE: "IDLE",
  REQUESTING_MIC: "REQUESTING_MIC",
  LISTENING: "LISTENING",
  TRANSCRIBING: "TRANSCRIBING",
  REVIEW_TRANSCRIPT: "REVIEW_TRANSCRIPT",
  SPEAKING: "SPEAKING",
  STOPPED: "STOPPED",
  TEXT_ONLY: "TEXT_ONLY",
  ERROR: "ERROR",
};

export function pickSupportedAudioMime() {
  if (typeof window === "undefined" || typeof window.MediaRecorder === "undefined") return null;
  const candidates = [
    "audio/webm;codecs=opus",
    "audio/webm",
    "audio/ogg;codecs=opus",
    "audio/mp4",
  ];
  if (typeof window.MediaRecorder.isTypeSupported !== "function") {
    return "audio/webm";
  }
  return candidates.find((m) => window.MediaRecorder.isTypeSupported(m)) || "";
}

export function isVoiceCaptureSupported() {
  return (
    typeof navigator !== "undefined" &&
    typeof navigator.mediaDevices?.getUserMedia === "function" &&
    typeof window !== "undefined" &&
    typeof window.MediaRecorder !== "undefined"
  );
}

export function isStalePlaybackId(currentId, incomingId) {
  return Boolean(incomingId) && String(currentId) !== String(incomingId);
}

export function useVoiceTurn({
  sessionId,
  fetchSpeech,
  replayKey,
  transcribeAudio,
  recordConsent,
  initialMicConsent = false,
  disabled = false,
}) {
  const [voiceState, setVoiceState] = useState(VOICE_STATES.IDLE);
  const [micConsented, setMicConsented] = useState(Boolean(initialMicConsent));
  const [muted, setMuted] = useState(false);
  const [draftTranscript, setDraftTranscript] = useState("");
  const [voiceError, setVoiceError] = useState("");
  const [voiceNotice, setVoiceNotice] = useState("");
  const [audioLevel, setAudioLevel] = useState(0);
  const [lastLatency, setLastLatency] = useState({ ttsMs: null, sttMs: null, bargeInMs: null });

  const replay = useRef(null);
  const localSpeech = useRef(null);
  const captureSeq = useRef(0);
  const [speechProblem, setSpeechProblem] = useState("");
  const playbackSeqRef = useRef(0);
  const audioElRef = useRef(null);
  const objectUrlRef = useRef(null);
  const speechAbortRef = useRef(null);
  const sttAbortRef = useRef(null);
  const mediaStreamRef = useRef(null);
  const recorderRef = useRef(null);
  const chunksRef = useRef([]);
  const recordTimerRef = useRef(null);
  const audioCtxRef = useRef(null);
  const playbackContext = useRef(null);
  const rafRef = useRef(null);

  useEffect(() => {
    setMicConsented(Boolean(initialMicConsent));
  }, [initialMicConsent, sessionId]);

  const stopAudioMeter = useCallback(() => {
    if (rafRef.current) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (audioCtxRef.current) {
      try {
        audioCtxRef.current.close();
      } catch {}
      audioCtxRef.current = null;
    }
    setAudioLevel(0);
  }, []);

  const stopMediaTracks = useCallback(() => {
    captureSeq.current++;
    chunksRef.current = [];
    if (recordTimerRef.current) {
      clearTimeout(recordTimerRef.current);
      recordTimerRef.current = null;
    }
    if (recorderRef.current && recorderRef.current.state !== "inactive") {
      try {
        recorderRef.current.stop();
      } catch {}
    }
    recorderRef.current = null;
    if (mediaStreamRef.current) {
      for (const track of mediaStreamRef.current.getTracks()) {
        try {
          track.stop();
        } catch {}
      }
      mediaStreamRef.current = null;
    }
    stopAudioMeter();
  }, [stopAudioMeter]);

  const stopSpeaking = useCallback(() => {
    const t0 = typeof performance !== "undefined" ? performance.now() : Date.now();
    playbackSeqRef.current += 1;
    if (localSpeech.current) {
      localSpeech.current = null;
      window.speechSynthesis.cancel();
    }
    if (speechAbortRef.current) {
      try {
        speechAbortRef.current.abort();
      } catch {}
      speechAbortRef.current = null;
    }
    if (audioElRef.current) {
      try {
        audioElRef.current.pause();
        audioElRef.current.currentTime = 0;
        audioElRef.current.src = "";
      } catch {}
      audioElRef.current = null;
    }
    if (objectUrlRef.current) {
      try {
        URL.revokeObjectURL(objectUrlRef.current);
      } catch {}
      objectUrlRef.current = null;
    }
    if (playbackContext.current) {
      if (audioCtxRef.current === playbackContext.current) stopAudioMeter();
      else playbackContext.current.close().catch(() => {});
      playbackContext.current = null;
    }
    setAudioLevel(0);
    setVoiceState((prev) => (prev === VOICE_STATES.SPEAKING ? VOICE_STATES.STOPPED : prev));
    const t1 = typeof performance !== "undefined" ? performance.now() : Date.now();
    return Math.max(0, Math.round((t1 - t0) * 100) / 100);
  }, [stopAudioMeter]);

  const stopAll = useCallback((nextState = VOICE_STATES.IDLE) => {
    stopSpeaking();
    if (sttAbortRef.current) {
      try {
        sttAbortRef.current.abort();
      } catch {}
      sttAbortRef.current = null;
    }
    stopMediaTracks();
    setVoiceState(nextState);
  }, [stopMediaTracks, stopSpeaking]);

  useEffect(() => {
    function handleHide() {
      if (typeof document !== "undefined" && document.hidden) {
        stopAll(VOICE_STATES.STOPPED);
      }
    }
    function handleUnload() {
      stopAll(VOICE_STATES.STOPPED);
    }
    if (typeof document !== "undefined") {
      document.addEventListener("visibilitychange", handleHide);
    }
    if (typeof window !== "undefined") {
      window.addEventListener("pagehide", handleUnload);
    }
    return () => {
      stopAll(VOICE_STATES.IDLE);
      if (typeof document !== "undefined") {
        document.removeEventListener("visibilitychange", handleHide);
      }
      if (typeof window !== "undefined") {
        window.removeEventListener("pagehide", handleUnload);
      }
    };
  }, [stopAll]);

  const startMeterFromStream = useCallback((stream, playback = null) => {
    if (typeof window === "undefined") return;
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) return;
    try {
      const ctx = playback || new Ctx();
      audioCtxRef.current = ctx;
      const src = playback ? ctx.createMediaElementSource(stream) : ctx.createMediaStreamSource(stream);
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 256;
      src.connect(analyser);
      if (playback) analyser.connect(ctx.destination);
      const buf = new Uint8Array(analyser.frequencyBinCount);
      let lastPush = 0;
      const tick = (now) => {
        if (!audioCtxRef.current) return;
        analyser.getByteTimeDomainData(buf);
        let sum = 0;
        for (let i = 0; i < buf.length; i++) {
          const v = (buf[i] - 128) / 128;
          sum += v * v;
        }
        const rms = Math.sqrt(sum / buf.length);
        if (now - lastPush > 60) {
          lastPush = now;
          setAudioLevel(Math.min(1, Math.round(rms * 400) / 100));
        }
        rafRef.current = requestAnimationFrame(tick);
      };
      rafRef.current = requestAnimationFrame(tick);
    } catch {}
  }, []);

  const grantConsent = useCallback(async () => {
    if (!sessionId || !recordConsent) return false;
    setSpeechProblem("");
    setVoiceError("");
    try {
      await recordConsent(sessionId, {
        scope: "MIC_TRANSCRIPTION",
        granted: true,
        policyVersion: "evi-voice-v1",
      });
      setMicConsented(true);
      setVoiceNotice("Đã cấp quyền thu âm chép lời nháp cho phiên này.");
      return true;
    } catch (err) {
      setVoiceError(err?.message || "Không lưu được xác nhận quyền micro.");
      return false;
    }
  }, [sessionId, recordConsent]);

  const revokeConsent = useCallback(async () => {
    stopAll(VOICE_STATES.TEXT_ONLY);
    setDraftTranscript("");
    setVoiceError("");
    if (sessionId && recordConsent) {
      try {
        await recordConsent(sessionId, {
          scope: "MIC_TRANSCRIPTION",
          granted: false,
          policyVersion: "evi-voice-v1",
        });
      } catch {}
    }
    setMicConsented(false);
    setVoiceNotice("Đã thu hồi quyền thu âm. Bạn có thể tiếp tục nhập chữ bất cứ lúc nào.");
  }, [sessionId, recordConsent, stopAll]);

  useEffect(() => {
    replay.current = null;
    setSpeechProblem("");
    setVoiceError("");
    setVoiceNotice("");
    setDraftTranscript("");
    stopAll();
  }, [sessionId, replayKey, disabled, stopAll]);

  const speakLocal = useCallback((text, local, onDone) => {
    if (!replayKey || disabled || !local?.localService || !text) return;
    stopSpeaking();
    const utterance = new SpeechSynthesisUtterance(text);
    localSpeech.current = utterance;
    utterance.lang = local.lang;
    utterance.voice = local;
    setSpeechProblem("");
    setVoiceError("");
    setVoiceState(VOICE_STATES.SPEAKING);
    utterance.onend = utterance.onerror = (event) => {
      if (localSpeech.current !== utterance) return;
      localSpeech.current = null;
      if (event.type === "error") setSpeechProblem("Thiết bị không đọc được câu hỏi. Hãy thử lại.");
      setVoiceState(VOICE_STATES.IDLE);
      onDone?.();
    };
    window.speechSynthesis.speak(utterance);
  }, [disabled, replayKey, stopSpeaking]);

  const speakCard = useCallback(async (cardId, onPlaybackEnd) => {
    if (disabled || !sessionId || !cardId || !fetchSpeech) return false;
    if (muted) {
      setVoiceNotice("Loa đang tắt tiếng. Phụ đề câu hỏi vẫn hiển thị bên dưới.");
      return false;
    }
    stopMediaTracks();
    stopSpeaking();

    setSpeechProblem("");
    if (replayKey && window.AudioContext) {
      try {
        playbackContext.current = new AudioContext();
        playbackContext.current.resume().catch(() => {});
      } catch {}
    }
    const playbackId = `pb-${Date.now()}-${++playbackSeqRef.current}`;
    const mySeq = playbackSeqRef.current;
    const ctrl = new AbortController();
    speechAbortRef.current = ctrl;
    setVoiceError("");
    setVoiceNotice("");
    setVoiceState(VOICE_STATES.SPEAKING);
    const t0 = typeof performance !== "undefined" ? performance.now() : Date.now();

    try {
      const { blob, playbackId: returnedId } = replayKey && replay.current?.key === cardId
        ? { blob: replay.current.blob, playbackId } : await fetchSpeech(sessionId, {
        cardId,
        playbackId,
        signal: ctrl.signal,
      });
      if (mySeq !== playbackSeqRef.current) return false;
      if (isStalePlaybackId(playbackId, returnedId)) {
        stopSpeaking();
        return false;
      }
      if (replayKey === cardId) replay.current = { key: cardId, blob };
      const ttsMs = Math.round((typeof performance !== "undefined" ? performance.now() : Date.now()) - t0);
      setLastLatency((prev) => ({ ...prev, ttsMs }));
      const url = URL.createObjectURL(blob);
      objectUrlRef.current = url;
      const audio = new Audio(url);
      audioElRef.current = audio;
      if (playbackContext.current?.state === "running") startMeterFromStream(audio, playbackContext.current);
      audio.onended = () => {
        if (mySeq === playbackSeqRef.current) {
          stopSpeaking();
          setVoiceState(VOICE_STATES.IDLE);
          onPlaybackEnd?.();
        }
      };
      audio.onerror = () => {
        if (mySeq === playbackSeqRef.current) {
          stopSpeaking();
          replay.current = null;
          if (replayKey) setSpeechProblem("Không phát được âm thanh trên thiết bị. Hãy thử lại.");
          setVoiceError("Không phát được âm thanh trên thiết bị. Hãy đọc phụ đề hoặc thử lại.");
          setVoiceState(VOICE_STATES.ERROR);
        }
      };
      await audio.play();
      return true;
    } catch (err) {
      if (err?.name === "AbortError" || mySeq !== playbackSeqRef.current) {
        return false;
      }
      stopSpeaking();
      if (replayKey) setSpeechProblem(err?.httpStatus === 429
        ? "Gemini đang giới hạn lượt đọc. Bạn có thể thử lại sau."
        : err?.message || "Evi chưa đọc được câu hỏi. Hãy thử lại.");
      setVoiceError(err?.message || "Không tổng hợp được giọng nói. Vui lòng đọc phụ đề hoặc dùng nhập chữ.");
      setVoiceState(VOICE_STATES.ERROR);
      return false;
    }
  }, [disabled, sessionId, replayKey, fetchSpeech, muted, stopMediaTracks, stopSpeaking, startMeterFromStream]);

  const submitBlobForTranscription = useCallback(async (blob, ext = "webm") => {
    if (!sessionId || !transcribeAudio) return null;
    if (!blob || blob.size === 0) {
      setVoiceError("Không ghi nhận được âm thanh. Hãy thử nói lại hoặc chuyển sang gõ chữ.");
      setVoiceState(VOICE_STATES.IDLE);
      return null;
    }
    if (blob.size > MAX_VOICE_BYTES) {
      setVoiceError("Đoạn ghi âm vượt quá 8 MiB. Hãy ghi câu ngắn hơn hoặc gõ chữ.");
      setVoiceState(VOICE_STATES.ERROR);
      return null;
    }

    const ctrl = new AbortController();
    sttAbortRef.current = ctrl;
    setVoiceState(VOICE_STATES.TRANSCRIBING);
    setVoiceError("");
    const t0 = typeof performance !== "undefined" ? performance.now() : Date.now();
    try {
      const res = await transcribeAudio(sessionId, {
        audioBlob: blob,
        filename: `evi-turn.${ext}`,
        signal: ctrl.signal,
      });
      if (ctrl.signal.aborted) return null;
      const sttMs = Math.round((typeof performance !== "undefined" ? performance.now() : Date.now()) - t0);
      setLastLatency((prev) => ({ ...prev, sttMs: res?.latency_ms || sttMs }));
      if (res?.empty || !res?.transcript?.trim()) {
        setVoiceError("Không nghe rõ lời nói hoặc chỉ có khoảng lặng. Hãy nói lại hoặc gõ trực tiếp.");
        setVoiceState(VOICE_STATES.IDLE);
        return null;
      }
      setDraftTranscript(res.transcript.trim());
      setVoiceState(VOICE_STATES.REVIEW_TRANSCRIPT);
      return res.transcript.trim();
    } catch (err) {
      if (err?.name === "AbortError") return null;
      if (err?.httpStatus === 403) {
        setMicConsented(false);
      }
      setVoiceError(err?.message || "Chép lời thất bại. Bạn có thể gõ trực tiếp câu trả lời bên dưới.");
      setVoiceState(VOICE_STATES.ERROR);
      return null;
    } finally {
      if (sttAbortRef.current === ctrl) sttAbortRef.current = null;
    }
  }, [sessionId, transcribeAudio]);

  const startListening = useCallback(async () => {
    if (disabled || !micConsented) return false;
    if (!isVoiceCaptureSupported()) {
      setVoiceError("Trình duyệt hoặc thiết bị hiện tại không hỗ trợ thu âm (getUserMedia/MediaRecorder). Hãy dùng nhập chữ.");
      setVoiceState(VOICE_STATES.TEXT_ONLY);
      return false;
    }
    stopSpeaking();
    setVoiceError("");
    setVoiceNotice("");
    const seq = ++captureSeq.current;
    setSpeechProblem("");
    setVoiceState(VOICE_STATES.REQUESTING_MIC);

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      if (seq !== captureSeq.current) {
        stream.getTracks().forEach(track => track.stop());
        return false;
      }
      mediaStreamRef.current = stream;
      const mime = pickSupportedAudioMime();
      const recorder = mime ? new window.MediaRecorder(stream, { mimeType: mime }) : new window.MediaRecorder(stream);
      chunksRef.current = [];
      recorder.ondataavailable = (ev) => {
        if (seq === captureSeq.current && ev.data && ev.data.size > 0) chunksRef.current.push(ev.data);
      };
      recorder.onstop = () => {
        if (seq !== captureSeq.current) return;
        const recordedType = recorder.mimeType || mime || "audio/webm";
        const ext = recordedType.includes("ogg") ? "ogg" : recordedType.includes("mp4") ? "m4a" : "webm";
        const blob = new Blob(chunksRef.current, { type: recordedType });
        chunksRef.current = [];
        stopMediaTracks();
        submitBlobForTranscription(blob, ext);
      };
      recorder.onerror = () => {
        if (seq !== captureSeq.current) return;
        stopMediaTracks();
        setVoiceError("Gặp lỗi khi thu âm từ micro. Hãy chuyển sang gõ chữ hoặc thử lại.");
        setVoiceState(VOICE_STATES.ERROR);
      };
      recorderRef.current = recorder;
      recorder.start(250);
      startMeterFromStream(stream);
      setVoiceState(VOICE_STATES.LISTENING);

      recordTimerRef.current = setTimeout(() => {
        if (recorderRef.current && recorderRef.current.state === "recording") {
          setVoiceNotice("Đã đạt giới hạn 60 giây mỗi lượt thu âm, đang chuyển sang chép lời.");
          try {
            recorderRef.current.stop();
          } catch {}
        }
      }, MAX_RECORD_MS);
      return true;
    } catch (err) {
      if (seq !== captureSeq.current) return false;
      stopMediaTracks();
      const name = err?.name || "";
      if (name === "NotAllowedError" || name === "PermissionDeniedError") {
        setVoiceError("Quyền truy cập micro đã bị từ chối trên trình duyệt. Hãy bật lại quyền mic hoặc tiếp tục bằng nhập chữ.");
      } else if (name === "NotFoundError" || name === "DevicesNotFoundError") {
        setVoiceError("Không tìm thấy micro trên thiết bị. Hãy tiếp tục bằng nhập chữ.");
      } else {
        setVoiceError(err?.message || "Không mở được micro. Hãy tiếp tục bằng nhập chữ.");
      }
      setVoiceState(VOICE_STATES.TEXT_ONLY);
      return false;
    }
  }, [disabled, micConsented, stopSpeaking, stopMediaTracks, startMeterFromStream, submitBlobForTranscription]);

  const stopListeningAndTranscribe = useCallback(() => {
    if (recorderRef.current && recorderRef.current.state === "recording") {
      try {
        recorderRef.current.stop();
      } catch {
        stopMediaTracks();
        setVoiceState(VOICE_STATES.IDLE);
      }
    } else {
      stopMediaTracks();
      setVoiceState(VOICE_STATES.IDLE);
    }
  }, [stopMediaTracks]);

  const bargeIn = useCallback(async () => {
    const bargeInMs = stopSpeaking();
    setLastLatency((prev) => ({ ...prev, bargeInMs }));
    if (micConsented) {
      await startListening();
    } else {
      setVoiceState(VOICE_STATES.STOPPED);
    }
    return bargeInMs;
  }, [micConsented, startListening, stopSpeaking]);

  const switchToTextOnly = useCallback(() => {
    stopAll(VOICE_STATES.TEXT_ONLY);
    setDraftTranscript("");
  }, [stopAll]);

  const clearDraft = useCallback(() => {
    setDraftTranscript("");
    setVoiceState(VOICE_STATES.IDLE);
  }, []);

  return {
    voiceState,
    setVoiceState,
    micConsented,
    muted,
    setMuted,
    draftTranscript,
    setDraftTranscript,
    voiceError,
    setVoiceError,
    voiceNotice,
    setVoiceNotice,
    audioLevel,
    lastLatency,
    grantConsent,
    revokeConsent,
    speakLocal,
    speechProblem,
    hasReplay: Boolean(replayKey && replay.current?.key === replayKey),
    speakCard,
    stopSpeaking,
    startListening,
    stopListeningAndTranscribe,
    bargeIn,
    switchToTextOnly,
    clearDraft,
    stopAll,
  };
}
