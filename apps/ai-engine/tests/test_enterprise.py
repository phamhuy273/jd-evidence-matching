from io import BytesIO
import json
from unittest.mock import Mock
from xml.sax.saxutils import escape
from zipfile import ZipFile

from fastapi.testclient import TestClient
from engine.application.evidence.scoring import overall_score, skill_score
from engine.chunking.core.token_fallback import TOKEN, token_windows
from engine.infrastructure.github import canonical_repo
from engine.infrastructure import gemini
from main import app


SAMPLE_VIETNAMESE_JD = """Vị trí: Backend Developer (Java / Spring Boot)

Mô tả công việc:
- Tham gia phát triển và bảo trì hệ thống backend cho nền tảng thương mại điện tử sử dụng Java 17 và Spring Boot 3.
- Thiết kế, xây dựng các RESTful API hiệu năng cao, chuẩn hóa xử lý ngoại lệ và kiểm soát quyền truy cập với Spring Security, JWT.
- Làm việc với cơ sở dữ liệu quan hệ PostgreSQL hoặc MySQL thông qua Spring Data JPA và Hibernate, tối ưu hóa truy vấn SQL phức tạp.
- Phối hợp với nhóm frontend và QA để tích hợp API, viết kiểm thử đơn vị và kiểm thử tích hợp đảm bảo chất lượng phần mềm.

Yêu cầu ứng viên:
- Có kinh nghiệm lập trình Java 17 trở lên và nắm vững hệ sinh thái Spring Boot, Spring Data JPA, Spring Security.
- Hiểu biết tốt về thiết kế cơ sở dữ liệu quan hệ, giao dịch dữ liệu và sử dụng Docker trong môi trường phát triển.
- Biết sử dụng Git theo quy trình làm việc nhóm, có tinh thần chủ động học hỏi và giải quyết vấn đề hiệu quả.
"""


def test_upload_uses_real_vietnamese_pilot_jd():
    content = ("\ufeff" + SAMPLE_VIETNAMESE_JD).encode("utf-8")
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
