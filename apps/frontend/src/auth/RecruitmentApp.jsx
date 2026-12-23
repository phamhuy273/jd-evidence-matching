
import { useEffect, useState } from "react";
import { api, resetCsrf } from "../api/matching.js";
import { Workspace } from "../matching/Workspace.jsx";
import { StudentPortal } from "../student/StudentPortal.jsx";
import { AuthScreen } from "./AuthScreen.jsx";
import { WaitState } from "../ui/WaitState.jsx";

export function RecruitmentApp() {
  const [account, setAccount] = useState();
  const [register, setRegister] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api("auth/me").then(setAccount).catch((failure) => {
      if (failure.httpStatus !== 401) setError(failure.message);
      setAccount(null);
    });
    const expire = () => { resetCsrf(); setAccount(null); };
    window.addEventListener("recruitment-session-expired", expire);
    return () => window.removeEventListener("recruitment-session-expired", expire);
  }, []);

  async function submit(event) {
    event.preventDefault();
    const { name, email, password } = Object.fromEntries(new FormData(event.currentTarget));
    setBusy(true);
    setError("");
    try {
      if (register) await api("auth/register", { name, email, password });
      setAccount(await api("auth/login", { email, password }));
      resetCsrf();
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  async function signOut() {
    try {
      await api("auth/logout", {});
      window.location.replace("/");
      resetCsrf();
      setAccount(null);
    } catch (failure) {
      setError(failure.message);
    }
  }

  if (account === undefined) return <main><WaitState page title="Đang mở không gian làm việc…">Đang kiểm tra phiên đăng nhập của bạn.</WaitState></main>;
  if (account) return <>
    {error && <p className="field-error" role="alert">{error}</p>}
    {account.role === "EMPLOYER"
      ? <Workspace accountId={account.id} key={account.id} onSignOut={signOut} />
      : <StudentPortal key={account.id} account={account} onSignOut={signOut} />}
  </>;

  return <AuthScreen key={String(register)} register={register} busy={busy} error={error}
    onSubmit={submit} onSwitch={() => { setRegister(!register); setError(""); }} />;
}
