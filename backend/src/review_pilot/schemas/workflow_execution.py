from datetime import datetime
from uuid import UUID
from pydantic import BaseModel


class WorkflowExecutionResponse(BaseModel):
    id: UUID
    ticket_id: UUID
    workflow_id: str
    run_id: str | None
    workflow_type: str
    status: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
