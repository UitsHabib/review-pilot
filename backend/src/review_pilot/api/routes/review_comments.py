from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from review_pilot.api.routes.review_tickets import _get_ticket_or_404
from review_pilot.db.session import get_db
from review_pilot.models import ReviewComment
from review_pilot.schemas import (
    CommentCreate,
    CommentResponse,
    CommentUpdate,
    SubmitReviewRequest,
    SubmitReviewResponse,
)
from review_pilot.services.github_review import (
    GitHubReviewError,
    ReviewLineComment,
    submit_review,
)
from review_pilot.workflows.activities.github_service import parse_github_pr_url

router = APIRouter(prefix="/review-tickets", tags=["review-comments"])


async def _get_comment_or_404(db: AsyncSession, ticket_id: UUID, comment_id: UUID) -> ReviewComment:
    comment = await db.get(ReviewComment, comment_id)
    if comment is None or comment.ticket_id != ticket_id:
        raise HTTPException(status_code=404, detail="Comment not found")
    return comment


@router.get("/{ticket_id}/comments", response_model=list[CommentResponse])
async def list_comments(ticket_id: UUID, db: AsyncSession = Depends(get_db)) -> list[ReviewComment]:
    await _get_ticket_or_404(db, ticket_id)
    result = await db.execute(
        select(ReviewComment)
        .where(ReviewComment.ticket_id == ticket_id)
        .order_by(ReviewComment.file_path, ReviewComment.start_line, ReviewComment.created_at)
    )
    return list(result.scalars())


@router.post("/{ticket_id}/comments", response_model=CommentResponse, status_code=201)
async def create_comment(
    ticket_id: UUID, request: CommentCreate, db: AsyncSession = Depends(get_db)
) -> ReviewComment:
    await _get_ticket_or_404(db, ticket_id)
    comment = ReviewComment(ticket_id=ticket_id, **request.model_dump())
    db.add(comment)
    await db.commit()
    await db.refresh(comment)
    return comment


@router.patch("/{ticket_id}/comments/{comment_id}", response_model=CommentResponse)
async def update_comment(
    ticket_id: UUID, comment_id: UUID, request: CommentUpdate, db: AsyncSession = Depends(get_db)
) -> ReviewComment:
    comment = await _get_comment_or_404(db, ticket_id, comment_id)
    if comment.posted_at is not None:
        raise HTTPException(status_code=409, detail="Comment was already posted to GitHub")
    if not request.body.strip():
        raise HTTPException(status_code=422, detail="Comment cannot be empty")
    comment.body = request.body
    await db.commit()
    await db.refresh(comment)
    return comment


@router.delete("/{ticket_id}/comments/{comment_id}", status_code=204)
async def delete_comment(
    ticket_id: UUID, comment_id: UUID, db: AsyncSession = Depends(get_db)
) -> None:
    comment = await _get_comment_or_404(db, ticket_id, comment_id)
    if comment.posted_at is not None:
        raise HTTPException(status_code=409, detail="Comment was already posted to GitHub")
    await db.delete(comment)
    await db.commit()


@router.post("/{ticket_id}/review/submit", response_model=SubmitReviewResponse)
async def submit_pr_review(
    ticket_id: UUID, request: SubmitReviewRequest, db: AsyncSession = Depends(get_db)
) -> SubmitReviewResponse:
    """Post every pending comment to the GitHub PR as a single review."""
    if not request.confirmed:
        raise HTTPException(status_code=409, detail="Review must be confirmed before it is posted")
    ticket = await _get_ticket_or_404(db, ticket_id)
    result = await db.execute(
        select(ReviewComment)
        .where(ReviewComment.ticket_id == ticket_id, ReviewComment.posted_at.is_(None))
        .order_by(ReviewComment.file_path, ReviewComment.start_line, ReviewComment.created_at)
    )
    pending = list(result.scalars())
    if not pending and not request.summary.strip():
        raise HTTPException(status_code=400, detail="Add a comment or a summary before submitting")

    repository, number = parse_github_pr_url(ticket.pr_url)
    try:
        review_url = await submit_review(
            repository,
            number,
            ticket.head_sha,
            request.event,
            request.summary,
            [ReviewLineComment(c.file_path, c.start_line, c.end_line, c.body) for c in pending],
        )
    except GitHubReviewError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    now = datetime.utcnow()
    for comment in pending:
        comment.posted_at = now
        comment.github_url = review_url
    await db.commit()
    return SubmitReviewResponse(review_url=review_url, posted=len(pending))
