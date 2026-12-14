import { memo, useId } from "react";
import "../styles/repository-map.css";

// Each stack represents one file in the illustrative demo. Its top plate
// is the operation the visitor can locate in the editor.
const modules = [
  { id: "spring", x: 172, y: 168, symbol: "signWith()", mark: "M-9-7l-8 7 8 7M9-7l8 7-8 7M3-10l-6 20" },
  { id: "nestjs", x: 356, y: 193, symbol: "@Post()", mark: "M-15-7h26l-5-5m5 5-5 5M15 7h-26l5-5m-5 5 5 5" },
  { id: "postgres", x: 540, y: 168, symbol: "ON CONFLICT", mark: "M-12-7a12 5 0 1 0 24 0 12 5 0 1 0-24 0v14a12 5 0 0 0 24 0V-7M-12 0a12 5 0 0 0 24 0" },
];

function Stack({ item, selected, phase, lines }) {
  const { x, y, symbol, mark } = item;
  return <g transform={"translate("+x+" "+y+")"} className="repo-stack"
    data-open={selected && phase >= 1} data-found={selected && phase >= 3}>
    <path d="M-66 4 0 38 66 4 0-30Z" fill="var(--map-shadow)" />
    {[0, 1, 2].map(i => <g key={i} className="repo-plate" style={{ "--layer": i }}>
      <path d="M-56 0v8l56 29 56-29V0L0 29Z" className="plate-side"/>
      <path d="M-56 0 0 29V37L-56 8Z" fill="#153fac" opacity=".13" />
      <path d="M-56 0 0-29 56 0 0 29Z" className="plate-top"/>
      {i === 2 ? <path d={mark} transform="scale(1.1 .86)" fill="none" stroke="currentColor"
        strokeLinecap="round" strokeLinejoin="round" strokeWidth="2.5"/> :
        <path d="M-20-3l16-8m-10 12L7-10M-6 5l22-11M2 9l10-5" fill="none" stroke="currentColor" strokeWidth="2"/>}
      <path d="M15 25l9-5m4-2 4-2" fill="none" stroke="currentColor" strokeWidth="1.6"/>
    </g>)}
    <g className="repo-symbol">
      <path d="M0-90v-10" stroke="currentColor" fill="none"/>
      <text x="0" y="-108" textAnchor="middle">{symbol} · {lines}</text>
    </g>
  </g>;
}

// Cache the surrounding city so only three file stacks change during playback.
const City = memo(function City() {
  const buildings = [];
  for (let row = 0; row < 14; row++) {
    for (let col = 0; col < 18; col++) {
      const x = col * 96 + row%2 * 48 - 60;
      const y = row * 24 - 28;
      if (x < 655 && x > 50 && y < 262) continue;
      const seed = (col*31 + row*23 + row*col*7) % 29;
      if (seed < 11 || y < 170 && x < 1300 && x > 50) continue;
      const height = 7 + (seed % 6) * 6 + (x > 1310 ? (seed%4)*12 : 0);
      buildings.push(<g key={row+"-"+col} transform={"translate("+x+" "+y+")"}>
        <path d={"M-39 0l39 20 39-20v-"+height+"l-39 20-39-20Z"} fill="var(--map-side)"/>
        <g transform={"translate(0 -"+height+")"}>
          <path d="M-39 0 0-20 39 0 0 20Z" fill="var(--map-top)"/>
          {seed%2 === 0 && <path d="M-15-2l13-7M-8 2 9-7M0 6l12-6" fill="none" strokeWidth="2"/>}
        </g>
      </g>);
    }
  }
  return <g stroke="var(--map-line)" strokeWidth=".85" strokeLinejoin="round">{buildings}</g>;
});

export function TraceField({ scenario, phase, running }) {
  const ordered = [...modules].sort((a,b) => Number(a.id === scenario.id) - Number(b.id === scenario.id));
  const grid = useId().replace(/:/g, "");
  return <svg viewBox="0 0 1440 280" preserveAspectRatio="none" data-playing={running} className="repo-landscape">
    <defs>
      <pattern id={grid} width="96" height="48" x="36" y="20" patternUnits="userSpaceOnUse">
        <path d="M0 0 96 48M0 48 96 0" fill="none" stroke="var(--map-line)" strokeWidth=".7" />
        <circle cx="48" cy="24" r="1.6" fill="var(--map-line)"/>
      </pattern>
    </defs>
    <rect width="100%" height="100%" fill={"url(#"+grid+")"}/>
    <City/>
    {/* Draw the highlighted branch last so shared segments stay visible. */}
    {ordered.map(item => {
      const chosen = item.id === scenario.id;
      const {x,y} = item;
      const mid = x + (240-y)*2;
      const route = "M-30 240H"+(2*x-mid)+"L"+x+" "+y+" "+mid+" 240H710L875 156V0";
      return <g key={item.id} fill="none" strokeLinejoin="round" strokeWidth="2">
        <path d={route} stroke="var(--map-line)"/>
        {chosen && <path d={route} pathLength="1" className="repo-selection" data-phase={phase} style={{ "--branch": 1 - x/1040 }}/>}
        <circle cx={mid} cy="240" r="4" fill="var(--map-top)" stroke={chosen && phase >= 2 ? "var(--primary)" : "var(--map-line)"}/>
      </g>;
    })}
    {modules.map(item => <Stack key={item.id} item={item} selected={scenario.id === item.id} lines={scenario.lines} phase={phase}/>)}
  </svg>;
}
