from unittest.mock import MagicMock

import pytest

from engine.application.workflows import recruiting
from engine.application.evidence.scoring import overall_score, skill_score
from engine.infrastructure.purpose_query import Candidate


@pytest.mark.parametrize(("similarities", "expected"), [
    ([], 0), ([1.0], 100), ([0.35], 35),
    ([0.9, 0.4], 65), ([0.4, 0.9], 65),
    ([0.95731, 0.73562, 0.35328], 68.21),
])
def test_skill_score_is_mean_of_the_selected_cosines(similarities, expected):
    assert skill_score([{"similarity": value} for value in similarities]) == expected


@pytest.mark.parametrize("invalid", [float("nan"), float("inf"), -0.01, 1.1])
def test_invalid_model_or_database_values_cannot_be_persisted_as_scores(invalid):
    with pytest.raises(ValueError, match="Cosine"):
        skill_score([{"similarity": invalid}])


@pytest.mark.parametrize(("mandatory", "preferred", "expected", "penalized"), [
    ([100, 0], [100], 65, False),
    ([0, 0], [100], 15, True),
    ([100, 50], [], 75, False),
    ([], [0, 60], 30, False),
    ([], [], 0, False),
])
def test_group_weights_and_missing_skill_penalty(mandatory, preferred, expected, penalized):
    rows = [dict(importance="MANDATORY", score=value) for value in mandatory]
    rows.extend(dict(importance="PREFERRED", score=value) for value in preferred)
    assert overall_score(rows) == (expected, penalized)


def test_assessment_marks_only_the_individual_missing_required_skill(monkeypatch):
    repo_id = "repo"
    db = MagicMock()
    store = MagicMock()
    store.job_skills.return_value = [
        ("Java", "LANGUAGE", "MANDATORY", "Java"),
        ("Spring Boot", "FRAMEWORK", "MANDATORY", "Spring Boot"),
        ("Docker", "DEVOPS", "PREFERRED", "Docker"),
    ]
    store.ready_repositories.return_value = [
        (repo_id, "https://github.com/example/sample", "a" * 40, "Test")
    ]
    java_hit = Candidate(repo_id, "src/Example.java", 1, 1, "AST_CLASS", "class Example {}", 0.9,
                         ["java", "source"], None, False)
    db.ranked_source_candidates.side_effect = [[java_hit], [], []]
    monkeypatch.setattr(recruiting, "store", store)
    monkeypatch.setattr(recruiting, "postgres", db)
    monkeypatch.setattr(recruiting, "embed", lambda inputs: [[0.5] for _ in inputs])

    recruiting.evaluate("job", 1, "candidate", lambda progress: None)

    total, skills = store.add_assessment.call_args.args[-2:]
    assert total == 31.5
    assert [skill["missing_mandatory"] for skill in skills] == [False, True, False]
    assert [skill["score"] for skill in skills] == [90, 0, 0]


def test_alternatives_keep_separate_queries_and_sources_and_count_once_in_diagnostic(monkeypatch):
    db, store = MagicMock(), MagicMock()
    repo_id = "repo"
    store.job_skills.return_value = [("Java", "LANGUAGE", "MANDATORY", "Java or Python", "lang"),
                                     ("Python", "LANGUAGE", "MANDATORY", "Java or Python", "lang"),
                                     ("PostgreSQL", "DATABASE", "MANDATORY", "Use PostgreSQL", None)]
    store.ready_repositories.return_value = [(repo_id, "https://github.com/example/sample", "a"*40, "Test")]
    db.ranked_source_candidates.side_effect = [
        [], [Candidate(repo_id, "main.py", 2, 4, "AST_FUNCTION", "def main(): pass", .8,
                       ["python", "source"], None, False)],
        [Candidate(repo_id, "db.sql", 1, 2, "SQL_SOURCE", "CREATE EXTENSION pgcrypto", .6,
                   ["postgresql"], None, False)]]
    embed = MagicMock(return_value=[[1.0]] * 3)
    monkeypatch.setattr(recruiting, "embed", embed)
    monkeypatch.setattr(recruiting, "postgres", db)
    monkeypatch.setattr(recruiting, "store", store)

    recruiting.evaluate("job", 1, "candidate", lambda _: None)
    embed.assert_called_once_with(["Java LANGUAGE Java or Python", "Python LANGUAGE Java or Python",
                                  "PostgreSQL DATABASE Use PostgreSQL"])
    total, skills = store.add_assessment.call_args.args[-2:]
    assert total == 70
    assert [s["alternative_group"] for s in skills] == ["lang", "lang", None]
    assert [s["missing_mandatory"] for s in skills] == [False, False, False]
    assert [s["score"] for s in skills] == [0, 80, 60]
    assert skills[0]["evidence"] == []
    assert skills[1]["evidence"][0]["source_url"].endswith("/main.py#L2-L4")
