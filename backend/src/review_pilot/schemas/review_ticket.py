from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, HttpUrl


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

    class Config:
        from_attributes = True
