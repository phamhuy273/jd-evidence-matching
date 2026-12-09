from unittest.mock import MagicMock, patch
import io

from engine.application.workflows import indexing
from engine.chunking.core.enterprise import enterprise_chunks
from engine.chunking.core.token_fallback import TOKEN
from engine.infrastructure.github import fetch_repo_files
from .test_full_snapshot import snapshot_bytes


def test_enterprise_reads_real_file_types_and_ignores_generated_directories():
    supported = ["app.py", "db/schema.SQL", "backend/Dockerfile", "web/Dockerfile.dev", "buildtools/api.dockerfile",
                 "deploy/compose.aws.yml", "docker-compose.yaml", "frontend/src/a.ts"]
    skipped = [".venv/lib/pkg.py", "web/.next/page.js", "misc/settings.yaml", "static/bundle.min.js",
               "tests/compose.txt", "frontend/node_modules/package/src/lib.ts"]
    payload = snapshot_bytes(supported + skipped)
    with patch("engine.infrastructure.github.urllib.request.urlopen", return_value=io.BytesIO(payload)):
        result = list(fetch_repo_files("owner", "repo", "a" * 40, include_project_files=True))
    assert [s["file_path"] for s in result] == supported
    assert [s["language"] for s in result] == ["python", "sql", "dockerfile", "dockerfile", "dockerfile",
                                              "compose", "compose", "typescript"]


def test_python_indexes_module_setup_and_decorated_async_methods_with_exact_lines():
    code = ('from fastapi import FastAPI\r\napp = FastAPI()\r\n\r\nclass Books:\r\n'
            '    @app.get("/sách")\r\n    async def read(self):\r\n        return "sách"\r\n')
    results = enterprise_chunks("api.py", code, "python")
    assert [c["chunk_type"] for c in results] == ["PYTHON_MODULE", "AST_CLASS", "AST_FUNCTION"]
    method = results[-1]
    assert (method["method_name"], method["class_name"], method["start_line"], method["end_line"]) == ("read", "Books", 5, 7)
    assert method["chunk_content"].splitlines() == code.splitlines()[4:7]
    assert method["source_imports"] == ("from fastapi import FastAPI",)
    assert "app = FastAPI()" in results[0]["chunk_content"]
    assert enterprise_chunks("empty.py", "# comment only\n", "python") == []


def test_html_templates_are_in_enterprise_input_with_exact_view_source_lines():
    paths = ["src/main/resources/templates/login.html", "web/index.HTM", "build/templates/login.html"]
    payload = snapshot_bytes(paths)
    with patch("engine.infrastructure.github.urllib.request.urlopen", return_value=io.BytesIO(payload)):
        files = list(fetch_repo_files("owner", "repo", "a"*40, include_project_files=True))
    assert [(f["file_path"], f["language"]) for f in files] == [(path, "html") for path in paths[:2]]
    with patch("engine.infrastructure.github.urllib.request.urlopen", return_value=io.BytesIO(payload)):
        assert list(fetch_repo_files("owner", "repo", "a"*40)) == []
    source = '\n<form th:action="@{/login}">\n  <input name="user"/>\n</form>\n'
    [chunk] = enterprise_chunks(paths[0], source, "html")
    assert (chunk["chunk_type"], chunk["start_line"], chunk["end_line"]) == ("HTML_TEMPLATE", 2, 4)
    assert chunk["chunk_content"].splitlines() == source.splitlines()[1:4]


def test_syntax_error_python_fallback_preserves_source():
    code = "\nasync def invalid(:\n    pass\n"
    [chunk] = enterprise_chunks("broken.py", code, "python")
    assert (chunk["chunk_type"], chunk["start_line"], chunk["end_line"]) == ("LINE_FALLBACK", 2, 3)
    assert chunk["chunk_content"].splitlines() == code.splitlines()[1:3]


def test_java_class_annotation_fields_and_method_have_separate_citable_evidence():
    code = ("package demo;\nimport org.junit.jupiter.api.Test;\n\n"
            "@Entity public class Account {\n @Id private int id;\n"
            " @Test void checks() { assert id == 0; }\n}\n")
    chunks = enterprise_chunks("Account.java", code, "java")
    assert [(c["chunk_type"], c["start_line"], c["end_line"]) for c in chunks] == [
        ("AST_CLASS_HEADER", 4, 4), ("AST_FIELD", 5, 5), ("AST_METHOD", 6, 6)]
    assert "@Entity" in chunks[0]["chunk_content"]
    assert "@Id" in chunks[1]["chunk_content"]
    assert all(c["source_imports"] == ("import org.junit.jupiter.api.Test;",) for c in chunks)


def test_ts_short_type_is_preserved_and_long_same_line_node_has_bounded_ranges():
    code = ("export type Item = { id: string };\n" + "\n" + "export const many = ["
            + ",".join(str(i) for i in range(800)) + "];\n")
    chunks = enterprise_chunks("types.ts", code, "typescript")
    assert chunks[0]["chunk_type"] == "AST_TYPES"
    long_parts = [c for c in chunks if c["start_line"] == 3]
    assert len(long_parts) > 1
    assert all(c["end_line"] == 3 and c["context_header"].endswith("// Lines: 3-3") for c in long_parts)
    assert all(len(TOKEN.findall(c["chunk_content"])) <= 500 and c["chunk_content"] in code for c in long_parts)


def test_config_and_sql_chunks_have_actual_file_lines():
    for name, lang, body, kind in [
        ("docker-compose.yml", "compose", "services:\n  db:\n    image: postgres:16", "CONFIG_COMPOSE"),
        ("Dockerfile", "dockerfile", "FROM python:3.11\nCOPY app /app", "CONFIG_DOCKERFILE"),
        ("init.sql", "sql", "CREATE EXTENSION IF NOT EXISTS vector;", "SQL_SOURCE"),
    ]:
        [chunk] = enterprise_chunks(name, "\n" + body + "\n", lang)
        assert (chunk["chunk_type"], chunk["start_line"], chunk["end_line"]) == (kind, 2, len(body.splitlines()) + 1)
        assert chunk["chunk_content"] == body


def test_commonjs_import_provenance_comes_from_real_calls():
    code = ('const { Pool } = require("pg");\n'
            'const label = "require(\'express\')";\n'
            'function db() { return new Pool(); }')
    method = next(c for c in enterprise_chunks("db.js", code, "javascript") if c["method_name"] == "db")
    assert method["source_imports"] == ('{ Pool } = require("pg")',)


def test_oversized_ast_window_ends_at_last_displayed_line():
    lines = ["export interface Items {", *(f"  item{i}: number;" for i in range(1, 104)), "}"]
    lines[69] = ""
    code = "\n".join(lines)
    chunks = enterprise_chunks("types.ts", code, "typescript")
    assert chunks[0]["end_line"] == 69
    for chunk in chunks:
        start, end = chunk["start_line"], chunk["end_line"]
        assert chunk["chunk_content"].splitlines() == lines[start - 1:end]
        assert chunk["context_header"].endswith(f"// Lines: {start}-{end}")


def test_enterprise_index_reuses_version_and_keeps_readme_out_of_model(monkeypatch):
    store = MagicMock()
    store.cached_embeddings.return_value = {}
    monkeypatch.setattr(indexing.ollama, "embedding_fingerprint", lambda: "test-model")
    store.lock_snapshot.return_value = ("repo-1", None)
    store.indexed_paths.return_value = set()
    monkeypatch.setattr(indexing, "postgres", store)
    fetch = MagicMock(return_value=[
        {"file_path": "README.md", "content": "We use all technologies", "language": "project"},
        {"file_path": "backend/main.py", "content": "from fastapi import FastAPI\napp = FastAPI()", "language": "python"},
    ])
    monkeypatch.setattr(indexing, "fetch_repo_files", fetch)
    embed = MagicMock(return_value=[[0.1]])
    monkeypatch.setattr(indexing, "embed", embed)
    cur = object()
    indexing.index_snapshot(cur, "a", "b", "1"*40, "https://github.com/a/b", enterprise=True)
    store.mark_indexed.assert_called_once_with(cur, "repo-1", 1)
    [texts] = embed.call_args.args
    assert len(texts) == 1 and "FastAPI()" in texts[0]
    assert store.lock_snapshot.call_args.args[-1] == indexing.enterprise_index_version("test-model")
    store.lock_snapshot.return_value = ("repo-1", 1)
    assert indexing.index_snapshot(cur, "a", "b", "1"*40, "https://github.com/a/b", enterprise=True) == "repo-1"
    assert fetch.call_count == embed.call_count == 1
