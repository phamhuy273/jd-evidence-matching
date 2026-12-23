"""Gemini JSON adapter for Evi Agent turns with remaining-budget timeouts and schema repair."""

import json
import logging
import os
import time
from typing import Any

import requests

from engine.config import GEMINI_API_KEY

logger = logging.getLogger(__name__)


def configured_agent_models() -> list[str]:
    """Use verified 3.x models from E0; never silently fall back to 404-deprecated 2.5 models."""
    raw = os.getenv("EVI_AGENT_MODELS", "gemini-3.1-flash-lite,gemini-3.5-flash-lite")
    models = [m.strip() for m in raw.split(",") if m.strip() and not m.strip().startswith("gemini-2.5")]
    return models or ["gemini-3.1-flash-lite", "gemini-3.5-flash-lite"]


AGENT_DECISION_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["action"],
    "properties": {
        "action": {
            "type": "string",
            "enum": ["call_tool", "finish", "ask_clarification"],
        },
        "tool": {
            "type": "string",
            "enum": ["read_evidence", "find_symbol", "read_context", "search_code"],
        },
        "source_key": {"type": "string"},
        "symbol_name": {"type": "string"},
        "skill_key": {"type": "string"},
        "query": {"type": "string"},
        "cards": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["skill_key", "question", "evidence_level", "source_keys"],
                "properties": {
                    "skill_key": {"type": "string"},
                    "question": {"type": "string"},
                    "purpose": {"type": "string"},
                    "evidence_level": {
                        "type": "string",
                        "enum": ["intent_match", "technology_only", "none"],
                    },
                    "source_keys": {"type": "array", "items": {"type": "string"}},
                    "limitations": {"type": "string"},
                    "minutes": {"type": "integer"},
                    "listening_points": {"type": "array", "items": {"type": "string"}},
                    "follow_up_hint": {"type": "string"},
                    "criteria": {
                        "type": "object",
                        "properties": {
                            "question_kind": {
                                "type": "string",
                                "enum": ["EXPLAIN", "PREDICT", "DEBUG", "TRADEOFF", "CONCEPTUAL"],
                            },
                            "concepts": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "concept_id": {"type": "string"},
                                        "title": {"type": "string"},
                                        "expected_core_points": {"type": "array", "items": {"type": "string"}},
                                        "accepted_equivalents": {"type": "array", "items": {"type": "string"}},
                                        "misconception_signals": {"type": "array", "items": {"type": "string"}},
                                        "clarify_prompt": {"type": "string"},
                                        "knowledge_basis": {
                                            "type": "string",
                                            "enum": ["OBSERVED_CODE", "CURATED_CORE", "HYPOTHETICAL"],
                                        },
                                    },
                                },
                            },
                        },
                    },
                },
            },
        },
        "concept_observations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "concept_id": {"type": "string"},
                    "same_contradiction": {"type": "boolean"},
                    "proposed_level": {
                        "type": "string",
                        "enum": ["UNDERSTOOD", "PARTIAL", "MISCONCEPTION", "INSUFFICIENT"],
                    },
                    "answer_evidence": {"type": "string"},
                    "correct_part": {"type": "string"},
                    "missing_part": {"type": "string"},
                    "contradiction": {"type": "string"},
                    "clarify_question": {"type": "string"},
                    "source_keys": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
        "feedback": {
            "type": "object",
            "properties": {
                "clear_points": {"type": "array", "items": {"type": "string"}},
                "code_verified": {"type": "array", "items": {"type": "string"}},
                "gaps": {"type": "array", "items": {"type": "string"}},
                "practice_tip": {"type": "string"},
                "source_keys": {"type": "array", "items": {"type": "string"}},
            },
        },
        "hint": {
            "type": "object",
            "properties": {
                "hint_text": {"type": "string"},
                "source_keys": {"type": "array", "items": {"type": "string"}},
            },
        },
        "summary": {
            "type": "object",
            "properties": {
                "headline": {"type": "string"},
                "items": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "skill_name": {"type": "string"},
                            "status_label": {"type": "string"},
                            "takeaway": {"type": "string"},
                            "next_step": {"type": "string"},
                            "source_keys": {"type": "array", "items": {"type": "string"}},
                        },
                    },
                },
                "unverified_notes": {"type": "array", "items": {"type": "string"}},
            },
        },
    },
}

FINISH_ONLY_SCHEMA: dict[str, Any] = {
    **AGENT_DECISION_SCHEMA,
    "properties": {
        **AGENT_DECISION_SCHEMA["properties"],
        "action": {
            "type": "string",
            "enum": ["finish", "ask_clarification"],
        },
    },
}


def _extract_json_text(response_json: dict[str, Any]) -> str:
    candidates = response_json.get("candidates") or []
    if not candidates:
        raise ValueError("Gemini trả về rỗng (không có candidates).")
    parts = candidates[0].get("content", {}).get("parts") or []
    return "".join(part.get("text", "") for part in parts if not part.get("thought"))


class AgentProviderError(RuntimeError):
    """Structured error carrying normalized Evi reason code (never raw user text)."""

    def __init__(self, reason_code: str, message: str, *, attempts: int = 1):
        super().__init__(message)
        self.reason_code = reason_code
        self.attempts = attempts


def generate_agent_json(
    prompt: str,
    schema: dict[str, Any],
    remaining_seconds: float,
    validate,
    *,
    max_attempts: int = 2,
    first_seconds: float = 14.0,
) -> tuple[Any, dict[str, Any]]:
    """Call Gemini JSON API bounded by remaining_seconds with JSON repair within turn budget."""
    api_key = (os.getenv("GEMINI_API_KEY") or GEMINI_API_KEY).strip()
    if not api_key:
        raise AgentProviderError("PROVIDER_ERROR", "Chưa cấu hình GEMINI_API_KEY.", attempts=0)

    models = configured_agent_models()
    headers = {"x-goog-api-key": api_key}
    config = {
        "responseMimeType": "application/json",
        "responseJsonSchema": schema,
        "temperature": 0.2,
    }

    started = time.monotonic()
    last_error: Exception | None = None
    last_reason = "PROVIDER_ERROR"
    model_index = 0
    total_input = 0
    total_output = 0
    attempts_allowed = max(1, min(2, int(max_attempts)))
    attempts_used = 0

    for attempt in range(attempts_allowed):
        elapsed = time.monotonic() - started
        left = remaining_seconds - elapsed
        if left <= 1.0:
            last_reason = "TIME_BUDGET_EXCEEDED"
            break
        attempts_used = attempt + 1
        # A stalled first call should leave the waiting student enough time for the second model.
        read_timeout = max(3.0, min(first_seconds if attempt == 0 and attempts_allowed > 1 else 14.0, left - 0.3))
        model = models[model_index]
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        instruction = (
            prompt
            if attempt == 0
            else prompt
            + "\nLần trước JSON bị lỗi hoặc thiếu trường bắt buộc. Hãy trả đúng JSON theo schema, chỉ chọn action và source_key hợp lệ."
        )
        payload = {
            "contents": [{"parts": [{"text": instruction}]}],
            "generationConfig": config,
        }
        try:
            response = requests.post(url, headers=headers, json=payload, timeout=(4.0, read_timeout))
            if response.ok:
                body = response.json()
                usage = body.get("usageMetadata") or {}
                total_input += int(usage.get("promptTokenCount") or 0)
                total_output += int(usage.get("candidatesTokenCount") or 0)
                raw_text = _extract_json_text(body)
                parsed = validate(json.loads(raw_text))
                return parsed, {
                    "model": body.get("modelVersion") or model,
                    "input_tokens": total_input,
                    "output_tokens": total_output,
                    "attempts": attempts_used,
                }
            last_error = RuntimeError(f"Gemini HTTP {response.status_code}")
            last_reason = "RATE_LIMITED_429" if response.status_code == 429 else "PROVIDER_ERROR"
            if response.status_code in (404, 429, 500, 502, 503, 504):
                model_index = min(model_index + 1, len(models) - 1)
                # An overloaded provider answers at once; a short pause gives the second model a chance.
                if attempt + 1 < attempts_allowed and remaining_seconds - (time.monotonic() - started) > 6:
                    time.sleep(1.2)
            else:
                raise AgentProviderError(last_reason, f"Gemini HTTP {response.status_code}", attempts=attempts_used)
        except AgentProviderError:
            raise
        except (ValueError, TypeError, KeyError, IndexError) as exc:
            last_error = exc
            last_reason = "INVALID_JSON"
            logger.warning("Evi agent Gemini JSON attempt %d failed (model=%s): %s", attempt + 1, model, exc)
        except requests.RequestException as exc:
            last_error = exc
            last_reason = "TIME_BUDGET_EXCEEDED" if "timeout" in str(exc).lower() else "PROVIDER_ERROR"
            logger.warning("Evi agent Gemini request attempt %d failed (model=%s): %s", attempt + 1, model, exc)
            if attempt == 0:
                model_index = min(model_index + 1, len(models) - 1)

    raise AgentProviderError(last_reason, f"Gemini agent chưa trả kết quả hợp lệ: {last_error}", attempts=attempts_used)
