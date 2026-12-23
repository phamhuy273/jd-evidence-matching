"""SQL for snapshot indexing and evidence retrieval."""

import json

import psycopg

from engine.application.evidence.evidence_scope import JWT_APPLICATION_TAGS
from engine.application.evidence.evidence_signals import chunk_evidence_tags
from engine.config import DATABASE_URL
from engine.infrastructure.purpose_query import ranked_source_candidates, role_tags


def connect():
    return psycopg.connect(DATABASE_URL)


def lock_snapshot(cur, repo_url, sha, version):
    cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (f"{repo_url}:{sha}:{version}",))
    cur.execute("""SELECT id, indexed_file_count FROM repositories
                   WHERE repo_url=%s AND commit_hash=%s AND pipeline_version=%s
                   ORDER BY indexed_file_count DESC NULLS LAST LIMIT 1""", (repo_url, sha, version))
    row = cur.fetchone()
    if row:
        return row
    cur.execute("""INSERT INTO repositories (repo_url, commit_hash, pipeline_version)
                   VALUES (%s,%s,%s) RETURNING id""", (repo_url, sha, version))
    return cur.fetchone()[0], None


def admitted_snapshot(cur, repo_url, sha, version, history_checked):
    """A complete index of this commit, optionally one whose submission passed the fork and history checks."""
    cur.execute("""SELECT r.id FROM repositories r
                   WHERE r.repo_url=%s AND r.commit_hash=%s AND r.pipeline_version=%s
                     AND r.indexed_file_count IS NOT NULL
                     AND (NOT %s OR EXISTS (SELECT 1 FROM candidate_repositories cr
                              WHERE cr.repo_id=r.id AND cr.status='COMPLETED' AND cr.resolved_at IS NULL))
                   ORDER BY r.indexed_file_count DESC LIMIT 1""", (repo_url, sha, version, history_checked))
    row = cur.fetchone()
    return row[0] if row else None


def indexed_paths(cur, repo_id):
    cur.execute("SELECT DISTINCT file_path FROM code_chunks WHERE repo_id=%s", (repo_id,))
    return {path for (path,) in cur.fetchall()}


def cached_embeddings(cur, keys):
    # Stop after one indexed row per input even after many commits reuse the same vector.
    cur.execute("""SELECT k.key, c.embedding::text
                   FROM unnest(%s::text[]) AS k(key)
                   CROSS JOIN LATERAL (SELECT embedding FROM code_chunks
                                       WHERE embedding_cache_key=k.key LIMIT 1) c""", (list(keys),))
    return dict(cur.fetchall())


def insert_chunks(cur, repo_id, chunks, vectors, keys=None):
    if keys is None:
        keys = [None] * len(chunks)

    def stored_tags(chunk):
        signals = chunk_evidence_tags(chunk)
        return sorted(set(signals).union(role_tags(chunk, signals))) if chunk.get("profile_evidence") else signals

    cur.executemany("""INSERT INTO code_chunks
        (repo_id,file_path,class_name,method_name,start_line,end_line,context_header,chunk_content,chunk_type,
         embedding,evidence_tags,embedding_cache_key)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::vector,%s::text[],%s)""",
        [
            (repo_id, chunk["file_path"], chunk["class_name"], chunk["method_name"],
             chunk["start_line"], chunk["end_line"], chunk["context_header"],
             chunk["chunk_content"], chunk["chunk_type"], vector if isinstance(vector, str) else json.dumps(vector),
             stored_tags(chunk), key)
            for chunk, vector, key in zip(chunks, vectors, keys, strict=True)
        ])


def mark_indexed(cur, repo_id, file_count):
    cur.execute("UPDATE repositories SET indexed_file_count=%s,last_parsed_at=NOW() WHERE id=%s",
                (file_count, repo_id))


def _path_patterns(extensions):
    return ["%" + suffix for suffix in extensions] if extensions is not None else None


def nearest_source_chunks(cur, repo_ids, vector, threshold, limit=5, *, extensions=None, tags=None):
    # Start with admissible source; within identical text choose the strongest, reproducible citation.
    # JVM and Python index technology-level JWT evidence. JS/TS also indexes the precise operation.
    technology_only_jwt_paths = (_path_patterns((".java", ".kt", ".groovy", ".scala", ".py"))
                                 if tags and JWT_APPLICATION_TAGS.intersection(tags) else [])
    cur.execute("""WITH candidates AS (
                       SELECT repo_id,file_path,start_line,end_line,chunk_type,chunk_content,id,
                              1-(embedding <=> %s::vector) AS similarity
                       FROM code_chunks
                       WHERE repo_id=ANY(%s) AND chunk_type <> 'PROJECT_CONTEXT'
                         AND COALESCE(lower(file_path) LIKE ANY(%s::text[]), TRUE)
                         AND (evidence_tags && COALESCE(%s::text[], ARRAY['source'])
                              OR (lower(file_path) LIKE ANY(%s::text[]) AND evidence_tags @> ARRAY['jwt']))
                   ), distinct_snippets AS (
                       SELECT DISTINCT ON (chunk_content) *
                       FROM candidates WHERE similarity BETWEEN %s AND 1
                       ORDER BY chunk_content,similarity DESC,repo_id,file_path,start_line,end_line,id
                   )
                   SELECT repo_id,file_path,start_line,end_line,chunk_type,chunk_content,similarity
                   FROM distinct_snippets
                   ORDER BY similarity DESC,repo_id,file_path,start_line,end_line,id LIMIT %s""",
                (json.dumps(vector), repo_ids, _path_patterns(extensions),
                 list(tags) if tags is not None else None, technology_only_jwt_paths, threshold, limit))
    return cur.fetchall()
