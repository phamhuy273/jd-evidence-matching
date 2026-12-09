"""Index narrow, citable statements from first-party Prisma schemas."""

from bisect import bisect_right
import re


_TOKENS = re.compile(r'//[^\n]*|/\*[\s\S]*?(?:\*/|\Z)|"(?:\\.|[^"\\])*(?:"|\Z)|[A-Za-z_]\w*|[^\s]')
_IDENT = re.compile(r"[A-Za-z_]\w*\Z")
_DRIVER = {"postgresql": "postgresql", "mysql": "mysql"}
_PROVIDERS = set(_DRIVER) | {"sqlite", "sqlserver", "mongodb", "cockroachdb"}


def prisma_schema_chunks(path, content):
    if any(part.lower() in {"generated", ".prisma", "node_modules"} for part in path.split("/")):
        return
    lines = [0] + [m.end() for m in re.finditer(r"\n", content)]
    previous = []
    depth = 0
    kind = None
    for tok in _TOKENS.finditer(content):
        value = tok[0]
        if value.startswith(("//", "/*")):
            continue
        if value == "{":
            if depth == 0:
                kind = (previous[0][0] if len(previous) == 2 and _IDENT.fullmatch(previous[1][0]) else None)
                start = previous[0].start() if previous else tok.start()
                header = (start, tok.end(), ["prisma"])
                witnesses = []
                mapping = None
            depth += 1
            previous.clear()
            continue
        if value == "}":
            if depth:
                depth -= 1
                if depth == 0:
                    if (kind == "model" and mapping is not None
                            and re.fullmatch(r"model\s+\w+\s*\{", content[header[0]:header[1]])):
                        witnesses.append(mapping)
                    for start, end, tags in witnesses:
                        first, last = bisect_right(lines, start), bisect_right(lines, end - 1)
                        yield dict(file_path=path, start_line=first, end_line=last, class_name=None, method_name=None,
                                   chunk_content=content[start:end], chunk_type="CONFIG_PRISMA", framework_tags=tags,
                                   context_header=f"// File: {path}\n// Lines: {first}-{last}")
            previous.clear()
            continue
        if depth == 1 and kind == "model" and mapping is None and previous and _IDENT.fullmatch(value):
            field = previous[-1]
            gap = content[header[1]:field.start()]
            field_indent = content[lines[bisect_right(lines, field.start()) - 1]:field.start()]
            if (_IDENT.fullmatch(field[0]) and re.fullmatch(r"[ \t]+", content[field.end():tok.start()])
                    and (not field_indent.strip() or not gap.strip())):
                # Include one real field and type; never include comments, default values or unrelated declarations.
                start = header[0] if not gap.strip() and len(gap) < 200 else field.start()
                mapping = (start, tok.end(), ["prisma", "role_prisma_mapping"])
        if (depth == 1 and kind in {"datasource", "generator"} and len(previous) == 2
                and previous[0][0] == "provider" and previous[1][0] == "=" and value.startswith('"')):
            provider = value[1:-1]
            if kind == "datasource" and provider in _PROVIDERS or (
                    kind == "generator" and provider in {"prisma-client", "prisma-client-js"}):
                tags = ["prisma"]
                if kind == "datasource" and provider in _DRIVER:
                    tags.append(_DRIVER[provider])
                if re.fullmatch(r'provider\s*=\s*"\w[\w-]*"', content[previous[0].start():tok.end()]):
                    witnesses.append((previous[0].start(), tok.end(), tags))
        previous.append(tok)
        if len(previous) > 2:
            previous.pop(0)
