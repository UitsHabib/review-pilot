from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class CommentCreate(BaseModel):
    file_path: str
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)
    body: str = Field(min_length=1)

    @model_validator(mode="after")
    def _ordered(self) -> "CommentCreate":
        if self.end_line < self.start_line:
            raise ValueError("end_line must not be before start_line")
        if not self.body.strip():
            raise ValueError("body must not be blank")
        return self


class CommentUpdate(BaseModel):
    body: str = Field(min_length=1)


class CommentResponse(BaseModel):
    id: UUID
    file_path: str
    start_line: int
    end_line: int
    body: str
    created_at: datetime
    posted_at: datetime | None
    github_url: str | None

    model_config = {"from_attributes": True}


class SubmitReviewRequest(BaseModel):
    event: Literal["REQUEST_CHANGES", "COMMENT", "APPROVE"] = "REQUEST_CHANGES"
    summary: str = ""
    confirmed: bool = False


class SubmitReviewResponse(BaseModel):
    review_url: str | None
    posted: int
