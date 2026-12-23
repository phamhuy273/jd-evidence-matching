"""Build and reuse the enterprise index for an immutable GitHub snapshot."""

import hashlib
import logging
import re
from uuid import uuid4

from engine.chunking.core.enterprise import enterprise_chunks
from engine.infrastructure import ollama, postgres
from engine.infrastructure.github import anonymous_head, canonical_repo, fetch_repo_files
from engine.infrastructure.ollama import embed

logger = logging.getLogger("ai-engine.indexing")
ENTERPRISE_INDEX_VERSION = "enterprise-ast-bge-m3-v7.5"


def enterprise_index_version(fingerprint):
    # With an unknown digest we can still process this request, but cannot safely
    # reuse it for a later request (even if the model tag or the SHA is the same).
    return ENTERPRISE_INDEX_VERSION + ":" + (fingerprint or "unverified-" + uuid4().hex)


def reuse_snapshot(url, ref, history_checked):
    """Return (sha, repository id) of an index that can be reused, or None to run the full GitHub checks."""
    if ref != "HEAD" and not re.fullmatch(r"[0-9a-f]{40}", ref):
        return None
    owner, repo = canonical_repo(url)
    fingerprint = ollama.embedding_fingerprint()
    head = anonymous_head(owner, repo) if fingerprint else None
    if not head:
        return None
    sha = head if ref == "HEAD" else ref
    with postgres.connect() as conn, conn.cursor() as cur:
        repo_id = postgres.admitted_snapshot(cur, f"https://github.com/{owner}/{repo}", sha,
                                             enterprise_index_version(fingerprint), history_checked)
    return (sha, repo_id) if repo_id else None


def index_snapshot(cur, owner, repo, sha, repo_url, enterprise=True, *, expected_fingerprint=None):
    del enterprise  # Kept for signature compatibility; only enterprise indexing is supported.
    fingerprint = expected_fingerprint or ollama.embedding_fingerprint()
    repo_id, indexed_file_count = postgres.lock_snapshot(cur, repo_url, sha, enterprise_index_version(fingerprint))
    if indexed_file_count is not None:
        ollama.check_embedding_fingerprint(fingerprint)
        return repo_id

    # Previously committed chunks belong to whole files of the same commit.
    indexed_paths = postgres.indexed_paths(cur, repo_id)
    pending = []
    file_count = 0
    vector_count = 0
    embedded_count = 0
    has_chunks = bool(indexed_paths)
    for source in fetch_repo_files(owner, repo, sha, include_project_files=True):
        path, content, language = source["file_path"], source["content"], source["language"]
        if language == "project":
            if path.lower() != "package.json":
                continue
            language = "node_package"
        file_count += 1
        if path in indexed_paths:
            continue
        chunks = enterprise_chunks(path, content, language)
        has_chunks = has_chunks or bool(chunks)
        for chunk in chunks:
            chunk["profile_evidence"] = True
            pending.append(chunk)
            if len(pending) == 16:
                embedded_count += _embed_and_store(cur, repo_id, pending, fingerprint)
                vector_count += len(pending)
                pending.clear()
    if not file_count or not has_chunks:
        raise ValueError("Repo không có đoạn mã hoặc cấu hình hỗ trợ để lập chỉ mục.")
    if pending:
        embedded_count += _embed_and_store(cur, repo_id, pending, fingerprint)
        vector_count += len(pending)
    # Any newly stored keys and chunk rows roll back together if the tag
    # changed during the build or the provider can no longer verify it.
    ollama.check_embedding_fingerprint(fingerprint)
    postgres.mark_indexed(cur, repo_id, file_count)
    logger.info("Indexed full snapshot %s@%s: %d files, %d vectors embedded, %d reused",
                repo_url, sha, file_count, embedded_count, vector_count - embedded_count)
    return repo_id


def _embed_and_store(cur, repo_id, chunks, fingerprint=None):
    texts = [chunk["context_header"] + "\n" + chunk["chunk_content"] for chunk in chunks]
    if fingerprint is None:
        postgres.insert_chunks(cur, repo_id, chunks, embed(texts))
        return len(texts)

    prefix = fingerprint.encode() + b"\0"
    keys = [hashlib.sha256(prefix + text.encode("utf-8")).hexdigest() for text in texts]
    inputs = dict(zip(keys, texts, strict=True))
    available = postgres.cached_embeddings(cur, inputs)
    missing = [key for key in inputs if key not in available]
    if missing:
        vectors = embed([inputs[key] for key in missing])
        available.update(zip(missing, vectors, strict=True))
    postgres.insert_chunks(cur, repo_id, chunks, [available[key] for key in keys], keys)
    return len(missing)
