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

    class Config:
        from_attributes = True


class ReviewTicketDetailResponse(ReviewTicketResponse):
    commits: list[PRCommitResponse]
    files_count: int
