from pathlib import Path

from engine.api import jobs
from engine.application.jd import extractor_identity
from engine.contracts import ExtractSkillsData, ExtractSkillsRequest


def test_signature_matches_generation_and_changes_with_model_order(monkeypatch):
    monkeypatch.setenv("GEMINI_MODELS", "model-a,model-b")
    before = jobs.skill_capabilities().data["extractor_fingerprint"]
    monkeypatch.setattr(jobs, "extract_skill_scope_from_jd", lambda **_: ExtractSkillsData(skills=[]))
    result = jobs.extract_skills(ExtractSkillsRequest(job_title="Backend", raw_jd_text="Apply for the backend role here."))
    assert result.data.extractor_fingerprint == before
    monkeypatch.setenv("GEMINI_MODELS", "model-b,model-a")
    assert jobs.skill_capabilities().data["extractor_fingerprint"] != before


def test_choice_policy_upgrade_changes_cache_fingerprint_with_the_same_models(monkeypatch):
    read_text = Path.read_text
    before = extractor_identity.extractor_fingerprint()

    def upgraded_policy(path, *args, **kwargs):
        source = read_text(path, *args, **kwargs)
        return source + "\n# upgraded choice parser\n" if path.name == "jd_requirements.py" else source

    monkeypatch.setattr(Path, "read_text", upgraded_policy)
    extractor_identity._policy_digest.cache_clear()  # Fresh worker after deployment.
    try:
        assert extractor_identity.extractor_fingerprint() != before
    finally:
        extractor_identity._policy_digest.cache_clear()
