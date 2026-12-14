import uuid
from typing import Any
from uuid import UUID
from sqlalchemy import delete, insert, select
from sqlalchemy.ext.asyncio import AsyncSession
from review_pilot.models import FileAnalysisStatus, FileImportance, FileReview, FileReviewStatus
from review_pilot.repositories.base_repository import BaseRepository

_UPDATABLE_FIELDS = (
    "change_type",
    "additions",
    "deletions",
    "previous_path",
    "diff",
    "diff_truncated",
)

_IMPORTANCE_RANK = {
    FileImportance.CRITICAL: 0,
    FileImportance.HIGH: 1,
    FileImportance.MEDIUM: 2,
    FileImportance.LOW: 3,
}


class FileReviewRepository(BaseRepository[FileReview]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(FileReview, session)

    async def get_all_by_ticket(
        self, ticket_id: UUID, sort: str = "path"
    ) -> list[FileReview]:
        """Files of a ticket ordered by `sort`: path, risk (high first) or importance."""
        result = await self.session.execute(
            select(FileReview)
            .where(FileReview.ticket_id == ticket_id)
            .order_by(FileReview.file_path)
        )
        files = list(result.scalars().all())
        if sort == "risk":
            files.sort(key=lambda f: -f.risk_score)
        elif sort == "importance":
            files.sort(key=lambda f: (_IMPORTANCE_RANK[f.importance], -f.risk_score))
        return files

    async def get_by_ticket_and_path(
        self, ticket_id: UUID, file_path: str
    ) -> FileReview | None:
        result = await self.session.execute(
            select(FileReview).where(
                FileReview.ticket_id == ticket_id,
                FileReview.file_path == file_path,
            )
        )
        return result.scalars().first()

    @staticmethod
    def _reset_review_state(row: FileReview) -> None:
        """Drop results computed from a diff that no longer matches the PR."""
        row.status = FileReviewStatus.NOT_REVIEWED
        row.reviewed_at = None
        row.risk_score = 0.0
        row.rationale = row.role = row.contribution = None
        row.analysis_status = FileAnalysisStatus.PENDING
        row.analysis_error = None

    async def upsert_files(
        self, ticket_id: UUID, files: list[dict[str, Any]]
    ) -> tuple[int, int, int]:
        """Sync a ticket's files with `files` (keyed by file_path).

        Returns (created, updated, deleted). Review state on existing rows is kept unless their diff changed.
        """
        result = await self.session.execute(
            select(FileReview).where(FileReview.ticket_id == ticket_id)
        )
        existing = {row.file_path: row for row in result.scalars().all()}

        incoming = {f["file_path"]: f for f in files}
        new_rows: list[dict[str, Any]] = []
        updated = 0
        for path, data in incoming.items():
            row = existing.get(path)
            if row is None:
                new_rows.append({"ticket_id": ticket_id, **data})
                continue
            if "diff" in data and row.diff != data["diff"]:
                self._reset_review_state(row)
            for field in _UPDATABLE_FIELDS:
                if field in data:
                    setattr(row, field, data[field])
            updated += 1

        stale_ids = [row.id for path, row in existing.items() if path not in incoming]
        if stale_ids:
            for i in range(0, len(stale_ids), 500):
                await self.session.execute(
                    delete(FileReview).where(FileReview.id.in_(stale_ids[i : i + 500]))
                )
        if new_rows:
            for row_data in new_rows:
                row_data.setdefault("id", uuid.uuid4())
            await self.session.execute(insert(FileReview), new_rows)
        await self.session.flush()
        return len(new_rows), updated, len(stale_ids)
