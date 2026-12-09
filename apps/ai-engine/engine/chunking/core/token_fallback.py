"""Token-window fallback with source coordinates."""

from bisect import bisect_left
import re

TOKEN = re.compile(r"\w+|[^\w\s]")


def _byte_column_reader(source):
    if source.isascii():
        return lambda line_start, offset: offset - line_start
    previous = line_origin = accumulated = 0

    def read(line_start, offset):
        nonlocal previous, line_origin, accumulated
        if line_start != line_origin:
            line_origin = previous = line_start
            accumulated = 0
        accumulated += len(source[previous:offset].encode("utf-8"))
        previous = offset
        return accumulated

    return read


def token_windows(path, source, size=500, overlap=50, *, include_columns=False):
    lines = source.splitlines(keepends=True)
    ends = []
    offset = 0
    for line in lines:
        offset += len(line)
        ends.append(offset)
    tokens = list(TOKEN.finditer(source))
    if include_columns:
        # Starts and ends are each monotonic, even for overlapping windows on one long line.
        start_column = _byte_column_reader(source)
        end_column = _byte_column_reader(source)
    for first in range(0, len(tokens), size - overlap):
        last = min(first + size, len(tokens))
        start_offset = tokens[first].start()
        end_offset = tokens[last - 1].end()
        start_line = bisect_left(ends, start_offset + 1) + 1
        end_line = bisect_left(ends, end_offset) + 1
        line_offset = ends[start_line - 2] if start_line > 1 else 0
        line_end = ends[end_line - 1]
        start = line_offset if not source[line_offset:start_offset].strip() else start_offset
        end = line_end if not source[end_offset:line_end].strip() else end_offset
        chunk = dict(file_path=path, class_name=None, method_name=None, start_line=start_line, end_line=end_line,
                   context_header=f"// File: {path}\n// Lines: {start_line}-{end_line}",
                   chunk_content=source[start:end].rstrip("\r\n"), chunk_type="LINE_FALLBACK")
        if include_columns:
            # Python AST column offsets count bytes. Token offsets above count characters.
            last_offset = ends[end_line - 2] if end_line > 1 else 0
            chunk["start_column"] = start_column(line_offset, start)
            chunk["end_column"] = end_column(last_offset, end)
        yield chunk
        if last == len(tokens):
            break
