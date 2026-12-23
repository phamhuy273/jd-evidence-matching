"""Durable outbox dispatcher, lease/heartbeat, recovery, and Celery execution for Evi turns."""

import json
import logging

from engine.application.interview import agent
from engine.application.interview.deferred_review import ReviewUnavailable
from engine.application.workflows import runs
from engine.infrastructure import interview_store, postgres

logger = logging.getLogger(__name__)

LAST_ATTEMPT = 2
# An overloaded provider needs longer than a crashed worker before the next try.
OVERLOAD_DELAY = (15, 45)


def dispatch_one(task, broker_errors) -> bool:
    """Atomically claim one queued interview command and publish it to the interviews queue."""
    with postgres.connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT c.id, c.turn_id, c.attempt, t.status, s.deleted_at, s.status, ca.status
            FROM interview_commands c
            JOIN interview_turns t ON t.id = c.turn_id
            JOIN interview_sessions s ON s.id = t.session_id
            JOIN candidates ca ON ca.id = s.candidate_id
            WHERE c.sent_at IS NULL
              AND c.cancelled_at IS NULL
              AND c.available_at <= now()
            ORDER BY c.available_at, c.id
            LIMIT 1
            FOR UPDATE OF c SKIP LOCKED
            """
        )
        row = cur.fetchone()
        if not row:
            return False

        cmd_id, turn_id, attempt, turn_status, deleted_at, session_status, app_status = row
        inactive = (
            deleted_at is not None
            or app_status == "WITHDRAWN"
            or turn_status != "QUEUED"
            or session_status in ("CANCELLED", "COMPLETED", "EXPIRED", "STALE")
        )
        if inactive:
            cur.execute("UPDATE interview_commands SET cancelled_at = now() WHERE id = %s", (cmd_id,))
            return True

        try:
            task.apply_async(args=[str(turn_id), int(attempt)], queue="interviews", retry=False)
        except broker_errors:
            delay = 2 ** min(int(attempt) + 1, 5)
            cur.execute(
                "UPDATE interview_commands SET available_at = now() + %s * interval '1 second' WHERE id = %s",
                (delay, cmd_id),
            )
            logger.warning("Broker unavailable. Interview turn %s retry in %ss", turn_id, delay)
            return True

        cur.execute("UPDATE interview_commands SET sent_at = now() WHERE id = %s", (cmd_id,))
        return True


def recover() -> None:
    """Fail expired queued turns and reclaim expired-lease running turns up to 3 attempts."""
    with postgres.connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            UPDATE interview_turns
            SET status = 'FAILED', error_code = 'DELIVERY_TIMEOUT', finished_at = now()
            WHERE status = 'QUEUED'
              AND created_at < now() - interval '30 minutes'
            """
        )
        cur.execute(
            """
            SELECT t.id, t.attempt, s.id, s.deleted_at, ca.status
            FROM interview_turns t
            JOIN interview_sessions s ON s.id = t.session_id
            JOIN candidates ca ON ca.id = s.candidate_id
            WHERE t.status = 'RUNNING'
              AND t.lease_until IS NOT NULL
              AND t.lease_until < now()
            FOR UPDATE OF t SKIP LOCKED
            """
        )
        for turn_id, attempt, session_id, deleted_at, app_status in cur.fetchall():
            if deleted_at is not None or app_status == "WITHDRAWN":
                cur.execute(
                    "UPDATE interview_turns SET status = 'CANCELLED', finished_at = now(), lease_until = NULL WHERE id = %s",
                    (turn_id,),
                )
                continue
            next_attempt = int(attempt) + 1
            if next_attempt <= 3:
                cur.execute(
                    """
                    UPDATE interview_turns
                    SET status = 'QUEUED', attempt = %s, lease_until = NULL, error_code = 'RETRYING'
                    WHERE id = %s AND attempt = %s AND status = 'RUNNING'
                    """,
                    (next_attempt, turn_id, attempt),
                )
                if cur.rowcount:
                    cur.execute(
                        """
                        INSERT INTO interview_commands (turn_id, attempt, available_at)
                        VALUES (%s, %s, now())
                        ON CONFLICT (turn_id, attempt) DO NOTHING
                        """,
                        (turn_id, next_attempt),
                    )
                    logger.warning("Requeued interrupted interview turn %s (attempt %s)", turn_id, next_attempt)
            else:
                cur.execute(
                    """
                    UPDATE interview_turns
                    SET status = 'FAILED', finished_at = now(), lease_until = NULL, error_code = 'WORKER_LOST'
                    WHERE id = %s AND attempt = %s AND status = 'RUNNING'
                    """,
                    (turn_id, attempt),
                )
                cur.execute(
                    """
                    UPDATE interview_sessions
                    SET status = CASE WHEN status = 'PREPARING' THEN 'FAILED' ELSE status END,
                        version = version + 1, updated_at = now()
                    WHERE id = %s
                    """,
                    (session_id,),
                )


def execute_turn(turn_id: str, attempt: int, *, llm_fn=None) -> bool:
    """Atomically claim one QUEUED turn, maintain lease heartbeat, and commit only if still valid."""
    with postgres.connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            UPDATE interview_turns t
            SET status = 'RUNNING',
                lease_until = now() + interval '60 seconds',
                error_code = NULL
            FROM interview_sessions s
            JOIN candidates c ON c.id = s.candidate_id
            WHERE t.id = %s::uuid
              AND t.attempt = %s
              AND t.status = 'QUEUED'
              AND s.id = t.session_id
              AND s.deleted_at IS NULL
              AND s.expires_at > now()
              AND s.status IN ('CREATED', 'PREPARING', 'READY', 'ACTIVE', 'PARTIAL')
              AND c.status <> 'WITHDRAWN'
            RETURNING s.id, s.mode, s.owner_user_id, s.organization_id, t.kind, t.payload_json
            """,
            (turn_id, int(attempt)),
        )
        row = cur.fetchone()
    if row is None:
        return False

    session_id, mode, owner_user_id, org_id, kind, raw_payload = row
    session_id_str = str(session_id)
    payload = json.loads(raw_payload) if isinstance(raw_payload, str) else dict(raw_payload or {})

    hb_sql = """
        UPDATE interview_turns
        SET lease_until = now() + interval '60 seconds'
        WHERE id = %s::uuid AND attempt = %s AND status = 'RUNNING'
    """

    try:
        with runs.heartbeat(hb_sql, (turn_id, int(attempt))):
            with postgres.connect() as conn, conn.cursor() as cur:
                scope = interview_store.load_verified_scope(
                    cur,
                    session_id_str,
                    mode,
                    str(owner_user_id),
                    str(org_id) if org_id else None,
                )
                if scope is None:
                    conn.rollback()
                    _mark_stale_or_cancelled(turn_id, attempt, session_id_str)
                    return False

                outcome = None
                if kind == "FINISH" and mode == "STUDENT" and scope.practice_mode == "MOCK":
                    from engine.application.interview import native_review
                    outcome = native_review.finish(cur,scope,payload,llm_fn,final=int(attempt) >= LAST_ATTEMPT)
                outcome = outcome or agent.run_turn(
                    cur,
                    scope,
                    turn_id,
                    kind,
                    payload,
                    llm_fn=llm_fn,
                    final=int(attempt) >= LAST_ATTEMPT,
                )

                if kind == "FINISH" and mode == "STUDENT":
                    from engine.application.interview.learning_memory import record_finish
                    record_finish(cur, scope, outcome)

                # Final pre-commit guard: abort late writes if cancelled, withdrawn, deleted, or JD revised.
                cur.execute(
                    """
                    UPDATE interview_turns t
                    SET status = 'SUCCEEDED',
                        approved_question = %s,
                        timing_json = %s::jsonb,
                        token_usage = %s::jsonb,
                        payload_json = %s::jsonb,
                        answered_card_id = COALESCE(%s::uuid, t.answered_card_id),
                        finished_at = now(),
                        lease_until = NULL
                    FROM interview_sessions s
                    JOIN candidates c ON c.id = s.candidate_id
                    JOIN job_descriptions j ON j.id = s.jd_id
                    WHERE t.id = %s::uuid
                      AND t.attempt = %s
                      AND t.status = 'RUNNING'
                      AND s.id = t.session_id
                      AND s.deleted_at IS NULL
                      AND s.expires_at > now()
                      AND s.status IN ('CREATED', 'PREPARING', 'READY', 'ACTIVE', 'PARTIAL')
                      AND c.status <> 'WITHDRAWN'
                      AND j.status = 'APPROVED'
                      AND j.revision = s.jd_revision
                    RETURNING t.id
                    """,
                    (
                        outcome["approved_question"],
                        json.dumps(outcome["timing_json"], ensure_ascii=False),
                        json.dumps(outcome["token_usage"], ensure_ascii=False),
                        json.dumps(outcome["payload_json"], ensure_ascii=False),
                        outcome.get("answered_card_id"),
                        turn_id,
                        int(attempt),
                    ),
                )
                if cur.fetchone() is None:
                    conn.rollback()
                    return False

                cur.execute(
                    """
                    UPDATE interview_sessions
                    SET status = %s,
                        active_card_id = COALESCE(%s::uuid, active_card_id),
                        version = version + 1,
                        updated_at = now()
                    WHERE id = %s::uuid
                    """,
                    (outcome["session_status"], outcome.get("active_card_id"), session_id_str),
                )
        return True
    except ReviewUnavailable as error:
        logger.warning("Session review postponed for turn %s (attempt %s): %s", turn_id, attempt, error)
        _handle_turn_failure(turn_id, attempt, session_id_str, delay=OVERLOAD_DELAY[min(int(attempt), 1)])
        return False
    except Exception:
        logger.exception("Interview turn %s (attempt %s) failed", turn_id, attempt)
        _handle_turn_failure(turn_id, attempt, session_id_str)
        return False


def _mark_stale_or_cancelled(turn_id: str, attempt: int, session_id: str) -> None:
    with postgres.connect() as conn, conn.cursor() as cur:
        cur.execute(
            """
            UPDATE interview_turns
            SET status = 'CANCELLED', finished_at = now(), lease_until = NULL, error_code = 'SCOPE_CHANGED'
            WHERE id = %s::uuid AND attempt = %s AND status = 'RUNNING'
            """,
            (turn_id, int(attempt)),
        )


def _handle_turn_failure(turn_id: str, attempt: int, session_id: str, *, delay: int = 2) -> None:
    next_attempt = int(attempt) + 1
    with postgres.connect() as conn, conn.cursor() as cur:
        if next_attempt <= 3:
            cur.execute(
                """
                UPDATE interview_turns
                SET status = 'QUEUED', attempt = %s, lease_until = NULL, error_code = 'RETRYING'
                WHERE id = %s::uuid AND attempt = %s AND status = 'RUNNING'
                """,
                (next_attempt, turn_id, int(attempt)),
            )
            if cur.rowcount:
                cur.execute(
                    """
                    INSERT INTO interview_commands (turn_id, attempt, available_at)
                    VALUES (%s::uuid, %s, now() + %s * interval '1 second')
                    ON CONFLICT (turn_id, attempt) DO NOTHING
                    """,
                    (turn_id, next_attempt, delay),
                )
        else:
            cur.execute(
                """
                UPDATE interview_turns
                SET status = 'FAILED', finished_at = now(), lease_until = NULL, error_code = 'AGENT_FAILED'
                WHERE id = %s::uuid AND attempt = %s AND status = 'RUNNING'
                """,
                (turn_id, int(attempt)),
            )
            cur.execute(
                """
                UPDATE interview_sessions
                SET status = CASE WHEN status = 'PREPARING' THEN 'FAILED' ELSE status END,
                    version = version + 1, updated_at = now()
                WHERE id = %s::uuid
                """,
                (session_id,),
            )
