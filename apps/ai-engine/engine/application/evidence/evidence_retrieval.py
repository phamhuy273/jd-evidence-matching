"""Pure read-only evidence retrieval separated from evaluation persistence and scoring."""

from uuid import UUID

from engine.application.evidence.evidence_intent import evidence_intent
from engine.application.evidence.evidence_scope import extensions_for_tags, match_basis, required_tags
from engine.application.evidence.evidence_selection import preferred_stack, select_evidence
from engine.application.evidence.scoring import MIN_SIMILARITY, requirement_groups, skill_score
from engine.infrastructure import postgres
from engine.infrastructure.ollama import embed


def skill_query(name, category, context):
    """Build the semantic embedding query string for an approved JD skill."""
    return " ".join(filter(None, (name, category, context)))


def retrieve_skill_evidence(
    cur,
    skill,
    all_skills,
    sources,
    vector,
    *,
    min_similarity=MIN_SIMILARITY,
    ranked_candidates_fn=None,
    select_evidence_fn=None,
    used=None,
):
    """Retrieve read-only source evidence for a single skill within pinned repository snapshots."""
    candidate_fn = ranked_candidates_fn or postgres.ranked_source_candidates
    selector_fn = select_evidence_fn or select_evidence
    intent = evidence_intent(skill.name, skill.category, skill.context)
    tags = required_tags(skill.name, skill.category, skill.context)
    candidates = candidate_fn(
        cur,
        list(sources),
        vector,
        skill=skill.name,
        intent=intent,
        tags=tags,
        extensions=extensions_for_tags(tags),
        preferred=preferred_stack(skill, all_skills),
    )
    repo_lookup = dict(sources)
    for key, value in list(sources.items()):
        repo_lookup.setdefault(str(key), value)
        try:
            repo_lookup.setdefault(UUID(str(key)), value)
        except ValueError:
            pass
    hits, level = selector_fn(
        skill.name,
        intent,
        candidates,
        repo_lookup,
        min_similarity,
        context=skill.context,
        **({"used": used} if used else {}),
    )
    return dict(
        skill_name=skill.name,
        category=skill.category,
        importance=skill.priority,
        alternative_group=skill.alternative_group,
        match_basis=match_basis(tags),
        original_context=skill.context,
        query_intent=intent,
        evidence_level=level,
        evidence=hits,
        score=skill_score(hits) if hits and not hits[0]["technology_only"] else 0,
        missing_mandatory=False,
        evidence_code_chunk=hits[0] if hits else None,
    )


def retrieve_skills_evidence(
    cur,
    skills,
    sources,
    vectors=None,
    *,
    embed_fn=None,
    min_similarity=MIN_SIMILARITY,
    ranked_candidates_fn=None,
    select_evidence_fn=None,
):
    """Retrieve read-only evidence details for a list of approved JD skills without writing scores."""
    if not skills:
        return []
    resolved_vectors = (
        vectors
        if vectors is not None
        else (embed_fn or embed)([skill_query(skill.name, skill.category, skill.context) for skill in skills])
    )
    urls = {url: str(key) for key, (url, *_) in sources.items()}
    used, details = set(), []
    for skill, vector in zip(skills, resolved_vectors, strict=True):
        item = retrieve_skill_evidence(
            cur,
            skill,
            skills,
            sources,
            vector,
            min_similarity=min_similarity,
            ranked_candidates_fn=ranked_candidates_fn,
            select_evidence_fn=select_evidence_fn,
            used=used,
        )
        details.append(item)
        for hit in item["evidence"]:
            repo = urls.get(hit.get("source_url", "").split("/blob/")[0])
            used.add((repo, hit["file_path"], hit["start_line"]))
    for group in requirement_groups(details, "MANDATORY"):
        missing = not any(item["evidence"] for item in group)
        for item in group:
            item["missing_mandatory"] = missing
    return details
