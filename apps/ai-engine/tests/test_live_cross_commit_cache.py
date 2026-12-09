"""Measure an adjacent public commit with and without its parent already indexed."""

import os
from time import perf_counter

import pytest

from engine.application.workflows import indexing
from engine.infrastructure import ollama, postgres


@pytest.mark.skipif(os.getenv("RUN_LIVE_RETRIEVAL") != "1", reason="requires GitHub, BGE-M3 and pgvector")
def test_parent_vector_reuse_preserves_child_sources_and_top_hits(monkeypatch):
    owner, repo = "angel-concha-layme", "fake-store-api"
    url = f"https://github.com/{owner}/{repo}"
    parent = "2bc5c3b7ddc0153bb12adad5766f8f2ff07a15ea"
    child = "5223a4dcd4c9d47568f85e26031778cbf0b32510"  # adds Dockerfile
    tags = ("java", "docker", "springboot")
    vectors = ollama.embed(["Java implementation", "Build a Docker container", "Start a Spring Boot application"])
    calls = []

    def measured_embed(texts):
        calls.append(len(texts))
        return ollama.embed(texts)

    monkeypatch.setattr(indexing, "embed", measured_embed)
    with postgres.connect() as conn, conn.cursor() as cur:
        # Isolate the cache from previously indexed repos, even if either SHA is already in use.
        for table in ("repositories", "code_chunks"):
            cur.execute(f"CREATE TEMP TABLE {table} (LIKE public.{table} INCLUDING ALL) ON COMMIT DROP")
        cur.execute("SET LOCAL search_path=pg_temp,public")

        def build(label, sha):
            calls.clear()
            start = perf_counter()
            rid = indexing.index_snapshot(cur, owner, repo, sha, url, enterprise=True)
            elapsed = perf_counter() - start
            print(f"{label} {sha[:10]} | seconds={elapsed:.3f} embedded={sum(calls)} batches={len(calls)}")
            return rid, sum(calls)

        def evidence(rid):
            cur.execute("""SELECT file_path,start_line,end_line,chunk_type,chunk_content,evidence_tags
                           FROM code_chunks WHERE repo_id=%s
                           ORDER BY file_path,start_line,end_line,chunk_type,chunk_content""", (rid,))
            inventory = cur.fetchall()
            top_hits = []
            for tag, vector in zip(tags, vectors, strict=True):
                hits = postgres.nearest_source_chunks(cur, [rid], vector, -1, tags=[tag])
                assert hits and all(hit[0] == rid for hit in hits)
                top_hits.append([hit[1:6] for hit in hits])
            return inventory, top_hits

        cur.execute("SAVEPOINT empty_cache")
        cold_id, cold_inputs = build("child without parent", child)
        cold_evidence = evidence(cold_id)
        cur.execute("ROLLBACK TO SAVEPOINT empty_cache")
        parent_id, _ = build("parent", parent)
        child_id, warm_inputs = build("child after parent", child)
        assert child_id != parent_id
        assert 0 < warm_inputs < cold_inputs
        assert evidence(child_id) == cold_evidence
        cur.execute("SELECT commit_hash FROM repositories WHERE id=%s", (child_id,))
        assert cur.fetchone()[0] == child
        assert build("identical child snapshot", child) == (child_id, 0)
        conn.rollback()
