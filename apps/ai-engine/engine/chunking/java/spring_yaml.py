"""Cite individual Spring Boot YAML settings without indexing arbitrary configuration values."""

import re

from engine.chunking.java.spring_properties import _DB_ENUM_VALUES, _ENUM_VALUES, _JDBC, _KEY_ONLY, _REDIS_KEY, _REDIS_SCHEME


_DOC_SEP = re.compile(r"^(?:---|\.\.\.)(?:\s*(?:#.*)?)$")
_ENTRY = re.compile(r"^(?P<indent>[ ]*)(?P<key>[A-Za-z0-9_.-]+)[ \t]*:[ \t]*(?P<value>.*)$")
_BLOCK_SCALAR = re.compile(r"^[|>][0-9+-]*(?:\s+#.*)?$")


def _strip_comment_and_quotes(raw_value):
    """Return (clean_value, value_offset_in_raw, safe_end_offset_in_raw) or (None, 0, 0) for empty/comment."""
    stripped = raw_value.rstrip()
    if not stripped or stripped.startswith("#"):
        return None, 0, 0
    if stripped[0] in ("'", '"'):
        quote = stripped[0]
        i = 1
        while i < len(stripped):
            ch = stripped[i]
            if quote == '"' and ch == "\\" and i + 1 < len(stripped):
                i += 2
                continue
            if quote == "'" and ch == "'" and i + 1 < len(stripped) and stripped[i + 1] == "'":
                i += 2
                continue
            if ch == quote:
                return stripped[1:i], 1, i
            i += 1
        return None, 0, 0
    # Unquoted value: inline YAML comment starts with whitespace + '#'
    comment = re.search(r"[ \t]+#", stripped)
    unquoted = stripped[:comment.start()].rstrip() if comment else stripped
    if not unquoted:
        return None, 0, 0
    return unquoted, 0, len(unquoted)


def yaml_chunks(path, content):
    stack = []
    block_indent = None
    for number, line in enumerate(content.splitlines(), 1):
        trimmed = line.strip()
        if not trimmed or trimmed.startswith("#"):
            continue
        if _DOC_SEP.fullmatch(trimmed):
            stack.clear()
            block_indent = None
            continue
        if "\t" in line[:len(line) - len(line.lstrip(" \t"))]:
            continue
        indent = len(line) - len(line.lstrip(" "))
        if block_indent is not None:
            if indent > block_indent:
                continue
            block_indent = None
        if trimmed.startswith("- ") or trimmed == "-":
            while stack and stack[-1][0] >= indent:
                stack.pop()
            block_indent = indent
            continue
        match = _ENTRY.match(line)
        if not match:
            continue
        key = match.group("key")
        raw_value = match.group("value")
        while stack and stack[-1][0] >= indent:
            stack.pop()
        if _BLOCK_SCALAR.fullmatch(raw_value.strip()):
            block_indent = indent
            continue
        value, inner_offset, _ = _strip_comment_and_quotes(raw_value)
        if value is None:
            stack.append((indent, key.split(".")))
            continue
        full_key = ".".join([seg for _, segs in stack for seg in segs] + key.split("."))
        val_start = match.start("value")
        end = match.end("key")
        tags = ["springboot", "spring"]
        if full_key in _ENUM_VALUES and value.strip().lower() in _ENUM_VALUES[full_key]:
            end = val_start + inner_offset + len(value.rstrip())
            if inner_offset and end < len(line) and line[end] == raw_value[0]:
                end += 1
        elif full_key in _DB_ENUM_VALUES and (db_tag := _DB_ENUM_VALUES[full_key].get(value.strip().lower())):
            end = val_start + inner_offset + len(value.rstrip())
            if inner_offset and end < len(line) and line[end] == raw_value[0]:
                end += 1
            tags.append(db_tag)
        elif full_key == "spring.datasource.url" and (scheme := _JDBC.match(value)):
            end = val_start + inner_offset + scheme.end()
            if scheme[1].lower() in ("postgresql", "mysql"):
                tags.append(scheme[1].lower())
        elif _REDIS_KEY.fullmatch(full_key):
            tags.append("redis")
            if full_key.endswith(".url") and (scheme := _REDIS_SCHEME.match(value)):
                end = val_start + inner_offset + scheme.end()
        elif full_key not in _KEY_ONLY:
            continue
        snippet = line[indent:end]
        yield dict(file_path=path, class_name=None, method_name=None, start_line=number, end_line=number,
                   context_header=f"// File: {path}\n// Setting: {full_key}\n// Lines: {number}-{number}",
                   chunk_content=snippet, chunk_type="CONFIG_SPRING_YAML", framework_tags=tags)
