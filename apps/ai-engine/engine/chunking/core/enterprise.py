"""Enterprise source and configuration chunks, with coordinates in the pinned file."""

import ast
import re

from engine.chunking.java.kotlin import kotlin_chunks
from engine.chunking.core.database_images import add_database_image_chunks
from engine.chunking.typescript.nest_framework import framework_witnesses
from engine.application.evidence.source_kind import is_test_path
from engine.chunking.java.java_annotations import QUALITY_TAGS, java_annotation_witnesses
from engine.chunking.java.java_database import JAVA_DATABASE_HINTS, java_database_witnesses
from engine.chunking.typescript.js_database import JS_DATABASE_HINTS, js_database_witnesses
from engine.chunking.typescript.js_runtime_orm import has_runtime_orm_hint, node_docker_start_line, node_package_chunks, runtime_orm_witnesses
from engine.chunking.typescript.prisma_schema import prisma_schema_chunks
from engine.chunking.core.source_spans import SourceSpans
from engine.chunking.typescript.nest_integrations import nest_integration_witnesses
from engine.chunking.typescript.nest_jwt import javascript_jwt_evidence
from engine.chunking.java.spring_properties import properties_chunks
from engine.chunking.java.spring_yaml import yaml_chunks
from engine.chunking.typescript.ts_bindings import TypescriptBindings
from engine.chunking.typescript.typescript_contracts import contract_witnesses, request_body_witnesses

from engine.chunking.python.python_jwt import chunk_uses_jwt, jwt_callees
from engine.chunking.python.python_postgres import postgres_witnesses
from engine.chunking.python.python_http import python_http_handlers
from engine.chunking.core.token_fallback import TOKEN, token_windows
from engine.chunking.core.tree_sitter_loader import ast_loader


TEXT_SOURCE_TYPES = {"dockerfile": "CONFIG_DOCKERFILE", "compose": "CONFIG_COMPOSE",
                     "sql": "SQL_SOURCE", "html": "HTML_TEMPLATE"}
_COMMENTS_AND_IMPORTS = re.compile(r"/\*.*?\*/|(?m:^\s*//[^\n]*)|(?m:^\s*(?:package|import)\b[^;]*;)", re.DOTALL)


def _range_chunks(path, lines, start, end, kind, class_name=None, method=None, line_offset=0, *, include_columns=False):
    while start <= end and not lines[start - 1].strip():
        start += 1
    while start <= end and not lines[end - 1].strip():
        end -= 1
    if start > end:
        return
    source = "".join(lines[start - 1:end])
    for part in token_windows(path, source, include_columns=include_columns):
        part["start_line"] += line_offset + start - 1
        part["end_line"] += line_offset + start - 1
        part["chunk_type"] = kind
        part["class_name"] = class_name
        part["method_name"] = method
        header = [f"// File: {path}"]
        if class_name:
            header.append(f"// Class: {class_name}")
        if method:
            header.append(f"// Method: {method}")
        header.append(f"// Lines: {part['start_line']}-{part['end_line']}")
        part["context_header"] = "\n".join(header)
        yield part


def _python_chunks(path, content, lines):
    try:
        tree = ast.parse(content)
    except (SyntaxError, ValueError, RecursionError):
        return [dict(chunk, uses_python_jwt=False) for chunk in token_windows(path, content)]

    imports = tuple(ast.unparse(node) for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom)))
    callees = jwt_callees(tree) if "jwt" in content else []
    http = SourceSpans(python_http_handlers(tree)) if "@" in content and not is_test_path(path) else None
    pg = SourceSpans(postgres_witnesses(tree)) if "on_conflict_do_nothing" in content or "JSONB" in content else None
    with_columns = bool(callees) or http is not None or pg is not None

    def scope(body, start, end, class_name=None):
        kind = "AST_CLASS" if class_name else "PYTHON_MODULE"
        cursor = start
        for node in body:
            if not isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            first = min((d.lineno for d in node.decorator_list), default=node.lineno)
            yield from _range_chunks(path, lines, cursor, first - 1, kind, class_name, include_columns=with_columns)
            if isinstance(node, ast.ClassDef):
                yield from scope(node.body, first, node.end_lineno, node.name)
            else:
                yield from _range_chunks(path, lines, first, node.end_lineno, "AST_FUNCTION", class_name, node.name,
                                         include_columns=with_columns)
            cursor = node.end_lineno + 1
        yield from _range_chunks(path, lines, cursor, end, kind, class_name, include_columns=with_columns)

    chunks = list(scope(tree.body, 1, len(lines))) if tree.body else []
    for chunk in chunks:
        chunk["source_imports"] = imports
        chunk["uses_python_jwt"] = bool(callees) and chunk_uses_jwt(callees, chunk)
        if http:
            chunk["behavior_tags"] = http.tags_for(chunk)
        if pg:
            chunk["database_tags"] = pg.tags_for(chunk)
    return chunks


def _declaration_gaps(path, lines, chunks, *, include_columns=False):
    # Methods often leave class annotations, fields and module setup outside their own ranges.
    cursor = 1
    for start, end in sorted((c["start_line"], c["end_line"]) for c in chunks):
        if cursor < start:
            yield from _range_chunks(path, lines, cursor, start - 1, "SOURCE_DECLARATIONS", include_columns=include_columns)
        cursor = max(cursor, end + 1)
    yield from _range_chunks(path, lines, cursor, len(lines), "SOURCE_DECLARATIONS", include_columns=include_columns)


def enterprise_chunks(path, content, language):
    if language == "node_package":
        return list(node_package_chunks(path, content))
    if language == "kotlin":
        return list(kotlin_chunks(path, content))
    if language == "spring_properties":
        return list(properties_chunks(path, content))
    if language == "spring_yaml":
        return list(yaml_chunks(path, content))
    if language == "prisma_schema":
        return list(prisma_schema_chunks(path, content))
    lines = content.splitlines(keepends=True)
    if language == "python":
        return _python_chunks(path, content, lines)
    if language in TEXT_SOURCE_TYPES:
        chunks = list(_range_chunks(path, lines, 1, len(lines), TEXT_SOURCE_TYPES[language]))
        if language == "dockerfile":
            entry = node_docker_start_line(content)
            for chunk in chunks:
                chunk["node_docker_start"] = entry is not None and chunk["start_line"] <= entry <= chunk["end_line"]
        if language in ("compose", "dockerfile"):
            add_database_image_chunks(path, language, content, chunks)
        return chunks

    javascript = language in ("typescript", "tsx", "javascript", "jsx")
    nest_source = javascript and "@nestjs/" in content
    jwt_source = javascript and any(name in content for name in ("@nestjs/jwt", "jsonwebtoken", "jose", "passport-jwt"))
    js_evidence = None
    java_annotations = None
    java_db = None
    java_package = None
    java = language == "java"
    with_columns = javascript or java
    test_file = javascript and is_test_path(path)
    database_source = javascript and any(h in content for h in JS_DATABASE_HINTS)
    runtime_source = javascript and has_runtime_orm_hint(content)
    contracts = language in ("typescript", "tsx") and not test_file and ("Request" in content or "Response" in content)
    typed_body = language in ("typescript", "tsx") and not test_file and "stringify" in content and "body" in content

    def collect_java_evidence(root):
        nonlocal java_annotations, java_db, java_package
        declaration = next((n for n in root.named_children if n.type == "package_declaration"), None)
        if declaration is not None and not declaration.has_error:
            name = next((n for n in declaration.named_children if n.type in ("identifier", "scoped_identifier")), None)
            if name is not None:
                java_package = name.text.decode("utf-8")
        java_annotations = SourceSpans(java_annotation_witnesses(root, path))
        lower = content.lower()
        if any(h in lower for h in JAVA_DATABASE_HINTS):
            java_db = SourceSpans(java_database_witnesses(root))

    def collect_js_evidence(root):
        nonlocal js_evidence
        if not (nest_source or jwt_source or database_source or runtime_source or typed_body):
            js_evidence = SourceSpans(contract_witnesses(root))
            return
        bindings = TypescriptBindings(root)
        spans = list(contract_witnesses(root)) if contracts else []
        if typed_body:
            spans.extend(request_body_witnesses(root, bindings))
        if nest_source:
            spans.extend(framework_witnesses(root, bindings, path=path))
            spans.extend(nest_integration_witnesses(root, bindings, path=path))
        if jwt_source:
            spans.extend(javascript_jwt_evidence(root, bindings=bindings))
        if database_source:
            spans.extend(js_database_witnesses(root, bindings))
        if runtime_source:
            spans.extend(runtime_orm_witnesses(path, root, bindings))
        js_evidence = SourceSpans(spans)

    collector = None
    if java:
        collector = collect_java_evidence
    elif nest_source or jwt_source or database_source or runtime_source or contracts or typed_body:
        collector = collect_js_evidence
    parsed = ast_loader.parse_and_chunk(path, content, language, include_class_headers=True, on_tree=collector)
    imports = parsed[0].get("source_imports", ()) if parsed else ()
    if not parsed or all(c["chunk_type"] == "LINE_FALLBACK" for c in parsed):
        chunks = list(token_windows(path, content, include_columns=with_columns))
    else:
        chunks = list(parsed)
        for gap in _declaration_gaps(path, lines, parsed, include_columns=with_columns):
            if re.search(r"[\w@]", _COMMENTS_AND_IMPORTS.sub("", gap["chunk_content"])):
                chunks.append(gap)

    # Some one-line declarations contain thousands of tokens even below the AST line cutoff.
    bounded = []
    for chunk in chunks:
        parts = [chunk]
        source = chunk["chunk_content"]
        if chunk["chunk_type"].startswith("AST_") and sum(1 for _ in TOKEN.finditer(source)) > 500:
            relative_lines = source.splitlines(keepends=True)
            parts = list(_range_chunks(path, relative_lines, 1, len(relative_lines),
                                       chunk["chunk_type"], chunk.get("class_name"), chunk.get("method_name"),
                                       line_offset=chunk["start_line"] - 1, include_columns=with_columns))
            if with_columns:
                # The original AST node may start in the middle of its first line.
                for part in parts:
                    if part["start_line"] == chunk["start_line"]:
                        part["start_column"] += chunk["start_column"]
                    if part["end_line"] == chunk["start_line"]:
                        part["end_column"] += chunk["start_column"]
        for part in parts:
            part["source_imports"] = imports
            if javascript:
                part["nest_tags"] = js_evidence.tags_for(part) if js_evidence is not None else []
                if test_file:
                    part["nest_tags"] = [t for t in part["nest_tags"] if t not in (
                        "rest_server", "rest_client", "impl_http_handler", "impl_nest_handler",
                        "impl_nest_service", "role_nest_configuration")]
            if java:
                if java_package:
                    part["context_header"] += "\n// Package: " + java_package
                symbols = java_annotations.tags_for(part) if java_annotations is not None else []
                part["spring_endpoint"] = "rest_server" in symbols
                part["java_annotations"] = [s for s in symbols if s != "rest_server" and s not in QUALITY_TAGS]
                part["behavior_tags"] = [s for s in symbols if s in QUALITY_TAGS]
                part["database_tags"] = java_db.tags_for(part) if java_db is not None else []
            bounded.append(part)
    return bounded
