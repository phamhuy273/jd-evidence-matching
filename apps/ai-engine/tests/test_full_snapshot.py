import io
import tarfile
from http.client import IncompleteRead
from unittest.mock import patch

import pytest

from engine.infrastructure.github import fetch_repo_files


def snapshot_bytes(paths):
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w:gz") as tar:
        for path in paths:
            entry = tarfile.TarInfo(f"repo-commit/{path}")
            entry.size = 1
            tar.addfile(entry, io.BytesIO(b"x"))
    return archive.getvalue()


def test_snapshot_reads_all_matching_files_and_keeps_source_filter():
    paths = [f"src/C{i}.java" for i in range(65)]
    payload = snapshot_bytes([*paths, "web/View.TSX", "web/node_modules/lib.ts", "build/C.java", "README.md"])
    with patch("engine.infrastructure.github.urllib.request.urlopen", return_value=io.BytesIO(payload)):
        files = list(fetch_repo_files("owner", "repo", "a" * 40))
    assert [f["file_path"] for f in files] == [*paths, "web/View.TSX"]
    assert files[-1]["language"] == "tsx"


class InterruptedResponse(io.BytesIO):
    def read(self, size=-1):
        if self.tell() > 0:
            raise IncompleteRead(b"", 1)
        return super().read(64)


def test_interrupted_download_retries_same_commit_before_yielding_files(monkeypatch):
    paths = ["src/First.java", "src/Second.java"]
    payload = snapshot_bytes(paths)
    incomplete = InterruptedResponse(payload)
    complete = io.BytesIO(payload)
    sha = "b" * 40
    monkeypatch.setattr("engine.infrastructure.github.time.sleep", lambda _: None)
    with patch("engine.infrastructure.github.urllib.request.urlopen", side_effect=[incomplete, complete]) as fetch:
        files = fetch_repo_files("owner", "repo", sha)
        first = next(files)
        assert incomplete.closed and complete.closed
        assert [file["file_path"] for file in [first, *files]] == paths
    assert [call.args[0] for call in fetch.call_args_list] == [
        f"https://codeload.github.com/owner/repo/tar.gz/{sha}",
        f"https://codeload.github.com/owner/repo/tar.gz/{sha}",
    ]


def test_short_response_never_yields_sources_when_all_attempts_fail(monkeypatch):
    payload = snapshot_bytes(["src/First.java"])
    # Even a prefix containing a readable tar entry isn't the advertised snapshot.
    responses = [io.BytesIO(payload[:-1]) for _ in range(3)]
    for response in responses:
        response.headers = {"Content-Length": str(len(payload))}
    monkeypatch.setattr("engine.infrastructure.github.time.sleep", lambda _: None)
    with patch("engine.infrastructure.github.urllib.request.urlopen", side_effect=responses) as fetch:
        with pytest.raises(ValueError, match="GitHub"):
            next(fetch_repo_files("owner", "repo", "c" * 40))
    assert fetch.call_count == len(responses)
    assert all(response.closed for response in responses)
