// Keep the original index for edits and evidence citations when alternatives are displayed together.
export function groupRequirements(skills) {
  const groups = new Map();
  skills.forEach((skill, index) => {
    const key = skill.alternative_group ? "group:" + skill.alternative_group : "skill:" + index;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push({ skill, index });
  });
  return [...groups].map(([key, members]) => ({ key, members }));
}
