import { useCallback, useEffect, useRef, useState } from "react";

const RUNNING_STATUSES = new Set(["CREATED", "PREPARING"]);

export function nextDraftIdempotencyKey(currentKey, prefix = "turn") {
  if (currentKey) return currentKey;
  if (typeof globalThis.crypto?.randomUUID === "function") {
    return `${prefix}-${globalThis.crypto.randomUUID()}`;
  }
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

export function isSessionBusy(session) {
  if (!session) return false;
  return RUNNING_STATUSES.has(session.status) || Boolean(session.activeTurn);
}

export function useEviSession({ storageKey, fetchSession, initialSessionId = null }) {
  const [sessionId, setSessionId] = useState(() => {
    if (initialSessionId) return initialSessionId;
    if (!storageKey || typeof window === "undefined") return null;
    try {
      return window.sessionStorage.getItem(storageKey) || null;
    } catch {
      return null;
    }
  });
  const [session, setSession] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [offline, setOffline] = useState(() => (typeof navigator !== "undefined" ? navigator.onLine === false : false));
  const lastSeqRef = useRef(0);
  const eventsRef = useRef([]);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const onOff = () => setOffline(true);
    const onOn = () => setOffline(false);
    window.addEventListener("offline", onOff);
    window.addEventListener("online", onOn);
    return () => {
      window.removeEventListener("offline", onOff);
      window.removeEventListener("online", onOn);
    };
  }, []);

  const selectSession = useCallback((nextId) => {
    lastSeqRef.current = 0;
    eventsRef.current = [];
    setSession(null);
    setError("");
    setSessionId(nextId || null);
    if (storageKey && typeof window !== "undefined") {
      try {
        if (nextId) window.sessionStorage.setItem(storageKey, nextId);
        else window.sessionStorage.removeItem(storageKey);
      } catch {}
    }
  }, [storageKey]);

  const reload = useCallback(async ({ resetEvents = false } = {}) => {
    if (!sessionId) return null;
    if (resetEvents) {
      lastSeqRef.current = 0;
      eventsRef.current = [];
    }
    const afterSeq = resetEvents ? 0 : lastSeqRef.current;
    const data = await fetchSession(sessionId, afterSeq);
    const mergedMap = new Map(eventsRef.current.map((ev) => [ev.seq, ev]));
    for (const ev of data.events || []) {
      mergedMap.set(ev.seq, ev);
    }
    const mergedEvents = Array.from(mergedMap.values()).sort((a, b) => a.seq - b.seq);
    eventsRef.current = mergedEvents;
    lastSeqRef.current = Math.max(
      data.lastSeq || 0,
      mergedEvents.length ? mergedEvents[mergedEvents.length - 1].seq : 0
    );
    const nextSession = { ...data, events: mergedEvents };
    setSession(nextSession);
    setError("");
    return nextSession;
  }, [sessionId, fetchSession]);

  const busy = isSessionBusy(session);

  useEffect(() => {
    if (!sessionId) return;
    let active = true;

    async function loadInitial() {
      setLoading(true);
      try {
        await reload({ resetEvents: true });
      } catch (err) {
        if (!active) return;
        if (err?.httpStatus === 404) {
          selectSession(null);
        } else {
          setError(err?.message || "Không tải được trạng thái phiên Evi.");
        }
      } finally {
        if (active) setLoading(false);
      }
    }

    loadInitial();
    return () => {
      active = false;
    };
  }, [sessionId, reload, selectSession]);

  useEffect(() => {
    if (!sessionId || !busy) return;
    let active = true;
    const timer = setTimeout(async () => {
      if (!active) return;
      try {
        if (typeof document === "undefined" || document.visibilityState === "visible") {
          await reload({ resetEvents: false });
        } else {
          setSession((prev) => (prev ? { ...prev } : prev));
        }
      } catch (err) {
        if (!active) return;
        if (err?.httpStatus === 404) {
          selectSession(null);
        } else {
          setError(err?.message || "Không tải được trạng thái phiên Evi.");
        }
      }
    }, 1000);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [sessionId, busy, session, reload, selectSession]);

  return {
    sessionId,
    session,
    loading,
    error,
    setError,
    offline,
    selectSession,
    reload,
    busy,
  };
}
