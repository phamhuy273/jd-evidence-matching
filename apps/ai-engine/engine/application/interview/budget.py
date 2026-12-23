"""Turn execution budgets, duplicate tool-call prevention, and telemetry helpers."""

from dataclasses import dataclass, field
import os
import time


@dataclass
class TurnBudget:
    """Enforces per-turn caps on model calls, tool calls, input tokens, and wall-clock time."""

    max_model_calls: int
    max_tool_calls: int
    max_input_tokens: int
    max_seconds: float
    started_monotonic: float = field(default_factory=time.monotonic)
    model_calls: int = 0
    tool_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    seen_tool_calls: set[tuple[str, tuple[tuple[str, str], ...]]] = field(default_factory=set)

    @classmethod
    def for_kind(cls, kind: str, *, skill_count: int = 0) -> "TurnBudget":
        normalized = (kind or "").strip().upper()
        if normalized == "PREPARE":
            tool_cap = max(6, int(skill_count) + 3)
            return cls(
                # Room for a tool round and one repair of the cards that are still missing.
                max_model_calls=5,
                max_tool_calls=tool_cap,
                max_input_tokens=48000,
                max_seconds=float(os.getenv("EVI_PREPARE_TIMEOUT_SECONDS", "90")),
            )
        if normalized == "FINISH":
            return cls(
                max_model_calls=1,
                max_tool_calls=0,
                max_input_tokens=12000,
                max_seconds=float(os.getenv("EVI_FINISH_TIMEOUT_SECONDS", "15")),
            )
        return cls(
            max_model_calls=4,
            max_tool_calls=2,
            max_input_tokens=24000,
            max_seconds=float(os.getenv("EVI_TURN_TIMEOUT_SECONDS", "45")),
        )

    def elapsed_ms(self) -> int:
        return max(0, int((time.monotonic() - self.started_monotonic) * 1000))

    def remaining_seconds(self) -> float:
        return max(0.0, self.max_seconds - (time.monotonic() - self.started_monotonic))

    def can_call_model(self) -> tuple[bool, str | None]:
        if self.model_calls >= self.max_model_calls:
            return False, "MODEL_BUDGET_EXCEEDED"
        if self.input_tokens >= self.max_input_tokens:
            return False, "TOKEN_BUDGET_EXCEEDED"
        if self.remaining_seconds() <= 0.5:
            return False, "TIME_BUDGET_EXCEEDED"
        return True, None

    @staticmethod
    def _call_key(tool: str, args: dict) -> tuple[str, tuple[tuple[str, str], ...]]:
        clean = tuple(sorted((str(k), str(v)) for k, v in args.items() if v is not None and str(v) != ""))
        return (tool.strip(), clean)

    def can_call_tool(self, tool: str, args: dict) -> tuple[bool, str | None]:
        if self.tool_calls >= self.max_tool_calls:
            return False, "TOOL_BUDGET_EXCEEDED"
        if self.remaining_seconds() <= 0.25:
            return False, "TIME_BUDGET_EXCEEDED"
        key = self._call_key(tool, args)
        if key in self.seen_tool_calls:
            return False, "DUPLICATE_TOOL_CALL"
        return True, None

    def record_model_usage(self, usage: dict | None) -> None:
        if usage and isinstance(usage, dict) and usage.get("attempts") is not None:
            self.model_calls += max(1, int(usage["attempts"]))
        else:
            self.model_calls += 1
        if usage:
            self.input_tokens += int(usage.get("input_tokens") or 0)
            self.output_tokens += int(usage.get("output_tokens") or 0)

    def record_tool_call(self, tool: str, args: dict) -> None:
        self.tool_calls += 1
        self.seen_tool_calls.add(self._call_key(tool, args))

    def timing_dict(self) -> dict:
        return {
            "elapsed_ms": self.elapsed_ms(),
            "model_calls": self.model_calls,
            "tool_calls": self.tool_calls,
        }

    def token_usage_dict(self) -> dict:
        return {
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "total_tokens": self.input_tokens + self.output_tokens,
        }
