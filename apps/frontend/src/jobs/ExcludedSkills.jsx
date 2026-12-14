export function ExcludedSkills({ items }) {
  if (!items?.length) return null;
  return (
    <details className="excluded-box">
      <summary>
        <span>Các mục đã loại khỏi tiêu chí chấm</span>
        <span className="excluded-count">{items.length}</span>
      </summary>
      <ul>
        {items.map((item) => (
          <li key={item.skill_name}>
            <strong>{item.skill_name}</strong> · {item.reason}
          </li>
        ))}
      </ul>
    </details>
  );
}
