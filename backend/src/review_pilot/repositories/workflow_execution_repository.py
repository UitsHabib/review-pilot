from uuid import UUID
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from review_pilot.models import WorkflowExecution
from review_pilot.repositories.base_repository import BaseRepository


class WorkflowExecutionRepository(BaseRepository[WorkflowExecution]):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(WorkflowExecution, session)

    async def get_by_ticket_id(self, ticket_id: UUID) -> WorkflowExecution | None:
        result = await self.session.execute(
            select(WorkflowExecution).where(
                WorkflowExecution.ticket_id == ticket_id
            )
        )
        return result.scalars().first()

    async def get_by_workflow_id(self, workflow_id: str) -> WorkflowExecution | None:
        result = await self.session.execute(
            select(WorkflowExecution).where(
                WorkflowExecution.workflow_id == workflow_id
            )
        )
        return result.scalars().first()
