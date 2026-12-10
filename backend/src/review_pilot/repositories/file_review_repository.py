import uuid
from typing import Any
from uuid import UUID
from sqlalchemy import delete, insert, select
from sqlalchemy.ext.asyncio import AsyncSession
from review_pilot.models import FileReview
from review_pilot.repositories.base_repository import BaseRepository

_UPDATABLE_FIELDS = (
    "change_type",
    "additions",
    "deletions",
    "previous_path",
    "diff",
    "diff_truncated",
)


class FileReviewRepository(BaseRepository[FileReview]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(FileReview, session)

    async def get_all_by_ticket(self, ticket_id: UUID) -> list[FileReview]:
        result = await self.session.execute(
            select(FileReview)
            .where(FileReview.ticket_id == ticket_id)
            .order_by(FileReview.file_path)
        )
        return list(result.scalars().all())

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

    async def upsert_files(
        self, ticket_id: UUID, files: list[dict[str, Any]]
    ) -> tuple[int, int, int]:
        """Sync a ticket's files with `files` (keyed by file_path).

        Returns (created, updated, deleted). Review state on existing rows is kept.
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
