"""Delivery recovery respects both worker locks and queued tasks."""

from unittest.mock import MagicMock

import pytest

from engine.application.workflows import outbox


@pytest.mark.parametrize("state,recent,unlocked,celery_state,replay", [
    ("PROCESSING", True, False, "STARTED", False),
    ("PROCESSING", True, True, "STARTED", True),
    ("PENDING", True, True, "QUEUED", False),
    ("PENDING", False, True, "QUEUED", True),
    ("PENDING", True, True, "FAILURE", True),
    ("PENDING", True, True, "PENDING", True),
])
def test_recovery(monkeypatch, state, recent, unlocked, celery_state, replay):
    db = MagicMock()
    cur = db.connect.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value
    cur.fetchall.return_value = [("task", "repo", state, recent)]
    cur.fetchone.return_value = (unlocked,)
    cur.rowcount = 1
    queue = MagicMock()
    queue.backend.get_task_meta.return_value = {"status": celery_state}
    monkeypatch.setattr(outbox, "postgres", db)
    monkeypatch.setattr(outbox, "celery_app", queue)
    outbox.recover_interrupted()
    updates = [args.args[1] for args in cur.execute.call_args_list if args.args[0].startswith("UPDATE")]
    assert updates == ([("repo", "task"), ("task",)] if replay else [])
