from unittest.mock import patch
from fastapi.testclient import TestClient
from main import app
from engine.contracts import ExtractSkillsData, SkillItem

client = TestClient(app)


def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "UP"
    assert data["service"] == "ai-engine"


def test_metrics_endpoint():
    client.get("/health")
    response = client.get("/metrics")
    assert response.status_code == 200
    assert "http_requests_total" in response.text


def test_task_status_endpoint():
    with patch("engine.api.matching.matching_task_status", return_value={
        "progress_status": "PROCESSING", "progress_percent": 15,
    }):
        status_resp = client.get("/api/v1/matching/tasks/task-1/status")
    assert status_resp.status_code == 200
    status_data = status_resp.json()
    assert status_data["data"]["progress_status"] == "PROCESSING"
    assert status_data["data"]["progress_percent"] == 15


def test_extract_skills_endpoint():
    payload = {
        "job_title": "Python Developer",
        "raw_jd_text": "Yêu cầu kinh nghiệm với Python, FastAPI, Docker và cơ sở dữ liệu PostgreSQL."
    }
    mock_skills = [
        SkillItem(skill_name="Python", category="LANGUAGE", importance="MANDATORY", weight=0.4),
        SkillItem(skill_name="FastAPI", category="FRAMEWORK", importance="MANDATORY", weight=0.3),
        SkillItem(skill_name="Docker", category="DEVOPS", importance="PREFERRED", weight=0.15),
        SkillItem(skill_name="PostgreSQL", category="DATABASE", importance="MANDATORY", weight=0.15),
    ]
    with patch("engine.api.jobs.extract_skill_scope_from_jd", return_value=ExtractSkillsData(skills=mock_skills)):
        response = client.post("/api/v1/jobs/extract-skills", json=payload)
        assert response.status_code == 200
        res = response.json()
        assert res["status"] == "SUCCESS"
        skills = res["data"]["skills"]
        assert len(skills) >= 3
        skill_names = [s["skill_name"] for s in skills]
        assert "Python" in skill_names
        assert "FastAPI" in skill_names
