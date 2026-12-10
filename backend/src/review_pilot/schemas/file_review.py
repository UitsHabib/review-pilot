from datetime import datetime
from uuid import UUID
from pydantic import BaseModel


class FileReviewResponse(BaseModel):
    id: UUID
    ticket_id: UUID
    file_path: str
    status: str
    risk_score: float
    importance: str
    reviewed_at: datetime | None
    change_type: str
    additions: int
    deletions: int
    previous_path: str | None
    diff_truncated: bool
    rationale: str | None
    role: str | None = None
    contribution: str | None = None
    analysis_status: str
    analysis_error: str | None

    class Config:
        from_attributes = True


class FileDiffResponse(BaseModel):
    file_id: UUID
    file_path: str
    diff: str | None
    diff_truncated: bool
