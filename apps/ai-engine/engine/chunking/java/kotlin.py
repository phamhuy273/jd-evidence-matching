"""Locate Kotlin and Spring Boot syntax in the exact token window shown as evidence."""

from bisect import bisect_left
from functools import lru_cache
import re

import tree_sitter_kotlin
from tree_sitter import Language, Parser

from engine.chunking.core.token_fallback import token_windows


_BOOT = "org.springframework.boot."
_ANNOTATIONS = {_BOOT + "autoconfigure.SpringBootApplication", _BOOT + "SpringBootConfiguration",
                _BOOT + "test.context.SpringBootTest"}
_RUNNERS = {_BOOT + "ApplicationRunner", _BOOT + "CommandLineRunner"}
_PROSE = {"line_comment", "block_comment", "string_literal", "character_literal", "multiline_string_literal"}


@lru_cache(maxsize=1)
def _grammar():
    return Language(tree_sitter_kotlin.language())


def _imports(root):
    names = {}
    for node in root.named_children:
        if node.type == "import":
            parts = node.named_children
            if parts and not any(child.type == "*" for child in node.children):
                qualified = parts[0].text.decode()
                local = parts[-1].text.decode() if len(parts) > 1 else qualified.rsplit(".", 1)[-1]
                names[local] = qualified
    return names


def _boot_use(node, imports):
    parts = node.named_children
    if not parts:
        return None
    symbol = parts[0]
    if node.type in {"annotation", "delegation_specifier"}:
        if symbol.type == "constructor_invocation" and symbol.named_children:
            symbol = symbol.named_children[0]
        name = symbol.text.decode()
        expected = _ANNOTATIONS if node.type == "annotation" else _RUNNERS
        return symbol if imports.get(name, name) in expected else None
    if node.type == "binary_expression":
        # The grammar can parse f<T>(*args) as two comparisons. Require the exact
        # Kotlin generic invocation before accepting an imported Boot entry point.
        left = node.child_by_field_name("left")
        if left is None or left.type != "binary_expression" or parts[-1].type != "parenthesized_expression":
            return None
        symbol = left.child_by_field_name("left")
        if symbol is None or symbol.type not in ("identifier", "navigation_expression"):
            return None
        if not re.fullmatch(rb"[\w.]+\s*<\s*[\w.]+\s*>\s*\(\s*\*\w+\s*\)", node.text):
            return None
    elif node.type != "call_expression":
        return None
    if symbol.type not in {"identifier", "navigation_expression"}:
        return None
    name = symbol.text.decode()
    first, dot, rest = name.partition(".")
    qualified = imports.get(first, first) + dot + rest
    return symbol if qualified in {_BOOT + "runApplication", _BOOT + "SpringApplication.run"} else None


def _in_window(spans, start, end):
    index = bisect_left(spans, (start,))
    return index < len(spans) and spans[index][1] <= end


def kotlin_chunks(path, content):
    tree = Parser(_grammar()).parse(content.encode())
    root = tree.root_node
    imports = _imports(root)
    identifiers, boot = [], []
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type in _PROSE or node.type in {"package_header", "import", "ERROR"}:
            continue
        if node.type == "identifier":
            identifiers.append((node.start_point, node.end_point))
        elif node.type in {"annotation", "delegation_specifier", "call_expression", "binary_expression"}:
            witness = _boot_use(node, imports)
            if witness is not None:
                if node.type in {"call_expression", "binary_expression"}:
                    args = node.named_children[-1]
                    end = (args.start_point.row, args.start_point.column + 1)
                else:
                    end = witness.end_point
                boot.append((tuple(node.start_point), tuple(end)))
        stack.extend(reversed(node.named_children))
    identifiers.sort()
    boot.sort()
    for part in token_windows(path, content, include_columns=True):
        start = (part["start_line"] - 1, part.pop("start_column"))
        end = (part["end_line"] - 1, part.pop("end_column"))
        if _in_window(identifiers, start, end):
            part["chunk_type"] = "KOTLIN_SOURCE"
            part["framework_tags"] = (["kotlin", "source", "spring", "springboot", "springboot_code"]
                                      if _in_window(boot, start, end) else ["kotlin", "source"])
            yield part
