"""Dispatch enterprise indexing and evaluation jobs through Celery."""

import logging
from uuid import uuid4

from celery import Celery, states
from kombu.exceptions import OperationalError
from redis.exceptions import RedisError

from engine.application.workflows import interview_tasks, runs
from engine.application.workflows.indexing import index_snapshot, reuse_snapshot
from engine.application.workflows.recruiting import evaluate
from engine.config import CELERY_BROKER_URL, CELERY_RESULT_BACKEND
from engine.infrastructure import postgres, recruiting_store as store
from engine.infrastructure.github import public_snapshot

logger = logging.getLogger(__name__)
celery_app = Celery("jd_matching", broker=CELERY_BROKER_URL, backend=CELERY_RESULT_BACKEND)
celery_app.conf.update(
    accept_content=["json"],
    task_serializer="json",
    result_serializer="json",
    task_track_started=True,
    result_expires=86400,
    task_time_limit=1800,
    worker_prefetch_multiplier=1,
)

PROCESSING_ERROR = "Lỗi khi truy cập dịch vụ đối sánh."
QUEUE_CONNECTION_ERRORS = (OperationalError, RedisError)


class MatchingTaskError(Exception):
    """An error safe to present to the caller, together with its last progress."""


def publish_task(task, args, task_id=None):
    task_id = task_id or str(uuid4())
    # Record known queued IDs before publishing so other IDs can still produce a 404.
    backend = celery_app.backend
    backend.store_result(task_id, {"progress_percent": 0}, "QUEUED")
    try:
        task.apply_async(
            args=args,
            task_id=task_id,
            retry=False,
        )
    except QUEUE_CONNECTION_ERRORS:
        try:
            backend.forget(task_id)
        except RedisError:
            logger.warning("Unable to clear unpublished task %s", task_id)
        raise
    return task_id


@celery_app.task(bind=True, name="enterprise.index", acks_late=True, reject_on_worker_lost=True,
                 soft_time_limit=1740)
def index_candidate_repo(self, repository_id):
    task_id = self.request.id
    with postgres.connect() as lock, lock.cursor() as lock_cursor:
        lock.autocommit = True
        lock_cursor.execute("SELECT pg_try_advisory_lock(hashtextextended(%s,1))", (repository_id,))
        if lock_cursor.fetchone()[0]:
            with runs.heartbeat("""UPDATE candidate_repositories SET heartbeat_at=now()
                                 WHERE id=%s AND task_id=%s AND status='PROCESSING'""", (repository_id, task_id)):
                _index_repository(repository_id, task_id)


def _index_repository(repository_id, task_id):
    with postgres.connect() as conn, conn.cursor() as cur:
        request = store.start_index(cur, repository_id, task_id)
    if not request:
        return
    url, ref, resolved_at = request
    try:
        reused = reuse_snapshot(url, ref, history_checked=resolved_at is None)
        if reused:
            sha, repo_id = reused
            with postgres.connect() as conn, conn.cursor() as cur:
                cur.execute("""UPDATE candidate_repositories SET requested_ref=%s
                               WHERE id=%s AND task_id=%s AND status='PROCESSING'""", (sha, repository_id, task_id))
                store.finish_index(cur, repository_id, task_id, repo_id=repo_id)
            return
        if resolved_at is None:
            owner, repo, sha = public_snapshot(url, ref, strict=True)
        else:
            owner, repo, sha = public_snapshot(url, ref, strict=True, require_portfolio_history=False)
        if resolved_at is None:
            with postgres.connect() as conn, conn.cursor() as cur:
                cur.execute("""UPDATE candidate_repositories SET requested_ref=%s
                               WHERE id=%s AND task_id=%s AND status='PROCESSING'""", (sha, repository_id, task_id))
        with postgres.connect() as conn, conn.cursor() as cur:
            repo_id = index_snapshot(cur, owner, repo, sha, f"https://github.com/{owner}/{repo}", enterprise=True)
            store.finish_index(cur, repository_id, task_id, repo_id=repo_id)
    except Exception as exc:
        logger.exception("Indexing repository %s failed", repository_id)
        error = str(exc) if isinstance(exc, ValueError) else "Không lập chỉ mục được repo. Kiểm tra worker và BGE-M3."
        with postgres.connect() as conn, conn.cursor() as cur:
            store.finish_index(cur, repository_id, task_id, error=error)
        raise MatchingTaskError(error, 0) from exc


@celery_app.task(bind=True, name="enterprise.evaluate")
def evaluate_indexed_candidate(self, job_id, revision, candidate_id):
    progress = 0

    def report_progress(percent):
        nonlocal progress
        self.update_state(state="PROGRESS", meta={"progress_percent": percent})
        progress = percent

    try:
        evaluate(job_id, revision, candidate_id, report_progress)
    except Exception as exc:
        logger.exception("Enterprise evaluation %s failed", self.request.id)
        error = str(exc) if isinstance(exc, ValueError) else PROCESSING_ERROR
        raise MatchingTaskError(error, progress) from exc
    return {"progress_percent": 100}


@celery_app.task(name="enterprise.run", ignore_result=True, acks_late=True)
def run_evaluation(run_id, attempt):
    runs.execute(run_id, attempt, evaluate)


@celery_app.task(name="evi.run_turn", ignore_result=True, acks_late=True, reject_on_worker_lost=True)
def run_interview_turn(turn_id, attempt):
    interview_tasks.execute_turn(turn_id, attempt)


def matching_task_status(task_id):
    meta = celery_app.backend.get_task_meta(task_id)
    state, result = meta["status"], meta["result"]
    if state == states.PENDING:
        return None
    if state == states.SUCCESS:
        return {"progress_status": "COMPLETED", "progress_percent": 100}
    if state in (states.FAILURE, states.REVOKED):
        message, percent = result.args if isinstance(result, MatchingTaskError) else (PROCESSING_ERROR, 0)
        return {"progress_status": "FAILED", "progress_percent": percent, "error": message}
    percent = result.get("progress_percent", 0) if isinstance(result, dict) else 0
    return {"progress_status": "PROCESSING", "progress_percent": percent}
