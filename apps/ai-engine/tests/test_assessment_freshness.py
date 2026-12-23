import os
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from engine.application.workflows import recruiting
from engine.infrastructure import postgres, recruiting_store


def test_stale_single_database_choice_requests_reapproval_before_queueing(monkeypatch):
    from fastapi.testclient import TestClient
    from engine.api import enterprise
    from main import app

    db = MagicMock()
    cur = db.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value
    jd = "Yêu cầu một trong các CSDL: MySQL, PostgreSQL, Oracle, SQL Server."
    cur.fetchall.return_value = [("PostgreSQL", "DATABASE", "MANDATORY", jd, jd, None, "DRAFT")]
    monkeypatch.setattr(postgres, "connect", db)
    publish = MagicMock()
    monkeypatch.setattr(enterprise.runs, "request_run", publish)
    monkeypatch.setattr(enterprise, "current_version", lambda: "test")
    url = f"/api/v1/enterprise/jobs/{uuid4()}/candidates/{uuid4()}/evaluate"
    response = TestClient(app).post(url, json={"revision": 1})
    assert response.status_code == 409
    assert "Kỹ năng" in response.text
    publish.assert_not_called()


def test_upgrade_uses_saved_sha_and_attaches_new_index_before_retrieval(monkeypatch):
    db = MagicMock()
    store = MagicMock()
    url, sha = "https://github.com/example/project", "a" * 40
    store.job_skills.return_value = [("Java", "LANGUAGE", "MANDATORY", None)]
    store.ready_repositories.side_effect = [[(rid, url, sha, "Candidate")] for rid in ("old", "new")]
    store.outdated_indexes.return_value = [("old", url, sha)]
    index = MagicMock(return_value="new")
    db.ranked_source_candidates.return_value = []
    monkeypatch.setattr(recruiting, "postgres", db)
    monkeypatch.setattr(recruiting, "store", store)
    monkeypatch.setattr(recruiting.ollama, "embedding_fingerprint", lambda: "test-model")
    monkeypatch.setattr(recruiting, "index_snapshot", index)
    monkeypatch.setattr(recruiting, "embed", lambda _: [[1]])
    recruiting.evaluate("job", 3, "candidate", lambda _: None)
    assert index.call_args.args[1:] == ("example", "project", sha, url)
    assert index.call_args.kwargs == {"enterprise": True, "expected_fingerprint": "test-model"}
    assert store.outdated_indexes.call_args.args[-1].endswith(":test-model")
    assert store.replace_candidate_index.call_args.args[1:] == ("candidate", "old", "new")
    assert db.ranked_source_candidates.call_args.args[1] == ["new"]
    assert set(store.add_assessment.call_args.kwargs["repository_ids"]) == {"new"}


@pytest.mark.skipif(os.getenv("RUN_LIVE_RETRIEVAL") != "1", reason="requires PostgreSQL")
def test_rankings_do_not_mix_old_scores_revisions_or_changed_snapshot_sets():
    job, candidate, first, second = (uuid4() for _ in range(4))
    with postgres.connect() as conn, conn.cursor() as cur:
        for table in ("job_descriptions", "required_skills", "candidates", "candidate_repositories", "evaluation_results"):
            cur.execute(f"CREATE TEMP TABLE {table} (LIKE public.{table} INCLUDING DEFAULTS) ON COMMIT DROP")
        cur.execute("SET LOCAL search_path=pg_temp,public")
        cur.execute("INSERT INTO job_descriptions(id,title,domain,raw_content) VALUES (%s,'Test','test','test')", (job,))
        cur.execute("""UPDATE job_descriptions SET excluded_skills='[{"skill_name":"Git","reason":"review"}]'::jsonb
                       WHERE id=%s""", (job,))
        cur.executemany("INSERT INTO required_skills(jd_id,skill_name,category) VALUES (%s,%s,'OTHER')",
                        [(job, name) for name in ("JWT", "OOP", "Git")])
        cur.execute("INSERT INTO candidate_repositories(candidate_id,url,status,repo_id) VALUES (%s,'one','COMPLETED',%s)", (candidate,first))
        cur.execute("INSERT INTO candidate_repositories(candidate_id,url,status) VALUES (%s,'two','FAILED')", (candidate,))
        cur.execute("INSERT INTO candidates(id,jd_id,name) VALUES (%s,%s,'Test')", (candidate, job))
        def save(ids):
            details = [dict(skill_name="JWT", importance="MANDATORY", evidence=[{"similarity": 0.48}])]
            return recruiting_store.add_assessment(cur, job, 0, candidate, first, "Test", 48, details, repository_ids=ids)
        assert save([first])
        ranking, stale = recruiting_store.rankings(cur, job)
        assert stale == 0 and len(ranking) == 1
        assert [item["skill_name"] for item in ranking[0]["excluded_skills"]] == ["Git", "OOP"]
        assert ranking[0]["excluded_skills"][0]["reason"] == "review"
        assert (ranking[0]["indexed_repositories"], ranking[0]["total_repositories"]) == (1, 2)
        assert ranking[0]["rank"] is None and ranking[0]["coverage_score"] == 100
        evaluation_id = ranking[0]["id"]
        assert recruiting_store.assessment(cur, evaluation_id) == ranking[0]["skills_assessment"]
        cur.execute("UPDATE evaluation_results SET assessment_version=NULL")
        assert recruiting_store.rankings(cur, job) == ([], 1)
        # Previous scorers used different file filters and technology signals, even for ungrouped JDs.
        for version in ("enterprise-evidence-v5", "enterprise-evidence-v6", "enterprise-evidence-v7",
                        "enterprise-evidence-v8", "enterprise-evidence-v8.1", "enterprise-evidence-v9",
                        "enterprise-evidence-v10.1", "enterprise-evidence-v10.2", "enterprise-evidence-v10.3"):
            cur.execute("UPDATE evaluation_results SET assessment_version=%s", (version,))
            assert recruiting_store.rankings(cur, job) == ([], 1)
            assert recruiting_store.assessment(cur, evaluation_id) is None
        cur.execute("UPDATE required_skills SET alternative_group='any-lang' WHERE skill_name='JWT'")
        assert recruiting_store.rankings(cur, job) == ([], 1)
        with pytest.raises(recruiting_store.ApprovedChoicesChanged):
            recruiting_store.job_skills(cur, job, 0)
        # A published JD cannot be edited, so evaluation continues with its approved criteria.
        cur.execute("UPDATE job_descriptions SET publication_status='PUBLISHED'")
        assert len(recruiting_store.job_skills(cur, job, 0)) == 3
        cur.execute("UPDATE job_descriptions SET publication_status='DRAFT'")
        cur.execute("UPDATE evaluation_results SET assessment_version=%s", (recruiting_store.ASSESSMENT_VERSION,))
        cur.execute("UPDATE candidate_repositories SET status='PENDING' WHERE url='two'")
        assert recruiting_store.rankings(cur, job) == ([], 1)
        assert not save([first])
        # Two submitted references can resolve to the same pinned snapshot.
        cur.execute("UPDATE candidate_repositories SET status='COMPLETED',repo_id=%s WHERE url='two'", (first,))
        ranking, stale = recruiting_store.rankings(cur, job)
        assert stale == 0 and ranking[0]["rank"] == 1
        assert (ranking[0]["indexed_repositories"], ranking[0]["total_repositories"]) == (2, 2)
        cur.execute("UPDATE candidate_repositories SET status='COMPLETED',repo_id=%s WHERE url='two'", (second,))
        assert not save([first])
        assert recruiting_store.rankings(cur, job) == ([], 1)
        assert save([first,second])
        cur.execute("UPDATE job_descriptions SET revision=revision+1")
        assert recruiting_store.rankings(cur, job) == ([], 0)
        assert not save([first,second])
        conn.rollback()
