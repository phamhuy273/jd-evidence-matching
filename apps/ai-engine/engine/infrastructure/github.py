from urllib.parse import quote
from collections import Counter
from http.client import IncompleteRead
import re
import shutil
import tarfile
import tempfile
import logging
import os
import urllib.request
import urllib.error
import json
import time
from typing import Optional

logger = logging.getLogger("ai-engine.github_fetcher")

# Chỉ lấy các ngôn ngữ mà tree_sitter_loader hỗ trợ
SUPPORTED_EXTENSIONS = {
    ".java": "java",
    ".ts":   "typescript",
    ".tsx":  "tsx",
    ".js":   "javascript",
    ".jsx":  "javascript",
}

# Bỏ qua các thư mục không cần thiết
SKIP_DIRS = {"node_modules", ".git", "dist", "build", "target", ".idea", "__pycache__"}
MAX_SOURCE_BYTES = 2 * 1024 * 1024
PROJECT_FILES = {"pom.xml", "package.json", "readme.md"}
ENTERPRISE_EXTENSIONS = {**SUPPORTED_EXTENSIONS, ".kt": "kotlin", ".py": "python", ".sql": "sql",
                         ".html": "html", ".htm": "html", ".prisma": "prisma_schema"}
GENERATED_DIRS = {".venv", "venv", ".tox", "site-packages", "__pypackages__", ".next", ".nuxt", "coverage"}
VENDORED_DIRS = {"vendor", "third_party", "third-party"}
SPRING_PROPERTIES = re.compile(r"application(?:-[\w.-]+)?\.properties")
SPRING_YAML = re.compile(r"application(?:-[\w.-]+)?\.ya?ml")
COMPOSE_FILENAME = re.compile(r"(?:docker-)?compose(?:[.-][\w.-]+)?\.ya?ml")
REPO_URL = re.compile(r"https://github\.com/([A-Za-z0-9-]+)/([A-Za-z0-9_.-]+)/?", re.IGNORECASE)


def _download_snapshot(url, destination):
    for attempt in range(3):
        destination.seek(0)
        destination.truncate()
        try:
            with urllib.request.urlopen(url, timeout=90) as response:
                length = getattr(response, "headers", {}).get("Content-Length")
                shutil.copyfileobj(response, destination, length=256 * 1024)
                if length is not None and destination.tell() != int(length):
                    raise EOFError("Incomplete GitHub archive")
            destination.seek(0)
            return
        except urllib.error.HTTPError as error:
            if error.code not in (408, 500, 502, 503, 504):
                raise
            failure = error
        except (IncompleteRead, EOFError, TimeoutError, ConnectionError, urllib.error.URLError) as error:
            failure = error
        if attempt == 2:
            raise ValueError("Không tải được toàn bộ snapshot từ GitHub sau 3 lần thử.") from failure
        logger.warning("Retrying GitHub snapshot download after %s (attempt %d/3)", type(failure).__name__, attempt + 1)
        time.sleep(2 ** attempt)


def _classify_file(parts, enterprise):
    name = parts[-1].lower()
    dirs = [part.casefold() for part in parts[:-1]]
    if any(part in SKIP_DIRS for part in dirs):
        return None, "generated_directory"
    if enterprise:
        if any(part in GENERATED_DIRS for part in dirs):
            return None, "generated_directory"
        # A Java/Kotlin package named vendor is a common first-party domain namespace.
        if any(part in VENDORED_DIRS for part in dirs):
            module_dirs = re.split(r"(?:^|/)src/(?:main|test)/(?:java|kotlin)(?:/|$)", "/".join(dirs), maxsplit=1)[0]
            if VENDORED_DIRS.intersection(module_dirs.split("/")):
                return None, "vendored_directory"
        if name.endswith((".min.js", ".min.jsx")):
            return None, "minified"
        if name == "dockerfile" or name.startswith("dockerfile.") or name.endswith(".dockerfile"):
            return "dockerfile", None
        if COMPOSE_FILENAME.fullmatch(name):
            return "compose", None
        if SPRING_PROPERTIES.fullmatch(name):
            return "spring_properties", None
        if SPRING_YAML.fullmatch(name):
            return "spring_yaml", None
        if len(parts) == 1 and name in PROJECT_FILES:
            return "project", None
        if name == "package.json":
            return "node_package", None
    extensions = ENTERPRISE_EXTENSIONS if enterprise else SUPPORTED_EXTENSIONS
    language = extensions.get(os.path.splitext(name)[1])
    return (language, None) if language else (None, "unsupported_type")


def _file_language(parts, enterprise):
    return _classify_file(parts, enterprise)[0]


def fetch_repo_files(owner: str, repo_name: str, revision: str, include_project_files=False):
    """Finish the download before yielding files to the slower embedding consumer."""
    url = f"https://codeload.github.com/{owner}/{repo_name}/tar.gz/{quote(revision, safe='')}"
    skipped = Counter()
    accepted = Counter()
    with tempfile.TemporaryFile() as snapshot:
        _download_snapshot(url, snapshot)
        with tarfile.open(fileobj=snapshot, mode="r|gz") as archive:
            for entry in archive:
                if not entry.isfile():
                    continue
                _, _, path = entry.name.partition("/")
                parts = path.split("/")
                if not path or any(part in {"", ".", ".."} for part in parts) or "\\" in path or len(path) > 500:
                    skipped["invalid_path"] += 1
                    continue
                if entry.size > MAX_SOURCE_BYTES:
                    skipped["oversize"] += 1
                    continue
                language, reason = _classify_file(parts, include_project_files)
                if reason:
                    skipped[reason] += 1
                    continue
                with archive.extractfile(entry) as source:
                    data = source.read()
                if b"\0" in data:
                    skipped["binary"] += 1
                    continue
                content = data.decode("utf-8-sig", errors="replace")
                accepted[language] += 1
                yield {"file_path": path, "content": content, "language": language}
    logger.info("Snapshot %s/%s@%s file filter: accepted=%s skipped=%s",
                owner, repo_name, revision, dict(accepted), dict(skipped))

def _api_get(url: str, headers: dict) -> Optional[dict]:
    """Helper: gọi GET request đến GitHub API, trả về JSON dict."""
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        logger.error(f"GitHub API HTTP {e.code}: {url}")
        return None
    except Exception as e:
        logger.error(f"GitHub API lỗi: {e} — {url}")
        return None

def canonical_repo(url):
    match = REPO_URL.fullmatch(url.strip())
    if not match:
        raise ValueError("Cần URL repo GitHub công khai.")
    owner, repo = match.groups()
    repo = repo.lower().removesuffix(".git")
    if repo in ("", ".", ".."):
        raise ValueError("Tên repo không hợp lệ.")
    return owner.lower(), repo


def anonymous_head(owner, repo):
    """Commit at HEAD if anyone can read the repository, else None.

    Git's own endpoint needs one request without a token, so a private repository can never pass.
    It says nothing about forks or history: only use it for snapshots that were admitted before.
    """
    url = f"https://github.com/{owner}/{repo}/info/refs?service=git-upload-pack"
    try:
        with urllib.request.urlopen(url, timeout=5) as response:
            match = re.search(rb"([0-9a-f]{40}) HEAD\0", response.read(1024))
    except (OSError, IncompleteRead):
        return None
    return match.group(1).decode() if match else None


def public_snapshot(url: str, ref: str, strict=False, *, require_portfolio_history=True):
    owner, repo = canonical_repo(url)
    if not re.fullmatch(r"HEAD|[0-9a-fA-F]{7,40}", ref):
        raise ValueError("Cần commit SHA hợp lệ hoặc HEAD.")
    base = f"https://api.github.com/repos/{owner}/{repo}"
    headers = {"Accept": "application/vnd.github+json"}
    token = os.getenv("GITHUB_PERSONAL_TOKEN") or os.getenv("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    get = _enterprise_api_get if strict else _api_get
    metadata = get(base, headers)
    if not metadata or metadata.get("private") is not False:
        raise ValueError("Không truy cập được repo GitHub công khai.")
    if strict and require_portfolio_history and metadata.get("fork") is not False:
        raise ValueError("Chỉ nhận repository gốc, không nhận fork.")
    commit = get(f"{base}/commits/{ref}", headers) or {}
    sha = commit.get("sha", "")
    if not re.fullmatch(r"[a-f0-9]{40}", sha) or (ref != "HEAD" and not sha.startswith(ref.lower())):
        raise ValueError("Không xác định được commit của repo.")
    if strict and require_portfolio_history:
        commits = get(f"{base}/commits?sha={sha}&per_page=10", headers)
        if not isinstance(commits, list) or len(commits) < 10:
            raise ValueError("Snapshot cần tối thiểu 10 commit trong lịch sử.")
    return owner, repo, sha


def _enterprise_api_get(url, headers):
    tokens = [token.strip() for token in os.getenv("GITHUB_PAT_POOL", "").split(",") if token.strip()]
    for attempt in range(3):
        request_headers = dict(headers)
        if tokens:
            request_headers["Authorization"] = "Bearer " + tokens[attempt % len(tokens)]
        wait = 2 ** attempt
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=request_headers), timeout=10) as response:
                return json.loads(response.read())
        except urllib.error.HTTPError as error:
            throttled = error.code == 429 or error.code == 403 and (
                error.headers.get("X-RateLimit-Remaining") == "0" or error.headers.get("Retry-After") is not None
            )
            if not throttled and error.code < 500:
                return None
            retry_after = error.headers.get("Retry-After", "")
            reset = error.headers.get("X-RateLimit-Reset", "")
            if retry_after.isdecimal():
                wait = max(wait, int(retry_after))
            elif throttled and reset.isdecimal() and not tokens:
                wait = max(wait, int(reset) - int(time.time()))
            if wait > 30:
                raise ValueError("GitHub đang giới hạn tần suất. Thử lại khi hạn mức được khôi phục.") from error
        except (TimeoutError, urllib.error.URLError):
            pass
        if attempt < 2:
            time.sleep(wait)
    raise ValueError("Không truy cập được GitHub sau nhiều lần thử.")
