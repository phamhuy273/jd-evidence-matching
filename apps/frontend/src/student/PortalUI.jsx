const paths = {
  jobs: "M4 7h16q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V9q0-2 2-2ZM8 7V5q0-2 2-2h4q2 0 2 2v2M2 12q10 4 20 0M12 13v3",
  profile: "M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM4 21v-2a5 5 0 0 1 5-5h6a5 5 0 0 1 5 5v2",
  applications: "M5 3h9l5 5v13H5ZM14 3v6h5M8 13h8m-8 4h5",
  search: "M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0ZM16 16l6 6",
  code: "M7 6l-6 6 6 6M17 6l6 6-6 6M14 3l-4 18",
  pin: "M20 10q0 5-8 12Q4 15 4 10a8 8 0 1 1 16 0ZM15 10a3 3 0 1 1-6 0 3 3 0 1 1 6 0Z",
  mode: "M3 4h18v13H3ZM12 17v4m-5 0h10",
  calendar: "M3 5h18v16H3ZM3 10h18M8 3v4m8-4v4",
  exit: "M10 4H4v16h6m-1-8h12m-5-5 5 5-5 5",
  arrow: "M3 12h17m-6-6 6 6-6 6",
  upload: "M12 16V3m-5 5 5-5 5 5M4 15v5h16v-5",
};
export function Icon({ name, size = 18 }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={paths[name]} /></svg>;
}

export function PortalHeading({ title, children }) {
  return <div className="student-banner">
    <svg className="student-wave" viewBox="0 0 600 200" preserveAspectRatio="none" aria-hidden="true">
      {Array.from({length: 34}, (_, i) => <path key={i} fill="none" stroke="currentColor"
        d={"M0 " + (190 + i * 2) + " C220 " + (200 - i * 9) + " 310 " + (-160 + i * 12) + " 620 " + (104 - i * 5)} />)}
    </svg>
    <h1>{title}</h1><p>{children}</p>
  </div>;
}

const modes = { ONSITE: "Tại văn phòng", HYBRID: "Kết hợp", REMOTE: "Từ xa" };
export function JobInfo({ item }) {
  const initials = item.company.trim().split(/\s+/).slice(0,2).map(word => word[0]).join("").toUpperCase();
  return <>
    <div className="student-company"><b aria-hidden="true">{initials}</b><span>{item.company}</span>
      <small>{item.level === "INTERN" ? "Intern" : item.level === "FRESHER" ? "Fresher" : item.level}</small>
    </div>
    <div className="student-meta">
      {item.location && <span><Icon name="pin" size={16}/>{item.location}</span>}
      {item.workMode && <span><Icon name="mode" size={16}/>{modes[item.workMode] ?? item.workMode}</span>}
    </div>
  </>;
}

export function Deadline({ date }) {
  return <span className="student-date"><Icon name="calendar" size={16}/>Hạn {date.split("-").reverse().join("/")}</span>;
}
