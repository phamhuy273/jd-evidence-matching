import base64
import hashlib
import json
import logging
import math
import os
import re

import requests

logger = logging.getLogger(__name__)
EMBED_PARAMS = {"model": "bge-m3", "truncate": False, "options": {"num_ctx": 2048}}
# Change this when splitting, pooling or normalizing long inputs changes.
LONG_INPUT_POLICY = "bisect-whitespace-weight-by-length-l2-v1"


def _base_url():
    return os.getenv("OLLAMA_URL", "http://localhost:11434").rstrip("/")


def embedding_fingerprint():
    """A tag can be repointed. Bind reusable vectors to the installed model's digest."""
    try:
        response = requests.get(_base_url() + "/api/tags", timeout=(2, 4))
        response.raise_for_status()
        model = EMBED_PARAMS["model"]
        names = {model, model + ":latest"} if ":" not in model else {model}
        for entry in response.json()["models"]:
            if entry.get("name") not in names:
                continue
            digest = str(entry.get("digest", "")).removeprefix("sha256:").lower()
            if re.fullmatch(r"[0-9a-f]{64}", digest):
                settings = json.dumps([digest, EMBED_PARAMS, LONG_INPUT_POLICY], sort_keys=True).encode()
                return base64.urlsafe_b64encode(hashlib.sha256(settings).digest()).decode().rstrip("=")
    except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError):
        pass
    logger.warning("Ollama did not report a valid model digest; embedding cache disabled for this operation")
    return None


def check_embedding_fingerprint(expected):
    if expected is not None and embedding_fingerprint() != expected:
        raise ValueError("Model nhúng đã thay đổi hoặc không xác minh được trong lúc xử lý. Hãy thử lại.")


def embed(texts):
    if not texts:
        return []
    url = _base_url() + "/api/embed"
    with requests.Session() as client:
        return _embed_batch(client, url, texts)


def _embed_batch(client, url, texts):
    response = client.post(url, json={**EMBED_PARAMS, "input": texts}, timeout=(10, 300))
    if response.status_code == 404:
        raise ValueError("Chưa tải BGE-M3. Chạy docker compose exec embeddings ollama pull bge-m3.")
    oversized = response.status_code == 413 or (
        response.status_code == 400 and "exceeds the context length" in response.text.lower())
    if oversized and len(texts) > 1:
        mid = len(texts) // 2
        return _embed_batch(client, url, texts[:mid]) + _embed_batch(client, url, texts[mid:])
    if oversized and len(texts[0]) > 1:
        # A single token-window can still be large in BGE's tokenizer. Include both halves.
        text = texts[0]
        mid = len(text) // 2
        boundary = max(text.rfind("\n", mid // 2, mid), text.rfind(" ", mid // 2, mid))
        split = boundary + 1 if boundary >= 0 else mid
        left = _embed_batch(client, url, [text[:split]])[0]
        right = _embed_batch(client, url, [text[split:]])[0]
        combined = [a * split + b * (len(text) - split) for a, b in zip(left, right, strict=True)]
        norm = math.hypot(*combined)
        if not math.isfinite(norm) or not norm:
            raise ValueError("Không tổng hợp được vector cho đoạn mã dài.")
        return [[value / norm for value in combined]]
    response.raise_for_status()
    vectors = response.json()["embeddings"]
    if len(vectors) != len(texts) or any(len(v) != 1024 or not any(v)
                                         or not all(map(math.isfinite, v)) for v in vectors):
        raise ValueError("BGE-M3 trả về vector không hợp lệ.")
    return vectors
