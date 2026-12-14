import eviToolbarUrl from "../../assets/evi/evi-toolbar.webp";
import eviRoomUrl from "../../assets/evi/evi-room.webp";
import eviHeroUrl from "../../assets/evi/evi-hero.webp";
import { Evi3DStage } from "./Evi3DStage.jsx";

export const AVATAR_VARIANTS = {
  toolbar: eviToolbarUrl,
  room: eviRoomUrl,
  hero: eviHeroUrl,
};

const stateLabels = {
  greeting: "Xin chào, Evi sẵn sàng đồng hành",
  idle: "Sẵn sàng đồng hành",
  preparing: "Đang lập dàn ý câu hỏi",
  listening: "Đang lắng nghe bạn trả lời…",
  transcribing: "Đang chép lời từ đoạn ghi âm…",
  researching: "Đang tra cứu mã nguồn tại commit",
  thinking: "Đang tổng hợp câu hỏi tiếp theo",
  speaking: "Đang đọc câu hỏi…",
  ready: "Dàn ý đã sẵn sàng",
  active: "Đang đối thoại theo lượt",
  partial: "Một số kỹ năng chưa có đủ nguồn",
  disconnected: "Mất kết nối — giữ nguyên câu hiện tại",
  completed: "Đã hoàn tất phiên",
  cancelled: "Đã dừng phiên",
  stale: "JD hoặc kho đã thay đổi",
  error: "Tạm gián đoạn xử lý",
};

export function resolveAvatarState(session, opts = {}) {
  const voiceState = typeof opts === "string" ? opts : opts?.voiceState;
  const offline = Boolean(typeof opts === "object" && opts?.offline);

  if (offline) return "disconnected";
  if (session?.activeTurn?.status === "QUEUED" || session?.activeTurn?.status === "RUNNING") {
    return session.activeTurn.kind === "PREPARE" ? "researching" : "thinking";
  }
  if (voiceState === "LISTENING" || voiceState === "REQUESTING_MIC") return "listening";
  if (voiceState === "TRANSCRIBING") return "transcribing";
  if (voiceState === "SPEAKING") return "speaking";
  const st = String(session?.status || "").toLowerCase();
  if (st === "preparing" || st === "created") return "preparing";
  if (st === "ready") return "ready";
  if (st === "active") return "active";
  if (st === "partial") return "partial";
  if (st === "completed") return "completed";
  if (st === "cancelled") return "cancelled";
  if (st === "stale" || st === "expired") return "stale";
  if (st === "failed") return "error";
  return "idle";
}

export function EviAvatar({ state = "idle", variant = "toolbar", label, audioLevel = 0, interactive3d = false }) {
  const caption = label || stateLabels[state] || stateLabels.idle;
  const busy = state === "preparing" || state === "researching" || state === "thinking" || state === "transcribing";
  const isAudioActive = state === "listening" || state === "speaking";
  const src = AVATAR_VARIANTS[variant] || eviToolbarUrl;
  const level = Math.max(0, Math.min(1, Number(audioLevel) || 0));
  const use3D = variant === "hero" || interactive3d;

  return (
    <div className={`evi-avatar evi-avatar--${variant} is-state-${state}`} data-state={state} data-variant={variant}>
      <span className={"evi-avatar-frame" + (busy ? " is-busy" : "") + (isAudioActive ? " is-audio" : "")}>
        {use3D ? (
          <Evi3DStage
            state={state}
            audioLevel={level}
            size={variant === "hero" ? 116 : 84}
            fallbackSrc={src}
            label="Trợ lý phỏng vấn Evi"
          />
        ) : (
          <img src={src} alt="Trợ lý phỏng vấn Evi" className="evi-avatar-img" />
        )}
        <span className="evi-avatar-dot" aria-hidden="true" />
      </span>
      <span className="evi-avatar-meta">
        <strong className="evi-avatar-name">Evi</strong>
        <span className="evi-avatar-status" aria-live="polite">{caption}</span>
        {isAudioActive && (
          <span className="evi-avatar-wave" aria-hidden="true" data-level={level}>
            {[0.12, 0.3, 0.55, 0.8].map((t, idx) => (
              <span key={idx} className={"evi-avatar-wave-bar" + (level >= t ? " is-lit" : "")} />
            ))}
          </span>
        )}
      </span>
    </div>
  );
}
