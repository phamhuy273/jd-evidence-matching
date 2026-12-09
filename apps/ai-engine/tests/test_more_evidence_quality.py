"""Pinned retrieval checks with human-readable task witnesses, independent of technology tags."""

import os
import re
from urllib.parse import quote

import pytest

from engine.application.evidence.evidence_scope import extensions_for_tags, required_tags
from engine.application.workflows.recruiting import skill_query
from engine.application.evidence.scoring import MIN_SIMILARITY
from engine.contracts import SkillItem
from engine.infrastructure import postgres
from engine.infrastructure.ollama import embed
from .purpose_retrieval_cases import PurposeCase
from .test_live_evidence_quality import PINS, assert_cited_span, evaluate_pinned_jd, snapshot

pytestmark = pytest.mark.skipif(os.getenv("RUN_LIVE_RETRIEVAL") != "1", reason="requires GitHub, BGE-M3 and pgvector")

TRACE = "phamhuy273/traceboard"
WEB = "spring-guides/gs-securing-web"
CASES = (
    (TRACE, PurposeCase("FastAPI", "FRAMEWORK", "Implement HTTP endpoints with FastAPI.", "intent_match", (
        (r"^backend/app/api/v1/(?:entities|reviews|sessions|tickets)\.py$",
         r"@router\.(?:get|post|patch|delete)\(.*?async def \w+\(.*?(?:await |return \w+\(|for pack in list_sample_packs\(\))"),
    ))),
    (TRACE, PurposeCase("Docker", "DEVOPS", "Configure Docker for deployment of application services.", "intent_match", (
        (r"(?:docker-compose|compose\.aws)\.yml$", r"(?m)^\s*(?:image:\s*\S+|build:\s*\S|build:\s*\n\s+context:)"),
        (r"(?:/|^)Dockerfile$", r"(?m)^FROM\s+\S+.*^(?:CMD|ENTRYPOINT|RUN)\s+\S+"),
    ))),
    (TRACE, PurposeCase("TypeScript", "LANGUAGE", "Implement typed request and response contracts with TypeScript.",
                        "intent_match", ((r"^frontend/src/lib/types\.ts$",
                            r"interface\s+\w+Response\s*\{.*?\w+\??\s*:\s*\w+"),
                            (r"^frontend/src/lib/api\.ts$", r"payload:\s*\w+Payload\b.*?body:\s*JSON\.stringify\(payload\)")))),
    (TRACE, PurposeCase("PostgreSQL", "DATABASE", "Implement idempotent inserts in PostgreSQL using ON CONFLICT.",
                        "intent_match", ((r"/api/v1/review_history\.py$",
                            r"\.on_conflict_do_nothing\(\s*index_elements"),))),
    (WEB, PurposeCase("Thymeleaf", "FRAMEWORK", "Implement a login form using Thymeleaf.",
                      "intent_match", ((r"/templates/login\.html$",
                          r'<form\s+th:action="@\{/login\}"\s+method="post"'),))),
)


@pytest.mark.parametrize(("snapshot", "case"), [
    pytest.param(repo, case, id=case.name) for repo, case in CASES], indirect=["snapshot"], scope="module")
def test_purpose_with_independent_source_witness(snapshot, case, monkeypatch):
    cur, repo_id, sources, repo = snapshot
    # A known witness must actually exist in the pinned snapshot, even when it
    # is missed by both selection strategies. This separates misses from absences.
    assert any(case.matches(path, "\n".join(lines)) for path, lines in sources.items())
    proposal = SkillItem(skill_name=case.name, category=case.category, original_context=case.excerpt)
    _, (result,) = evaluate_pinned_jd(snapshot, monkeypatch, case.excerpt, [proposal])
    tags = required_tags(case.name, case.category, case.excerpt)
    query, = embed([skill_query(case.name, case.category, case.excerpt)])
    candidates = postgres.nearest_source_chunks(cur, [repo_id], query, -1, 5,
                                               extensions=extensions_for_tags(tags), tags=tags)
    before = [row for row in candidates if row[-1] >= MIN_SIMILARITY] or candidates[:1]
    old = [i for i, row in enumerate(before, 1) if case.matches(row[1], row[5])]
    hits = result["evidence"]
    new = [i for i, hit in enumerate(hits, 1) if case.matches(hit["file_path"], hit["code_snippet"])]
    print(f"ADDITIONAL {case.name} | baseline={old}/{len(before)} | current={new}/{len(hits)} | "
          f"level={result['evidence_level']} | "
          f"citations={[(h['file_path'], h['start_line'], h['end_line'], h['evidence_role']) for h in hits]}")
    assert result["evidence_level"] == case.expected_level
    assert 0 < len(hits) <= 5
    for hit in hits:
        path, start, end = hit["file_path"], hit["start_line"], hit["end_line"]
        assert_cited_span(path, start, end, hit["code_snippet"], sources)
        assert hit["source_url"] == f"https://github.com/{repo}/blob/{PINS[repo]}/{quote(path)}#L{start}-L{end}"
        assert not re.search(r"(?:^|/)README", path, re.I)
    if case.expected_level == "intent_match":
        assert len(new) == len(hits), "A claim of matching this task requires a visible implementation witness."
    if case.name == "TypeScript":
        assert {h["evidence_role"] for h in hits} == {"request_contract", "response_contract"}
