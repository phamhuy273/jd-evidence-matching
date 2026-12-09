from datetime import datetime, timezone
from typing import Generic, List, Literal, Optional, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class StandardResponse(BaseModel, Generic[T]):
    code: int
    status: str
    message: str = "Thao tác thực hiện thành công."
    data: Optional[T] = None
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


# ===================================================================
# Extract & Filter Skills Models
# ===================================================================
class ExtractSkillsRequest(BaseModel):
    job_title: str
    raw_jd_text: str


class SkillItem(BaseModel):
    skill_name: str = Field(min_length=1, max_length=100)
    category: str = Field(min_length=1, max_length=50)
    importance: Literal["MANDATORY", "PREFERRED"] = "MANDATORY"
    original_context: str = Field(default="", max_length=1000)
    weight: float = 1.0
    alternative_group: Optional[str] = Field(default=None, max_length=80)


class FilterSkillsRequest(BaseModel):
    skills: List[SkillItem] = Field(max_length=20)
    raw_jd_text: Optional[str] = None
    reviewed: bool = False


class ExcludedSkill(BaseModel):
    skill_name: str
    reason: str


class SkillReviewWarning(ExcludedSkill):
    original_context: Optional[str] = Field(default=None, max_length=1000)


class ExtractSkillsData(BaseModel):
    extractor_fingerprint: Optional[str] = None
    skills: List[SkillItem]
    excluded_skills: List[ExcludedSkill] = Field(default_factory=list)
    review_warnings: List[SkillReviewWarning] = Field(default_factory=list)


# ===================================================================
# Task Status Model
# ===================================================================
class TaskStatusData(BaseModel):
    task_id: str
    progress_status: str  # PROCESSING, COMPLETED, FAILED
    progress_percent: int
    error: Optional[str] = None


# ===================================================================
# CV Extraction Models
# ===================================================================
class GitHubRepoItem(BaseModel):
    """Đại diện cho 1 GitHub repo tìm được từ CV."""
    url: str
    owner: str
    repo_name: str
    source: str = "text"  # "text" = tìm trong text PDF | "annotation" = link ẩn trong PDF


class CVExtractData(BaseModel):
    """Kết quả trả về sau khi phân tích file CV PDF."""
    candidate_name: Optional[str] = None
    github_repos: List[GitHubRepoItem] = []
