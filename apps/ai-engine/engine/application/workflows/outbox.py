
"""Dispatch committed indexing requests and retry temporary broker failures."""

import logging
import os
import time

from engine.application.workflows import interview_tasks, runs
from engine.application.workflows.tasks import (
    QUEUE_CONNECTION_ERRORS,
    celery_app,
    index_candidate_repo,
    publish_task,
    run_evaluation,
    run_interview_turn,
)
from engine.infrastructure import postgres

logger = logging.getLogger(__name__)


def dispatch_one():
    with postgres.connect() as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT o.id,o.repository_id,o.attempt,r.status,c.status
            FROM task_outbox o JOIN candidate_repositories r ON r.id=o.repository_id
            JOIN candidates c ON c.id=r.candidate_id
            WHERE o.sent_at IS NULL AND o.cancelled_at IS NULL AND o.available_at<=now()
            ORDER BY o.available_at,o.id LIMIT 1 FOR UPDATE OF o SKIP LOCKED
        """)
        row = cur.fetchone()
        if not row:
            return False
        task, repository, attempt, repo_state, application_state = row
        if application_state == "WITHDRAWN" or repo_state == "CANCELLED":
            cur.execute("UPDATE task_outbox SET cancelled_at=now() WHERE id=%s", (task,))
            return True
        if repo_state == "PENDING":
            try:
                # Database row locks are released between attempts. A replay can
                # enqueue the same ID, so the worker also guards the execution.
                publish_task(index_candidate_repo, (str(repository),), str(task))
            except QUEUE_CONNECTION_ERRORS:
                delay = 2 ** min(attempt + 1, 6)
                cur.execute("""UPDATE task_outbox SET attempt=attempt+1,
                               available_at=now()+%s*interval '1 second' WHERE id=%s""", (delay, task))
                logger.warning("Broker unavailable. Index request %s will retry in %ss", task, delay)
                return True
        cur.execute("UPDATE task_outbox SET sent_at=now() WHERE id=%s", (task,))
        return True


def recover_interrupted():
    """Requeue abandoned deliveries only when no worker owns the repository."""
    with postgres.connect() as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT o.id,o.repository_id,r.status,o.sent_at > now()-interval '30 minutes'
            FROM task_outbox o JOIN candidate_repositories r ON r.id=o.repository_id AND r.task_id=o.id
            JOIN candidates c ON c.id=r.candidate_id
            WHERE o.sent_at < now()-interval '90 seconds' AND o.cancelled_at IS NULL
              AND (r.heartbeat_at IS NULL OR r.heartbeat_at < now()-interval '90 seconds') AND c.status <> 'WITHDRAWN' AND r.status IN ('PENDING','PROCESSING')
            ORDER BY o.sent_at FOR UPDATE OF o SKIP LOCKED
        """)
        for task, repo, state, recent in cur.fetchall():
            cur.execute("SELECT pg_try_advisory_xact_lock(hashtextextended(%s,1))", (str(repo),))
            if not cur.fetchone()[0]:
                continue
            # A slow queue is not a lost delivery. Give queued messages a full
            # task timeout before replaying them with their original identity.
            if state == "PENDING" and recent and celery_app.backend.get_task_meta(str(task))["status"] == "QUEUED":
                continue
            cur.execute("""UPDATE candidate_repositories SET status=CASE WHEN recovery_count>=3 THEN 'FAILED' ELSE 'PENDING' END,
                           error=CASE WHEN recovery_count>=3 THEN 'Worker bị gián đoạn. Hãy thử lại.' END,
                           recovery_count=recovery_count+1
                           WHERE id=%s AND task_id=%s AND status IN ('PENDING','PROCESSING')""", (repo, task))
            if cur.rowcount:
                cur.execute("UPDATE task_outbox SET sent_at=NULL,available_at=now() WHERE id=%s", (task,))
                logger.warning("Recovering interrupted repository task %s", task)


def run():
    logging.basicConfig(level=logging.INFO)
    next_recovery = 0
    while True:
        try:
            evi_enabled = os.getenv("EVI_ENABLED", "false").strip().lower() in ("1", "true", "yes", "on")
            if time.monotonic() >= next_recovery:
                next_recovery = time.monotonic() + 30
                runs.recover()
                recover_interrupted()
                if evi_enabled:
                    interview_tasks.recover()
            dispatched = runs.dispatch_one(run_evaluation, QUEUE_CONNECTION_ERRORS)
            dispatched_evi = interview_tasks.dispatch_one(run_interview_turn, QUEUE_CONNECTION_ERRORS) if evi_enabled else False
            if not dispatch_one() and not dispatched and not dispatched_evi:
                time.sleep(0.25)
        except Exception:
            logger.exception("Unable to dispatch pending index requests")
            time.sleep(3)


if __name__ == "__main__":
    run()

