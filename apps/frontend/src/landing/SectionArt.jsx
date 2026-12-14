import "../styles/section-art.css";

// Commit lanes stay in the margins of the hero and frame the closing link.
export function CommitLanes() {
  return <div className="commit-lanes" aria-hidden="true">
    {[false, true].map(reverse => <svg key={String(reverse)} viewBox="0 0 180 540" fill="none" preserveAspectRatio="none">
      <g stroke="currentColor" strokeWidth="2">
        <path d="M42 0v540M42 58c0 42 60 30 60 78v180c0 48-60 43-60 98"/>
        <path d="M102 160c0 41 50 30 50 74v26c0 36-50 26-50 56"/>
        {[[42,58],[42,165],[42,345],[42,414],[102,160],[102,316],[152,247]].map(([x,y],i) =>
          <circle key={i} cx={x} cy={y} r="7" className="lane-commit" style={{"--tick":i}}/>)}
      </g>
    </svg>)}
  </div>;
}

export function SourcePath({ path }) {
  const [directory, file] = path.split("/").slice(-2);
  return <span className="source-path">
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
      <circle cx="6" cy="18" r="3"/><circle cx="18" cy="6" r="3"/><path d="M6 3v12m12-6q0 9-9 9"/>
    </svg>
    main <b>/</b><span key={path}>{directory} <b>/</b> <strong>{file}</strong></span>
  </span>;
}

export function EvidenceLens({ index }) {
  const colors = ["#b6690a","#008968","#637495"];
  return <svg viewBox="0 0 340 144" className="section-art lens-art" fill="none" aria-hidden="true">
    <g stroke="currentColor" strokeLinecap="round" strokeWidth="6" opacity=".22">
      {[110,174,124,191,97,159,73].map((width,i) =>
        <path key={i} d={"M"+(i%3*20+30)+" "+(18+i*18)+"h"+width}/>)}
    </g>
    <g style={{transform:"translateY("+((index-1)*20)+"px)"}} className="lens-position">
      <path d="M30 72H208" stroke={colors[index]} strokeWidth="6" strokeLinecap="round"/>
      <path d="M244 94l24 24" stroke="currentColor" strokeWidth="11" strokeLinecap="round"/>
      <circle cx="220" cy="70" r="38" fill="var(--surface)" stroke="currentColor" strokeWidth="4"/>
      <g key={index} className="lens-mark">
        <path d={["M205 63h30m-30 11h18","M204 69l10 10 21-22","M207 68h26"][index]} stroke={colors[index]} strokeWidth="5" strokeLinecap="round" strokeLinejoin="round"/>
      </g>
    </g>
  </svg>;
}

export function StepStack({ index }) {
  return <svg viewBox="0 0 340 144" className="section-art step-art" aria-hidden="true">
    {["JD","{ }","Git","</>"].map((label,i) =>
      <g key={label} transform={"translate("+(i*65+28)+" 36) skewY(-13)"}>
        <g className="step-sheet" data-current={i===index}>
          <rect width="82" height="106" rx="7" fill="currentColor" stroke="var(--primary)" strokeWidth="1.4"/>
          <text x="14" y="38" fontSize="19" fontWeight="700">{label}</text>
          <path d="M15 57h50M15 69h37m-37 12h46" strokeWidth="4" strokeLinecap="round"/>
        </g>
      </g>)}
  </svg>;
}

export function CodeTree({ index }) {
  return <svg viewBox="0 0 340 144" className="section-art tree-art" fill="none" aria-hidden="true">
    {[0,1,2,3,4].map(i => {
      const y=16+i*28;
      const path="M25 72H72C112 72 96 "+y+" 148 "+y+"H238";
      return <g key={i} className="tree-branch" data-current={i===index}>
        <path d={path} stroke="currentColor" strokeWidth="1.8" pathLength="1"/>
        <circle cx="148" cy={y} r="5" fill="currentColor"/>
        {[0,1,2,3,4,5].map(k=><rect key={k} x={241+12*k} y={y-7} width="8" height="14" rx="2"
          fill="currentColor" opacity={.25+((k*3+i*4)%7)/9}/>)}
      </g>;
    })}
    <circle cx="25" cy="72" r="9" fill="#8bd5ff"/>
  </svg>;
}
