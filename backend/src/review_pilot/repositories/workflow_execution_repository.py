from datetime import datetime
from uuid import UUID
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from review_pilot.models import WorkflowExecution
from review_pilot.repositories.base_repository import BaseRepository

WORKFLOW_TYPE_PR_ANALYSIS = "pr_analysis"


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

    async def get_latest_for_ticket(self, ticket_id: UUID) -> WorkflowExecution | None:
        result = await self.session.execute(
            select(WorkflowExecution)
            .where(WorkflowExecution.ticket_id == ticket_id)
            .order_by(WorkflowExecution.created_at.desc())
        )
        return result.scalars().first()

    async def upsert_by_workflow_id(
        self,
        ticket_id: UUID,
        workflow_id: str,
        run_id: str | None,
        status: str,
    ) -> WorkflowExecution:
        """Create the execution row if missing, else update its status and run_id."""
        execution = await self.get_by_workflow_id(workflow_id)
        if execution is None:
            return await self.create(
                ticket_id=ticket_id,
                workflow_id=workflow_id,
                run_id=run_id,
                workflow_type=WORKFLOW_TYPE_PR_ANALYSIS,
                status=status,
            )
        execution.status = status
        if run_id:
            execution.run_id = run_id
        execution.updated_at = datetime.utcnow()
        await self.session.flush()
        return execution
