"""Read-only Evi source inspection tools pinned to verified session repository SHAs."""

from functools import partial
import json
import time
from typing import Any

from engine.application.evidence.evidence_intent import evidence_intent
from engine.application.evidence.evidence_retrieval import retrieve_skill_evidence, skill_query
from engine.application.evidence.evidence_scope import (
    extensions_for_tags,
    required_tags,
    retrievable_skill_name,
)
from engine.application.evidence.evidence_selection import preferred_stack, select_evidence
from engine.application.evidence.scoring import ApprovedSkill, scorable_skills
from engine.application.interview.contracts import SessionScope, ToolResult, VerifiedSource
from engine.application.interview.grounding import (
    MAX_CONTEXT_NEIGHBORS,
    MAX_QUERY_CHARS,
    MAX_SEARCH_NEW_SOURCES,
    MAX_SYMBOL_RESULTS,
    backmatch_anchor_chunk,
    backmatch_hit_chunk,
    build_source_url,
    content_sha256,
    is_valid_commit_sha,
    is_valid_symbol_name,
    sanitize_snippet,
)
from .practice_pool import practice_pool
from engine.infrastructure import interview_store, postgres
from engine.infrastructure.ollama import embed


def _elapsed_ms(started_ns: int) -> int:
    return max(0, int((time.monotonic_ns() - started_ns) // 1_000_000))


def _approved_skills_from_scope(scope: SessionScope) -> list[ApprovedSkill]:
    raw_rows = [
        (
            entry.get("skillName", ""),
            entry.get("category", "OTHER"),
            entry.get("importance", "MANDATORY"),
            entry.get("originalContext", ""),
            entry.get("alternativeGroup"),
        )
        for entry in scope.skills_snapshot
        if entry.get("skillName")
    ]
    if not raw_rows:
        return []
    return [ApprovedSkill(*row) for row in scorable_skills(raw_rows)]


def _register_verified_chunk(
    cur,
    scope: SessionScope,
    turn_id: str | None,
    chunk: dict[str, Any],
    origin: str,
) -> VerifiedSource:
    sanitized, truncated, warnings = sanitize_snippet(chunk["chunk_content"])
    return interview_store.register_source(
        cur,
        scope.session_id,
        turn_id,
        repo_id=chunk["repo_id"],
        commit_sha=chunk["commit_sha"],
        chunk_id=chunk["chunk_id"],
        file_path=chunk["file_path"],
        line_start=chunk["line_start"],
        line_end=chunk["line_end"],
        content_hash=chunk["content_hash"],
        snippet=sanitized,
        origin=origin,
        repo_url=chunk["repo_url"],
        truncated=truncated,
        warnings=warnings,
    )


def _load_employer_hits(
    cur,
    scope: SessionScope,
    skill_entry: dict[str, Any],
) -> tuple[list[dict[str, Any]] | None, str | None, str | None]:
    cur.execute(
        """
        SELECT skills_detail
        FROM evaluation_results
        WHERE id = %s::uuid
          AND jd_id = %s::uuid
          AND job_revision = %s
          AND assessment_version = %s
          AND snapshot_ids = %s::uuid[]
        """,
        (
            scope.evaluation_id,
            scope.jd_id,
            scope.jd_revision,
            scope.assessment_version,
            sorted(scope.snapshot_ids),
        ),
    )
    row = cur.fetchone()
    if row is None:
        return None, None, "EVALUATION_SCOPE_MISMATCH"
    skills_detail = row[0]
    if isinstance(skills_detail, str):
        skills_detail = json.loads(skills_detail)
    target_idx = skill_entry.get("skillIndex")
    target_name = (skill_entry.get("skillName") or "").strip().casefold()

    chosen = None
    if isinstance(skills_detail, list):
        if isinstance(target_idx, int) and 0 <= target_idx < len(skills_detail):
            candidate = skills_detail[target_idx]
            if (candidate.get("skill_name") or "").strip().casefold() == target_name or not target_name:
                chosen = candidate
        if chosen is None:
            for item in skills_detail:
                if (item.get("skill_name") or "").strip().casefold() == target_name:
                    chosen = item
                    break
    if chosen is None:
        return None, None, "SKILL_OUT_OF_SCOPE"
    return list(chosen.get("evidence") or []), chosen.get("evidence_level") or "none", None


def read_evidence(
    cur,
    scope: SessionScope,
    turn_id: str | None,
    skill_key: str,
    *,
    evidence_indices: list[int] | None = None,
    embed_fn=None,
) -> ToolResult:
    """Read initial verified evidence for a JD skill strictly within pinned SHA scope."""
    started = time.monotonic_ns()
    skill_entry = scope.skill_by_key(skill_key)
    if skill_entry is None:
        return ToolResult(
            tool="read_evidence",
            status="REJECTED",
            reason_code="SKILL_OUT_OF_SCOPE",
            notes=["Kỹ năng không thuộc phạm vi JD hoặc danh sách đã chọn."],
            elapsed_ms=_elapsed_ms(started),
        )

    if scope.mode == "EMPLOYER":
        raw_hits, evidence_level, err = _load_employer_hits(cur, scope, skill_entry)
        if err is not None:
            return ToolResult(
                tool="read_evidence",
                status="UNVERIFIED" if err == "EVALUATION_SCOPE_MISMATCH" else "REJECTED",
                reason_code=err,
                notes=["Không thể đối chiếu đánh giá với snapshot hiện tại của phiên."],
                elapsed_ms=_elapsed_ms(started),
            )
    elif scope.mode == "STUDENT":
        raw_name = skill_entry.get("skillName", "")
        canon_name = retrievable_skill_name(raw_name)
        if not canon_name:
            return ToolResult(
                tool="read_evidence",
                status="EMPTY",
                reason_code="SKILL_NOT_RETRIEVABLE",
                notes=[f"Kỹ năng '{raw_name}' không thuộc nhóm truy xuất trực tiếp bằng mã nguồn."],
                elapsed_ms=_elapsed_ms(started),
                metadata={"skill_key": skill_key, "skill_name": raw_name, "evidence_level": "none"},
            )
        try:
            all_skills = _approved_skills_from_scope(scope)
        except ValueError as exc:
            return ToolResult(
                tool="read_evidence",
                status="EMPTY",
                reason_code="SKILL_NOT_RETRIEVABLE",
                notes=[str(exc)],
                elapsed_ms=_elapsed_ms(started),
            )
        target_skill = next((s for s in all_skills if s.name == canon_name), None)
        if target_skill is None:
            target_skill = ApprovedSkill(
                canon_name,
                skill_entry.get("category", "OTHER"),
                skill_entry.get("importance", "MANDATORY"),
                skill_entry.get("originalContext", ""),
                skill_entry.get("alternativeGroup"),
            )
        vector = (embed_fn or embed)([skill_query(target_skill.name, target_skill.category, target_skill.context)])[0]
        detail = retrieve_skill_evidence(
            cur, target_skill, all_skills, scope.snapshot_repos, vector,
            ranked_candidates_fn=partial(postgres.ranked_source_candidates, per_profile=20),
            select_evidence_fn=partial(select_evidence, direct_limit=20),
        )
        raw_hits = list(detail.get("evidence") or [])
        evidence_level = detail.get("evidence_level") or "none"
    else:
        return ToolResult(
            tool="read_evidence",
            status="REJECTED",
            reason_code="INVALID_SESSION_MODE",
            elapsed_ms=_elapsed_ms(started),
        )

    if scope.mode == "STUDENT" and evidence_indices is None and evidence_level == "intent_match":
        raw_hits = practice_pool(cur, scope, raw_name, raw_hits)
    if evidence_indices is not None:
        filtered_hits = []
        seen_idx: set[int] = set()
        for idx in evidence_indices:
            if isinstance(idx, int) and 0 <= idx < len(raw_hits) and idx not in seen_idx:
                seen_idx.add(idx)
                filtered_hits.append(raw_hits[idx])
        raw_hits = filtered_hits

    sources: list[VerifiedSource] = []
    notes: list[str] = []
    unverified_reasons: list[str] = []
    anchor_keys: list[str] = []

    for hit in raw_hits:
        chunk, err = backmatch_hit_chunk(cur, scope.snapshot_repos, hit)
        if chunk is None:
            reason = err or "SOURCE_UNVERIFIED_MISSING"
            unverified_reasons.append(reason)
            notes.append(f"{reason}: không khớp duy nhất hit '{hit.get('file_path', '')}' với snapshot SHA.")
            continue
        src = _register_verified_chunk(cur, scope, turn_id, chunk, "INITIAL_HIT")
        if src.source_key not in {s.source_key for s in sources}:
            sources.append(src)

        anchor_hit = hit.get("framework_anchor")
        if isinstance(anchor_hit, dict):
            anchor_chunk, anchor_err = backmatch_anchor_chunk(
                cur, scope.snapshot_repos, anchor_hit, chunk["repo_id"]
            )
            if anchor_chunk is None:
                notes.append(
                    f"{anchor_err or 'SOURCE_UNVERIFIED_MISSING'}: không xác minh được framework_anchor."
                )
            else:
                anchor_src = _register_verified_chunk(cur, scope, turn_id, anchor_chunk, "FRAMEWORK_ANCHOR")
                anchor_keys.append(anchor_src.source_key)
                if anchor_src.source_key not in {s.source_key for s in sources}:
                    sources.append(anchor_src)

    if sources:
        status = "OK"
        reason_code = None
    elif unverified_reasons:
        status = "UNVERIFIED"
        reason_code = unverified_reasons[0]
    else:
        status = "EMPTY"
        reason_code = "NO_EVIDENCE_FOUND"

    return ToolResult(
        tool="read_evidence",
        status=status,
        sources=sources,
        reason_code=reason_code,
        notes=notes,
        elapsed_ms=_elapsed_ms(started),
        metadata={
            "skill_key": skill_key,
            "skill_name": skill_entry.get("skillName"),
            "evidence_level": evidence_level,
            "framework_anchor_keys": anchor_keys,
        },
    )


def find_symbol(
    cur,
    scope: SessionScope,
    turn_id: str | None,
    source_key: str,
    symbol_name: str,
) -> ToolResult:
    """Locate method/class definitions matching symbol_name strictly inside pinned snapshot_ids."""
    started = time.monotonic_ns()
    anchor = interview_store.get_session_source(cur, scope.session_id, source_key)
    if anchor is None or anchor["repo_id"] not in scope.snapshot_repos:
        return ToolResult(
            tool="find_symbol",
            status="REJECTED",
            reason_code="INVALID_SOURCE_ID",
            notes=["source_key không tồn tại trong phiên hoặc nằm ngoài phạm vi kho đã khóa."],
            elapsed_ms=_elapsed_ms(started),
        )

    clean = (symbol_name or "").strip()
    if not is_valid_symbol_name(clean):
        return ToolResult(
            tool="find_symbol",
            status="REJECTED",
            reason_code="INVALID_SYMBOL_NAME",
            notes=["Tên ký hiệu không hợp lệ."],
            elapsed_ms=_elapsed_ms(started),
        )

    short_name = clean.split(".")[-1].split("$")[-1]
    cur.execute(
        """
        SELECT id, repo_id, file_path, start_line, end_line, chunk_content, chunk_type, class_name, method_name
        FROM code_chunks
        WHERE repo_id = ANY(%s::uuid[])
          AND chunk_type <> 'PROJECT_CONTEXT'
          AND (
              method_name = %s
              OR class_name = %s
              OR lower(COALESCE(method_name, '')) = lower(%s)
              OR lower(COALESCE(class_name, '')) = lower(%s)
          )
        ORDER BY
          CASE WHEN repo_id = %s::uuid THEN 0 ELSE 1 END,
          CASE WHEN method_name = %s OR class_name = %s THEN 0 ELSE 1 END,
          CASE WHEN id = %s::uuid THEN 1 ELSE 0 END,
          file_path, start_line, end_line, id
        LIMIT %s
        """,
        (
            list(scope.snapshot_ids),
            short_name,
            short_name,
            short_name,
            short_name,
            anchor["repo_id"],
            short_name,
            short_name,
            anchor["chunk_id"],
            MAX_SYMBOL_RESULTS,
        ),
    )
    rows = cur.fetchall()
    if not rows:
        return ToolResult(
            tool="find_symbol",
            status="EMPTY",
            reason_code="SYMBOL_NOT_FOUND",
            notes=[f"Không tìm thấy định nghĩa nào cho '{short_name}' trong phạm vi SHA đã cấp."],
            elapsed_ms=_elapsed_ms(started),
            metadata={"symbol": short_name, "ambiguous_definitions": False},
        )

    sources: list[VerifiedSource] = []
    seen_ids: set[str] = set()
    for chunk_id, repo_id, file_path, line_start, line_end, content, _, _, _ in rows:
        repo_id_str = str(repo_id)
        repo_url, commit_sha = scope.snapshot_repos[repo_id_str]
        if not is_valid_commit_sha(commit_sha):
            continue
        chunk_dict = {
            "chunk_id": str(chunk_id),
            "repo_id": repo_id_str,
            "repo_url": repo_url,
            "commit_sha": commit_sha,
            "file_path": file_path,
            "line_start": int(line_start),
            "line_end": int(line_end),
            "chunk_content": content,
            "content_hash": content_sha256(content),
        }
        src = _register_verified_chunk(cur, scope, turn_id, chunk_dict, "FIND_SYMBOL")
        if src.source_key not in seen_ids:
            seen_ids.add(src.source_key)
            sources.append(src)

    ambiguous = len(rows) > 1
    notes = []
    if ambiguous:
        notes.append(
            "MULTIPLE_DEFINITIONS_FOUND: tìm thấy nhiều định nghĩa trùng tên; trùng tên ký hiệu không chứng minh quan hệ gọi hàm."
        )

    return ToolResult(
        tool="find_symbol",
        status="OK" if sources else "EMPTY",
        sources=sources,
        reason_code=None if sources else "SYMBOL_NOT_FOUND",
        notes=notes,
        elapsed_ms=_elapsed_ms(started),
        metadata={"symbol": short_name, "ambiguous_definitions": ambiguous, "match_count": len(rows)},
    )


def read_context(
    cur,
    scope: SessionScope,
    turn_id: str | None,
    source_key: str,
) -> ToolResult:
    """Read immediate adjacent chunks in the exact same file without fabricating contiguous spans."""
    started = time.monotonic_ns()
    anchor = interview_store.get_session_source(cur, scope.session_id, source_key)
    if anchor is None or anchor["repo_id"] not in scope.snapshot_repos:
        return ToolResult(
            tool="read_context",
            status="REJECTED",
            reason_code="INVALID_SOURCE_ID",
            notes=["source_key không tồn tại trong phiên hoặc nằm ngoài phạm vi kho đã khóa."],
            elapsed_ms=_elapsed_ms(started),
        )

    repo_id_str = anchor["repo_id"]
    repo_url, commit_sha = scope.snapshot_repos[repo_id_str]
    if not is_valid_commit_sha(commit_sha):
        return ToolResult(
            tool="read_context",
            status="UNVERIFIED",
            reason_code="INVALID_COMMIT_SHA",
            elapsed_ms=_elapsed_ms(started),
        )

    cur.execute(
        """
        SELECT id, start_line, end_line, chunk_content
        FROM code_chunks
        WHERE repo_id = %s::uuid
          AND file_path = %s
          AND chunk_type <> 'PROJECT_CONTEXT'
          AND end_line < %s
        ORDER BY end_line DESC, start_line DESC, id
        LIMIT 1
        """,
        (repo_id_str, anchor["file_path"], anchor["line_start"]),
    )
    prev_row = cur.fetchone()

    cur.execute(
        """
        SELECT id, start_line, end_line, chunk_content
        FROM code_chunks
        WHERE repo_id = %s::uuid
          AND file_path = %s
          AND chunk_type <> 'PROJECT_CONTEXT'
          AND start_line > %s
        ORDER BY start_line ASC, end_line ASC, id
        LIMIT 1
        """,
        (repo_id_str, anchor["file_path"], anchor["line_end"]),
    )
    next_row = cur.fetchone()

    neighbors: list[tuple[str, Any]] = []
    if prev_row is not None:
        neighbors.append(("before", prev_row))
    if next_row is not None:
        neighbors.append(("after", next_row))
    neighbors = neighbors[:MAX_CONTEXT_NEIGHBORS]

    if not neighbors:
        return ToolResult(
            tool="read_context",
            status="EMPTY",
            reason_code="NO_ADJACENT_CONTEXT",
            notes=["Không có chunk liền kề nào khác trong cùng tệp."],
            elapsed_ms=_elapsed_ms(started),
            metadata={"anchor_source_key": anchor["source_key"], "discontinuities": []},
        )

    sources: list[VerifiedSource] = []
    discontinuities: list[dict[str, Any]] = []
    for position, (chunk_id, start_line, end_line, content) in neighbors:
        start_int = int(start_line)
        end_int = int(end_line)
        if position == "before" and anchor["line_start"] - end_int > 1:
            discontinuities.append(
                {
                    "position": "before",
                    "between": [end_int + 1, anchor["line_start"] - 1],
                    "omitted_lines": anchor["line_start"] - end_int - 1,
                }
            )
        if position == "after" and start_int - anchor["line_end"] > 1:
            discontinuities.append(
                {
                    "position": "after",
                    "between": [anchor["line_end"] + 1, start_int - 1],
                    "omitted_lines": start_int - anchor["line_end"] - 1,
                }
            )
        chunk_dict = {
            "chunk_id": str(chunk_id),
            "repo_id": repo_id_str,
            "repo_url": repo_url,
            "commit_sha": commit_sha,
            "file_path": anchor["file_path"],
            "line_start": start_int,
            "line_end": end_int,
            "chunk_content": content,
            "content_hash": content_sha256(content),
        }
        sources.append(_register_verified_chunk(cur, scope, turn_id, chunk_dict, "READ_CONTEXT"))

    notes = []
    if discontinuities:
        notes.append("DISCONTINUOUS_CONTEXT: giữa các chunk có dòng lược bỏ, giữ nguyên khoảng dòng rời.")

    return ToolResult(
        tool="read_context",
        status="OK",
        sources=sources,
        reason_code=None,
        notes=notes,
        elapsed_ms=_elapsed_ms(started),
        metadata={"anchor_source_key": anchor["source_key"], "discontinuities": discontinuities},
    )


def search_code(
    cur,
    scope: SessionScope,
    turn_id: str | None,
    skill_key: str,
    query: str,
    *,
    embed_fn=None,
) -> ToolResult:
    """Semantic search bounded to pinned snapshot_ids using BGE-M3 + pgvector, deduplicating existing sources."""
    started = time.monotonic_ns()
    skill_entry = scope.skill_by_key(skill_key)
    if skill_entry is None:
        return ToolResult(
            tool="search_code",
            status="REJECTED",
            reason_code="SKILL_OUT_OF_SCOPE",
            notes=["Kỹ năng không thuộc phạm vi JD hoặc danh sách đã chọn."],
            elapsed_ms=_elapsed_ms(started),
        )

    clean_query = (query or "").strip()[:MAX_QUERY_CHARS]
    if not clean_query:
        return ToolResult(
            tool="search_code",
            status="REJECTED",
            reason_code="INVALID_QUERY",
            notes=["Truy vấn tìm kiếm mã nguồn không được để trống."],
            elapsed_ms=_elapsed_ms(started),
        )

    raw_name = skill_entry.get("skillName", "")
    canon_name = retrievable_skill_name(raw_name) or raw_name
    category = skill_entry.get("category", "OTHER")
    context = skill_entry.get("originalContext", "")
    intent = evidence_intent(canon_name, category, context)
    tags = required_tags(canon_name, category, context)
    try:
        all_skills = _approved_skills_from_scope(scope)
        target_skill = ApprovedSkill(
            canon_name,
            category,
            skill_entry.get("importance", "MANDATORY"),
            context,
            skill_entry.get("alternativeGroup"),
        )
        preferred = preferred_stack(target_skill, all_skills)
    except ValueError:
        preferred = ()

    vector = (embed_fn or embed)([clean_query])[0]
    candidates = postgres.ranked_source_candidates(
        cur,
        list(scope.snapshot_ids),
        vector,
        skill=canon_name,
        intent=intent,
        tags=tags,
        extensions=extensions_for_tags(tags),
        preferred=preferred,
    )

    _, registered_spans, registered_hashes = interview_store.list_session_registered_chunks(cur, scope.session_id)
    sources: list[VerifiedSource] = []
    notes: list[str] = []

    for row in candidates:
        repo_id_str = str(row.repo_id)
        if repo_id_str not in scope.snapshot_repos:
            continue
        span = (repo_id_str, row.path, int(row.start), int(row.end))
        chash = content_sha256(row.code)
        if span in registered_spans or chash in registered_hashes:
            continue
        repo_url, commit_sha = scope.snapshot_repos[repo_id_str]
        chunk, err = backmatch_hit_chunk(
            cur,
            scope.snapshot_repos,
            {
                "file_path": row.path,
                "start_line": row.start,
                "end_line": row.end,
                "code_snippet": row.code,
                "source_url": build_source_url(repo_url, commit_sha, row.path, row.start, row.end),
            },
        )
        if chunk is None:
            notes.append(f"{err or 'SOURCE_UNVERIFIED_MISSING'}: bỏ qua kết quả tìm kiếm không khớp duy nhất.")
            continue
        src = _register_verified_chunk(cur, scope, turn_id, chunk, "SEARCH_CODE")
        sources.append(src)
        registered_spans.add(span)
        registered_hashes.add(chash)
        if len(sources) >= MAX_SEARCH_NEW_SOURCES:
            break

    if not sources:
        return ToolResult(
            tool="search_code",
            status="EMPTY",
            reason_code="NO_NEW_SOURCES_FOUND",
            notes=notes or ["Không tìm thấy đoạn mã mới phù hợp ngoài các nguồn đã đọc."],
            elapsed_ms=_elapsed_ms(started),
            metadata={"skill_key": skill_key, "query": clean_query},
        )

    return ToolResult(
        tool="search_code",
        status="OK",
        sources=sources,
        reason_code=None,
        notes=notes,
        elapsed_ms=_elapsed_ms(started),
        metadata={"skill_key": skill_key, "query": clean_query, "new_sources": len(sources)},
    )
