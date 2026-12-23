"""Retrieve an independent shortlist for each kind of evidence in the pinned snapshots."""

import json
from typing import NamedTuple

from engine.application.evidence.evidence_intent import evidence_role, purpose_tags
from engine.application.evidence.evidence_scope import JWT_APPLICATION_TAGS, technologies_for_signals


def role_tags(chunk, signals):
    return [
        f"purpose:{name}:{evidence_role(name, chunk['file_path'], chunk['chunk_type'], chunk['chunk_content'], signals)}"
        for name in sorted(technologies_for_signals(signals))
    ]


class Candidate(NamedTuple):
    repo_id: object
    path: str
    start: int
    end: int
    kind: str
    code: str
    similarity: float
    signals: list
    anchor: list | None
    preferred_stack: bool


# An application method can be supporting evidence for Boot only within the same
# snapshot, production source module and package subtree as the cited Java Boot entry.
_QUERY = r"""
WITH anchors AS MATERIALIZED (
    SELECT repo_id, file_path, start_line, end_line,
           regexp_replace(file_path, '(^|/)src/main/java/.*$', '') AS module,
           split_part(context_header, E'\n// Package: ', 2) AS package
    FROM code_chunks
    WHERE %(boot)s AND repo_id = ANY(%(repos)s) AND 'boot_application_anchor' = ANY(evidence_tags)
      AND file_path ~ '(^|/)src/main/java/' AND split_part(context_header, E'\n// Package: ', 2) <> ''
), eligible AS (
    SELECT c.*, a.anchor,
           COALESCE(lower(c.file_path) LIKE ANY(%(preferred)s::text[]), false) AS preferred,
           1 - (c.embedding <=> %(vector)s::vector) AS similarity,
           c.evidence_tags && %(specific)s::text[] AS specific,
           %(workflow_skill)s AND 'impl_java_workflow'=ANY(c.evidence_tags) AS workflow,
           CASE WHEN a.anchor IS NOT NULL THEN 'implementation' ELSE (
               SELECT tag FROM unnest(c.evidence_tags) tag WHERE starts_with(tag, %(prefix)s) LIMIT 1
           ) END AS profile
    FROM code_chunks c
    LEFT JOIN LATERAL (
        SELECT jsonb_build_array(b.file_path,b.start_line,b.end_line) AS anchor
        FROM anchors b
        WHERE b.repo_id=c.repo_id AND 'impl_spring_method'=ANY(c.evidence_tags)
          AND c.file_path ~ '(^|/)src/main/java/'
          AND regexp_replace(c.file_path,'(^|/)src/main/java/.*$','')=b.module
          AND (split_part(c.context_header, E'\n// Package: ', 2)=b.package
               OR starts_with(split_part(c.context_header, E'\n// Package: ', 2), b.package || '.'))
        ORDER BY length(b.package) DESC,b.file_path,b.start_line,b.end_line LIMIT 1
    ) a ON true
    WHERE c.repo_id=ANY(%(repos)s) AND c.chunk_type <> 'PROJECT_CONTEXT'
      AND COALESCE(lower(c.file_path) LIKE ANY(%(extensions)s::text[]),true)
      AND (a.anchor IS NOT NULL OR c.evidence_tags && %(tags)s::text[]
           OR (lower(c.file_path) LIKE ANY(%(jwt_fallback)s::text[]) AND 'jwt'=ANY(c.evidence_tags)))
), distinct_hits AS (
    SELECT DISTINCT ON (profile, specific, workflow, preferred, chunk_content)
           repo_id,file_path,start_line,end_line,chunk_type,chunk_content,evidence_tags,
           similarity,anchor,profile,specific,workflow,preferred,id
    FROM eligible WHERE similarity BETWEEN -1 AND 1
    ORDER BY profile,specific,workflow,preferred,chunk_content,similarity DESC,repo_id,file_path,start_line,end_line,id
), shortlist AS (
    SELECT *,row_number() OVER (PARTITION BY profile,specific,workflow,preferred
                ORDER BY similarity DESC,repo_id,file_path,start_line,end_line,id) AS position
    FROM distinct_hits
)
SELECT repo_id,file_path,start_line,end_line,chunk_type,chunk_content,similarity,evidence_tags,anchor,preferred
FROM shortlist WHERE position<=%(per_profile)s ORDER BY similarity DESC,repo_id,file_path,start_line,end_line,id
"""


def ranked_source_candidates(cur, repo_ids, vector, *, skill, intent, tags, extensions, preferred=(), per_profile=40):
    fallback = ["%.java", "%.kt", "%.groovy", "%.scala", "%.py"] if JWT_APPLICATION_TAGS.intersection(tags or ()) else []
    cur.execute(_QUERY, dict(per_profile=per_profile, repos=repo_ids, vector=json.dumps(vector), tags=list(tags or ()),
                             specific=list(purpose_tags(skill, intent)), prefix=f"purpose:{skill}:",
                             boot=skill == "Spring Boot" and intent in ("implementation", "technology"),
                             workflow_skill=skill in ("Java", "Spring Boot") and intent in ("implementation", "technology"),
                             preferred=["%" + ext for ext in preferred], jwt_fallback=fallback,
                             extensions=["%" + ext for ext in extensions] if extensions else None))
    return [Candidate(*row) for row in cur.fetchall()]
