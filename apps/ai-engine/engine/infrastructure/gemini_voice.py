"""Gemini Voice adapter for E6 Vietnamese TTS playback and STT draft transcription."""

from array import array
import base64
import io
import logging
import os
import re
import time
from typing import Any
import wave

import requests

from engine.config import GEMINI_API_KEY

logger = logging.getLogger(__name__)

MAX_AUDIO_BYTES = 8 * 1024 * 1024
MAX_TTS_CHARS = 1200
ALLOWED_AUDIO_MIMES = {
    "audio/wav",
    "audio/x-wav",
    "audio/webm",
    "audio/ogg",
    "audio/mp4",
    "audio/mpeg",
    "audio/mp3",
}


class VoiceProviderError(Exception):
    """Typed voice error mapped cleanly to Spring/browser HTTP status codes."""

    def __init__(self, status_code: int, reason_code: str, message: str, *, retryable: bool = False):
        super().__init__(message)
        self.status_code = status_code
        self.reason_code = reason_code
        self.message = message
        self.retryable = retryable


def configured_tts_models() -> list[str]:
    raw = os.getenv("EVI_TTS_MODELS", "gemini-3.1-flash-tts-preview")
    models = [m.strip() for m in raw.split(",") if m.strip()]
    return models or ["gemini-3.1-flash-tts-preview"]


def configured_stt_models() -> list[str]:
    raw = os.getenv("EVI_STT_MODELS", "gemini-3.5-transcribe")
    models = [m.strip() for m in raw.split(",") if m.strip() and not m.strip().startswith("gemini-2.5")]
    return models or ["gemini-3.5-transcribe"]


def normalize_audio_mime(raw_mime: str | None) -> str:
    base = str(raw_mime or "").split(";")[0].strip().lower()
    if base == "audio/wave":
        return "audio/wav"
    if base == "video/webm":
        return "audio/webm"
    return base


def pcm_l16_to_wav(pcm_bytes: bytes, sample_rate: int = 24000, channels: int = 1) -> bytes:
    """Wrap raw 16-bit signed PCM frames in a standard RIFF/WAV container in memory."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(max(1, int(channels)))
        wf.setsampwidth(2)
        wf.setframerate(max(8000, int(sample_rate)))
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def _extract_rate(mime_type: str, default: int = 24000) -> int:
    m = re.search(r"rate=(\d+)", mime_type or "", flags=re.IGNORECASE)
    return int(m.group(1)) if m else default


def is_silent_wav(audio_bytes: bytes, mime_type: str) -> bool:
    """Detect zero-energy WAV clips before calling STT."""
    if normalize_audio_mime(mime_type) not in ("audio/wav", "audio/x-wav"):
        return False
    try:
        with wave.open(io.BytesIO(audio_bytes), "rb") as wf:
            if wf.getsampwidth() != 2 or wf.getnframes() == 0:
                return wf.getnframes() == 0
            frames = wf.readframes(wf.getnframes())
        samples = array("h")
        samples.frombytes(frames[: len(frames) - (len(frames) % 2)])
        if not samples:
            return True
        peak = max(abs(s) for s in samples)
        return peak < 120
    except Exception:
        return False


def _gemini_key() -> str:
    api_key = (os.getenv("GEMINI_API_KEY") or GEMINI_API_KEY or "").strip()
    if not api_key:
        raise VoiceProviderError(503, "VOICE_KEY_MISSING", "Chưa cấu hình GEMINI_API_KEY cho giọng nói.", retryable=False)
    return api_key


def _map_http_error(status: int, kind: str) -> VoiceProviderError:
    if status == 429:
        return VoiceProviderError(
            429,
            "RATE_LIMIT_EXCEEDED",
            "Dịch vụ giọng nói đang chạm giới hạn lượt gọi. Vui lòng tiếp tục bằng nhập chữ hoặc thử lại sau.",
            retryable=True,
        )
    if status in (400, 422):
        return VoiceProviderError(
            422,
            f"INVALID_{kind}_INPUT",
            "Dữ liệu đầu vào giọng nói không được nhà cung cấp chấp nhận.",
            retryable=False,
        )
    return VoiceProviderError(
        503,
        "VOICE_PROVIDER_UNAVAILABLE",
        "Dịch vụ giọng nói tạm thời gián đoạn. Bạn có thể tiếp tục trả lời bằng văn bản.",
        retryable=True,
    )


def synthesize_speech(
    text: str,
    *,
    language: str = "vi",
    timeout_seconds: float = 25.0,
) -> dict[str, Any]:
    """Synthesize approved question text into WAV audio bytes without logging or storing raw text/audio."""
    clean_text = " ".join(str(text or "").split()).strip()
    if not clean_text:
        raise VoiceProviderError(422, "EMPTY_TTS_TEXT", "Nội dung câu hỏi cần đọc không được trống.")
    if len(clean_text) > MAX_TTS_CHARS:
        clean_text = clean_text[:MAX_TTS_CHARS]

    api_key = _gemini_key()
    models = configured_tts_models()
    voice_name = os.getenv("EVI_TTS_VOICE_NAME", "Kore").strip() or "Kore"
    lang_hint = "tiếng Việt tự nhiên, phát âm chuẩn các thuật ngữ kỹ thuật tiếng Anh" if language != "en" else "clear technical English"
    prompt = (
        f"Đọc nguyên văn đúng một lần bằng giọng phỏng vấn chuyên nghiệp, {lang_hint}. "
        f"Không thêm lời chào hay giải thích ngoài câu sau:\n{clean_text}"
    )

    started = time.monotonic()
    last_err: VoiceProviderError | None = None
    for idx, model in enumerate(models):
        elapsed = time.monotonic() - started
        left = timeout_seconds - elapsed
        if left <= 1.0:
            break
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {
                    "voiceConfig": {
                        "prebuiltVoiceConfig": {"voiceName": voice_name},
                    }
                },
            },
        }
        try:
            resp = requests.post(
                url,
                headers={"x-goog-api-key": api_key},
                json=payload,
                timeout=(4.0, max(5.0, left)),
            )
            if not resp.ok:
                last_err = _map_http_error(resp.status_code, "TTS")
                logger.warning("Evi TTS model=%s status=%s", model, resp.status_code)
                if resp.status_code in (404, 429, 500, 502, 503, 504) and idx + 1 < len(models):
                    continue
                raise last_err

            data = resp.json()
            parts = ((data.get("candidates") or [{}])[0].get("content", {}).get("parts")) or []
            inline = next((p.get("inlineData") for p in parts if isinstance(p, dict) and p.get("inlineData")), None)
            if not inline or not inline.get("data"):
                last_err = VoiceProviderError(503, "EMPTY_TTS_AUDIO", "Nhà cung cấp không trả về dữ liệu âm thanh.", retryable=True)
                continue

            raw_audio = base64.b64decode(inline["data"])
            mime = str(inline.get("mimeType") or "audio/l16;rate=24000")
            if "wav" in mime.lower():
                wav_bytes = raw_audio
            else:
                wav_bytes = pcm_l16_to_wav(raw_audio, sample_rate=_extract_rate(mime, 24000), channels=1)

            usage = data.get("usageMetadata") or {}
            latency_ms = max(1, int((time.monotonic() - started) * 1000))
            return {
                "audio_bytes": wav_bytes,
                "content_type": "audio/wav",
                "model_id": data.get("modelVersion") or model,
                "latency_ms": latency_ms,
                "token_usage": {
                    "input_tokens": int(usage.get("promptTokenCount") or 0),
                    "output_tokens": int(usage.get("candidatesTokenCount") or 0),
                    "total_tokens": int(usage.get("totalTokenCount") or 0),
                },
            }
        except VoiceProviderError:
            raise
        except requests.Timeout as exc:
            last_err = VoiceProviderError(503, "VOICE_TIMEOUT", "Hết thời gian chờ tổng hợp giọng nói.", retryable=True)
            logger.warning("Evi TTS timeout model=%s: %s", model, type(exc).__name__)
        except requests.RequestException as exc:
            last_err = VoiceProviderError(503, "VOICE_NETWORK_ERROR", "Lỗi kết nối dịch vụ giọng nói.", retryable=True)
            logger.warning("Evi TTS network error model=%s: %s", model, type(exc).__name__)

    raise last_err or VoiceProviderError(503, "VOICE_PROVIDER_UNAVAILABLE", "Dịch vụ giọng nói chưa sẵn sàng.", retryable=True)


def transcribe_audio(
    audio_bytes: bytes,
    mime_type: str,
    *,
    language: str = "vi",
    timeout_seconds: float = 25.0,
) -> dict[str, Any]:
    """Transcribe candidate/HR audio bytes to a draft text string in memory (never log raw text/audio)."""
    if not audio_bytes:
        raise VoiceProviderError(422, "EMPTY_AUDIO", "Tệp âm thanh trống. Hãy thu âm lại hoặc chuyển sang gõ chữ.")
    if len(audio_bytes) > MAX_AUDIO_BYTES:
        raise VoiceProviderError(413, "PAYLOAD_TOO_LARGE", "Đoạn âm thanh vượt quá giới hạn 8 MiB mỗi lượt.")

    norm_mime = normalize_audio_mime(mime_type)
    if norm_mime not in ALLOWED_AUDIO_MIMES:
        raise VoiceProviderError(422, "UNSUPPORTED_AUDIO_FORMAT", f"Định dạng âm thanh không được hỗ trợ ({norm_mime or 'unknown'}).")

    started = time.monotonic()
    if is_silent_wav(audio_bytes, norm_mime):
        return {
            "transcript": "",
            "empty": True,
            "reason_code": "EMPTY_AUDIO",
            "model_id": "silence-detector",
            "latency_ms": max(1, int((time.monotonic() - started) * 1000)),
            "token_usage": {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0},
        }

    api_key = _gemini_key()
    models = configured_stt_models()
    b64_audio = base64.b64encode(audio_bytes).decode("ascii")
    prompt = (
        "Hãy chép lại nguyên văn lời nói trong đoạn âm thanh bằng tiếng Việt "
        "(hoặc tiếng Anh nếu người nói dùng tiếng Anh). "
        "Giữ nguyên chính xác tên class, hàm, annotation, từ khóa kỹ thuật (ví dụ @RequestParam, JwtService, signWith, PostgreSQL, NestJS, BGE-M3). "
        "Chỉ trả về phần lời nói đã chép lại, không giải thích. Nếu chỉ có im lặng hoặc tạp âm không rõ lời, trả về chuỗi rỗng."
    )
    if language == "en":
        prompt = (
            "Transcribe the speech verbatim in English while preserving technical identifiers cleanly. "
            "Return only the transcribed speech, or an empty string if silent/unintelligible."
        )

    last_err: VoiceProviderError | None = None
    for idx, model in enumerate(models):
        elapsed = time.monotonic() - started
        left = timeout_seconds - elapsed
        if left <= 1.0:
            break
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": prompt},
                        {"inlineData": {"mimeType": norm_mime, "data": b64_audio}},
                    ]
                }
            ],
            "generationConfig": {"temperature": 0.0},
        }
        try:
            resp = requests.post(
                url,
                headers={"x-goog-api-key": api_key},
                json=payload,
                timeout=(4.0, max(5.0, left)),
            )
            if not resp.ok:
                last_err = _map_http_error(resp.status_code, "STT")
                logger.warning("Evi STT model=%s status=%s", model, resp.status_code)
                if resp.status_code in (404, 429, 500, 502, 503, 504) and idx + 1 < len(models):
                    continue
                raise last_err

            data = resp.json()
            parts = ((data.get("candidates") or [{}])[0].get("content", {}).get("parts")) or []
            raw_text = "".join(p.get("text", "") for p in parts if isinstance(p, dict) and not p.get("thought"))
            transcript = " ".join(raw_text.split()).strip()
            usage = data.get("usageMetadata") or {}
            latency_ms = max(1, int((time.monotonic() - started) * 1000))
            return {
                "transcript": transcript,
                "empty": not bool(transcript),
                "reason_code": None if transcript else "EMPTY_AUDIO",
                "model_id": data.get("modelVersion") or model,
                "latency_ms": latency_ms,
                "token_usage": {
                    "input_tokens": int(usage.get("promptTokenCount") or 0),
                    "output_tokens": int(usage.get("candidatesTokenCount") or 0),
                    "total_tokens": int(usage.get("totalTokenCount") or 0),
                },
            }
        except VoiceProviderError:
            raise
        except requests.Timeout as exc:
            last_err = VoiceProviderError(503, "VOICE_TIMEOUT", "Hết thời gian chép lời. Hãy thử lại hoặc gõ văn bản.", retryable=True)
            logger.warning("Evi STT timeout model=%s: %s", model, type(exc).__name__)
        except requests.RequestException as exc:
            last_err = VoiceProviderError(503, "VOICE_NETWORK_ERROR", "Lỗi kết nối dịch vụ chép lời.", retryable=True)
            logger.warning("Evi STT network error model=%s: %s", model, type(exc).__name__)

    raise last_err or VoiceProviderError(503, "VOICE_PROVIDER_UNAVAILABLE", "Dịch vụ chép lời chưa sẵn sàng.", retryable=True)
