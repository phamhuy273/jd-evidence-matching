import { useCallback, useEffect, useState } from "react";
import { getLearningPath, setLearningEnabled, setLearningNote } from "../../api/evi.js";
import "./learningPath.css";

const day = (iso) => (iso ? iso.split("-").reverse().join("/") : "");
const levels = { UNDERSTOOD: "understood", PARTIAL: "partial", MISCONCEPTION: "misconception" };

export function LearningPathView({ path, compact, busy, error, onToggle, onNote, onPractice }) {
  if (!path) return error ? <p className="evi-muted" role="status">{error}</p> : null;
  const { enabled, next = [], skills = [], untried = [], excluded = [] } = path;
  return (
    <section className="panel learning-path" aria-labelledby="learning-path-title">
      <header>
        <h3 id="learning-path-title">Lộ trình của bạn</h3>
        <label className="evi-checkbox-row">
          <input type="checkbox" checked={enabled} disabled={busy} onChange={(e) => onToggle(e.target.checked)} />
          Evi nhớ các buổi trước
        </label>
      </header>
      {!enabled && <p className="evi-muted">Evi đang không dùng và không ghi lịch sử luyện tập. Mỗi buổi sẽ bắt đầu như mới.</p>}
      {enabled && !next.length && <p>Buổi đầu Evi chọn những kỹ năng thấy rõ trong mã của bạn. Sau mỗi buổi, phần còn vướng sẽ hiện ở đây và được hỏi lại.</p>}
      {enabled && next.length > 0 && <>
        <h4>Buổi tới Evi ưu tiên hỏi lại</h4>
        <ol>
          {next.map((step) => <li key={step.skillName}>
            <strong>{step.skillName}</strong>
            <span>{step.topic ? `${step.reason}: ${step.topic}` : step.reason}</span>
          </li>)}
        </ol>
        <p className="evi-muted">Mỗi buổi còn có thêm kỹ năng mới, ưu tiên phần có trong mã của bạn.</p>
      </>}
      {enabled && skills.length > 0 && <details className="learning-known" open={!compact}>
        <summary><h4>Evi đã ghi nhận ({skills.length} kỹ năng)</h4></summary>
        {skills.map((skill) => <details key={skill.skillName}>
          <summary className="learning-skill"><strong>{skill.skillName}</strong> <span data-level={levels[skill.topics[0]?.level]}>{skill.topics[0]?.label}</span></summary>
          {skill.topics.map((topic) => <div className="learning-topic" key={topic.sessionId + topic.conceptId}>
            <p><strong>{topic.title || "Nhận xét chung"}</strong> <span data-level={levels[topic.level]}>{topic.label}</span></p>
            {topic.note && <p>{topic.note}</p>}
            <p className="evi-muted">{topic.transferred && "Đã vận dụng trên ví dụ khác. "}
              Đánh giá ngày {day(topic.assessedOn)}, nên ôn lại từ {day(topic.dueOn)}.</p>
            <button type="button" className="btn-ghost btn-xs" disabled={busy}
              onClick={() => onNote({ ...topic, skillName: skill.skillName }, true)}>Nhận xét này chưa đúng</button>
          </div>)}
          {onPractice && <button type="button" className="btn-ghost btn-xs" disabled={busy}
            onClick={() => onPractice(skill.skillName)}>Chỉ luyện {skill.skillName}</button>}
        </details>)}
      </details>}
      {enabled && untried.length > 0 && <p className="evi-muted">Chưa luyện: {untried.join(", ")}.</p>}
      {excluded.length > 0 && <details>
        <summary>Nhận xét bạn đã loại ({excluded.length})</summary>
        {excluded.map((note) => <div className="learning-topic" key={note.sessionId + note.skillName + note.conceptId}>
          <p>{note.title || note.skillName}</p>
          <button type="button" className="btn-ghost btn-xs" disabled={busy} onClick={() => onNote(note, false)}>Khôi phục</button>
        </div>)}
      </details>}
      {error && <p className="field-error" role="alert">{error}</p>}
    </section>
  );
}

export function LearningPath({ applicationId, compact = false, onPractice }) {
  const [path, setPath] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    setPath(await getLearningPath(applicationId));
  }, [applicationId]);
  useEffect(() => {
    if (!applicationId) return;
    load().catch(() => setError("Chưa tải được lộ trình. Bạn vẫn có thể luyện tập bình thường."));
  }, [applicationId, load]);
  async function change(action) {
    setBusy(true);
    setError("");
    try {
      await action();
      await load();
    } catch (err) {
      setError(err?.message || "Chưa lưu được thay đổi.");
    } finally {
      setBusy(false);
    }
  }
  return <LearningPathView path={path} compact={compact} busy={busy} error={error} onPractice={onPractice}
    onToggle={(enabled) => change(() => setLearningEnabled(enabled))}
    onNote={(note, excluded) => change(() => setLearningNote(note, excluded))} />;
}
