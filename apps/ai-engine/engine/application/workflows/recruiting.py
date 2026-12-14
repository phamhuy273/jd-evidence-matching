"""Evaluate approved JD skills against indexed candidate repositories."""

from engine.application.evidence.evidence_retrieval import retrieve_skills_evidence, skill_query
from engine.application.evidence.evidence_selection import select_evidence

from engine.application.workflows.indexing import enterprise_index_version, index_snapshot
from engine.infrastructure.github import canonical_repo
from engine.application.evidence.scoring import (
    ApprovedSkill, MIN_SIMILARITY, overall_score, scorable_skills,
)
from engine.infrastructure import ollama, postgres, recruiting_store as store
from engine.infrastructure.ollama import embed


def evaluate(job_id, revision, candidate_id, progress, *, allow_partial=False, run=None):
    with postgres.connect() as conn, conn.cursor() as cur:
        skills = store.job_skills(cur, job_id, revision)
        repos = store.ready_repositories(cur, candidate_id, job_id, allow_partial)
        if not skills or not repos:
            raise ValueError("Cần JD đã duyệt và ít nhất một repo đã lập chỉ mục.")
        if run and sorted({repo[0] for repo in repos}) != run[3]:
            raise ValueError("Kho đã thay đổi.")
        skills = [ApprovedSkill(*row) for row in scorable_skills(skills)]
        fingerprint = ollama.embedding_fingerprint()
        version = enterprise_index_version(fingerprint)
        if run and run[2] != version:
            raise ValueError("Model đã thay đổi.")
        outdated = store.outdated_indexes(cur, candidate_id, job_id, version, allow_partial=allow_partial)
        for previous, url, sha in outdated:
            owner, repo = canonical_repo(url)
            current = index_snapshot(cur, owner, repo, sha, url, enterprise=True, expected_fingerprint=fingerprint)
            store.replace_candidate_index(cur, candidate_id, previous, current)
        if outdated:
            repos = store.ready_repositories(cur, candidate_id, job_id, allow_partial)
            if not repos:
                raise ValueError("Trạng thái repo đã thay đổi. Hãy chạy đối sánh lại.")
            if run:
                cur.execute("""UPDATE evaluation_runs SET snapshot_ids=%s
                               WHERE id=%s AND attempt=%s AND status='RUNNING'""",
                            (sorted({r[0] for r in repos}), run[0], run[1]))
                if not cur.rowcount:
                    raise ValueError("Lượt đã dừng.")
    progress(25)
    sources = {repo_id: (url, sha) for repo_id, url, sha, _ in repos}
    vectors = embed([skill_query(skill.name, skill.category, skill.context) for skill in skills])
    ollama.check_embedding_fingerprint(fingerprint)
    with postgres.connect() as conn, conn.cursor() as cur:
        details = retrieve_skills_evidence(
            cur,
            skills,
            sources,
            vectors=vectors,
            min_similarity=MIN_SIMILARITY,
            ranked_candidates_fn=postgres.ranked_source_candidates,
            select_evidence_fn=select_evidence,
        )
        score, _ = overall_score(details)
        repo_id, _, _, candidate_name = repos[0]
        evaluation_id = store.add_assessment(cur, job_id, revision, candidate_id, repo_id, candidate_name, score, details,
                                    repository_ids=sources)
        if not evaluation_id:
            raise ValueError("JD hoặc danh sách kho đã thay đổi trong lúc đối sánh. Hãy chạy lại.")
        if run:
            cur.execute("""UPDATE evaluation_runs SET status='SUCCEEDED',progress=100,finished_at=now(),
                           evaluation_id=%s,snapshot_ids=%s WHERE id=%s AND attempt=%s AND status='RUNNING'""",
                        (evaluation_id, sorted(sources), run[0], run[1]))
            if not cur.rowcount:
                raise ValueError("Lượt không còn hiệu lực.")
    if not run:
        progress(95)
