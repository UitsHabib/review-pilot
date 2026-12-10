import uuid
from datetime import datetime
from enum import Enum
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    Enum as SQLEnum,
)
from sqlalchemy import Uuid as UUID
from review_pilot.db.base import Base


class FileReviewStatus(str, Enum):
    NOT_REVIEWED = "not-reviewed"
    REVIEWED = "reviewed"
    NEEDS_ATTENTION = "needs-attention"
    SKIPPED = "skipped"


class FileImportance(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class FileAnalysisStatus(str, Enum):
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"


class ChangeType(str, Enum):
    ADDED = "added"
    MODIFIED = "modified"
    REMOVED = "removed"
    RENAMED = "renamed"


def _enum_values(enum_cls: type[Enum]) -> list[str]:
    return [member.value for member in enum_cls]


class FileReview(Base):
    __tablename__ = "file_reviews"
    __table_args__ = (
        UniqueConstraint("ticket_id", "file_path", name="uq_file_reviews_ticket_path"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    ticket_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("review_tickets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    file_path: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[FileReviewStatus] = mapped_column(
        SQLEnum(FileReviewStatus, values_callable=_enum_values),
        nullable=False,
        default=FileReviewStatus.NOT_REVIEWED,
        index=True,
    )
    risk_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    importance: Mapped[FileImportance] = mapped_column(
        SQLEnum(FileImportance, values_callable=_enum_values),
        nullable=False,
        default=FileImportance.MEDIUM,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    change_type: Mapped[ChangeType] = mapped_column(
        SQLEnum(ChangeType, values_callable=_enum_values),
        nullable=False,
        default=ChangeType.MODIFIED,
        server_default=ChangeType.MODIFIED.value,
    )
    additions: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    deletions: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    previous_path: Mapped[str | None] = mapped_column(String, nullable=True)
    diff: Mapped[str | None] = mapped_column(Text, nullable=True)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    role: Mapped[str | None] = mapped_column(Text, nullable=True)
    contribution: Mapped[str | None] = mapped_column(Text, nullable=True)
    analysis_status: Mapped[FileAnalysisStatus] = mapped_column(
        SQLEnum(FileAnalysisStatus, values_callable=_enum_values),
        nullable=False,
        default=FileAnalysisStatus.PENDING,
        server_default=FileAnalysisStatus.PENDING.value,
    )
    analysis_error: Mapped[str | None] = mapped_column(String, nullable=True)
    diff_truncated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
