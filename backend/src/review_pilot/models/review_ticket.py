import uuid
from datetime import datetime
from enum import Enum
from typing import Any
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import JSON, String, Integer, DateTime, Text, Enum as SQLEnum
from sqlalchemy import Uuid as UUID
from review_pilot.db.base import Base


class ReviewTicketStatus(str, Enum):
    NOT_STARTED = "not-started"
    UNDERSTANDING = "understanding"
    REVIEWING = "reviewing"
    WAITING = "waiting"
    COMPLETED = "completed"


class ReviewTicketPriority(str, Enum):
    P0 = "P0"
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"
    P4 = "P4"


class IngestionStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class AnalysisStatus(str, Enum):
    NOT_STARTED = "not_started"
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"


def _enum_values(enum_cls: type[Enum]) -> list[str]:
    return [member.value for member in enum_cls]


class ReviewTicket(Base):
    __tablename__ = "review_tickets"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    pr_url: Mapped[str] = mapped_column(String, nullable=False, index=True)
    github_pr_id: Mapped[int] = mapped_column(Integer, nullable=False)
    repository: Mapped[str] = mapped_column(String, nullable=False)
    title: Mapped[str] = mapped_column(String, nullable=False)
    author: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[ReviewTicketStatus] = mapped_column(
        SQLEnum(ReviewTicketStatus, values_callable=_enum_values),
        nullable=False,
        default=ReviewTicketStatus.NOT_STARTED,
        index=True,
    )
    priority: Mapped[ReviewTicketPriority] = mapped_column(
        SQLEnum(
            ReviewTicketPriority,
            values_callable=_enum_values,
            native_enum=False,
            length=2,
            create_constraint=False,
        ),
        nullable=False,
        default=ReviewTicketPriority.P2,
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    additions: Mapped[int | None] = mapped_column(Integer, nullable=True)
    deletions: Mapped[int | None] = mapped_column(Integer, nullable=True)
    head_sha: Mapped[str | None] = mapped_column(String, nullable=True)
    # PR head each analysis ran against; differs from head_sha once the PR moves on.
    analysis_head_sha: Mapped[str | None] = mapped_column(String, nullable=True)
    understanding_head_sha: Mapped[str | None] = mapped_column(String, nullable=True)
    findings_head_sha: Mapped[str | None] = mapped_column(String, nullable=True)
    ingestion_status: Mapped[IngestionStatus] = mapped_column(
        SQLEnum(IngestionStatus, values_callable=_enum_values),
        nullable=False,
        default=IngestionStatus.PENDING,
        server_default=IngestionStatus.PENDING.value,
    )
    ingestion_error: Mapped[str | None] = mapped_column(String, nullable=True)
    analysis_status: Mapped[AnalysisStatus] = mapped_column(
        SQLEnum(AnalysisStatus, values_callable=_enum_values),
        nullable=False,
        default=AnalysisStatus.NOT_STARTED,
        server_default=AnalysisStatus.NOT_STARTED.value,
    )
    analysis_error: Mapped[str | None] = mapped_column(String, nullable=True)
    analysis_workflow_id: Mapped[str | None] = mapped_column(String, nullable=True)
    analysis_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    analysis_areas: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    understanding_status: Mapped[AnalysisStatus] = mapped_column(
        SQLEnum(AnalysisStatus, values_callable=_enum_values),
        nullable=False,
        default=AnalysisStatus.NOT_STARTED,
        server_default=AnalysisStatus.NOT_STARTED.value,
    )
    understanding_error: Mapped[str | None] = mapped_column(String, nullable=True)
    understanding_workflow_id: Mapped[str | None] = mapped_column(String, nullable=True)
    understanding_brief: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    findings_status: Mapped[AnalysisStatus] = mapped_column(
        SQLEnum(AnalysisStatus, values_callable=_enum_values),
        nullable=False,
        default=AnalysisStatus.NOT_STARTED,
        server_default=AnalysisStatus.NOT_STARTED.value,
    )
    findings_error: Mapped[str | None] = mapped_column(String, nullable=True)
    findings_workflow_id: Mapped[str | None] = mapped_column(String, nullable=True)
    findings_mode: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
