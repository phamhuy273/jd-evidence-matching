from unittest.mock import MagicMock

import pytest

from engine.application.workflows import recruiting
from engine.application.evidence.scoring import scorable_skills
from engine.infrastructure.purpose_query import Candidate


def test_old_approved_skills_use_the_strongest_priority_for_each_checkable_technology():
    assert scorable_skills([
        ("Git", "TOOL", "MANDATORY", "Use Git"),
        ("OOP", "OTHER", "MANDATORY", "Use OOP"),
        ("Java 17", "LANGUAGE", "PREFERRED", "Prefer Java 17"),
        ("Java", "LANGUAGE", "MANDATORY", "Build in Java"),
        ("Hibernate/JPA", "FRAMEWORK", "PREFERRED", "Use Hibernate/JPA"),
    ]) == [
        ("Java", "LANGUAGE", "MANDATORY", "Build in Java"),
        ("JPA/Hibernate", "FRAMEWORK", "PREFERRED", "Use Hibernate/JPA"),
    ]


def test_old_unverifiable_skills_are_excluded_before_matching_and_scoring(monkeypatch):
    db, store = MagicMock(), MagicMock()
    store.job_skills.return_value = [("Oracle", "DATABASE", "MANDATORY", ""),
                                    ("OOP", "OTHER", "MANDATORY", ""),
                                    ("JWT", "SECURITY", "PREFERRED", "verify JWT")]
    store.ready_repositories.return_value = [("repo", "https://github.com/org/repo", "a"*40, "Test")]
    db.ranked_source_candidates.return_value = [
        Candidate("repo", "auth.ts", 10, 10, "AST_METHOD", "return jwt.verify(token, key);", 0.65,
                  ["jwt", "jwt_verify"], None, False)]
    embed = MagicMock(return_value=[[1]])
    monkeypatch.setattr(recruiting, "store", store)
    monkeypatch.setattr(recruiting, "postgres", db)
    monkeypatch.setattr(recruiting, "embed", embed)
    recruiting.evaluate("job", 3, "candidate", lambda _: None)
    embed.assert_called_once_with(["JWT SECURITY verify JWT"])
    score, details = store.add_assessment.call_args.args[-2:]
    assert score == 65 and [row["skill_name"] for row in details] == ["JWT"]


@pytest.mark.parametrize(("similarities", "expected", "technology_only", "expected_score"), [
    ([], [], False, 0),
    ([0.20, 0.10], [0.20], True, 0),
    ([-0.20, -0.55], [-0.20], True, 0),
    ([0.65, 0.35, 0.30], [0.65, 0.35], False, 50),
])
def test_direct_technology_presence_and_semantic_score(monkeypatch, similarities, expected,
                                                       technology_only, expected_score):
    db, store = MagicMock(), MagicMock()
    url, sha = "https://github.com/org/project", "f" * 40
    store.job_skills.return_value = [("Java", "LANGUAGE", "MANDATORY", "Experience with Java")]
    store.ready_repositories.return_value = [("repo", url, sha, "Candidate")]
    db.ranked_source_candidates.return_value = [
        Candidate("repo", "src/App.java", line, line, "AST_METHOD", f"int value{line}() {{\n  int n = {line};\n  if (n > 0) n++;\n  return n;\n}}",
                  similarity, ["java", "source"], None, False)
        for line, similarity in enumerate(similarities, start=1)
    ]
    monkeypatch.setattr(recruiting, "MIN_SIMILARITY", 0.35)
    monkeypatch.setattr(recruiting, "store", store)
    monkeypatch.setattr(recruiting, "postgres", db)
    monkeypatch.setattr(recruiting, "embed", lambda _: [[1]])
    recruiting.evaluate("job", 1, "candidate", lambda _: None)

    query = db.ranked_source_candidates.call_args
    assert query.args[1:] == (["repo"], [1])
    assert query.kwargs == {"extensions": (".java",), "tags": ("java",), "skill": "Java",
                            "intent": "technology", "preferred": ()}
    total, (skill,) = store.add_assessment.call_args.args[-2:]
    assert (skill["score"], total) == (expected_score, expected_score)
    assert skill["missing_mandatory"] is (not expected)
    assert [hit["similarity"] for hit in skill["evidence"]] == expected
    assert all(hit["technology_only"] is technology_only for hit in skill["evidence"])
    if expected:
        assert skill["evidence_code_chunk"]["source_url"] == f"{url}/blob/{sha}/src/App.java#L1-L1"
    else:
        assert skill["evidence_code_chunk"] is None


def test_no_direct_skills_refuses_to_publish_an_artificial_zero(monkeypatch):
    db, store, embedding = MagicMock(), MagicMock(), MagicMock()
    store.job_skills.return_value = [("Clean Code", "OTHER", "MANDATORY", "")]
    store.ready_repositories.return_value = [("repo", "url", "a"*40, "Test")]
    monkeypatch.setattr(recruiting, "store", store)
    monkeypatch.setattr(recruiting, "postgres", db)
    monkeypatch.setattr(recruiting, "embed", embedding)
    with pytest.raises(ValueError, match="kiểm chứng bằng mã nguồn"):
        recruiting.evaluate("job", 1, "candidate", lambda _: None)
    embedding.assert_not_called()
    store.add_assessment.assert_not_called()
