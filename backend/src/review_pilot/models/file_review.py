import uuid
from datetime import datetime
from enum import Enum
from sqlalchemy import Column, String, Float, DateTime, Enum as SQLEnum, ForeignKey, Index
from sqlalchemy.dialects.postgresql import UUID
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
    status = Column(
        SQLEnum(FileReviewStatus),
        nullable=False,
        default=FileReviewStatus.NOT_REVIEWED,
        index=True,
    )
    risk_score = Column(Float, nullable=False, default=0.0)
    importance = Column(
        SQLEnum(FileImportance), nullable=False, default=FileImportance.MEDIUM
    )
    reviewed_at = Column(DateTime, nullable=True)

    __table_args__ = (
        Index("ix_file_reviews_ticket_id", "ticket_id"),
        Index("ix_file_reviews_status", "status"),
    )
