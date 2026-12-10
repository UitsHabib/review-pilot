from uuid import UUID
from pydantic import BaseModel, ConfigDict


class PRCommitResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    sha: str
    message: str
    author: str
