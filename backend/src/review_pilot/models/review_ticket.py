import uuid
from datetime import datetime
from enum import Enum
from sqlalchemy import Column, String, Integer, DateTime, Enum as SQLEnum, Index
from sqlalchemy.dialects.postgresql import UUID
from review_pilot.db.base import Base


class ReviewTicketStatus(str, Enum):
    NOT_STARTED = "not-started"
    UNDERSTANDING = "understanding"
    REVIEWING = "reviewing"
    WAITING = "waiting"
    COMPLETED = "completed"


class ReviewTicketPriority(str, Enum):
    URGENT = "urgent"
    HIGH = "high"
    STANDARD = "standard"
    LOW = "low"


class ReviewTicket(Base):
    __tablename__ = "review_tickets"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    pr_url = Column(String, nullable=False, index=True)
    github_pr_id = Column(Integer, nullable=False)
    repository = Column(String, nullable=False)
    title = Column(String, nullable=False)
    author = Column(String, nullable=False)
    status = Column(
        SQLEnum(ReviewTicketStatus),
        nullable=False,
        default=ReviewTicketStatus.NOT_STARTED,
        index=True,
    )
    priority = Column(
        SQLEnum(ReviewTicketPriority),
        nullable=False,
        default=ReviewTicketPriority.STANDARD,
    )
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)

    __table_args__ = (
        Index("ix_review_tickets_pr_url", "pr_url"),
        Index("ix_review_tickets_status", "status"),
    )
