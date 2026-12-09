"""HTTP endpoints for candidate intake, matching, and evidence explanations."""

import re
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from engine.application.workflows.explanations import render_explanation
from engine.application.workflows.tasks import (
    QUEUE_CONNECTION_ERRORS, evaluate_indexed_candidate, index_candidate_repo, publish_task,
)
from engine.contracts import StandardResponse
from engine.infrastructure import postgres, recruiting_store as store
from engine.infrastructure.github import canonical_repo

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


class EvidenceReviewInput(BaseModel):
    relevance: int = Field(ge=1, le=2)


def success(data, code=200):
    return StandardResponse(code=code, status="ACCEPTED" if code == 202 else "SUCCESS", data=data)


def dispatch_index(repository_id, retry=False):
    task_id = str(uuid4())
    with postgres.connect() as conn, conn.cursor() as cur:
        if not store.prepare_index(cur, repository_id, task_id, retry):
            raise HTTPException(409, "Repo không ở trạng thái có thể gửi tác vụ.")
    try:
        publish_task(index_candidate_repo, (str(repository_id),), task_id)
    except QUEUE_CONNECTION_ERRORS:
        with postgres.connect() as conn, conn.cursor() as cur:
            store.finish_index(cur, repository_id, task_id, error="Hàng đợi chưa sẵn sàng. Thử lại sau.")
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
    tasks = [dispatch_index(repository_id) for repository_id in repository_ids]
    return success({"id": str(candidate_id), "task_ids": tasks}, 202)


@router.get("/jobs/{job_id}/candidates")
def list_candidates(job_id: UUID):
    with postgres.connect() as conn, conn.cursor() as cur:
        return success(store.candidate_list(cur, job_id))


@router.post("/repositories/{repository_id}/retry", status_code=202)
def retry_repository(repository_id: UUID):
    return success({"task_id": dispatch_index(repository_id, retry=True)}, 202)


@router.post("/jobs/{job_id}/candidates/{candidate_id}/evaluate", status_code=202)
def submit_evaluation(job_id: UUID, candidate_id: UUID, request: MatchInput):
    with postgres.connect() as conn, conn.cursor() as cur:
        try:
            skills = store.job_skills(cur, job_id, request.revision)
        except store.ApprovedChoicesChanged as error:
            raise HTTPException(409, str(error)) from error
        if not skills:
            raise HTTPException(409, "Xác nhận kỹ năng của JD hoặc tải lại phiên bản mới.")
        if not store.ready_repositories(cur, candidate_id, job_id):
            raise HTTPException(409, "Ứng viên chưa có repo sẵn sàng.")
    try:
        task = publish_task(evaluate_indexed_candidate, (str(job_id), request.revision, str(candidate_id)))
    except QUEUE_CONNECTION_ERRORS as error:
        raise HTTPException(503, "Hàng đợi đối sánh chưa sẵn sàng.") from error
    return success({"task_id": task}, 202)


@router.get("/jobs/{job_id}/results")
def results(job_id: UUID):
    with postgres.connect() as conn, conn.cursor() as cur:
        rankings, outdated = store.rankings(cur, job_id)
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
