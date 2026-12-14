import { useCallback, useEffect, useRef, useState } from "react";
import { VOICE_STATES } from "./useVoiceTurn.js";

export const DEFAULT_SILENCE_MS = 800;

export function shouldTriggerSilenceStop({ speechStarted, silenceElapsedMs, silenceMs = DEFAULT_SILENCE_MS }) {
  return Boolean(speechStarted) && silenceElapsedMs >= Math.max(400, Number(silenceMs) || DEFAULT_SILENCE_MS);
}

export function useHandsFreeVoice({
  enabledByCapability = false,
  role = "STUDENT",
  voice,
  onAutoSubmitStudent,
  defaultSilenceMs = DEFAULT_SILENCE_MS,
}) {
  const [enabled, setEnabled] = useState(false);
  const [silenceMs, setSilenceMs] = useState(defaultSilenceMs);
  const [autoSendCountdown, setAutoSendCountdown] = useState(0);
  const [echoWarning, setEchoWarning] = useState("");

  const speechStartedRef = useRef(false);
  const silenceStartRef = useRef(0);
  const speakStartedAtRef = useRef(0);
  const countdownTimerRef = useRef(null);

  const isEmployer = role === "EMPLOYER";
  const active = Boolean(enabledByCapability && enabled && voice?.micConsented);

  const cancelAutoSend = useCallback(() => {
    if (countdownTimerRef.current) {
      clearInterval(countdownTimerRef.current);
      countdownTimerRef.current = null;
    }
    setAutoSendCountdown(0);
  }, []);

  useEffect(() => {
    if (!voice?.micConsented && enabled) {
      setEnabled(false);
      cancelAutoSend();
    }
  }, [voice?.micConsented, enabled, cancelAutoSend]);

  useEffect(() => {
    if (voice?.voiceState === VOICE_STATES.SPEAKING) {
      speakStartedAtRef.current = Date.now();
    } else {
      speakStartedAtRef.current = 0;
    }
  }, [voice?.voiceState]);

  // Escape shortcut lets HR or SV stop speaking / barge-in immediately
  useEffect(() => {
    if (typeof window === "undefined") return;
    function onKeyDown(ev) {
      if (ev.key === "Escape" && voice?.voiceState === VOICE_STATES.SPEAKING) {
        if (active) {
          voice.bargeIn();
        } else {
          voice.stopSpeaking();
        }
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [active, voice]);

  // Silence-window VAD when actively listening in optional hands-free mode
  useEffect(() => {
    if (!active || voice?.voiceState !== VOICE_STATES.LISTENING) {
      speechStartedRef.current = false;
      silenceStartRef.current = 0;
      return;
    }
    const level = Number(voice.audioLevel || 0);
    const now = Date.now();
    if (level >= 0.08) {
      speechStartedRef.current = true;
      silenceStartRef.current = 0;
      return;
    }
    if (speechStartedRef.current) {
      if (!silenceStartRef.current) silenceStartRef.current = now;
      if (shouldTriggerSilenceStop({
        speechStarted: speechStartedRef.current,
        silenceElapsedMs: now - silenceStartRef.current,
        silenceMs,
      })) {
        speechStartedRef.current = false;
        silenceStartRef.current = 0;
        voice.stopListeningAndTranscribe();
      }
    }
  }, [active, voice?.voiceState, voice?.audioLevel, silenceMs, voice]);

  // Echo guard during TTS playback
  useEffect(() => {
    if (!active || voice?.voiceState !== VOICE_STATES.SPEAKING) return;
    if (speakStartedAtRef.current && Date.now() - speakStartedAtRef.current < 350 && Number(voice.audioLevel || 0) > 0.45) {
      setEchoWarning("Phát hiện tín hiệu loa ngoài ngay khi Evi bắt đầu đọc — đã chuyển về Bấm để nói để tránh vọng âm.");
      setEnabled(false);
    }
  }, [active, voice?.voiceState, voice?.audioLevel]);

  // Optional cancellable auto-submit for SV only (HR must always approve manually)
  useEffect(() => {
    cancelAutoSend();
    if (!active || isEmployer || voice?.voiceError || voice?.voiceState !== VOICE_STATES.REVIEW_TRANSCRIPT) return;
    const text = String(voice.draftTranscript || "").trim();
    if (!text || !onAutoSubmitStudent) return;

    let remaining = 3;
    setAutoSendCountdown(remaining);
    countdownTimerRef.current = setInterval(async () => {
      remaining -= 1;
      if (remaining > 0) {
        setAutoSendCountdown(remaining);
      } else {
        cancelAutoSend();
        const ok = await onAutoSubmitStudent(text);
        if (ok !== false) voice.clearDraft();
      }
    }, 1000);
    return () => cancelAutoSend();
  }, [active, isEmployer, voice?.voiceState, voice?.draftTranscript, voice?.voiceError, onAutoSubmitStudent, cancelAutoSend, voice?.clearDraft]);

  return {
    enabled,
    setEnabled: (val) => {
      setEchoWarning("");
      cancelAutoSend();
      setEnabled(Boolean(val));
    },
    silenceMs,
    setSilenceMs,
    autoSendCountdown,
    cancelAutoSend,
    echoWarning,
  };
}
