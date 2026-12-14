import os
from dotenv import load_dotenv

# Tự động nạp biến môi trường từ .env
load_dotenv()

def _flag(name: str) -> bool:
    return os.getenv(name, "false").strip().lower() in ("1", "true", "yes", "on")

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:password_db_secret@localhost:5432/jd_matching_db")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GITHUB_PERSONAL_TOKEN = os.getenv("GITHUB_PERSONAL_TOKEN", "")
EMBEDDING_MODEL_NAME = os.getenv("EMBEDDING_MODEL_NAME", "BAAI/bge-m3")
AI_ENGINE_PORT = int(os.getenv("AI_ENGINE_PORT", "8001"))
CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0")
CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/1")

EVI_ENABLED = _flag("EVI_ENABLED")
EVI_STUDENT_ENABLED = _flag("EVI_STUDENT_ENABLED")
EVI_VOICE_ENABLED = _flag("EVI_VOICE_ENABLED")
EVI_REALTIME_ENABLED = _flag("EVI_REALTIME_ENABLED")
EVI_INTERNAL_TOKEN = os.getenv("EVI_INTERNAL_TOKEN", "").strip()
