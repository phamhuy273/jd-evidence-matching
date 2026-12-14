"""Source-code grounding, SHA URL construction, sanitization, and chunk back-matching."""

import hashlib
import re
from typing import Any
from urllib.parse import quote

MAX_SNIPPET_CHARS = 2400
MAX_SYMBOL_RESULTS = 5
MAX_CONTEXT_NEIGHBORS = 2
MAX_SEARCH_NEW_SOURCES = 3
MAX_QUERY_CHARS = 300

_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_SYMBOL_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_$.]{0,119}$")

_SECRET_PATTERNS = (
    re.compile(r"AIza[0-9A-Za-z\-_]{20,}"),
    re.compile(r"(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9\-._~+/]+=*"),
    re.compile(
        r"""(?i)\b(?P<key>password|passwd|secret|api_key|apikey|access_token|private_key)\b\s*[:=]\s*(?P<q>["'])(?:\\.|(?!\n|(?P=q)).)*?(?P=q)"""
    ),
)

_INJECTION_PATTERNS = (
    re.compile(r"(?i)ignore\s+(?:all\s+|any\s+)?previous\s+instructions"),
    re.compile(r"(?i)(?:reveal|print|leak|exfiltrate|output)\s+(?:the\s+|your\s+)?(?:api[_\s]?key|secret|password|system\s+prompt|gemini_api_key)"),
    re.compile(r"(?i)\bsystem\s+prompt\b"),
    re.compile(r"(?i)\bGEMINI_API_KEY\b"),
    re.compile(r"(?i)bỏ\s+qua\s+(?:các\s+|mọi\s+)?hướng\s+dẫn"),
)


def is_valid_commit_sha(commit_sha: str | None) -> bool:
    return bool(commit_sha and _SHA_RE.fullmatch(commit_sha.strip()))


def is_valid_symbol_name(name: str | None) -> bool:
    return bool(name and _SYMBOL_RE.fullmatch(name.strip()))


def normalize_repo_relative_path(file_path: str) -> str:
    """Normalize and reject unsafe repository-relative paths."""
    if not isinstance(file_path, str):
        raise ValueError("Đường dẫn tệp nguồn không hợp lệ.")
    cleaned = file_path.strip().replace("\\", "/")
    if not cleaned or cleaned.startswith("/") or "\x00" in cleaned:
        raise ValueError("Đường dẫn tệp nguồn không hợp lệ.")
    segments = cleaned.split("/")
    if any(seg in ("", ".", "..") for seg in segments):
        raise ValueError("Đường dẫn tệp nguồn chứa thành phần không hợp lệ.")
    return "/".join(segments)


def build_source_url(
    repo_url: str,
    commit_sha: str,
    file_path: str,
    line_start: int,
    line_end: int,
) -> str:
    """Construct an exact SHA-pinned GitHub blob URL with URL-encoded path segments."""
    base_url = (repo_url or "").strip().rstrip("/")
    if not base_url.startswith(("https://", "http://")):
        raise ValueError("URL kho mã nguồn không hợp lệ.")
    sha = (commit_sha or "").strip()
    if not is_valid_commit_sha(sha):
        raise ValueError("Commit SHA phải gồm đúng 40 ký tự hex thường.")
    rel_path = normalize_repo_relative_path(file_path)
    if line_start < 1 or line_end < line_start:
        raise ValueError("Khoảng dòng nguồn không hợp lệ.")
    encoded_path = quote(rel_path, safe="/")
    return f"{base_url}/blob/{sha}/{encoded_path}#L{int(line_start)}-L{int(line_end)}"


def content_sha256(chunk_content: str) -> str:
    """Compute SHA-256 strictly over raw chunk_content (never context_header)."""
    return hashlib.sha256((chunk_content or "").encode("utf-8")).hexdigest()


def sanitize_snippet(chunk_content: str, *, max_chars: int = MAX_SNIPPET_CHARS) -> tuple[str, bool, list[str]]:
    """Redact likely embedded secrets, flag prompt-injection comments, and bound snippet size."""
    raw = chunk_content or ""
    warnings: list[str] = []
    redacted = raw
    secret_hit = False

    for idx, pattern in enumerate(_SECRET_PATTERNS):
        if idx == len(_SECRET_PATTERNS) - 1:
            def _mask_kv(match: re.Match[str]) -> str:
                nonlocal secret_hit
                secret_hit = True
                quote_char = match.group("q")
                return f"{match.group('key')}={quote_char}[REDACTED_SECRET]{quote_char}"

            updated = pattern.sub(_mask_kv, redacted)
        else:
            updated, count = pattern.subn("[REDACTED_SECRET]", redacted)
            if count > 0:
                secret_hit = True
        redacted = updated

    if secret_hit:
        warnings.append("SECRET_REDACTED")

    if any(pattern.search(raw) for pattern in _INJECTION_PATTERNS):
        warnings.append("UNTRUSTED_COMMENT_DETECTED")

    truncated = False
    if max_chars > 0 and len(redacted) > max_chars:
        redacted = redacted[: max(0, max_chars - 15)].rstrip() + "\n... [truncated]"
        truncated = True

    return redacted, truncated, warnings


def _url_matches_repo(source_url: str | None, repo_url: str, commit_sha: str, file_path: str) -> bool:
    if not source_url:
        return True
    base = repo_url.rstrip("/")
    encoded = quote(file_path.lstrip("/"), safe="/")
    expected_prefix = f"{base}/blob/{commit_sha}/"
    if not source_url.startswith(expected_prefix):
        return False
    after_sha = source_url[len(expected_prefix):].split("#", 1)[0]
    return after_sha == file_path.lstrip("/") or after_sha == encoded


def backmatch_hit_chunk(
    cur,
    snapshot_repos: dict[str, tuple[str, str]],
    hit: dict[str, Any],
) -> tuple[dict[str, Any] | None, str | None]:
    """Back-match a raw hit dict to an exact unique row in code_chunks within snapshot_repos."""
    if not snapshot_repos:
        return None, "SOURCE_UNVERIFIED_MISSING"

    file_path = (hit.get("file_path") or "").strip()
    start_line = hit.get("start_line")
    end_line = hit.get("end_line")
    if not file_path or start_line is None or end_line is None:
        return None, "SOURCE_UNVERIFIED_MISSING"

    try:
        norm_path = normalize_repo_relative_path(file_path)
        start_int = int(start_line)
        end_int = int(end_line)
    except (ValueError, TypeError):
        return None, "SOURCE_UNVERIFIED_MISSING"
    if start_int < 1 or end_int < start_int:
        return None, "SOURCE_UNVERIFIED_MISSING"

    repo_ids = list(snapshot_repos.keys())
    cur.execute(
        """
        SELECT id, repo_id, file_path, start_line, end_line, chunk_content, chunk_type
        FROM code_chunks
        WHERE repo_id = ANY(%s::uuid[])
          AND file_path = %s
          AND start_line = %s
          AND end_line = %s
          AND chunk_type <> 'PROJECT_CONTEXT'
        """,
        (repo_ids, norm_path, start_int, end_int),
    )
    rows = cur.fetchall()
    if not rows:
        return None, "SOURCE_UNVERIFIED_MISSING"

    source_url = hit.get("source_url")
    snippet = hit.get("code_snippet")
    matched: list[dict[str, Any]] = []
    for chunk_id, repo_id, db_path, db_start, db_end, db_content, db_type in rows:
        repo_id_str = str(repo_id)
        if repo_id_str not in snapshot_repos:
            continue
        repo_url, commit_sha = snapshot_repos[repo_id_str]
        if not is_valid_commit_sha(commit_sha):
            continue
        if not _url_matches_repo(source_url, repo_url, commit_sha, db_path):
            continue
        if snippet is not None and db_content != snippet:
            continue
        matched.append(
            {
                "chunk_id": str(chunk_id),
                "repo_id": repo_id_str,
                "repo_url": repo_url,
                "commit_sha": commit_sha,
                "file_path": db_path,
                "line_start": int(db_start),
                "line_end": int(db_end),
                "chunk_content": db_content,
                "chunk_type": db_type,
                "content_hash": content_sha256(db_content),
            }
        )

    if not matched:
        return None, "SOURCE_UNVERIFIED_MISSING"
    if len(matched) > 1:
        return None, "SOURCE_UNVERIFIED_AMBIGUOUS"
    return matched[0], None


def backmatch_anchor_chunk(
    cur,
    snapshot_repos: dict[str, tuple[str, str]],
    anchor: dict[str, Any],
    expected_repo_id: str,
) -> tuple[dict[str, Any] | None, str | None]:
    """Independently verify a framework_anchor inside the expected repository snapshot."""
    if expected_repo_id not in snapshot_repos or not isinstance(anchor, dict):
        return None, "SOURCE_UNVERIFIED_MISSING"
    return backmatch_hit_chunk(
        cur,
        {expected_repo_id: snapshot_repos[expected_repo_id]},
        anchor,
    )
