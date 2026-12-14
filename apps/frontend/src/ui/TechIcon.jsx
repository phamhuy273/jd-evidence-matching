const ICON_PROPS = {
  fill: "none",
  stroke: "currentColor",
  strokeWidth: "1.9",
  strokeLinecap: "round",
  strokeLinejoin: "round",
};

const TECH_CATALOG = [
  {
    key: "java",
    name: "Java",
    aliases: ["java", "jvm", "jdk", "maven", "gradle"],
    color: "#EA580C",
    bg: "#FFF7ED",
    marquee: true,
    render: (size) => (
      <svg width={size} height={size} viewBox="0 0 24 24" {...ICON_PROPS}>
        <path d="M17 8h1a4 4 0 1 1 0 8h-1" />
        <path d="M3 8h14v9a4 4 0 0 1-4 4H7a4 4 0 0 1-4-4Z" />
        <line x1="6" y1="2" x2="6" y2="4" />
        <line x1="10" y1="2" x2="10" y2="4" />
        <line x1="14" y1="2" x2="14" y2="4" />
      </svg>
    ),
  },
  {
    key: "spring-boot",
    name: "Spring Boot",
    aliases: ["spring boot", "springboot", "spring", "spring mvc", "spring data"],
    color: "#16A34A",
    bg: "#F0FDF4",
    marquee: true,
    render: (size) => (
      <svg width={size} height={size} viewBox="0 0 24 24" {...ICON_PROPS}>
        <path d="M12 22c4.97 0 9-4.03 9-9 0-3.5-2-7-6-10 0 3-2 5-5 5-3.87 0-7 3.13-7 7 0 3.87 3.13 7 9 7Z" />
        <path d="M8 15c2-1 5-3 7-6" />
      </svg>
    ),
  },
  {
    key: "spring-security",
    name: "Spring Security",
    aliases: ["spring security", "security", "oauth", "oauth2"],
    color: "#15803D",
    bg: "#ECFDF5",
    render: (size) => (
      <svg width={size} height={size} viewBox="0 0 24 24" {...ICON_PROPS}>
        <path d="M12 3l7 3v5c0 4.5-3 8.2-7 10-4-1.8-7-5.5-7-10V6l7-3Z" />
        <polyline points="9 12 11 14 15 10" />
      </svg>
    ),
  },
  {
    key: "python",
    name: "Python",
    aliases: ["python", "django", "flask"],
    color: "#2563EB",
    bg: "#EFF6FF",
    marquee: true,
    render: (size) => (
      <svg width={size} height={size} viewBox="0 0 24 24" {...ICON_PROPS}>
        <path d="M12 3c-3 0-4 1-4 3.5V9h5v1H6.5C4.5 10 3 11.5 3 14s1.5 4 3.5 4H8v-2.5C8 13.5 9.5 12 11.5 12h4c1.5 0 2.5-1 2.5-2.5V6.5C18 4 16 3 12 3Z" />
        <path d="M12 21c3 0 4-1 4-3.5V15h-5v-1h6.5c2 0 3.5-1.5 3.5-4s-1.5-4-3.5-4H16v2.5c0 2-1.5 3.5-3.5 3.5h-4C7 12 6 13 6 14.5v3C6 20 8 21 12 21Z" />
      </svg>
    ),
  },
  {
    key: "fastapi",
    name: "FastAPI",
    aliases: ["fastapi", "fast api"],
    color: "#0D9488",
    bg: "#F0FDFA",
    render: (size) => (
      <svg width={size} height={size} viewBox="0 0 24 24" {...ICON_PROPS}>
        <circle cx="12" cy="12" r="9" />
        <polygon points="13 6.5 8 13 12 13 11 17.5 16 11 12 11 13 6.5" fill="currentColor" stroke="none" />
      </svg>
    ),
  },
  {
    key: "typescript",
    name: "TypeScript",
    aliases: ["typescript", "ts"],
    color: "#2563EB",
    bg: "#EFF6FF",
    marquee: true,
    render: (size) => (
      <svg width={size} height={size} viewBox="0 0 24 24" {...ICON_PROPS}>
        <rect x="3" y="3" width="18" height="18" rx="3" />
        <path d="M7.5 11h5M10 11v6M15.8 11.5c-.8-.5-2-.4-2 .5 0 1 2.3.9 2.3 2.2 0 1-1.3 1.4-2.5.8" />
      </svg>
    ),
  },
  {
    key: "javascript",
    name: "JavaScript",
    aliases: ["javascript", "js", "node", "node.js", "nodejs", "express"],
    color: "#CA8A04",
    bg: "#FEFCE8",
    render: (size) => (
      <svg width={size} height={size} viewBox="0 0 24 24" {...ICON_PROPS}>
        <rect x="3" y="3" width="18" height="18" rx="3" />
        <path d="M10.5 10.5v4.5a1.8 1.8 0 0 1-3 1.3" />
        <path d="M16.2 11.4c-.7-.5-2-.4-2 .5 0 1 2.3.9 2.3 2.2 0 1-1.3 1.4-2.5.8" />
      </svg>
    ),
  },
  {
    key: "nestjs",
    name: "NestJS",
    aliases: ["nestjs", "nest.js", "nest"],
    color: "#E11D48",
    bg: "#FFF1F2",
    marquee: true,
    render: (size) => (
      <svg width={size} height={size} viewBox="0 0 24 24" {...ICON_PROPS}>
        <path d="M12 3l8 4.5v9L12 21l-8-4.5v-9L12 3Z" />
        <path d="M9 15V9l6 6V9" />
      </svg>
    ),
  },
  {
    key: "react",
    name: "React",
    aliases: ["react", "reactjs", "react.js", "next.js", "nextjs"],
    color: "#0284C7",
    bg: "#F0F9FF",
    marquee: true,
    render: (size) => (
      <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7">
        <circle cx="12" cy="12" r="2" fill="currentColor" stroke="none" />
        <ellipse cx="12" cy="12" rx="9" ry="3.8" />
        <ellipse cx="12" cy="12" rx="9" ry="3.8" transform="rotate(60 12 12)" />
        <ellipse cx="12" cy="12" rx="9" ry="3.8" transform="rotate(120 12 12)" />
      </svg>
    ),
  },
  {
    key: "postgresql",
    name: "PostgreSQL",
    aliases: ["postgresql", "postgres", "pgvector", "psql"],
    color: "#2563EB",
    bg: "#EFF6FF",
    marquee: true,
    render: (size) => (
      <svg width={size} height={size} viewBox="0 0 24 24" {...ICON_PROPS}>
        <ellipse cx="12" cy="5.5" rx="7.5" ry="3" />
        <path d="M4.5 5.5v13c0 1.66 3.36 3 7.5 3s7.5-1.34 7.5-3v-13" />
        <path d="M4.5 12c0 1.66 3.36 3 7.5 3s7.5-1.34 7.5-3" />
      </svg>
    ),
  },
  {
    key: "mysql",
    name: "MySQL",
    aliases: ["mysql", "mariadb", "sql"],
    color: "#0369A1",
    bg: "#F0F9FF",
    marquee: true,
    render: (size) => (
      <svg width={size} height={size} viewBox="0 0 24 24" {...ICON_PROPS}>
        <path d="M4 17c2-5 6-10 11-10 2.5 0 4 1.5 4 3.5S17.5 14 15 14c-2 0-3 1-4 3" />
        <circle cx="15" cy="10" r="1.1" fill="currentColor" stroke="none" />
      </svg>
    ),
  },
  {
    key: "redis",
    name: "Redis",
    aliases: ["redis", "cache", "caching"],
    color: "#DC2626",
    bg: "#FEF2F2",
    marquee: true,
    render: (size) => (
      <svg width={size} height={size} viewBox="0 0 24 24" {...ICON_PROPS}>
        <polygon points="12 3 21 8 12 13 3 8 12 3" />
        <polyline points="3 12.5 12 17.5 21 12.5" />
        <polyline points="3 16.5 12 21.5 21 16.5" />
      </svg>
    ),
  },
  {
    key: "docker",
    name: "Docker",
    aliases: ["docker", "dockerfile", "docker compose", "container"],
    color: "#0284C7",
    bg: "#F0F9FF",
    marquee: true,
    render: (size) => (
      <svg width={size} height={size} viewBox="0 0 24 24" {...ICON_PROPS}>
        <rect x="4" y="10" width="3.5" height="3" />
        <rect x="8.5" y="10" width="3.5" height="3" />
        <rect x="13" y="10" width="3.5" height="3" />
        <rect x="8.5" y="6" width="3.5" height="3" />
        <path d="M2 14.5c.8 3.5 3.8 5.5 8.5 5.5 5.5 0 9.5-2.5 11-6.5-1.2-.5-2.4-.5-3.5 0" />
      </svg>
    ),
  },
  {
    key: "jwt",
    name: "JWT",
    aliases: ["jwt", "json web token", "token", "auth"],
    color: "#7C3AED",
    bg: "#F5F3FF",
    render: (size) => (
      <svg width={size} height={size} viewBox="0 0 24 24" {...ICON_PROPS}>
        <circle cx="8" cy="14" r="4" />
        <path d="M11 11l8-8" />
        <path d="M16 6l2.5 2.5" />
        <path d="M13.5 8.5l2 2" />
      </svg>
    ),
  },
  {
    key: "rest-api",
    name: "REST API",
    aliases: ["rest api", "restful", "rest", "api", "graphql", "http"],
    color: "#0284C7",
    bg: "#F0F9FF",
    render: (size) => (
      <svg width={size} height={size} viewBox="0 0 24 24" {...ICON_PROPS}>
        <path d="M7 8l-4 4 4 4" />
        <path d="M17 8l4 4-4 4" />
        <path d="M14 5l-4 14" />
      </svg>
    ),
  },
  {
    key: "typeorm",
    name: "TypeORM",
    aliases: ["typeorm", "jpa", "hibernate", "orm", "sqlalchemy"],
    color: "#D97706",
    bg: "#FFFBEB",
    render: (size) => (
      <svg width={size} height={size} viewBox="0 0 24 24" {...ICON_PROPS}>
        <rect x="3" y="4" width="7" height="6" rx="1.5" />
        <rect x="14" y="4" width="7" height="6" rx="1.5" />
        <rect x="8.5" y="14" width="7" height="6" rx="1.5" />
        <path d="M10 7h4M6.5 10v4.5h2M17.5 10v4.5h-2" />
      </svg>
    ),
  },
  {
    key: "prisma",
    name: "Prisma",
    aliases: ["prisma"],
    color: "#4F46E5",
    bg: "#EEF2FF",
    render: (size) => (
      <svg width={size} height={size} viewBox="0 0 24 24" {...ICON_PROPS}>
        <path d="M12 3l8 15-8 3-8-3 8-15Z" />
        <path d="M12 3v18" />
      </svg>
    ),
  },
  {
    key: "kotlin",
    name: "Kotlin",
    aliases: ["kotlin"],
    color: "#7C3AED",
    bg: "#F5F3FF",
    render: (size) => (
      <svg width={size} height={size} viewBox="0 0 24 24" {...ICON_PROPS}>
        <polygon points="4 4 20 4 12 12 20 20 4 20 4 4" />
      </svg>
    ),
  },
  {
    key: "junit",
    name: "JUnit",
    aliases: ["junit", "mockmvc", "pytest", "jest", "testing", "unit test"],
    color: "#059669",
    bg: "#ECFDF5",
    render: (size) => (
      <svg width={size} height={size} viewBox="0 0 24 24" {...ICON_PROPS}>
        <path d="M9 3h6M10 3v5.5L5.2 17a2 2 0 0 0 1.7 3h10.2a2 2 0 0 0 1.7-3L14 8.5V3" />
        <path d="M7.5 15h9" />
      </svg>
    ),
  },
  {
    key: "html",
    name: "HTML",
    aliases: ["html", "thymeleaf", "css", "tailwind"],
    color: "#EA580C",
    bg: "#FFF7ED",
    render: (size) => (
      <svg width={size} height={size} viewBox="0 0 24 24" {...ICON_PROPS}>
        <polygon points="4 3 20 3 18.5 18 12 21 5.5 18 4 3" />
        <polyline points="8.5 9 15.5 9 15 14 12 15.5 9 14" />
      </svg>
    ),
  },
];

const FALLBACK_TECH = {
  key: "generic",
  color: "#2563EB",
  bg: "#EFF6FF",
  render: (size) => (
    <svg width={size} height={size} viewBox="0 0 24 24" {...ICON_PROPS}>
      <polyline points="16 18 22 12 16 6" />
      <polyline points="8 6 2 12 8 18" />
    </svg>
  ),
};

export const MARQUEE_TECHNOLOGIES = TECH_CATALOG.filter((item) => item.marquee);

export function resolveTechMeta(name) {
  const norm = String(name || "").trim().toLowerCase();
  if (!norm) return FALLBACK_TECH;
  for (const item of TECH_CATALOG) {
    if (item.aliases.some((alias) => norm === alias)) return item;
  }
  for (const item of TECH_CATALOG) {
    if (item.aliases.some((alias) => alias.length >= 3 && norm.includes(alias))) return item;
  }
  return FALLBACK_TECH;
}

export function TechIcon({ name, size = 16, badge = false, className = "" }) {
  const meta = resolveTechMeta(name);
  return (
    <span
      className={"tech-icon" + (badge ? " tech-icon--badge" : "") + (className ? " " + className : "")}
      style={{ "--tech-color": meta.color, "--tech-bg": meta.bg }}
      aria-hidden="true"
    >
      {meta.render(size)}
    </span>
  );
}
