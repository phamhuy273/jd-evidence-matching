import { useState } from "react";
import { BrandLogo, BrandWordmark } from "../ui/BrandLogo.jsx";

const icons = {
  user: "M16 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM4 21v-1a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v1",
  mail: "M5 5h14q2 0 2 2v10q0 2-2 2H5q-2 0-2-2V7q0-2 2-2ZM3 7l9 6 9-6",
  lock: "M6 10h12q2 0 2 2v7q0 2-2 2H6q-2 0-2-2v-7q0-2 2-2ZM7 10V8a5 5 0 0 1 10 0v2M12 14v3",
  eye: "M2 12Q12-4 22 12Q12 28 2 12ZM15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z",
  hide: "M3 3l18 18M9 5q7-2 13 7l-3 4M5 8l-3 4q6 9 13 7",
};
function Icon({ name }) {
  return <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none"
    stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d={icons[name]} /></svg>;
}

// Illustrative trace, the same example the landing page uses.
const traceLines = [
  [16, "String generateToken(User user) {"],
  [17, "  return Jwts.builder().subject(user.getName())"],
  [18, "      .signWith(signingKey).compact();"],
  [19, "}"],
];
function EvidenceTrace() {
  return <ol className="auth-trace" aria-label="Ví dụ một yêu cầu được đối chiếu với mã nguồn">
    <li><small>Yêu cầu trong JD</small><p>Phát hành <mark>JWT</mark> khi người dùng đăng nhập</p></li>
    <li><small>Kết quả đối chiếu</small><p>Có đoạn mã ký token</p></li>
    <li><small>JwtService.java, dòng 18</small>
      <pre><code>{traceLines.map(([no, text]) =>
        <span key={no} data-hit={no === 18 || undefined}><i>{no}</i>{text}</span>)}</code></pre></li>
  </ol>;
}

export function AuthScreen({ register, busy, error, onSubmit, onSwitch }) {
  const [visible, setVisible] = useState(false);
  return <main className="auth-page">
    <aside className="auth-visual">
      <div><h2>Từ mã nguồn<br/>đến bằng chứng.</h2>
        <p>Khám phá kỹ năng qua những dòng code thực tế trên GitHub.</p></div>
      <EvidenceTrace />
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
          <button className="auth-submit" disabled={busy}>{busy ? "Đang xử lý…" : register ? "Tạo tài khoản" : "Đăng nhập"}</button>
        </form>
        <p className="auth-switch">{register ? "Đã có tài khoản?" : "Chưa có tài khoản?"}{" "}
          <button type="button" disabled={busy} onClick={onSwitch}>{register ? "Đăng nhập" : "Đăng ký sinh viên"}</button>
        </p>
      </div>
    </section>
  </main>;
}
