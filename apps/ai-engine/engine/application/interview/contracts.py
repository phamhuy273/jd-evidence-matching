"""Immutable domain contracts for Evi interview sessions and read-only tools."""

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class SessionScope:
    """Server-verified session scope bound to immutable JD revision and repository SHAs."""

    session_id: str
    mode: str
    owner_user_id: str
    organization_id: str | None
    jd_id: str
    candidate_id: str
    evaluation_id: str | None
    jd_revision: int
    snapshot_ids: tuple[str, ...]
    snapshot_repos: dict[str, tuple[str, str]]
    skills_snapshot: tuple[dict[str, Any], ...]
    selected_skill_keys: tuple[str, ...]
    index_version: str
    assessment_version: str
    status: str
    version: int
    duration_minutes: int = 10
    language: str = "vi"
    practice_mode: str = "INTERVIEW"
    active_card_id: str | None = None

    def skill_by_key(self, skill_key: str) -> dict[str, Any] | None:
        key = (skill_key or "").strip()
        if self.selected_skill_keys and key not in self.selected_skill_keys:
            return None
        for entry in self.skills_snapshot:
            if entry.get("skillKey") == key:
                return entry
        return None


@dataclass(frozen=True)
class VerifiedSource:
    """Grounded source citation verified against pinned repository SHA and code_chunks."""

    source_key: str
    source_id: str
    repo_id: str
    commit_sha: str
    chunk_id: str | None
    file_path: str
    line_start: int
    line_end: int
    content_hash: str
    snippet: str
    origin: str
    source_url: str
    truncated: bool = False
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["warnings"] = list(self.warnings)
        return payload


@dataclass(frozen=True)
class ToolResult:
    """Structured result emitted by an Evi read-only inspection tool."""

    tool: str
    status: str
    sources: list[VerifiedSource] = field(default_factory=list)
    reason_code: str | None = None
    notes: list[str] = field(default_factory=list)
    elapsed_ms: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool": self.tool,
            "status": self.status,
            "sources": [source.to_dict() for source in self.sources],
            "reason_code": self.reason_code,
            "notes": list(self.notes),
            "elapsed_ms": self.elapsed_ms,
            "metadata": dict(self.metadata),
        }
