from unittest.mock import MagicMock

import pytest

from engine.application.workflows import recruiting
from engine.application.evidence.evidence_scope import eligible_extensions
from engine.infrastructure.purpose_query import Candidate


@pytest.mark.parametrize(("skill", "expected"), [
    ("Java", {".java"}),
    ("Java 17", {".java"}),
    ("JavaScript", {".js", ".jsx"}),
    ("TypeScript", {".ts", ".tsx"}),
    ("FastAPI", {".py"}),
])
def test_language_or_framework_uses_compatible_sources(skill, expected):
    assert set(eligible_extensions(skill)) == expected


@pytest.mark.parametrize("skill", ["Spring Boot", "JPA", "JUnit5"])
def test_jvm_skills_allow_java_and_exclude_typescript(skill):
    extensions = eligible_extensions(skill)
    assert ".java" in extensions
    assert set(extensions).isdisjoint({".js", ".jsx", ".ts", ".tsx"})


@pytest.mark.parametrize("skill", ["REST API", "JWT", "PostgreSQL"])
def test_cross_language_skill_accepts_any_source_language(skill):
    assert eligible_extensions(skill) is None


def test_enterprise_uses_skill_scope_even_when_two_skills_share_the_same_jd_sentence(monkeypatch):
    store = MagicMock()
    context = "Implement REST APIs using Java."
    store.job_skills.return_value = [
        ("Java", "LANGUAGE", "MANDATORY", context),
        ("REST API", "OTHER", "PREFERRED", context),
    ]
    store.ready_repositories.return_value = [("repo-id", "https://github.com/example/repo", "a" * 40, "Candidate")]
    postgres = MagicMock()
    ts_hit = Candidate("repo-id", "src/controller.ts", 1, 10, "AST_METHOD",
                       "@Get() list() { return this.orders.list(); }", 0.8,
                       ["typescript", "rest_server", "impl_http_handler"], None, False)

    def ranked_source_candidates(cur, repo_ids, vector, *, skill, intent, tags, extensions, preferred):
        return [ts_hit] if extensions is None or ".ts" in extensions else []

    postgres.ranked_source_candidates.side_effect = ranked_source_candidates
    monkeypatch.setattr(recruiting, "store", store)
    monkeypatch.setattr(recruiting, "postgres", postgres)
    monkeypatch.setattr(recruiting, "embed", lambda queries: [[0.1], [0.2]])

    recruiting.evaluate("job-id", 1, "candidate-id", lambda percent: None)

    java, rest = store.add_assessment.call_args.args[-1]
    assert (java["score"], java["evidence"], java["evidence_code_chunk"]) == (0, [], None)
    assert rest["score"] == 80
    assert (java["match_basis"], rest["match_basis"]) == ("direct", "direct")
    assert postgres.ranked_source_candidates.call_args.kwargs["tags"] == ("rest_server",)
    assert ".java" in postgres.ranked_source_candidates.call_args.kwargs["preferred"]
    assert rest["evidence"][0]["file_path"] == "src/controller.ts"
