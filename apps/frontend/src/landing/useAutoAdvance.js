import { useEffect, useRef, useState } from "react";

export function useAutoAdvance(count, delay, initialIndex = 0) {
  const ref = useRef(null);
  const [index, setIndex] = useState(initialIndex);
  const [cycle, setCycle] = useState(0);
  const [paused, setPaused] = useState(false);
  const [keyboardFocused, setKeyboardFocused] = useState(false);
  const [inView, setInView] = useState(false);
  const [pageVisible, setPageVisible] = useState(true);
  const [reducedMotion, setReducedMotion] = useState(false);

  useEffect(() => {
    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const syncMotion = () => setReducedMotion(motion.matches);
    const syncPage = () => setPageVisible(!document.hidden);
    syncMotion();
    syncPage();
    motion.addEventListener("change", syncMotion);
    document.addEventListener("visibilitychange", syncPage);

    const observer = typeof IntersectionObserver === "undefined" ? null :
      new IntersectionObserver(([entry]) => setInView(entry.isIntersecting));
    if (observer && ref.current) observer.observe(ref.current);
    else setInView(true);
    return () => {
      observer?.disconnect();
      motion.removeEventListener("change", syncMotion);
      document.removeEventListener("visibilitychange", syncPage);
    };
  }, []);

  const visible = inView && pageVisible;
  const auto = !paused && !reducedMotion;
  const running = visible && auto && !keyboardFocused;
  useEffect(() => {
    if (!running) return undefined;
    const timer = setTimeout(() => setIndex((current) => (current + 1) % count), delay);
    return () => clearTimeout(timer);
  }, [running, index, cycle, count, delay]);

  function select(next) {
    setIndex(next);
    setCycle((current) => current + 1);
  }

  function toggle() {
    setPaused(!paused);
    setKeyboardFocused(false);
  }

  return {
    index, cycle, select, toggle, auto, running, visible, reducedMotion,
    containerProps: {
      ref,
      onFocus: (event) => setKeyboardFocused(event.target.matches(":focus-visible")),
      onBlur: (event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setKeyboardFocused(false);
      },
    },
  };
}
