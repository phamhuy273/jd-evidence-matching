import { useId } from "react";

export function BrandLogo({ size = 34 }) {
  const uid = useId().replace(/:/g, "");
  const leftUpper = `ce-lu-${uid}`;
  const leftLower = `ce-ll-${uid}`;
  const rightUpper = `ce-ru-${uid}`;
  const rightLower = `ce-rl-${uid}`;
  const rightInner = `ce-ri-${uid}`;
  const linkTrace = `ce-tr-${uid}`;

  return (
    <span className="ce-logo-mark" style={{ width: size, height: size }} aria-hidden="true">
      <svg width={size} height={size} viewBox="0 0 64 64" fill="none">
        <defs>
          <linearGradient id={leftUpper} x1="25" y1="15" x2="9" y2="33" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#60A5FA" />
            <stop offset="58%" stopColor="#93C5FD" />
            <stop offset="100%" stopColor="#C4D9FF" />
          </linearGradient>
          <linearGradient id={leftLower} x1="10" y1="32" x2="26" y2="49" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#3B82F6" />
            <stop offset="55%" stopColor="#7CB2FF" />
            <stop offset="100%" stopColor="#C4D9FF" />
          </linearGradient>
          <linearGradient id={linkTrace} x1="25" y1="16" x2="39" y2="30" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#60A5FA" />
            <stop offset="100%" stopColor="#7C5CFF" />
          </linearGradient>
          <linearGradient id={rightUpper} x1="39" y1="16" x2="55" y2="32" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#60A5FA" />
            <stop offset="100%" stopColor="#3B5BFF" />
          </linearGradient>
          <linearGradient id={rightLower} x1="54" y1="32" x2="38" y2="48" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#C5BAFF" />
            <stop offset="55%" stopColor="#9F85FF" />
            <stop offset="100%" stopColor="#7C5CFF" />
          </linearGradient>
          <linearGradient id={rightInner} x1="39" y1="48" x2="25" y2="33" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#8B5CF6" />
            <stop offset="55%" stopColor="#4F46E5" />
            <stop offset="100%" stopColor="#1D4ED8" />
          </linearGradient>
        </defs>

        {/* Left lower fold (underneath left upper ribbon) */}
        <path
          d="M 10.5 32 L 24.5 46"
          stroke={`url(#${leftLower})`}
          strokeWidth="7.4"
          strokeLinecap="round"
        />
        {/* Left upper ribbon (< top wing) */}
        <path
          d="M 24.5 18 L 10.5 32"
          stroke={`url(#${leftUpper})`}
          strokeWidth="7.4"
          strokeLinecap="round"
        />
        {/* Inner circuit trace from top-left ring to center-right node */}
        <path
          d="M 26.5 20 L 38 30.5"
          stroke={`url(#${linkTrace})`}
          strokeWidth="3.6"
          strokeLinecap="round"
        />
        {/* Top-left hollow ring node */}
        <circle cx="24.5" cy="18" r="5" fill="#FFFFFF" stroke="#5B9BFF" strokeWidth="3.1" />
        {/* Center-right solid node */}
        <circle cx="38.5" cy="30.8" r="4.6" fill="#7C5CFF" />

        {/* Right upper wing */}
        <path
          d="M 39.5 18 L 53.5 32"
          stroke={`url(#${rightUpper})`}
          strokeWidth="7.4"
          strokeLinecap="round"
        />
        {/* Right inner branch ending at center-left solid node */}
        <path
          d="M 39.5 46 L 26.5 33.5"
          stroke={`url(#${rightInner})`}
          strokeWidth="7.4"
          strokeLinecap="round"
        />
        {/* Right lower ribbon fold */}
        <path
          d="M 53.5 32 L 39.5 46"
          stroke={`url(#${rightLower})`}
          strokeWidth="7.4"
          strokeLinecap="round"
        />
        {/* Center-left solid deep-indigo node */}
        <circle cx="26.2" cy="33.2" r="4.7" fill="#1E40AF" />
      </svg>
    </span>
  );
}

export function BrandWordmark({ className = "brand-wordmark" }) {
  return (
    <span className={className}>
      <span className="brand-word-code">Code</span>{" "}
      <span className="brand-word-evidence">Evidence</span>
    </span>
  );
}
