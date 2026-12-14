import { MARQUEE_TECHNOLOGIES } from "../ui/TechIcon.jsx";

export function TechMarquee() {
  return (
    <section className="tech-strip" aria-labelledby="tech-strip-heading">
      <div className="container">
        <p id="tech-strip-heading" className="tech-strip-heading">Kiểm chứng trên nhiều công nghệ</p>
      </div>
      <div className="marquee-viewport">
        <div className="marquee-track">
          {[0, 1].map((dup) => (
            <ul className="marquee-list" key={dup} aria-hidden={dup === 1}>
              {MARQUEE_TECHNOLOGIES.map((tech) => (
                <li
                  key={tech.name + "-" + dup}
                  className="marquee-item"
                  style={{ "--brand-color": tech.color, "--brand-bg": tech.bg }}
                >
                  <span className="marquee-icon" aria-hidden="true">{tech.render(20)}</span>
                  <span className="marquee-name">{tech.name}</span>
                </li>
              ))}
            </ul>
          ))}
        </div>
      </div>
    </section>
  );
}
