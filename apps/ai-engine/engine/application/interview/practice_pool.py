"""Rotate equally eligible practice examples without reading employer evaluations."""
from urllib.parse import quote
import logging
import psycopg
from .practice_quality import quality
from .learning_memory import enabled, review_plan


def practice_pool(cur, scope, skill_name, hits):
    if len(hits) < 2 or not enabled('READ'):
        return hits
    try:
        with cur.connection.transaction():
            return _rotate(cur, scope, skill_name, hits)
    except psycopg.Error as exc:
        logging.getLogger(__name__).warning("Practice history unavailable (%s)", type(exc).__name__)
        return hits


def _rotate(cur, scope, skill_name, hits):
    # Only reuse coverage metadata. Match a span across re-indexed repository IDs.
    cur.execute("""
        WITH recent AS (
            SELECT id, updated_at FROM interview_sessions
            WHERE owner_user_id=%s AND mode='STUDENT' AND deleted_at IS NULL
              AND status='COMPLETED' AND id<>%s
              AND NOT EXISTS (SELECT 1 FROM evi_learning_preferences p
                              WHERE p.owner_user_id=interview_sessions.owner_user_id AND NOT p.enabled)
            ORDER BY updated_at DESC, id LIMIT 12
        )
        SELECT r.repo_url, src.commit_sha, src.file_path, src.line_start, src.line_end,
               count(DISTINCT recent.id), max(recent.updated_at)
        FROM recent JOIN interview_cards c ON c.session_id=recent.id
        JOIN interview_sources src ON src.session_id=c.session_id AND src.source_key=ANY(c.source_keys)
        JOIN repositories r ON r.id=src.repo_id
        WHERE c.skill_name=%s AND r.repo_url=ANY(%s)
        GROUP BY 1,2,3,4,5
    """, (scope.owner_user_id, scope.session_id, skill_name,
          [url for url, _ in scope.snapshot_repos.values()]))
    coverage = {
        f"{url}/blob/{sha}/{quote(path)}#L{start}-L{end}": (count, last)
        for url, sha, path, start, end, count, last in cur.fetchall()
    }
    return diversify(hits, coverage)


def diversify(hits, coverage):
    # Stable tie break by original ranking. Preserve the two contract directions.
    pool = list(hits)
    chosen = []
    files = set()
    roles = set()
    ranks = {h["source_url"]:quality(h["file_path"],h.get("code_snippet","")) for h in pool}
    while pool and len(chosen) < 4:
        def priority(hit):
            count, last = coverage.get(hit["source_url"], (0, None))
            role = hit["evidence_role"]
            repeated_contract = role in ("request_contract", "response_contract") and role in roles
            return ranks[hit["source_url"]] < 2, repeated_contract, count, hit["file_path"] in files, last
        hit = min(pool, key=priority)
        pool.remove(hit)
        chosen.append(hit)
        files.add(hit["file_path"])
        roles.add(hit["evidence_role"])
    return chosen


def review_order(cur, scope, selected):
    """Prioritize the latest unresolved topic, never importing another session's code."""
    names = {s["skillKey"]: s["skillName"] for s in scope.skills_snapshot}
    _, targets = review_plan(cur, scope, [names[k] for k in selected if k in names])
    positions = {n: i for i, n in enumerate(targets)}
    return sorted(selected, key=lambda k: positions.get(names.get(k), len(targets)))
