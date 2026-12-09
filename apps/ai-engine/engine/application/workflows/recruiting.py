"""Evaluate approved JD skills against indexed candidate repositories."""

from engine.application.evidence.evidence_intent import evidence_intent
from engine.application.evidence.evidence_selection import preferred_stack, select_evidence

from engine.application.workflows.indexing import enterprise_index_version, index_snapshot
from engine.infrastructure.github import canonical_repo
from engine.application.evidence.evidence_scope import extensions_for_tags, match_basis, required_tags
from engine.application.evidence.scoring import (
    ApprovedSkill, MIN_SIMILARITY, overall_score, requirement_groups, scorable_skills, skill_score,
)
from engine.infrastructure import ollama, postgres, recruiting_store as store
from engine.infrastructure.ollama import embed


def skill_query(name, category, context):
    return " ".join(filter(None, (name, category, context)))


def evaluate(job_id, revision, candidate_id, progress):
    with postgres.connect() as conn, conn.cursor() as cur:
        skills = store.job_skills(cur, job_id, revision)
        repos = store.ready_repositories(cur, candidate_id, job_id)
        if not skills or not repos:
            raise ValueError("Cần JD đã duyệt và ít nhất một repo đã lập chỉ mục.")
        skills = [ApprovedSkill(*row) for row in scorable_skills(skills)]
        fingerprint = ollama.embedding_fingerprint()
        outdated = store.outdated_indexes(cur, candidate_id, job_id, enterprise_index_version(fingerprint))
        for previous, url, sha in outdated:
            owner, repo = canonical_repo(url)
            current = index_snapshot(cur, owner, repo, sha, url, enterprise=True, expected_fingerprint=fingerprint)
            store.replace_candidate_index(cur, candidate_id, previous, current)
        if outdated:
            repos = store.ready_repositories(cur, candidate_id, job_id)
            if not repos:
                raise ValueError("Trạng thái repo đã thay đổi. Hãy chạy đối sánh lại.")
    progress(25)
    sources = {repo_id: (url, sha) for repo_id, url, sha, _ in repos}
    vectors = embed([skill_query(skill.name, skill.category, skill.context) for skill in skills])
    ollama.check_embedding_fingerprint(fingerprint)
    details = []
    with postgres.connect() as conn, conn.cursor() as cur:
        for skill, vector in zip(skills, vectors, strict=True):
            intent = evidence_intent(skill.name, skill.category, skill.context)
            tags = required_tags(skill.name, skill.category, skill.context)
            candidates = postgres.ranked_source_candidates(
                cur, list(sources), vector, skill=skill.name, intent=intent, tags=tags,
                extensions=extensions_for_tags(tags), preferred=preferred_stack(skill, skills))
            hits, level = select_evidence(skill.name, intent, candidates, sources, MIN_SIMILARITY, context=skill.context)
            details.append(dict(skill_name=skill.name, category=skill.category, importance=skill.priority,
                                alternative_group=skill.alternative_group, match_basis=match_basis(tags),
                                original_context=skill.context, query_intent=intent, evidence_level=level,
                                evidence=hits, score=skill_score(hits) if hits and not hits[0]["technology_only"] else 0,
                                missing_mandatory=False,
                                evidence_code_chunk=hits[0] if hits else None))
        for group in requirement_groups(details, "MANDATORY"):
            missing = not any(item["evidence"] for item in group)
            for item in group:
                item["missing_mandatory"] = missing
        score, _ = overall_score(details)
        repo_id, _, _, candidate_name = repos[0]
        if not store.add_assessment(cur, job_id, revision, candidate_id, repo_id, candidate_name, score, details,
                                    repository_ids=sources):
            raise ValueError("JD hoặc danh sách kho đã thay đổi trong lúc đối sánh. Hãy chạy lại.")
    progress(95)
