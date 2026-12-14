"""HTTP endpoints for candidate intake, matching, and evidence explanations."""

import re
from concurrent.futures import ThreadPoolExecutor
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from engine.application.workflows.explanations import render_explanation
from engine.application.workflows import runs
from engine.contracts import StandardResponse
from engine.infrastructure import postgres, recruiting_store as store
from engine.infrastructure.github import canonical_repo, public_snapshot

router = APIRouter(prefix="/api/v1/enterprise", tags=["Enterprise"])


class RepositoryInput(BaseModel):
    url: str = Field(max_length=255)
    ref: str = Field(default="HEAD", pattern=r"^(HEAD|[0-9a-fA-F]{7,40})$")


class CandidateInput(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    email: str | None = Field(default=None, max_length=254)
    repositories: list[RepositoryInput] = Field(min_length=1, max_length=10)


class MatchInput(BaseModel):
    revision: int = Field(ge=0)
    allowPartial: bool = False


class BatchInput(BaseModel):
    revision: int = Field(ge=0)
    candidateIds: list[UUID] = Field(min_length=1, max_length=100)


class EvidenceReviewInput(BaseModel):
    relevance: int = Field(ge=1, le=2)


def success(data, code=200):
    return StandardResponse(code=code, status="ACCEPTED" if code == 202 else "SUCCESS", data=data)


class SnapshotRequest(BaseModel):
    urls: list[str] = Field(min_length=1, max_length=10)


_snapshot_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="github-preview")


@router.post("/snapshots/resolve")
def resolve_snapshots(request: SnapshotRequest):
    def resolve(url):
        try:
            owner, repo, sha = public_snapshot(url, "HEAD", strict=True, require_portfolio_history=False)
            return {"url": f"https://github.com/{owner}/{repo}", "sha": sha}
        except ValueError as error:
            raise HTTPException(422, f"{canonical_url_or_label(url)}. {error}") from error

    def canonical_url_or_label(url):
        try:
            owner, repo = canonical_repo(url)
            return f"{owner}/{repo}"
        except ValueError:
            return "Repository không hợp lệ"

    return success(list(_snapshot_pool.map(resolve, request.urls)))


def queue_index(cur, repository_id, retry=False):
    task_id = str(uuid4())
    if not store.prepare_index(cur, repository_id, task_id, retry):
        raise HTTPException(409, "Repo không ở trạng thái có thể gửi tác vụ.")
    cur.execute("""
        INSERT INTO task_outbox(id,repository_id) VALUES (%s,%s)
        ON CONFLICT (repository_id) DO UPDATE SET id=excluded.id, attempt=0,
            available_at=now(), sent_at=NULL, cancelled_at=NULL
        """, (task_id, repository_id))
    return task_id


@router.post("/jobs/{job_id}/candidates", status_code=202)
def create_candidate(job_id: UUID, request: CandidateInput):
    name = request.name.strip()
    email = request.email.strip() if request.email else None
    if not name or email and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise HTTPException(400, "Kiểm tra họ tên và email ứng viên.")
    sources = {}
    try:
        for item in request.repositories:
            owner, repo = canonical_repo(item.url)
            url = f"https://github.com/{owner}/{repo}"
            if url in sources and sources[url] != item.ref:
                raise ValueError("Mỗi kho GitHub chỉ nhận một phiên bản trong hồ sơ.")
            sources[url] = item.ref
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
    with postgres.connect() as conn, conn.cursor() as cur:
        created = store.add_candidate(cur, job_id, name, email, list(sources.items()))
        if not created:
            raise HTTPException(404, "Không tìm thấy JD.")
        candidate_id, repository_ids = created
        tasks = [queue_index(cur, repository_id) for repository_id in repository_ids]
    return success({"id": str(candidate_id), "task_ids": tasks}, 202)


@router.get("/jobs/{job_id}/candidates")
def list_candidates(job_id: UUID):
    with postgres.connect() as conn, conn.cursor() as cur:
        return success(store.candidate_list(cur, job_id))


@router.post("/repositories/{repository_id}/retry", status_code=202)
def retry_repository(repository_id: UUID):
    with postgres.connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT c.id FROM candidates c JOIN candidate_repositories cr ON cr.candidate_id=c.id
                       WHERE cr.id=%s AND c.status<>'WITHDRAWN' FOR UPDATE OF c""", (repository_id,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(404, "Không tìm thấy kho.")
        cur.execute("SELECT 1 FROM evaluation_runs WHERE candidate_id=%s AND status IN ('QUEUED','RUNNING')", row)
        if cur.fetchone():
            raise HTTPException(409, "Hủy hoặc đợi lượt đối sánh hiện tại trước khi thử lại.")
        task_id = queue_index(cur, repository_id, retry=True)
    return success({"task_id": task_id}, 202)


@router.post("/jobs/{job_id}/candidates/{candidate_id}/evaluate", status_code=202)
def submit_evaluation(job_id: UUID, candidate_id: UUID, request: MatchInput):
    version = current_version()
    with postgres.connect() as conn, conn.cursor() as cur:
        require_skills(cur, job_id, request.revision)
        try:
            run = runs.request_run(cur, job_id, request.revision, candidate_id, version, request.allowPartial)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
    return success(run, 202)


def current_version():
    try:
        return runs.model_version()
    except ValueError as exc:
        raise HTTPException(503, str(exc)) from exc


def require_skills(cur, job_id, revision):
    try:
        if not store.job_skills(cur, job_id, revision):
            raise HTTPException(409, "Xác nhận kỹ năng của JD hoặc tải lại phiên bản mới.")
    except store.ApprovedChoicesChanged as error:
        raise HTTPException(409, str(error)) from error


@router.post("/jobs/{job_id}/evaluations/batch", status_code=202)
def submit_batch(job_id: UUID, request: BatchInput):
    version = current_version()
    accepted, skipped = [], []
    batch_id = uuid4()
    with postgres.connect() as conn, conn.cursor() as cur:
        require_skills(cur, job_id, request.revision)
        for cid in sorted(set(request.candidateIds)):
            try:
                with conn.transaction():
                    run = runs.request_run(cur, job_id, request.revision, cid, version, batch_id=batch_id)
                if run["reused"]:
                    skipped.append(dict(id=str(cid), reason="Đã có kết quả hoặc đang chạy."))
                else:
                    accepted.append(dict(id=str(cid), **run))
            except ValueError as exc:
                skipped.append(dict(id=str(cid), reason=str(exc)))
    return success(dict(batchId=str(batch_id), accepted=accepted, skipped=skipped), 202)


@router.get("/jobs/{job_id}/results")
def results(job_id: UUID):
    with postgres.connect() as conn, conn.cursor() as cur:
        rankings, outdated = store.rankings(cur, job_id, current_version())
        reviews = store.stored_reviews(cur, [item["id"] for item in rankings])
    for item in rankings:
        for skill_index, skill in enumerate(item["skills_assessment"]):
            for evidence_index, hit in enumerate(skill["evidence"]):
                hit["review_relevance"] = reviews.get((item["id"], skill_index, evidence_index))
    return success({"ranking": rankings, "outdated_count": outdated})


@router.post("/evaluations/{evaluation_id}/skills/{skill_index}/explanation")
def explanation(evaluation_id: UUID, skill_index: int):
    try:
        return success(render_explanation(evaluation_id, skill_index))
    except LookupError as error:
        raise HTTPException(404, str(error)) from error
    except RuntimeError as error:
        raise HTTPException(503, str(error)) from error


@router.put("/evaluations/{evaluation_id}/skills/{skill_index}/evidence/{evidence_index}/review")
def review_evidence(evaluation_id: UUID, skill_index: int, evidence_index: int, request: EvidenceReviewInput):
    with postgres.connect() as conn, conn.cursor() as cur:
        skills = store.assessment(cur, evaluation_id)
        if skills is None or not 0 <= skill_index < len(skills) or not 0 <= evidence_index < len(skills[skill_index]["evidence"]):
            raise HTTPException(404, "Không tìm thấy bằng chứng.")
        store.put_review(cur, evaluation_id, skill_index, evidence_index, request.relevance)
    return success({"relevance": request.relevance})
