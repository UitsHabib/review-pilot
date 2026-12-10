from typing import Any, Literal
from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, Field
from review_pilot.schemas.pr_commit import PRCommitResponse


class ReviewTicketCreate(BaseModel):
    pr_url: str
    priority: str | None = "standard"


class ReviewTicketResponse(BaseModel):
    id: UUID
    pr_url: str
    github_pr_id: int
    repository: str
    title: str
    author: str
    status: str
    priority: str
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    description: str | None
    additions: int | None
    deletions: int | None
    head_sha: str | None
    ingestion_status: str
    ingestion_error: str | None
    analysis_status: str
    analysis_error: str | None
    analysis_summary: str | None
    analysis_areas: list[str] | None
    understanding_status: str = "not_started"
    understanding_error: str | None = None
    understanding_brief: dict[str, Any] | None = None
    saved_local_path: str | None = None

    class Config:
        from_attributes = True


class ReviewTicketDetailResponse(ReviewTicketResponse):
    commits: list[PRCommitResponse]
    files_count: int
    analysis_total: int = 0
    analysis_done: int = 0


class AnalyzeRequest(BaseModel):
    failed_only: bool = False
    provider: Literal["claude", "copilot"] = "claude"


class AnalysisLogLine(BaseModel):
    id: int
    message: str
    created_at: datetime

    class Config:
        from_attributes = True


class UnderstandRequest(BaseModel):
    provider: Literal["claude", "copilot"] = "claude"
    local_path: str | None = None
    confirmed: bool = False
    recheck: bool = False


class ExpectationInput(BaseModel):
    id: str | None = None
    text: str = Field(min_length=1, max_length=500)


class ExpectationsRequest(BaseModel):
    expectations: list[ExpectationInput] = Field(max_length=20)


class Range(BaseModel):
    start_line: int
    end_line: int


class ReviewStepResponse(BaseModel):
    id: UUID
    position: int
    title: str
    reason: str
    file_id: UUID | None
    file_path: str
    ranges: list[Range]
    note: str
    done: bool


class ReviewStepUpdate(BaseModel):
    done: bool
