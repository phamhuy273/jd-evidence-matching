"""PostgreSQL scope verification, source grounding storage, and event helpers for Evi."""

import json
from typing import Any

from engine.application.interview.contracts import SessionScope, VerifiedSource
from engine.application.interview.grounding import (
    build_source_url,
    is_valid_commit_sha,
    normalize_repo_relative_path,
)


def verify_session_scope(
    cur,
    session_id: str,
    expected_mode: str,
    expected_owner_id: str,
    expected_org_id: str | None = None,
) -> dict[str, Any] | None:
    """Verify immutable ownership, role mode, expiry, JD revision, pinned SHAs, and withdrawal state."""
    mode = (expected_mode or "").strip().upper()
    if mode not in ("EMPLOYER", "STUDENT"):
        return None
    if mode == "EMPLOYER" and not expected_org_id:
        return None
    if mode == "STUDENT" and expected_org_id is not None:
        return None

    cur.execute(
        """
        SELECT s.id, s.mode, s.owner_user_id, s.organization_id, s.jd_id, s.candidate_id,
               s.evaluation_id, s.jd_revision, s.snapshot_ids, s.index_version,
               s.assessment_version, s.status, s.version, s.duration_minutes, s.language,
               s.practice_mode, s.allow_partial, s.expires_at,
               s.skills_snapshot, s.selected_skill_keys, s.active_card_id
        FROM interview_sessions s
        JOIN candidates c ON c.id = s.candidate_id
        JOIN job_descriptions j ON j.id = s.jd_id
        WHERE s.id = %s::uuid
          AND s.mode = %s
          AND s.owner_user_id = %s::uuid
          AND s.deleted_at IS NULL
          AND s.expires_at > now()
          AND c.status <> 'WITHDRAWN'
          AND j.status = 'APPROVED'
          AND j.revision = s.jd_revision
          AND (
              (s.mode = 'EMPLOYER' AND s.organization_id = %s::uuid AND s.evaluation_id IS NOT NULL)
              OR (s.mode = 'STUDENT' AND s.organization_id IS NULL AND s.evaluation_id IS NULL)
          )
        """,
        (session_id, mode, expected_owner_id, expected_org_id),
    )
    row = cur.fetchone()
    if row is None:
        return None

    snapshot_ids = [str(uid) for uid in (row[8] or [])]
    if not snapshot_ids:
        return None

    cur.execute(
        """
        SELECT id, repo_url, commit_hash
        FROM repositories
        WHERE id = ANY(%s::uuid[])
        """,
        (snapshot_ids,),
    )
    snapshot_repos: dict[str, list[str]] = {}
    for repo_id, repo_url, commit_hash in cur.fetchall():
        if not is_valid_commit_sha(commit_hash) or not repo_url:
            return None
        snapshot_repos[str(repo_id)] = [repo_url.rstrip("/"), commit_hash.strip()]

    if len(snapshot_repos) != len(set(snapshot_ids)):
        return None

    raw_skills = row[18]
    if isinstance(raw_skills, str):
        raw_skills = json.loads(raw_skills)

    return {
        "session_id": str(row[0]),
        "mode": row[1],
        "owner_user_id": str(row[2]),
        "organization_id": str(row[3]) if row[3] else None,
        "jd_id": str(row[4]),
        "candidate_id": str(row[5]),
        "evaluation_id": str(row[6]) if row[6] else None,
        "jd_revision": int(row[7]),
        "snapshot_ids": snapshot_ids,
        "snapshot_repos": {k: (v[0], v[1]) for k, v in snapshot_repos.items()},
        "skills_snapshot": list(raw_skills or []),
        "selected_skill_keys": list(row[19] or []),
        "index_version": row[9],
        "assessment_version": row[10],
        "status": row[11],
        "version": int(row[12]),
        "duration_minutes": int(row[13]),
        "language": row[14],
        "practice_mode": row[15],
        "allow_partial": bool(row[16]),
        "expires_at": row[17].isoformat() if row[17] else None,
        "active_card_id": str(row[20]) if len(row) > 20 and row[20] else None,
    }


def to_session_scope(scope_dict: dict[str, Any]) -> SessionScope:
    """Convert verified scope dictionary to an immutable SessionScope contract."""
    repos = {
        str(repo_id): (str(pair[0]), str(pair[1]))
        for repo_id, pair in (scope_dict.get("snapshot_repos") or {}).items()
    }
    return SessionScope(
        session_id=str(scope_dict["session_id"]),
        mode=str(scope_dict["mode"]),
        owner_user_id=str(scope_dict["owner_user_id"]),
        organization_id=str(scope_dict["organization_id"]) if scope_dict.get("organization_id") else None,
        jd_id=str(scope_dict["jd_id"]),
        candidate_id=str(scope_dict["candidate_id"]),
        evaluation_id=str(scope_dict["evaluation_id"]) if scope_dict.get("evaluation_id") else None,
        jd_revision=int(scope_dict["jd_revision"]),
        snapshot_ids=tuple(str(uid) for uid in (scope_dict.get("snapshot_ids") or [])),
        snapshot_repos=repos,
        skills_snapshot=tuple(dict(item) for item in (scope_dict.get("skills_snapshot") or [])),
        selected_skill_keys=tuple(str(k) for k in (scope_dict.get("selected_skill_keys") or [])),
        index_version=str(scope_dict["index_version"]),
        assessment_version=str(scope_dict["assessment_version"]),
        status=str(scope_dict["status"]),
        version=int(scope_dict["version"]),
        duration_minutes=int(scope_dict.get("duration_minutes") or 10),
        language=str(scope_dict.get("language") or "vi"),
        practice_mode=str(scope_dict.get("practice_mode") or "INTERVIEW"),
        active_card_id=str(scope_dict["active_card_id"]) if scope_dict.get("active_card_id") else None,
    )


def load_verified_scope(
    cur,
    session_id: str,
    expected_mode: str,
    expected_owner_id: str,
    expected_org_id: str | None = None,
) -> SessionScope | None:
    """Verify session scope against DB and return an immutable SessionScope contract."""
    scope_dict = verify_session_scope(cur, session_id, expected_mode, expected_owner_id, expected_org_id)
    return to_session_scope(scope_dict) if scope_dict is not None else None


def verify_turn_for_session(cur, session_id: str, turn_id: str) -> dict[str, Any] | None:
    """Ensure turn_id belongs to session_id and is not cancelled."""
    cur.execute(
        """
        SELECT id, kind, status
        FROM interview_turns
        WHERE id = %s::uuid
          AND session_id = %s::uuid
          AND status <> 'CANCELLED'
        """,
        (turn_id, session_id),
    )
    row = cur.fetchone()
    if row is None:
        return None
    return {"turn_id": str(row[0]), "kind": row[1], "status": row[2]}


def register_source(
    cur,
    session_id: str,
    turn_id: str | None,
    *,
    repo_id: str,
    commit_sha: str,
    chunk_id: str | None,
    file_path: str,
    line_start: int,
    line_end: int,
    content_hash: str,
    snippet: str,
    origin: str,
    repo_url: str,
    truncated: bool = False,
    warnings: tuple[str, ...] | list[str] = (),
) -> VerifiedSource:
    """Register or reuse a verified source inside session_id and link it to turn_id."""
    norm_path = normalize_repo_relative_path(file_path)
    source_url = build_source_url(repo_url, commit_sha, norm_path, line_start, line_end)

    cur.execute("SELECT id FROM interview_sessions WHERE id = %s::uuid FOR UPDATE", (session_id,))

    existing = None
    if chunk_id:
        cur.execute(
            """
            SELECT id, source_key, repo_id, commit_sha, chunk_id, file_path, line_start, line_end,
                   content_hash, snippet, origin
            FROM interview_sources
            WHERE session_id = %s::uuid AND chunk_id = %s::uuid
            LIMIT 1
            """,
            (session_id, chunk_id),
        )
        existing = cur.fetchone()
    if existing is None:
        cur.execute(
            """
            SELECT id, source_key, repo_id, commit_sha, chunk_id, file_path, line_start, line_end,
                   content_hash, snippet, origin
            FROM interview_sources
            WHERE session_id = %s::uuid
              AND repo_id = %s::uuid
              AND file_path = %s
              AND line_start = %s
              AND line_end = %s
            LIMIT 1
            """,
            (session_id, repo_id, norm_path, int(line_start), int(line_end)),
        )
        existing = cur.fetchone()

    if existing is not None:
        (
            source_id,
            source_key,
            db_repo_id,
            db_sha,
            db_chunk_id,
            db_path,
            db_start,
            db_end,
            db_hash,
            db_snippet,
            db_origin,
        ) = existing
        if turn_id:
            cur.execute(
                """
                INSERT INTO interview_turn_sources (turn_id, source_id)
                VALUES (%s::uuid, %s::uuid)
                ON CONFLICT DO NOTHING
                """,
                (turn_id, source_id),
            )
        return VerifiedSource(
            source_key=source_key,
            source_id=str(source_id),
            repo_id=str(db_repo_id),
            commit_sha=db_sha,
            chunk_id=str(db_chunk_id) if db_chunk_id else None,
            file_path=db_path,
            line_start=int(db_start),
            line_end=int(db_end),
            content_hash=db_hash,
            snippet=db_snippet,
            origin=db_origin,
            source_url=build_source_url(repo_url, db_sha, db_path, int(db_start), int(db_end)),
            truncated=truncated,
            warnings=tuple(warnings),
        )

    cur.execute(
        """
        SELECT COALESCE(MAX(substring(source_key FROM '^src-([0-9]+)$')::integer), 0) + 1
        FROM interview_sources
        WHERE session_id = %s::uuid
        """,
        (session_id,),
    )
    next_num = cur.fetchone()[0]
    source_key = f"src-{next_num}"

    cur.execute(
        """
        INSERT INTO interview_sources
            (session_id, source_key, repo_id, commit_sha, chunk_id, file_path, line_start, line_end,
             content_hash, snippet, origin)
        VALUES (%s::uuid, %s, %s::uuid, %s, %s::uuid, %s, %s, %s, %s, %s, %s)
        RETURNING id
        """,
        (
            session_id,
            source_key,
            repo_id,
            commit_sha,
            chunk_id,
            norm_path,
            int(line_start),
            int(line_end),
            content_hash,
            snippet,
            origin,
        ),
    )
    source_id = cur.fetchone()[0]
    if turn_id:
        cur.execute(
            """
            INSERT INTO interview_turn_sources (turn_id, source_id)
            VALUES (%s::uuid, %s::uuid)
            ON CONFLICT DO NOTHING
            """,
            (turn_id, source_id),
        )

    return VerifiedSource(
        source_key=source_key,
        source_id=str(source_id),
        repo_id=str(repo_id),
        commit_sha=commit_sha,
        chunk_id=str(chunk_id) if chunk_id else None,
        file_path=norm_path,
        line_start=int(line_start),
        line_end=int(line_end),
        content_hash=content_hash,
        snippet=snippet,
        origin=origin,
        source_url=source_url,
        truncated=truncated,
        warnings=tuple(warnings),
    )


def get_session_source(cur, session_id: str, source_key: str) -> dict[str, Any] | None:
    """Fetch a registered source belonging exclusively to session_id."""
    cur.execute(
        """
        SELECT s.id, s.source_key, s.repo_id, s.commit_sha, s.chunk_id, s.file_path,
               s.line_start, s.line_end, s.content_hash, s.snippet, s.origin, r.repo_url
        FROM interview_sources s
        JOIN repositories r ON r.id = s.repo_id
        WHERE s.session_id = %s::uuid AND s.source_key = %s
        """,
        (session_id, (source_key or "").strip()),
    )
    row = cur.fetchone()
    if row is None:
        return None
    return {
        "source_id": str(row[0]),
        "source_key": row[1],
        "repo_id": str(row[2]),
        "commit_sha": row[3],
        "chunk_id": str(row[4]) if row[4] else None,
        "file_path": row[5],
        "line_start": int(row[6]),
        "line_end": int(row[7]),
        "content_hash": row[8],
        "snippet": row[9],
        "origin": row[10],
        "repo_url": row[11].rstrip("/"),
    }


def list_session_registered_chunks(
    cur,
    session_id: str,
) -> tuple[set[str], set[tuple[str, str, int, int]], set[str]]:
    """Return chunk_ids, span keys, and content hashes already registered in session_id."""
    cur.execute(
        """
        SELECT chunk_id, repo_id, file_path, line_start, line_end, content_hash
        FROM interview_sources
        WHERE session_id = %s::uuid
        """,
        (session_id,),
    )
    chunk_ids: set[str] = set()
    spans: set[tuple[str, str, int, int]] = set()
    hashes: set[str] = set()
    for cid, rid, path, start, end, chash in cur.fetchall():
        if cid:
            chunk_ids.add(str(cid))
        spans.add((str(rid), path, int(start), int(end)))
        if chash:
            hashes.add(chash)
    return chunk_ids, spans, hashes


def append_event(
    cur,
    session_id: str,
    turn_id: str | None,
    *,
    tool: str,
    status: str,
    result_count: int,
    elapsed_ms: int,
    reason_code: str | None = None,
    source_keys: list[str] | tuple[str, ...] = (),
) -> int:
    """Append an ordered tool observation event with monotonic seq per session."""
    cur.execute("SELECT id FROM interview_sessions WHERE id = %s::uuid FOR UPDATE", (session_id,))
    cur.execute(
        "SELECT COALESCE(MAX(seq), 0) + 1 FROM interview_events WHERE session_id = %s::uuid",
        (session_id,),
    )
    seq = int(cur.fetchone()[0])
    cur.execute(
        """
        INSERT INTO interview_events
            (session_id, seq, turn_id, tool, status, result_count, elapsed_ms, reason_code, source_keys)
        VALUES (%s::uuid, %s, %s::uuid, %s, %s, %s, %s, %s, %s::text[])
        """,
        (
            session_id,
            seq,
            turn_id,
            tool,
            status,
            int(result_count),
            max(0, int(elapsed_ms)),
            reason_code,
            list(source_keys),
        ),
    )
    return seq
