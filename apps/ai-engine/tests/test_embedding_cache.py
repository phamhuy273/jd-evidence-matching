import os
from unittest.mock import Mock
from uuid import uuid4

import pytest
import requests

from engine.application.workflows import indexing
from engine.infrastructure import ollama, postgres


def test_identity_tracks_installed_digest_settings_and_long_input_policy(monkeypatch):
    reply = Mock()
    monkeypatch.setattr(ollama.requests, "get", lambda *args, **kwargs: reply)
    def use(digest):
        reply.json.return_value = {"models": [
            {"name": "other:latest", "digest": "f" * 64},
            {"name": "bge-m3:latest", "digest": digest}]}
        return ollama.embedding_fingerprint()

    first = use("a" * 64)
    assert first and first == use("sha256:" + "a" * 64)
    second = use("b" * 64)
    assert second and second != first
    assert indexing.enterprise_index_version(first) != indexing.enterprise_index_version(second)
    assert len(indexing.enterprise_index_version(first)) <= 80
    monkeypatch.setitem(ollama.EMBED_PARAMS, "options", {"num_ctx": 4096})
    third = ollama.embedding_fingerprint()
    assert third != second
    monkeypatch.setattr(ollama, "LONG_INPUT_POLICY", "another-pooling-rule")
    assert ollama.embedding_fingerprint() != third
    with pytest.raises(ValueError, match="Model"):
        ollama.check_embedding_fingerprint(first)
    assert use("invalid") is None


def test_unverified_model_disables_reuse_but_can_still_embed(monkeypatch):
    monkeypatch.setattr(ollama.requests, "get", Mock(side_effect=requests.Timeout()))
    assert ollama.embedding_fingerprint() is None
    assert indexing.enterprise_index_version(None) != indexing.enterprise_index_version(None)
    db = Mock()
    monkeypatch.setattr(indexing, "postgres", db)
    embed = Mock(return_value=[[0.2]])
    monkeypatch.setattr(indexing, "embed", embed)
    chunks = [{"context_header": "header", "chunk_content": "line"}]
    assert indexing._embed_and_store(None, "snapshot", chunks, None) == 1
    db.cached_embeddings.assert_not_called()
    db.insert_chunks.assert_called_once_with(None, "snapshot", chunks, [[0.2]])


def test_batch_reuse_requires_exact_header_code_and_fingerprint(monkeypatch):
    cache = {}
    def persist(cur, repo_id, chunks, vectors, keys):
        cache.update(zip(keys, vectors, strict=True))
    db = Mock()
    db.cached_embeddings.side_effect = lambda cur, keys: {k: cache[k] for k in keys if k in cache}
    db.insert_chunks.side_effect = persist
    embed = Mock(side_effect=lambda texts: [[float(len(t))] for t in texts])
    monkeypatch.setattr(indexing, "postgres", db)
    monkeypatch.setattr(indexing, "embed", embed)
    chunk = {"context_header": "File: a", "chunk_content": "call()"}
    assert indexing._embed_and_store(None, "first", [chunk, chunk], "v1") == 1
    siblings = [chunk, {**chunk, "chunk_content": " call()"}, {**chunk, "context_header": "File: b"}]
    assert indexing._embed_and_store(None, "next", siblings, "v1") == 2
    assert embed.call_args.args[0] == ["File: a\n call()", "File: b\ncall()"]
    assert indexing._embed_and_store(None, "next", [chunk], "v1") == 0
    assert indexing._embed_and_store(None, "next", [chunk], "v2") == 1
    assert embed.call_count == 3


@pytest.mark.skipif(os.getenv("RUN_VECTOR_DB_TESTS") != "1", reason="requires PostgreSQL with pgvector")
def test_model_change_mid_index_rolls_back_snapshot_and_cache_keys(monkeypatch):
    digests = iter(["initial-model", "changed-model"])
    monkeypatch.setattr(ollama, "embedding_fingerprint", lambda: next(digests))
    monkeypatch.setattr(indexing, "fetch_repo_files", lambda *args, **kwargs: [
        {"file_path": "hello.py", "content": "def greet():\n    return 1\n", "language": "python"}])
    monkeypatch.setattr(indexing, "embed", lambda texts: [[1.0] + [0.0] * 1023 for _ in texts])
    with postgres.connect() as conn, conn.cursor() as cur:
        for table in ("repositories", "code_chunks"):
            cur.execute(f"CREATE TEMP TABLE {table} (LIKE public.{table} INCLUDING DEFAULTS) ON COMMIT DROP")
        cur.execute("SET LOCAL search_path = pg_temp, public")
        with pytest.raises(ValueError, match="Model"), conn.transaction():
            indexing.index_snapshot(cur, "owner", "repo", "a" * 40, "https://github.com/owner/repo", enterprise=True)
        for table in ("repositories", "code_chunks"):
            assert cur.execute(f"SELECT count(*) FROM {table}").fetchone() == (0,)
        conn.rollback()


@pytest.mark.skipif(os.getenv("RUN_VECTOR_DB_TESTS") != "1", reason="requires PostgreSQL with pgvector")
def test_reused_vector_has_fresh_source_and_tags_and_failed_insert_rolls_back(monkeypatch):
    repo_a, repo_b = uuid4(), uuid4()
    chunks = [{"file_path": "A.java", "start_line": 1, "end_line": 1, "method_name": None, "class_name": "A",
               "chunk_type": "AST_CLASS", "context_header": "File: A.java", "chunk_content": "class A {}"}]
    with postgres.connect() as conn, conn.cursor() as cur:
        cur.execute("CREATE TEMP TABLE code_chunks (LIKE public.code_chunks INCLUDING DEFAULTS) ON COMMIT DROP")
        cur.execute("SET LOCAL search_path = pg_temp, public")
        embed = Mock(return_value=[[0.8, 0.6] + [0.0] * 1022])
        monkeypatch.setattr(indexing, "embed", embed)
        monkeypatch.setattr(postgres, "chunk_evidence_tags", lambda chunk: ["java"])
        assert indexing._embed_and_store(cur, repo_a, chunks, "model-1") == 1
        monkeypatch.setattr(postgres, "chunk_evidence_tags", lambda chunk: ["java", "new-rule"])
        assert indexing._embed_and_store(cur, repo_b, chunks, "model-1") == 0
        cur.execute("""SELECT a.id<>b.id, a.embedding=b.embedding, a.embedding_cache_key=b.embedding_cache_key,
                       a.evidence_tags, b.evidence_tags, b.file_path,b.start_line,b.end_line
                       FROM code_chunks a JOIN code_chunks b ON a.repo_id=%s AND b.repo_id=%s""", (repo_a,repo_b))
        assert cur.fetchone() == (True, True, True, ["java"], ["java", "new-rule"], "A.java", 1, 1)
        cur.execute("SAVEPOINT attempt")
        assert indexing._embed_and_store(cur, repo_b, chunks, "model-2") == 1
        cur.execute("ROLLBACK TO SAVEPOINT attempt")
        assert indexing._embed_and_store(cur, repo_b, chunks, "model-2") == 1
        assert embed.call_count == 3
        conn.rollback()
