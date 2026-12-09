"""Identity of the rules, prompt and configured models that produced a JD suggestion."""

from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path

from engine.application.evidence.evidence_scope import retrievable_skill_names
from engine.infrastructure.gemini import configured_models


@lru_cache(maxsize=1)
def _policy_digest():
    engine = Path(__file__).resolve().parents[2]
    files = ("infrastructure/gemini.py", "application/jd/jd_skills.py", "application/jd/jd_requirements.py",
             "application/evidence/evidence_scope.py", "contracts.py")
    digest = sha256()
    for filename in files:
        digest.update(filename.encode() + b"\0")
        digest.update((engine / filename).read_text(encoding="utf-8").encode() + b"\0")
    return digest.hexdigest()


def extractor_fingerprint():
    parts = [_policy_digest(), configured_models(), retrievable_skill_names()]
    return sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()
