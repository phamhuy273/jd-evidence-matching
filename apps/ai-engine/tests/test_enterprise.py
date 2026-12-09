from pathlib import Path
from io import BytesIO
import json
from unittest.mock import Mock
from xml.sax.saxutils import escape
from zipfile import ZipFile

from fastapi.testclient import TestClient
from engine.application.scoring import overall_score, skill_score
from engine.chunking.token_fallback import TOKEN, token_windows
from engine.infrastructure.github import canonical_repo
from engine.infrastructure import gemini
from main import app


def test_upload_uses_real_vietnamese_pilot_jd():
    root = Path(__file__).resolve().parents[3]
    archive_path = next((root / "docs").rglob("pilot_dataset*.zip"))
    with ZipFile(archive_path) as archive:
        name = next(path for path in archive.namelist() if "jd_java_01" in path and path.endswith(".txt"))
        content = archive.read(name)
    client = TestClient(app)
    response = client.post("/api/v1/jobs/document", files={"file": ("jd.txt", content, "text/plain")})
    assert response.status_code == 200
    assert len(response.json()["data"]["content"].split()) >= 100
    content_text = content.decode("utf-8-sig")
    docx = BytesIO()
    with ZipFile(docx, "w") as archive:
        paragraphs = "".join(f"<w:p><w:r><w:t>{escape(line)}</w:t></w:r></w:p>" for line in content_text.splitlines())
        archive.writestr("word/document.xml",
                         f'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                         f'<w:body>{paragraphs}</w:body></w:document>')
    decoded = client.post("/api/v1/jobs/document", files={"file": ("jd.docx", docx.getvalue())})
    assert decoded.status_code == 200
    assert decoded.json()["data"]["content"].split() == content_text.split()
    rejected = client.post("/api/v1/jobs/document", files={"file": ("bad.docx", b"unreadable")})
    assert rejected.status_code == 400


def test_token_windows_preserve_coordinates_and_overlap():
    source = "\n".join(f"variable{index};" for index in range(320))
    chunks = list(token_windows("Example.java", source))
    assert [(item["start_line"], item["end_line"]) for item in chunks] == [(1, 250), (226, 320)]
    assert len(TOKEN.findall(chunks[0]["chunk_content"])) == 500
    assert chunks[0]["chunk_content"].splitlines()[-25:] == chunks[1]["chunk_content"].splitlines()[:25]


def test_scoring_means_top_hits_and_penalizes_missing_mandatory_group():
    assert skill_score([{"similarity": 0.8}, {"similarity": 0.4}]) == 60
    assert overall_score([dict(score=60, importance="MANDATORY"), dict(score=80, importance="PREFERRED")]) == (66, False)
    assert overall_score([dict(score=0, importance="MANDATORY"), dict(score=80, importance="PREFERRED")]) == (12, True)
    assert overall_score([dict(score=80, importance="PREFERRED")]) == (80, False)


def test_github_canonical_url():
    assert canonical_repo("https://github.com/Spring-Guides/gs-rest-service.git/") == ("spring-guides", "gs-rest-service")


def test_gemini_retries_when_original_context_is_absent(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-only")
    monkeypatch.setenv("GEMINI_MODELS", "configured-model")
    monkeypatch.setattr(gemini.time, "sleep", lambda _: None)

    def response(quote):
        skills = [{"skill_name": "Java", "category": "LANGUAGE", "importance": "MANDATORY",
                   "original_context": quote}]
        data = {"candidates": [{"content": {"parts": [{"text": json.dumps(skills)}]}}]}
        return Mock(ok=True, **{"json.return_value": data})

    post = Mock(side_effect=[response("Khoan dung"), response("Yeu cau Java")])
    monkeypatch.setattr(gemini.requests, "post", post)
    extracted = gemini.extract_skills_from_jd("Backend", "Yeu cau Java va Spring Boot")
    assert extracted[0].original_context == "Yeu cau Java"
    assert post.call_count == 2
    assert "responseJsonSchema" in post.call_args.kwargs["json"]["generationConfig"]
