"""Unit tests for Evi E6 voice adapter (WAV wrap, silence guard, size/MIME limits, internal auth)."""

import base64
import io
import wave

from fastapi.testclient import TestClient
import pytest

from engine.infrastructure import gemini_voice
from main import app


def _make_wav(samples: list[int], rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(b"".join(int(s).to_bytes(2, "little", signed=True) for s in samples))
    return buf.getvalue()


def test_pcm_l16_to_wav_produces_valid_header():
    wav_bytes = gemini_voice.pcm_l16_to_wav(b"\x01\x00\xff\x7f" * 100, sample_rate=24000, channels=1)
    assert wav_bytes[:4] == b"RIFF"
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getframerate() == 24000
        assert wf.getnframes() == 200


def test_silence_detector_skips_provider_on_flat_wav(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-key")
    called = {"count": 0}
    monkeypatch.setattr(gemini_voice.requests, "post", lambda *a, **kw: called.__setitem__("count", called["count"] + 1))

    silent = _make_wav([0] * 1600)
    res = gemini_voice.transcribe_audio(silent, "audio/wav")
    assert res["empty"] is True
    assert res["reason_code"] == "EMPTY_AUDIO"
    assert res["transcript"] == ""
    assert called["count"] == 0


def test_transcribe_enforces_mime_and_8mib_limit():
    with pytest.raises(gemini_voice.VoiceProviderError) as exc_mime:
        gemini_voice.transcribe_audio(b"abc", "text/plain")
    assert exc_mime.value.status_code == 422

    too_big = b"a" * (gemini_voice.MAX_AUDIO_BYTES + 1)
    with pytest.raises(gemini_voice.VoiceProviderError) as exc_big:
        gemini_voice.transcribe_audio(too_big, "audio/webm")
    assert exc_big.value.status_code == 413


def test_synthesize_wraps_l16_and_maps_429(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-key")

    class FakeResp:
        def __init__(self, code, body):
            self.status_code = code
            self.ok = code == 200
            self._body = body

        def json(self):
            return self._body

    pcm = b"\x10\x02\xf0\xfd" * 50
    monkeypatch.setattr(
        gemini_voice.requests,
        "post",
        lambda *a, **kw: FakeResp(
            200,
            {
                "modelVersion": "gemini-3.1-flash-tts-preview",
                "candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "audio/l16;rate=24000", "data": base64.b64encode(pcm).decode()}}]}}],
                "usageMetadata": {"promptTokenCount": 20, "candidatesTokenCount": 40, "totalTokenCount": 60},
            },
        ),
    )
    res = gemini_voice.synthesize_speech("Giải thích @RequestParam?", language="vi")
    assert res["audio_bytes"][:4] == b"RIFF"
    assert res["content_type"] == "audio/wav"

    monkeypatch.setattr(gemini_voice.requests, "post", lambda *a, **kw: FakeResp(429, {}))
    with pytest.raises(gemini_voice.VoiceProviderError) as err:
        gemini_voice.synthesize_speech("Thử lại", language="vi")
    assert err.value.status_code == 429 and err.value.retryable is True


def test_internal_voice_endpoints_require_auth_and_flag(monkeypatch):
    client = TestClient(app)
    monkeypatch.setenv("EVI_INTERNAL_TOKEN", "test-tok")
    monkeypatch.setenv("EVI_ENABLED", "true")
    monkeypatch.setenv("EVI_VOICE_ENABLED", "false")

    r_unauth = client.post("/api/v1/internal/interviews/voice/speech", json={"text": "Xin chào"})
    assert r_unauth.status_code == 401

    r_off = client.post(
        "/api/v1/internal/interviews/voice/speech",
        headers={"X-Internal-Token": "test-tok"},
        json={"text": "Xin chào"},
    )
    assert r_off.status_code == 403

    monkeypatch.setenv("EVI_VOICE_ENABLED", "true")
    monkeypatch.setattr(
        gemini_voice,
        "synthesize_speech",
        lambda text, language="vi": {
            "audio_bytes": b"RIFFtest",
            "content_type": "audio/wav",
            "model_id": "gemini-3.1-flash-tts-preview",
            "latency_ms": 120,
            "token_usage": {},
        },
    )
    r_ok = client.post(
        "/api/v1/internal/interviews/voice/speech",
        headers={"X-Internal-Token": "test-tok"},
        json={"text": "Xin chào"},
    )
    assert r_ok.status_code == 200
    assert r_ok.headers["cache-control"].startswith("no-store")
    assert r_ok.content == b"RIFFtest"
