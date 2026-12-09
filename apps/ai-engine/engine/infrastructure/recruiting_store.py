"""PostgreSQL queries for the enterprise recruiting workflow."""

from psycopg.types.json import Jsonb
from engine.application.evidence.evidence_scope import retrievable_skill_name
from engine.application.jd.jd_skills import approved_choices_need_review, exclusion_reason
from engine.application.evidence.portfolio_ranking import rank_portfolios
from engine.application.jd.skill_context import resolve_skill_context

ASSESSMENT_VERSION = "enterprise-evidence-v10.3"


class ApprovedChoicesChanged(ValueError):
    """The stored criteria no longer express the choices in the approved JD."""


def add_candidate(cur, job_id, name, email, repositories):
    cur.execute("SELECT id FROM job_descriptions WHERE id=%s", (job_id,))
    if cur.fetchone() is None:
        return None
    cur.execute("INSERT INTO candidates(jd_id,name,email) VALUES (%s,%s,%s) RETURNING id", (job_id, name, email))
    candidate_id = cur.fetchone()[0]
    return candidate_id, [
        cur.execute("""INSERT INTO candidate_repositories(candidate_id,url,requested_ref)
                       VALUES (%s,%s,%s) RETURNING id""", (candidate_id, url, ref)).fetchone()[0]
        for url, ref in repositories
    ]


def candidate_list(cur, job_id):
    cur.execute("""SELECT c.id,c.name,c.email,cr.id,cr.url,cr.status,cr.error,r.commit_hash
                   FROM candidates c JOIN candidate_repositories cr ON cr.candidate_id=c.id
                   LEFT JOIN repositories r ON r.id=cr.repo_id WHERE c.jd_id=%s
                   ORDER BY c.created_at,c.id,cr.url""", (job_id,))
    candidates = {}
    for cid, name, email, rid, url, state, error, sha in cur.fetchall():
        candidate = candidates.setdefault(str(cid), dict(id=str(cid), name=name, email=email, repositories=[]))
        candidate["repositories"].append(dict(id=str(rid), url=url, status=state, error=error, commit_hash=sha))
    return list(candidates.values())


def start_index(cur, repository_id, task_id):
    cur.execute("""UPDATE candidate_repositories SET status='PROCESSING'
                   WHERE id=%s AND status IN ('PENDING','PROCESSING') AND task_id=%s RETURNING url,requested_ref""",
                (repository_id, task_id))
    return cur.fetchone()


def finish_index(cur, repository_id, task_id, repo_id=None, error=None):
    cur.execute("""UPDATE candidate_repositories SET repo_id=%s,status=%s,error=%s
                   WHERE id=%s AND task_id=%s""",
                (repo_id, "FAILED" if error else "COMPLETED", error, repository_id, task_id))


def prepare_index(cur, repository_id, task_id, retry=False):
    states = ("FAILED",) if retry else ("PENDING",)
    cur.execute("""UPDATE candidate_repositories SET status='PENDING',task_id=%s,error=NULL
                   WHERE id=%s AND status=ANY(%s)
                   AND (task_id IS NULL OR status='FAILED') RETURNING id""", (task_id, repository_id, list(states)))
    return cur.fetchone() is not None


def job_skills(cur, job_id, revision):
    cur.execute("""SELECT s.skill_name,s.category,s.importance,s.original_context,j.raw_content,s.alternative_group
                   FROM required_skills s JOIN job_descriptions j ON j.id=s.jd_id
                   WHERE j.id=%s AND j.status='APPROVED' AND j.revision=%s ORDER BY s.skill_name""", (job_id, revision))
    rows = cur.fetchall()
    skills = [(name, category, importance, resolve_skill_context(name, context, jd), alternative_group)
              for name, category, importance, context, jd, alternative_group in rows]
    if rows and approved_choices_need_review(skills, rows[0][4]):
        raise ApprovedChoicesChanged("JD đã duyệt có nhóm lựa chọn cần cập nhật. "
                                     "Mở tab Kỹ năng, phân tích lại JD rồi xác nhận các yêu cầu.")
    return skills


def ready_repositories(cur, candidate_id, job_id):
    cur.execute("""SELECT cr.repo_id,r.repo_url,r.commit_hash,c.name
                   FROM candidates c JOIN candidate_repositories cr ON cr.candidate_id=c.id
                   JOIN repositories r ON r.id=cr.repo_id
                   WHERE c.id=%s AND c.jd_id=%s AND cr.status='COMPLETED'
                   AND NOT EXISTS (SELECT 1 FROM candidate_repositories pending
                                   WHERE pending.candidate_id=c.id AND pending.status IN ('PENDING','PROCESSING'))
                   ORDER BY r.repo_url,r.id""", (candidate_id, job_id))
    return cur.fetchall()


def outdated_indexes(cur, candidate_id, job_id, version):
    cur.execute("""SELECT r.id,r.repo_url,r.commit_hash
                   FROM candidate_repositories cr JOIN repositories r ON cr.repo_id=r.id
                   JOIN candidates c ON c.id=cr.candidate_id
                   WHERE c.id=%s AND c.jd_id=%s AND cr.status='COMPLETED'
                     AND r.pipeline_version<>%s
                   ORDER BY r.repo_url,r.commit_hash""", (candidate_id, job_id, version))
    return cur.fetchall()


def replace_candidate_index(cur, candidate_id, previous_id, current_id):
    cur.execute("""UPDATE candidate_repositories SET repo_id=%s
                   WHERE candidate_id=%s AND repo_id=%s AND status='COMPLETED'""",
                (current_id, candidate_id, previous_id))


def add_assessment(cur, job_id, revision, candidate_id, repo_id, name, score, assessments, *, repository_ids):
    snapshot_ids = sorted(repository_ids)
    cur.execute("""INSERT INTO evaluation_results(jd_id,job_revision,candidate_id,repo_id,candidate_name,total_score,
                                                   skills_detail,assessment_version,snapshot_ids)
                   SELECT id,%s,%s,%s,%s,%s,%s,%s,%s FROM job_descriptions
                   WHERE id=%s AND revision=%s AND status='APPROVED'
                     AND %s::uuid[]=ARRAY(SELECT DISTINCT repo_id FROM candidate_repositories
                                          WHERE candidate_id=%s AND status='COMPLETED' ORDER BY repo_id)
                     AND NOT EXISTS (SELECT 1 FROM candidate_repositories WHERE candidate_id=%s
                                     AND status IN ('PENDING','PROCESSING')) RETURNING id""",
                (revision, candidate_id, repo_id, name, score, Jsonb(assessments), ASSESSMENT_VERSION,
                 snapshot_ids, job_id, revision, snapshot_ids, candidate_id, candidate_id))
    return cur.fetchone() is not None


def rankings(cur, job_id):
    cur.execute("""WITH scope AS (
                       SELECT j.id,j.revision,j.excluded_skills,ARRAY(SELECT skill_name FROM required_skills
                           WHERE jd_id=j.id ORDER BY skill_name) AS names
                       FROM job_descriptions j WHERE j.id=%s AND j.status='APPROVED'),
                   latest AS (
                       SELECT DISTINCT ON (e.candidate_id) e.* FROM evaluation_results e
                       JOIN scope s ON e.jd_id=s.id AND e.job_revision=s.revision
                       WHERE e.candidate_id IS NOT NULL
                       ORDER BY e.candidate_id,e.created_at DESC,e.id DESC)
                   SELECT e.id,e.candidate_id,e.candidate_name,e.total_score,e.skills_detail,
                          e.assessment_version=%s AND e.snapshot_ids=coverage.ready AND NOT coverage.pending,
                          coverage.completed,coverage.total,scope.excluded_skills,scope.names
                   FROM latest e CROSS JOIN scope CROSS JOIN LATERAL (
                       SELECT array_agg(DISTINCT cr.repo_id ORDER BY cr.repo_id)
                                  FILTER (WHERE cr.status='COMPLETED') AS ready,
                              count(*) FILTER (WHERE cr.status='COMPLETED' AND cr.repo_id IS NOT NULL) AS completed,
                              bool_or(cr.status IN ('PENDING','PROCESSING')) AS pending,count(*) AS total
                         FROM candidate_repositories cr WHERE cr.candidate_id=e.candidate_id) coverage""",
                (job_id, ASSESSMENT_VERSION))
    ranking = []
    outdated = 0
    excluded = None
    for eid, cid, name, score, skills, current, ready, total, stored, names in cur.fetchall():
        if current:
            if excluded is None:
                by_name = {entry["skill_name"].casefold(): entry for entry in stored or []}
                for term in names:
                    if retrievable_skill_name(term) is None:
                        by_name.setdefault(term.casefold(), dict(skill_name=term, reason=exclusion_reason(term)))
                excluded = list(by_name.values())
            ranking.append(dict(id=str(eid), candidate_id=str(cid), candidate_name=name, total_score=float(score),
                                skills_assessment=skills, excluded_skills=excluded, indexed_repositories=ready,
                                total_repositories=total))
        else:
            outdated += 1
    return rank_portfolios(ranking), outdated


def assessment(cur, evaluation_id):
    cur.execute("""SELECT e.skills_detail FROM evaluation_results e
                   JOIN job_descriptions j ON j.id=e.jd_id AND j.revision=e.job_revision
                   WHERE e.id=%s AND e.assessment_version=%s AND e.candidate_id IS NOT NULL
                     AND j.status='APPROVED'""", (evaluation_id, ASSESSMENT_VERSION))
    row = cur.fetchone()
    return row[0] if row else None


def get_explanation(cur, evaluation_id, skill_index, version):
    cur.execute("""SELECT explanation FROM evidence_explanations
                   WHERE evaluation_id=%s AND skill_index=%s AND version=%s""", (evaluation_id, skill_index, version))
    row = cur.fetchone()
    return row[0] if row else None


def save_explanation(cur, evaluation_id, skill_index, version, explanation):
    cur.execute("""INSERT INTO evidence_explanations(evaluation_id,skill_index,version,explanation)
                   VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING""", (evaluation_id, skill_index, version, Jsonb(explanation)))


def stored_reviews(cur, evaluation_ids):
    if not evaluation_ids:
        return {}
    cur.execute("""SELECT evaluation_id,skill_index,evidence_index,relevance
                   FROM evidence_reviews WHERE evaluation_id=ANY(%s::uuid[])""", (evaluation_ids,))
    return {(str(eval_id), skill, index): relevance for eval_id, skill, index, relevance in cur.fetchall()}


def put_review(cur, evaluation_id, skill, evidence, relevance):
    cur.execute("""INSERT INTO evidence_reviews(evaluation_id,skill_index,evidence_index,relevance)
                   VALUES (%s,%s,%s,%s) ON CONFLICT (evaluation_id,skill_index,evidence_index)
                   DO UPDATE SET relevance=EXCLUDED.relevance, updated_at=NOW()""",
                (evaluation_id, skill, evidence, relevance))
