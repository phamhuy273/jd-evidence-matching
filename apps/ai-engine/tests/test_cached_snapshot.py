import os
import urllib.error
import uuid
from contextlib import nullcontext
from io import BytesIO
from unittest.mock import MagicMock, Mock

import pytest

from engine.application.workflows import indexing, tasks
from engine.infrastructure import github, postgres

SHA, OLD = "a" * 40, "b" * 40
URL = "https://github.com/owner/repo"


def advert(sha=SHA):
    return BytesIO(b"001e# service=git-upload-pack\n0000015a" + sha.encode() + b" HEAD\0multi_ack symref=HEAD:refs/heads/main\n")


def test_anonymous_head_reads_the_advertised_commit(monkeypatch):
    opened = Mock(return_value=advert())
    monkeypatch.setattr(github.urllib.request, "urlopen", opened)
    assert github.anonymous_head("owner", "repo") == SHA
    assert opened.call_args.args == ("https://github.com/owner/repo/info/refs?service=git-upload-pack",)


@pytest.mark.parametrize("outcome", [
    {"side_effect": urllib.error.HTTPError(URL, 401, "private or missing", {}, None)},
    {"side_effect": TimeoutError()},
    {"return_value": BytesIO(b"001e# service=git-upload-pack\n0000")},
])
def test_private_missing_or_empty_repository_has_no_anonymous_head(monkeypatch, outcome):
    monkeypatch.setattr(github.urllib.request, "urlopen", Mock(**outcome))
    assert github.anonymous_head("owner", "repo") is None


@pytest.fixture
def lookup(monkeypatch):
    found = Mock(return_value="repo-id")
    monkeypatch.setattr(indexing.ollama, "embedding_fingerprint", lambda: "digest")
    monkeypatch.setattr(indexing, "anonymous_head", Mock(return_value=SHA))
    monkeypatch.setattr(indexing.postgres, "connect", MagicMock())
    monkeypatch.setattr(indexing.postgres, "admitted_snapshot", found)
    return found


@pytest.mark.parametrize("ref,sha", [("HEAD", SHA), (OLD, OLD)])
def test_known_commit_is_reused(lookup, ref, sha):
    assert indexing.reuse_snapshot("https://github.com/Owner/Repo.git", ref, True) == (sha, "repo-id")
    assert lookup.call_args.args[1:] == (URL, sha, indexing.enterprise_index_version("digest"), True)


def test_unknown_commit_private_repo_or_branch_name_needs_the_full_checks(lookup, monkeypatch):
    assert indexing.reuse_snapshot(URL, "main", True) is None
    lookup.return_value = None
    assert indexing.reuse_snapshot(URL, "HEAD", True) is None
    lookup.reset_mock()
    monkeypatch.setattr(indexing, "anonymous_head", Mock(return_value=None))
    assert indexing.reuse_snapshot(URL, "HEAD", True) is None
    lookup.assert_not_called()


@pytest.mark.parametrize("reused", [(SHA, "repo-id"), None])
def test_index_task_skips_github_checks_only_when_reused(monkeypatch, reused):
    full, index, finish = Mock(return_value=("owner", "repo", SHA)), Mock(return_value="new-id"), Mock()
    monkeypatch.setattr(tasks.postgres, "connect", lambda: nullcontext(MagicMock()))
    monkeypatch.setattr(tasks.store, "start_index", Mock(return_value=(URL, "HEAD", None)))
    monkeypatch.setattr(tasks.store, "finish_index", finish)
    monkeypatch.setattr(tasks, "reuse_snapshot", Mock(return_value=reused))
    monkeypatch.setattr(tasks, "public_snapshot", full)
    monkeypatch.setattr(tasks, "index_snapshot", index)
    tasks._index_repository("request", "task")
    assert full.called is index.called is (reused is None)
    assert finish.call_args.kwargs == {"repo_id": "repo-id" if reused else "new-id"}


@pytest.mark.skipif(os.getenv("RUN_VECTOR_DB_TESTS") != "1", reason="requires PostgreSQL with pgvector")
def test_only_a_checked_submission_proves_the_history():
    with postgres.connect() as conn, conn.cursor() as cur:
        repo_id = str(uuid.uuid4())
        url = "https://github.com/owner/" + repo_id
        try:
            cur.execute("""INSERT INTO repositories(id,repo_url,commit_hash,pipeline_version,indexed_file_count)
                           VALUES (%s,%s,%s,'v',3)""", (repo_id, url, SHA))
            assert postgres.admitted_snapshot(cur, url, SHA, "v", False) == uuid.UUID(repo_id)
            assert postgres.admitted_snapshot(cur, url, SHA, "v", True) is None
            assert postgres.admitted_snapshot(cur, url, SHA, "other", False) is None
            assert postgres.admitted_snapshot(cur, url, OLD, "v", False) is None
        finally:
            conn.rollback()
