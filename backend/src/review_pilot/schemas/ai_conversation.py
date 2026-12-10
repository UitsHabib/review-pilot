from datetime import datetime
from uuid import UUID
from pydantic import BaseModel


class AIConversationResponse(BaseModel):
    id: UUID
    ticket_id: UUID
    file_id: UUID | None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
