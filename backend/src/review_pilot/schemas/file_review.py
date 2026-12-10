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

    class Config:
        from_attributes = True
