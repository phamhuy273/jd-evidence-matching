import { useState } from "react";
import { BrandLogo, BrandWordmark } from "../ui/BrandLogo.jsx";

const icons = {
  user: "M16 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM4 21v-1a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v1",
  mail: "M5 5h14q2 0 2 2v10q0 2-2 2H5q-2 0-2-2V7q0-2 2-2ZM3 7l9 6 9-6",
  lock: "M6 10h12q2 0 2 2v7q0 2-2 2H6q-2 0-2-2v-7q0-2 2-2ZM7 10V8a5 5 0 0 1 10 0v2M12 14v3",
  eye: "M2 12Q12-4 22 12Q12 28 2 12ZM15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z",
  hide: "M3 3l18 18M9 5q7-2 13 7l-3 4M5 8l-3 4q6 9 13 7",
  arrow: "M4 12h16m-6-6 6 6-6 6",
};
function Icon({ name }) {
  return <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none"
    stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d={icons[name]} /></svg>;
}

function CodeLayers() {
  return <svg className="auth-art" viewBox="0 0 560 390" aria-hidden="true" fill="none">
    <defs>
      <linearGradient id="glass" x2="1" y2="1">
        <stop stopColor="#ecffff" stopOpacity=".88"/><stop offset=".52" stopColor="#96caff" stopOpacity=".25"/>
        <stop offset="1" stopColor="#dfcbff" stopOpacity=".75"/>
      </linearGradient>
      <linearGradient id="tile" x2=".9" y2="1">
        <stop stopColor="#8eeaff"/><stop offset=".5" stopColor="#387aff"/><stop offset="1" stopColor="#7038f4"/>
      </linearGradient>
      <path id="plate" d="M260 34Q280 23 300 34L433 107Q455 120 433 133L300 206Q280 217 260 206L127 133Q105 120 127 107Z"/>
    </defs>
    <g stroke="#bef4ff" opacity=".68" strokeWidth="1.5">
      <path d="M0 82l280 154L560 82M0 324l280-154 280 154M0 126l280 154 280-154M0 280l280-154 280 154" strokeDasharray="4 5"/>
      {[ [74,123], [483,168], [92,273], [459,269] ].map(([x,y]) =>
        <g key={x}><circle cx={x} cy={y} r="11" /><circle cx={x} cy={y} r="4" fill="white" /></g>)}
    </g>
    {[135,72,9].map((y,i) => <g key={y} transform={"translate(0 "+y+")"}>
      <use href="#plate" y="10" fill="#143aca" stroke="#aecfff" strokeWidth="1.6"/>
      <use href="#plate" fill={i === 2 ? "url(#tile)" : "url(#glass)"} stroke="white" strokeWidth="2"/>
      <path d="M156 161l36 20m9 5 8 4" stroke="#82fbff" strokeWidth="4" strokeLinecap="round"/>
    </g>)}
    <path d="M249 99l-44 22 44 22m62-44 44 22-44 22m-14-56-34 68" stroke="white" strokeWidth="13" strokeLinecap="round" strokeLinejoin="round"/>
  </svg>;
}

export function AuthScreen({ register, busy, error, onSubmit, onSwitch }) {
  const [visible, setVisible] = useState(false);
  return <main className="auth-page">
    <aside className="auth-visual">
      <CodeLayers />
      <div><h2>Từ mã nguồn<br/>đến <span>bằng chứng.</span></h2>
        <p>Khám phá kỹ năng qua những dòng code thực tế trên GitHub.</p></div>
    </aside>
    <section className="auth-area">
      <div className="auth-content">
        <a className="brand" href="/"><BrandLogo size={42}/><BrandWordmark /></a>
        <h1>{register ? "Tạo tài khoản sinh viên" : "Đăng nhập"}</h1>
        <p>{register ? "Tạo hồ sơ để ứng tuyển bằng dự án GitHub của bạn." : "Dành cho sinh viên và nhà tuyển dụng."}</p>
        <form onSubmit={onSubmit} aria-busy={busy}>
          {register && <div><label htmlFor="auth-name">Họ tên</label>
            <div className="auth-input"><Icon name="user"/><input id="auth-name" name="name" maxLength={150} autoComplete="name" placeholder="Nhập họ và tên" required /></div></div>}
          <div><label htmlFor="auth-email">Email</label>
            <div className="auth-input"><Icon name="mail"/><input id="auth-email" type="email" name="email" maxLength={254} autoComplete="username" placeholder="ban@example.com" required /></div></div>
          <div><label htmlFor="auth-pass">Mật khẩu</label>
            <div className="auth-input"><Icon name="lock"/><input id="auth-pass" type={visible ? "text" : "password"} name="password"
              minLength={register ? 10 : undefined} maxLength={72} autoComplete={register ? "new-password" : "current-password"}
              placeholder={register ? "Tối thiểu 10 ký tự" : "Nhập mật khẩu"} required />
              <button type="button" aria-label={visible ? "Ẩn mật khẩu" : "Hiện mật khẩu"} onClick={() => setVisible(!visible)}>
                <Icon name={visible ? "hide" : "eye"}/></button></div></div>
          {error && <p className="field-error" role="alert">{error}</p>}
          <button className="auth-submit" disabled={busy}>{busy ? "Đang xử lý…" : register ? "Tạo tài khoản" : "Đăng nhập"} <Icon name="arrow"/></button>
        </form>
        <p className="auth-switch">{register ? "Đã có tài khoản?" : "Chưa có tài khoản?"}{" "}
          <button type="button" disabled={busy} onClick={onSwitch}>{register ? "Đăng nhập" : "Đăng ký sinh viên"}</button>
        </p>
      </div>
    </section>
  </main>;
}
