import { useEffect, useState } from "react";
import { Evi3DStage } from "../evi/shared/Evi3DStage.jsx";

const EVI_MOODS = [
  {
    id: "greeting",
    label: "Chào hỏi",
    caption: "“Xin chào! Tôi là Evi — cùng đối chiếu câu hỏi phỏng vấn trực tiếp từ commit GitHub.”",
  },
  {
    id: "researching",
    label: "Đọc mã nguồn",
    caption: "“Đang đọc JwtService.java (L16–19) và kiểm tra filter xác thực trước khi đặt câu hỏi…”",
  },
  {
    id: "listening",
    label: "Đang lắng nghe",
    caption: "“Đang ghi nhận câu trả lời của bạn để đối chiếu với thao tác thực tế trong mã nguồn…”",
  },
  {
    id: "speaking",
    label: "Đang hỏi đáp",
    caption: "“Tại dòng 18 của JwtService.java, chuyện gì xảy ra nếu signingKey bị thay đổi khi hệ thống đang chạy?”",
  },
  {
    id: "completed",
    label: "Hoàn tất ✓",
    caption: "“Đã tổng kết theo từng ý kiến thức — rõ phần đã nắm, phần cần bổ sung và dòng mã kiểm chứng.”",
  },
];

const ROLE_CARDS = {
  hr: {
    label: "Cho Nhà tuyển dụng (HR)",
    title: "Chuẩn bị & điều phối phỏng vấn bám sát commit",
    points: [
      "Tự lập dàn ý từ đúng tệp, dòng mã và tình huống thay đổi yêu cầu trên kho GitHub ứng viên.",
      "Ghi chú riêng tư, ý cần lắng nghe và gợi ý đào sâu chỉ HR nhìn thấy — ẩn hoàn toàn khi bật Chế độ trình chiếu.",
      "Đề xuất câu hỏi tiếp theo ngay trong buổi dựa trên tóm tắt câu trả lời thực tế.",
    ],
  },
  student: {
    label: "Cho Sinh viên / Ứng viên",
    title: "Luyện phỏng vấn kỹ thuật định tính trên mã của chính mình",
    points: [
      "Phỏng vấn thử bằng giọng nói hoặc nhập chữ trên chính dự án của bạn. Evi nhận xét khi buổi phỏng vấn kết thúc.",
      "Nhận xét định tính 4 mức rõ ràng theo từng ý kiến thức — không chấm điểm số, phần trăm hay xếp loại.",
      "Lịch sử luyện tập cô lập hoàn toàn, không ghi vào hồ sơ tuyển dụng và tự hết hạn sau 24 giờ.",
    ],
  },
};

export function EviShowcase() {
  const [mood, setMood] = useState("greeting");
  const [role, setRole] = useState("hr");
  const [simAudio, setSimAudio] = useState(0);

  useEffect(() => {
    if (mood !== "listening" && mood !== "speaking") {
      setSimAudio(0);
      return undefined;
    }
    const id = setInterval(() => {
      setSimAudio(Number((0.28 + Math.random() * 0.62).toFixed(2)));
    }, 180);
    return () => clearInterval(id);
  }, [mood]);

  const activeMood = EVI_MOODS.find((m) => m.id === mood) || EVI_MOODS[0];
  const activeRole = ROLE_CARDS[role] || ROLE_CARDS.hr;

  return (
    <section className="section section-evi" id="evi-assistant" aria-labelledby="evi-heading">
      <div className="container">
        <header className="section-intro">
          <span className="evi-eyebrow">Trợ lý phỏng vấn Evi 3D</span>
          <h2 id="evi-heading">Gặp gỡ Evi — trợ lý đọc mã nguồn &amp; đồng hành phỏng vấn</h2>
          <p>Rê chuột để Evi dõi theo, kéo xoay 360° hoặc chọn trạng thái bên dưới để xem phản ứng trực tiếp.</p>
        </header>

        <div className="evi-showcase-grid">
          <div className="evi-showcase-stage-card">
            <div className="evi-showcase-canvas-wrap">
              <Evi3DStage
                state={mood}
                audioLevel={simAudio}
                size={340}
                showHint={true}
                interactive={true}
                label="Trợ lý phỏng vấn Evi 3D tương tác trên Landing Page"
              />
            </div>

            <div className="evi-mood-bar" role="group" aria-label="Thử trạng thái tương tác của Evi">
              {EVI_MOODS.map((m) => (
                <button
                  key={m.id}
                  type="button"
                  aria-pressed={mood === m.id}
                  className={"evi-mood-btn" + (mood === m.id ? " is-active" : "")}
                  onClick={() => setMood(m.id)}
                >
                  {m.label}
                </button>
              ))}
            </div>

            <p className="evi-mood-caption" aria-live="polite">
              {activeMood.caption}
            </p>
          </div>

          <div className="evi-showcase-info">
            <div className="evi-role-switch" role="tablist" aria-label="Vai trò của Evi">
              <button
                type="button"
                role="tab"
                aria-selected={role === "hr"}
                className={"evi-role-tab" + (role === "hr" ? " is-active" : "")}
                onClick={() => setRole("hr")}
              >
                {ROLE_CARDS.hr.label}
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={role === "student"}
                className={"evi-role-tab" + (role === "student" ? " is-active" : "")}
                onClick={() => setRole("student")}
              >
                {ROLE_CARDS.student.label}
              </button>
            </div>

            <article className="evi-role-panel" role="tabpanel">
              <h3>{activeRole.title}</h3>
              <ul className="evi-role-list">
                {activeRole.points.map((pt) => (
                  <li key={pt}>{pt}</li>
                ))}
              </ul>
              <div className="evi-showcase-actions">
                <a className="btn-primary" href="/workspace.html">
                  <span>Trải nghiệm Evi trong Workspace</span>
                  <svg className="arrow" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" aria-hidden="true">
                    <path d="M5 12h14" /><path d="m12 5 7 7-7 7" />
                  </svg>
                </a>
              </div>
            </article>
          </div>
        </div>
      </div>
    </section>
  );
}

