from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from engine.api import enterprise
from engine.application.jd.jd_skills import filter_jd_skills
from engine.application.evidence.portfolio_ranking import rank_portfolios, technology_coverage
from engine.contracts import SkillItem


def skill(name, importance, *evidence):
    return dict(skill_name=name, importance=importance,
                evidence=[dict(similarity=value, technology_only=value < 0.35) for value in evidence])


def candidate(name, skills, cosine_score=50.0, completed=1, total=1):
    return dict(id=name, candidate_id=name, candidate_name=name, skills_assessment=skills,
                total_score=cosine_score, indexed_repositories=completed, total_repositories=total)


def test_equal_technology_evidence_shares_rank_despite_different_cosines_or_chunk_counts():
    complete = [skill("Java", "MANDATORY", 0.97), skill("Docker", "PREFERRED", 0.77, 0.82)]
    weak_but_direct = [skill("Java", "MANDATORY", -0.03), skill("Docker", "PREFERRED", 0.65)]
    no_java = [skill("Java", "MANDATORY"), skill("Docker", "PREFERRED", 0.99)]
    results = rank_portfolios([candidate("C", no_java, 85), candidate("B", complete, 95),
                               candidate("A", weak_but_direct, 20)])
    assert [(r["candidate_name"], r["rank"], r["coverage_score"]) for r in results] == [
        ("A", 1, 100), ("B", 1, 100), ("C", 3, 30)]
    assert [r["total_score"] for r in results] == [20, 95, 85]
    assert (results[2]["mandatory_covered"], results[2]["mandatory_total"],
            results[2]["preferred_covered"], results[2]["preferred_total"]) == (0, 1, 1, 1)


def test_missing_every_mandatory_requirement_halves_the_ranking_score_and_raises_the_flag():
    none = [skill("Java", "MANDATORY"), skill("JWT", "MANDATORY"), skill("Docker", "PREFERRED", 0.9)]
    one_of_four = [skill("Java", "MANDATORY", 0.6), *(skill(name, "MANDATORY") for name in ("JWT", "MySQL", "Redis")),
                   skill("Docker", "PREFERRED")]
    results = rank_portfolios([candidate("An", none), candidate("Bo", one_of_four)])
    assert [(r["candidate_name"], r["rank"], r["coverage_score"], r["ranking_score"], r["mandatory_missing"])
            for r in results] == [("Bo", 1, 17.5, 17.5, False), ("An", 2, 30, 15, True)]


def test_jd_without_mandatory_requirements_is_not_penalized():
    coverage = technology_coverage([skill("Docker", "PREFERRED", 0.9), skill("Redis", "PREFERRED")])
    assert (coverage["ranking_score"], coverage["mandatory_missing"]) == (50, False)


@pytest.mark.parametrize("importance", ["MANDATORY", "PREFERRED"])
def test_single_priority_group_receives_full_weight(importance):
    coverage = technology_coverage([skill("Java", importance, 0.4), skill("Docker", importance)])
    assert coverage["coverage_score"] == 50


def test_different_technologies_at_the_same_weight_and_incomplete_portfolios():
    java_only = [skill("Java", "MANDATORY", 0.8), skill("Python", "MANDATORY")]
    python_only = [skill("Java", "MANDATORY"), skill("Python", "MANDATORY", 0.5)]
    both = [skill("Java", "MANDATORY", 1.0), skill("Python", "MANDATORY", 1.0)]
    results = rank_portfolios([candidate("Ada", both, completed=1, total=2),
                               candidate("Bo", python_only), candidate("An", java_only)])
    assert [(r["candidate_name"], r["rank"], r["coverage_score"]) for r in results] == [
        ("An", 1, 50), ("Bo", 1, 50), ("Ada", None, 100)]


def test_results_route_keeps_ties_and_null_ranks(monkeypatch):
    group = [skill("Java", "MANDATORY", 0.6)]
    ordered = rank_portfolios([candidate("An", group), candidate("Bo", group),
                               candidate("Chi", group, completed=1, total=2)])
    monkeypatch.setattr(enterprise.postgres, "connect", MagicMock())
    monkeypatch.setattr(enterprise, "current_version", lambda: "test")
    monkeypatch.setattr(enterprise.store, "rankings", lambda *args: (ordered, 1))
    monkeypatch.setattr(enterprise.store, "stored_reviews", lambda *args: {})
    data = enterprise.results(uuid4()).data
    assert [entry["rank"] for entry in data["ranking"]] == [1, 1, None]
    assert [entry["coverage_score"] for entry in data["ranking"]] == [100, 100, 100]
    assert data["outdated_count"] == 1


def test_one_or_both_languages_share_a_rank_and_two_independent_groups_remain_distinct():
    def portfolio(name, java=(), python=(), postgres=(), docker=(), html=()):
        rows = [dict(skill("Java", "MANDATORY", *java), alternative_group="any-language"),
                dict(skill("Python", "MANDATORY", *python), alternative_group="any-language"),
                skill("PostgreSQL", "MANDATORY", *postgres),
                dict(skill("Docker", "PREFERRED", *docker), alternative_group="any-tool"),
                dict(skill("HTML", "PREFERRED", *html), alternative_group="any-tool")]
        return candidate(name, rows)

    results = rank_portfolios([
        portfolio("Anna", java=(0.8,), postgres=(0.72,), docker=(0.7,)),
        portfolio("Bach", python=(-0.1,), postgres=(0.72,), html=(0.7,)),
        portfolio("Chi", java=(0.8,), python=(0.7,), postgres=(0.72,), docker=(0.7,)),
        portfolio("Diep", postgres=(0.72,))])
    assert [(row["rank"], row["coverage_score"]) for row in results] == [(1, 100), (1, 100), (1, 100), (4, 35)]
    assert [(row["mandatory_total"], row["preferred_total"]) for row in results] == [(2, 1)] * 4


@pytest.mark.parametrize(("connector", "expected_total", "expected_coverage"), [
    ("or", 2, 100), ("and", 3, 76.67),
])
def test_requirement_wording_changes_portfolio_denominator(connector, expected_total, expected_coverage):
    jd = f"Java {connector} Python is required. Spring Boot is mandatory. JWT is preferred. Docker is not required."
    names = ("Java", "Python", "Spring Boot", "JWT", "Docker")
    proposals = [SkillItem(skill_name=name, category="TECH", importance="MANDATORY", original_context=name)
                 for name in names]
    approved = filter_jd_skills(proposals, jd)
    assert {s.skill_name for s in approved.excluded_skills} == {"Docker"}
    found = {"Java", "Spring Boot", "JWT"}
    assessments = [{**s.model_dump(), "evidence": [{"similarity": 0.8}] if s.skill_name in found else []}
                   for s in approved.skills]
    coverage = technology_coverage(assessments)
    assert (coverage["mandatory_covered"], coverage["mandatory_total"]) == (2, expected_total)
    assert (coverage["preferred_covered"], coverage["preferred_total"]) == (1, 1)
    assert coverage["coverage_score"] == expected_coverage
