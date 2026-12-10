import uuid
from enum import Enum
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import Column, String, Float, DateTime, Enum as SQLEnum, ForeignKey
from sqlalchemy import Uuid as UUID
from review_pilot.db.base import Base


def _values(enum_cls: type[Enum]) -> list[str]:
    return [m.value for m in enum_cls]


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


class FileReview(Base):
    __tablename__ = "file_reviews"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    ticket_id = Column(
        UUID(as_uuid=True),
        ForeignKey("review_tickets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    file_path = Column(String, nullable=False)
    status: Mapped[FileReviewStatus] = mapped_column(
        SQLEnum(FileReviewStatus, values_callable=_values),
        nullable=False,
        default=FileReviewStatus.NOT_REVIEWED,
        index=True,
    )
    risk_score = Column(Float, nullable=False, default=0.0)
    importance: Mapped[FileImportance] = mapped_column(
        SQLEnum(FileImportance, values_callable=_values), nullable=False, default=FileImportance.MEDIUM
    )
    reviewed_at = Column(DateTime, nullable=True)
