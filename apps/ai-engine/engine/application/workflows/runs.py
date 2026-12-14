"""Postgres is the source of truth for admission, dispatch and completion."""
from contextlib import contextmanager
import logging
from threading import Event, Thread

from engine.application.workflows.indexing import enterprise_index_version
from engine.infrastructure import ollama, postgres, recruiting_store as store

log = logging.getLogger(__name__)


def model_version():
    fingerprint = ollama.embedding_fingerprint()
    if not fingerprint:
        raise ValueError("Không xác minh được BGE-M3. Hãy kiểm tra Ollama.")
    return enterprise_index_version(fingerprint)


def request_run(cur, job, revision, candidate, version, allow_partial=False, *, batch_id=None):
    cur.execute("""SELECT status FROM candidates WHERE id=%s AND jd_id=%s FOR UPDATE""", (candidate, job))
    row = cur.fetchone()
    if not row or row[0] == "WITHDRAWN":
        raise ValueError("Đơn không còn khả dụng.")
    cur.execute("""SELECT status,repo_id FROM candidate_repositories
                   WHERE candidate_id=%s ORDER BY id FOR UPDATE""", (candidate,))
    repos = cur.fetchall()
    ids = sorted({rid for status, rid in repos if status == "COMPLETED" and rid})
    if not ids or any(status not in ("COMPLETED", "FAILED") for status, _ in repos):
        raise ValueError("Kho mã chưa sẵn sàng.")
    partial = any(status == "FAILED" for status, _ in repos)
    if partial and not allow_partial:
        raise ValueError("Cần xác nhận đối sánh thiếu kho.")
    cur.execute("""SELECT id,status,job_revision=%s AND assessment_version=%s AND index_version=%s
                          AND snapshot_ids=%s::uuid[] AND partial=%s
                   FROM evaluation_runs WHERE candidate_id=%s
                   ORDER BY created_at DESC,id DESC LIMIT 1 FOR UPDATE""",
                (revision, store.ASSESSMENT_VERSION, version, ids, partial, candidate))
    last = cur.fetchone()
    if last:
        run_id, status, compatible = last
        if compatible and status in ("QUEUED", "RUNNING", "SUCCEEDED"):
            return dict(task_id=str(run_id), status=status, reused=True)
        if status in ("QUEUED", "RUNNING"):
            raise ValueError("Đang có lượt đối sánh khác.")
    cur.execute("""INSERT INTO evaluation_runs(candidate_id,job_revision,assessment_version,index_version,
                   snapshot_ids,partial,batch_id) VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                (candidate, revision, store.ASSESSMENT_VERSION, version, ids, partial, batch_id))
    run_id = cur.fetchone()[0]
    cur.execute("INSERT INTO employer_tasks(task_id,job_id) VALUES (%s,%s)", (run_id, job))
    return dict(task_id=str(run_id), status="QUEUED", reused=False)


def dispatch_one(task, broker_errors):
    with postgres.connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT id,attempt FROM evaluation_runs WHERE status='QUEUED'
                      AND available_at<=now() AND (sent_at IS NULL OR sent_at<now()-interval '5 minutes')
                      ORDER BY available_at LIMIT 1 FOR UPDATE SKIP LOCKED""")
        row = cur.fetchone()
        if not row:
            return False
        rid, attempt = row
        try:
            task.apply_async(args=[str(rid), attempt], queue="evaluations", retry=False)
        except broker_errors:
            cur.execute("""UPDATE evaluation_runs SET available_at=now()+interval '5 seconds',
                           error_code='BROKER_UNAVAILABLE' WHERE id=%s""", (rid,))
        else:
            cur.execute("UPDATE evaluation_runs SET sent_at=now(),error_code=NULL WHERE id=%s", (rid,))
        return True


def recover():
    with postgres.connect() as conn, conn.cursor() as cur:
        cur.execute("""UPDATE evaluation_runs SET status='FAILED',error_code='DELIVERY_TIMEOUT',finished_at=now()
                       WHERE status='QUEUED' AND created_at < now()-interval '30 minutes'""")
        cur.execute("""UPDATE evaluation_runs SET attempt=attempt+1, sent_at=NULL, progress=0,
                       status=CASE WHEN attempt<3 THEN 'QUEUED' ELSE 'FAILED' END,
                       finished_at=CASE WHEN attempt>=3 THEN now() END,error_code='WORKER_LOST'
                       WHERE status='RUNNING' AND heartbeat_at<now()-interval '90 seconds'""")


@contextmanager
def heartbeat(sql, args):
    stop = Event()

    def pulse():
        while not stop.wait(20):
            try:
                with postgres.connect() as conn, conn.cursor() as cur:
                    cur.execute(sql, args)
                    if not cur.rowcount:
                        break
            except Exception:
                log.warning("Failed to refresh worker heartbeat", exc_info=True)
    thread = Thread(target=pulse, daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join(timeout=1)


def execute(rid, attempt, evaluate):
    with postgres.connect() as conn, conn.cursor() as cur:
        cur.execute("""UPDATE evaluation_runs r SET status='RUNNING',heartbeat_at=now(),progress=5,error_code=NULL
                       FROM candidates c WHERE r.id=%s AND r.attempt=%s AND r.status='QUEUED'
                       AND c.id=r.candidate_id AND c.status<>'WITHDRAWN'
                       RETURNING c.jd_id,r.job_revision,c.id,r.partial,r.index_version,r.assessment_version,
                                 r.snapshot_ids""", (rid, attempt))
        row = cur.fetchone()
    if not row:
        return
    job, revision, candidate, partial, index_version, assessment_version, snapshots = row
    guard = " WHERE id=%s AND attempt=%s AND status='RUNNING'"

    def progress(percent):
        with postgres.connect() as conn, conn.cursor() as cur:
            cur.execute("UPDATE evaluation_runs SET progress=%s" + guard, (percent, rid, attempt))
            if not cur.rowcount:
                raise ValueError("Lượt đã dừng.")

    try:
        with heartbeat("UPDATE evaluation_runs SET heartbeat_at=now()" + guard, (rid, attempt)):
            if assessment_version != store.ASSESSMENT_VERSION:
                raise ValueError("Phiên bản đã thay đổi.")
            evaluate(job, revision, candidate, progress, allow_partial=partial,
                     run=(rid, attempt, index_version, snapshots))
    except Exception as exc:
        log.exception("Evaluation run %s attempt %s failed", rid, attempt)
        retry = attempt < 3 and not isinstance(exc, ValueError)
        with postgres.connect() as conn, conn.cursor() as cur:
            if retry:
                cur.execute("""UPDATE evaluation_runs SET status='QUEUED',attempt=attempt+1,sent_at=NULL,
                               available_at=now()+(pow(2,attempt+1)+random())*interval '1 second',
                               error_code='RETRYING'""" + guard, (rid, attempt))
            else:
                cur.execute("""UPDATE evaluation_runs SET status=%s,finished_at=now(),error_code=%s""" + guard,
                            ("STALE" if isinstance(exc, ValueError) else "FAILED",
                             "INPUT_CHANGED" if isinstance(exc, ValueError) else "EVALUATION_FAILED", rid, attempt))

