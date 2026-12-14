"""Unit tests for FastAPI Evi internal authentication and scope isolation."""

from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def test_internal_health_requires_configured_token(monkeypatch):
    monkeypatch.delenv("EVI_INTERNAL_TOKEN", raising=False)
    res = client.get("/api/v1/internal/interviews/health")
    assert res.status_code == 401


def test_internal_health_rejects_missing_and_invalid_token(monkeypatch):
    monkeypatch.setenv("EVI_INTERNAL_TOKEN", "secret-evi-token")
    res_missing = client.get("/api/v1/internal/interviews/health")
    assert res_missing.status_code == 401

    res_wrong = client.get(
        "/api/v1/internal/interviews/health",
        headers={"X-Internal-Token": "wrong-token"},
    )
    assert res_wrong.status_code == 403


def test_internal_health_accepts_valid_token_and_ignores_client_role(monkeypatch):
    monkeypatch.setenv("EVI_INTERNAL_TOKEN", "secret-evi-token")
    monkeypatch.setenv("EVI_ENABLED", "true")
    monkeypatch.setenv("EVI_STUDENT_ENABLED", "true")
    monkeypatch.setenv("EVI_VOICE_ENABLED", "false")
    monkeypatch.setenv("EVI_REALTIME_ENABLED", "false")
    res = client.get(
        "/api/v1/internal/interviews/health",
        headers={"X-Internal-Token": "secret-evi-token", "X-Role": "ADMIN"},
    )
    assert res.status_code == 200
    body = res.json()["data"]
    assert body["evi_enabled"] is True
    assert body["evi_student_enabled"] is True
    assert body["evi_voice_enabled"] is False
    assert body["evi_realtime_enabled"] is False
