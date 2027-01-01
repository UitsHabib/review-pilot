from typing import Annotated, Any, Literal
from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, Field
from review_pilot.schemas.pr_commit import PRCommitResponse


Priority = Literal["P0", "P1", "P2", "P3", "P4"]
ProviderKey = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,47}$")]


class ReviewTicketCreate(BaseModel):
    pr_url: str
    priority: Priority = "P2"


class ReviewTicketUpdate(BaseModel):
    priority: Priority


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
    analysis_head_sha: str | None = None
    understanding_head_sha: str | None = None
    findings_head_sha: str | None = None
    ingestion_status: str
    ingestion_error: str | None
    analysis_status: str
    analysis_error: str | None
    analysis_summary: str | None
    analysis_areas: list[str] | None
    understanding_status: str = "not_started"
    understanding_error: str | None = None
    understanding_brief: dict[str, Any] | None = None
    findings_status: str = "not_started"
    findings_error: str | None = None
    findings_mode: str | None = None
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
    provider: ProviderKey = "claude"


class AnalysisLogLine(BaseModel):
    id: int
    message: str
    created_at: datetime

    class Config:
        from_attributes = True


class UnderstandRequest(BaseModel):
    provider: ProviderKey = "claude"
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


class FindingsRequest(BaseModel):
    provider: ProviderKey = "claude"
    local_path: str | None = None
    mode: Literal["per_file", "grouped"] = "grouped"
    confirmed: bool = False


class FindingResponse(BaseModel):
    id: UUID
    position: int
    severity: str
    category: str
    title: str
    description: str
    suggestion: str
    file_id: UUID | None
    file_path: str
    start_line: int
    end_line: int
    done: bool
    dismissed: bool


class FindingUpdate(BaseModel):
    done: bool | None = None
    dismissed: bool | None = None


class AIUsageCall(BaseModel):
    id: int
    stage: Literal["summary", "file", "understanding", "review"]
    label: str | None
    provider: str
    model: str | None
    cost_usd: float | None
    aic: float | None
    premium_requests: float | None
    input_tokens: int | None
    output_tokens: int | None
    cache_read_tokens: int | None
    cache_write_tokens: int | None
    source: str
    created_at: datetime

    class Config:
        from_attributes = True


class AIUsageTotals(BaseModel):
    calls: int
    cost_usd: float | None
    aic: float | None
    premium_requests: float | None
    input_tokens: int | None
    output_tokens: int | None


class AIUsageResponse(BaseModel):
    claude: AIUsageTotals
    copilot: AIUsageTotals
    incomplete: bool
    calls: list[AIUsageCall]


class AIUsageSummary(BaseModel):
    claude: AIUsageTotals
    copilot: AIUsageTotals
    incomplete: bool


class ReviewTicketListItem(ReviewTicketResponse):
    usage: AIUsageSummary
