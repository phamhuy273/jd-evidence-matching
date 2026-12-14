"""Opt in on a QA database with at least one successful full web run.

All fixture writes roll back. Queries, embeddings, eligibility and results use the
actual services. Only the connection boundary is redirected to the transaction.
"""
from contextlib import nullcontext
import os
from time import perf_counter
from uuid import uuid4

import pytest

from engine.api.enterprise import BatchInput, submit_batch
from engine.application.workflows import runs, recruiting
from engine.infrastructure import postgres, recruiting_store as store

pytestmark = pytest.mark.skipif(os.getenv("RUN_QA_EVALUATIONS") != "1", reason="requires populated QA database")


@pytest.fixture
def inbox(monkeypatch):
    with postgres.connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT c.jd_id,r.job_revision,c.id FROM evaluation_runs r
                       JOIN candidates c ON c.id=r.candidate_id JOIN job_descriptions j ON j.id=c.jd_id
                       WHERE r.status='SUCCEEDED' AND c.status<>'WITHDRAWN' AND NOT r.partial
                       AND r.job_revision=j.revision ORDER BY r.created_at DESC LIMIT 1""")
        job, rev, source = cur.fetchone()
        monkeypatch.setattr(postgres, "connect", lambda: nullcontext(conn))
        def clone():
            cid = cur.execute("INSERT INTO candidates(jd_id,name) VALUES (%s,'QA test') RETURNING id",
                              (job,)).fetchone()[0]
            cur.execute("""INSERT INTO candidate_repositories(candidate_id,url,requested_ref,status,repo_id)
                           SELECT %s,url,requested_ref,status,repo_id FROM candidate_repositories
                           WHERE candidate_id=%s""", (cid, source))
            return cid
        try:
            yield cur, job, rev, clone, runs.model_version()
        finally:
            conn.rollback()


def test_partial_consent_and_freshness(inbox):
    cur, job, rev, clone, version = inbox
    cid = clone()
    cur.execute("""INSERT INTO candidate_repositories(candidate_id,url,status,requested_ref)
                   VALUES (%s,'https://github.com/example/unsupported','FAILED',%s)""", (cid, 'a'*40))
    with pytest.raises(ValueError, match="xác nhận"):
        runs.request_run(cur, job, rev, cid, version)
    run = runs.request_run(cur, job, rev, cid, version, True)
    runs.execute(run["task_id"], 0, recruiting.evaluate)
    ranking, _ = store.rankings(cur, job, version)
    result = next(row for row in ranking if row['candidate_id'] == str(cid))
    assert result["rank"] is None
    assert result["indexed_repositories"] < result["total_repositories"]
    rid = cur.execute("SELECT id FROM candidate_repositories WHERE candidate_id=%s AND status='FAILED'", (cid,)).fetchone()[0]
    assert store.prepare_index(cur, rid, uuid4(), True)
    assert cur.execute("SELECT requested_ref FROM candidate_repositories WHERE id=%s", (rid,)).fetchone()[0] == "a"*40
    assert all(row["candidate_id"] != str(cid) for row in store.rankings(cur, job, version)[0])
    assert store.assessment(cur, result["id"]) is None


def test_batch_retry_late_delivery_and_withdrawal(inbox):
    cur, job, rev, clone, version = inbox
    a, b, c, d = [clone() for _ in range(4)]
    cur.execute("UPDATE candidates SET status='WITHDRAWN' WHERE id=%s", (b,))
    cur.execute("UPDATE candidate_repositories SET status='FAILED' WHERE candidate_id=%s", (c,))
    data = submit_batch(job, BatchInput(revision=rev, candidateIds=[a, b, c, d, a])).data
    assert len(data["accepted"]) == len(data["skipped"]) == 2
    rid = runs.request_run(cur, job, rev, a, version)["task_id"]
    assert rid in {item["task_id"] for item in data["accepted"]}
    cur.execute("""UPDATE evaluation_runs SET status='RUNNING',heartbeat_at=now()-interval '2 minutes'
                   WHERE id=%s""", (rid,))
    runs.recover()
    runs.execute(rid, 0, lambda *a, **kw: pytest.fail("stale delivery ran"))
    runs.execute(rid, 1, recruiting.evaluate)
    runs.execute(rid, 1, lambda *a, **kw: pytest.fail("duplicate delivery ran"))
    assert cur.execute("SELECT count(*) FROM evaluation_results WHERE candidate_id=%s", (a,)).fetchone()[0] == 1
    assert runs.request_run(cur, job, rev, a, version)["task_id"] == rid
    assert not store.rankings(cur, job, "different-model")[0]
    cur.execute("UPDATE candidates SET status='WITHDRAWN' WHERE id=%s", (d,))
    rid2 = cur.execute("SELECT id FROM evaluation_runs WHERE candidate_id=%s", (d,)).fetchone()[0]
    runs.execute(rid2, 0, lambda *args, **kw: pytest.fail("withdrawn application ran"))
    assert not cur.execute("SELECT id FROM evaluation_results WHERE candidate_id=%s", (d,)).fetchone()


def test_live_eval_timing(inbox):
    cur, job, rev, clone, version = inbox
    times = []
    for _ in range(21):
        cid = clone()
        start = perf_counter()
        run = runs.request_run(cur, job, rev, cid, version)
        runs.execute(run["task_id"], 0, recruiting.evaluate)
        times.append(round((perf_counter()-start)*1000))
        assert cur.execute("SELECT status FROM evaluation_runs WHERE id=%s", (run["task_id"],)).fetchone()[0] == "SUCCEEDED"
    print("warmup and 20 worker measurements (ms)", times)



def test_withdraw_after_embedding_never_saves_evidence(inbox, monkeypatch):
    cur, job, rev, clone, version = inbox
    cid = clone()
    rid = runs.request_run(cur, job, rev, cid, version)["task_id"]
    embed = recruiting.embed

    def withdraw(texts):
        vectors = embed(texts)
        cur.execute("UPDATE candidates SET status='WITHDRAWN' WHERE id=%s", (cid,))
        cur.execute("UPDATE evaluation_runs SET status='CANCELLED' WHERE id=%s", (rid,))
        return vectors

    monkeypatch.setattr(recruiting, "embed", withdraw)
    runs.execute(rid, 0, recruiting.evaluate)
    assert cur.execute("SELECT status FROM evaluation_runs WHERE id=%s", (rid,)).fetchone()[0] == "CANCELLED"
    assert not cur.execute("SELECT id FROM evaluation_results WHERE candidate_id=%s", (cid,)).fetchone()
    item = next(row for row in store.candidate_list(cur, job) if row["id"] == str(cid))
    assert not item["repositories"] and not item.get("run") and not item["email"]


def test_inbox_reflects_invalidated_coverage(inbox):
    cur, job, rev, clone, version = inbox
    cid = clone()
    rid = runs.request_run(cur, job, rev, cid, version)["task_id"]
    runs.execute(rid, 0, recruiting.evaluate)
    def status():
        return next(row["run"]["status"] for row in store.candidate_list(cur, job) if row["id"] == str(cid))
    assert status() == "SUCCEEDED"
    cur.execute("UPDATE candidate_repositories SET status='PENDING' WHERE candidate_id=%s", (cid,))
    assert status() == "STALE"
