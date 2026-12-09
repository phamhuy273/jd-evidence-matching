export function ExcludedSkills({ items }) {
  if (!items?.length) return null;
  return <details className="recruit-card">
    <summary>Các mục đã loại khỏi tiêu chí chấm ({items.length})</summary>
    <ul>{items.map((item) => <li key={item.skill_name}><strong>{item.skill_name}</strong> · {item.reason}</li>)}</ul>
  </details>;
}
