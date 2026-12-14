import { useState } from "react";

export function SiteTheme() {
  const [dark, setDark] = useState(() => document.documentElement.dataset.theme === "dark");

  function toggle() {
    const next = dark ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("ce-theme-v7", next); } catch {}
    setDark(!dark);
  }

  return (
    <button
      type="button"
      className="theme-toggle"
      id="theme-toggle"
      aria-label="Chuyển giao diện sáng hoặc tối"
      aria-pressed={dark}
      title={dark ? "Chuyển sang giao diện sáng" : "Chuyển sang giao diện tối"}
      onClick={toggle}
    >
      <svg className="icon-sun" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <circle cx="12" cy="12" r="4" />
        <path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l2 2m10 10 2 2M5 19l2-2M17 7l2-2" />
      </svg>
      <svg className="icon-moon" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M20.9 13.35A9 9 0 0 1 10.65 3.1 9 9 0 1 0 20.9 13.35z" />
      </svg>
    </button>
  );
}

export function trackSpotlight(event) {
  if (typeof window === "undefined") return;
  if (!window.matchMedia("(prefers-reduced-motion: no-preference)").matches) return;
  const card = event.target.closest(".card-glow");
  if (!card) return;
  const bounds = card.getBoundingClientRect();
  card.style.setProperty("--mx", event.clientX - bounds.left + "px");
  card.style.setProperty("--my", event.clientY - bounds.top + "px");
}
