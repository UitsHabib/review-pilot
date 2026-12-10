from typing import Literal
from datetime import datetime
from uuid import UUID
from pydantic import BaseModel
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
