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


def test_unavailable_broker_returns_503():
    from fastapi.testclient import TestClient
    from engine.api import enterprise
    from main import app

    db = MagicMock()
    with patch.object(enterprise, "postgres", db), \
            patch.object(enterprise.store, "job_skills", return_value=[("Java", "LANGUAGE", "MANDATORY", "Java", None)]), \
            patch.object(enterprise.store, "ready_repositories", return_value=[("repo", "url", "a" * 40, "Cand")]), \
            patch.object(enterprise, "publish_task", side_effect=OperationalError("Redis unavailable")):
        response = TestClient(app).post(
            f"/api/v1/enterprise/jobs/{uuid4()}/candidates/{uuid4()}/evaluate",
            json={"revision": 1},
        )
    assert response.status_code == 503
