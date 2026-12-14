from threading import Event
from time import monotonic, sleep
from unittest.mock import MagicMock, patch
from uuid import uuid4

from celery import Celery
from celery.contrib.testing.worker import start_worker
from kombu.exceptions import OperationalError

from engine.application.workflows import tasks


def wait_for_status(task_id, expected_status, expected_percent):
    deadline = monotonic() + 5
    while monotonic() < deadline:
        state = tasks.matching_task_status(task_id)
        if state and (state["progress_status"], state["progress_percent"]) == (expected_status, expected_percent):
            return state
        sleep(0.02)
    raise AssertionError(f"Missing {expected_status} state for {task_id}: {state}")


def test_celery_worker_publishes_progress_and_terminal_status(monkeypatch):
    monkeypatch.delenv("CELERY_BROKER_URL", raising=False)
    monkeypatch.delenv("CELERY_RESULT_BACKEND", raising=False)
    app = Celery("matching-test", broker="memory://", backend="cache+memory://", set_as_current=False)
    task = app.task(bind=True, name=tasks.evaluate_indexed_candidate.name)(tasks.evaluate_indexed_candidate.run.__func__)
    monkeypatch.setattr(tasks, "celery_app", app)
    monkeypatch.setattr(tasks, "evaluate_indexed_candidate", task)
    processing = Event()
    finish = Event()

    def run_eval(job_id, revision, candidate_id, report_progress):
        report_progress(25)
        processing.set()
        assert finish.wait(5)
        if candidate_id == "invalid-candidate":
            raise ValueError("Cần JD đã duyệt và ít nhất một repo đã lập chỉ mục.")

    monkeypatch.setattr(tasks, "evaluate", run_eval)
    try:
        with start_worker(app, perform_ping_check=False, loglevel="WARNING", pool="solo"):
            assert tasks.matching_task_status(str(uuid4())) is None
            task_id = tasks.publish_task(task, ("job", 1, "cand-1"))
            try:
                assert processing.wait(5)
                wait_for_status(task_id, "PROCESSING", 25)
            finally:
                finish.set()
            wait_for_status(task_id, "COMPLETED", 100)

            failed_id = tasks.publish_task(task, ("job", 1, "invalid-candidate"))
            failure = wait_for_status(failed_id, "FAILED", 25)
            assert failure["error"] == "Cần JD đã duyệt và ít nhất một repo đã lập chỉ mục."
    finally:
        app.close()


def test_broker_failure_keeps_durable_run(monkeypatch):
    from engine.application.workflows import runs
    db = MagicMock()
    cur = db.connect.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value
    cur.fetchone.return_value = (uuid4(), 0)
    monkeypatch.setattr(runs, "postgres", db)
    worker = MagicMock()
    worker.apply_async.side_effect = OperationalError("offline")
    assert runs.dispatch_one(worker, (OperationalError,))
    assert "BROKER_UNAVAILABLE" in cur.execute.call_args.args[0]


def test_reuse_live_and_completed_runs():
    from engine.application.workflows import runs
    cur = MagicMock()
    for state in ("RUNNING", "QUEUED", "SUCCEEDED"):
        cur.fetchone.side_effect = [("SUBMITTED",), ("previous", state, True)]
        cur.fetchall.return_value = [("COMPLETED", uuid4())]
        assert runs.request_run(cur, "job", 1, "candidate", "v1")["task_id"] == "previous"
