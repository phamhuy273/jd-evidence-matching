import { groupRequirements } from "../jobs/requirements.js";

export const hitsFor = (skill) => skill.evidence ?? (skill.evidence_code_chunk ? [skill.evidence_code_chunk] : []);

// Coverage after the 50% cut for portfolios that miss every mandatory skill.
export const rankingScore = (candidate) => candidate.ranking_score ?? candidate.coverage_score;

const requestsAction = (skill) => Boolean(skill.query_intent && skill.query_intent !== "technology");

export function evidenceCoverage({ skills_assessment: skills = [] }) {
  const groups = ["MANDATORY", "PREFERRED"].flatMap((importance) =>
    groupRequirements(skills.filter((skill) => skill.importance === importance)));
  const coverage = { technologyCovered: 0, technologyTotal: groups.length, actionCovered: 0, actionTotal: 0 };

  for (const { members } of groups) {
    if (members.some(({ skill }) => hitsFor(skill).length > 0)) coverage.technologyCovered++;

    const actionSkills = members.map(({ skill }) => skill).filter(requestsAction);
    if (actionSkills.length > 0) coverage.actionTotal++;
    if (actionSkills.some((skill) => skill.evidence_level === "intent_match"
      && hitsFor(skill).some((hit) => hit.technology_only !== true))) {
      coverage.actionCovered++;
    }
  }

  return coverage;
}
