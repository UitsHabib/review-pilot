import uuid
from datetime import timedelta
from temporalio.client import Client, WorkflowExecutionStatus
from review_pilot.core.config import TASK_QUEUE, settings
from review_pilot.workflows.definitions import (
    FileAnalysisInput,
    FileAnalysisWorkflow,
    FindingsInput,
    FindingsWorkflow,
    PRAnalysisInput,
    PRAnalysisWorkflow,
    UnderstandingInput,
    UnderstandingWorkflow,
)

WORKFLOW_EXECUTION_TIMEOUT = timedelta(hours=2)


class TemporalClient:
    def __init__(self) -> None:
        self.client: Client | None = None

    async def connect(self) -> None:
        """Connect to Temporal server."""
        self.client = await Client.connect(
            f"{settings.temporal_host}:{settings.temporal_port}",
            namespace=settings.temporal_namespace,
        )

    async def _ensure_connected(self) -> Client:
        if self.client is None:
            await self.connect()
        assert self.client is not None
        return self.client

    async def disconnect(self) -> None:
        """Disconnect from Temporal server."""
        self.client = None

    @staticmethod
    def new_workflow_id(ticket_id: str) -> str:
        return f"pr-analysis-{ticket_id}-{uuid.uuid4()}"

    async def start_pr_analysis_workflow(
        self, ticket_id: str, pr_url: str, workflow_id: str | None = None
    ) -> str:
        """Start PR ingestion; returns the workflow ID. The run ID is recorded by the workflow."""
        client = await self._ensure_connected()

        workflow_id = workflow_id or self.new_workflow_id(ticket_id)
        await client.start_workflow(
            PRAnalysisWorkflow.run,
            PRAnalysisInput(ticket_id=ticket_id, pr_url=pr_url),
            id=workflow_id,
            task_queue=TASK_QUEUE,
            execution_timeout=WORKFLOW_EXECUTION_TIMEOUT,
        )
        return workflow_id

    async def start_file_analysis_workflow(
        self, ticket_id: str, workflow_id: str, failed_only: bool = False, provider: str = "claude"
    ) -> str:
        """Start (re-)analysis of an ingested ticket; returns the workflow ID."""
        client = await self._ensure_connected()
        await client.start_workflow(
            FileAnalysisWorkflow.run,
            FileAnalysisInput(ticket_id=ticket_id, failed_only=failed_only, provider=provider),
            id=workflow_id,
            task_queue=TASK_QUEUE,
            execution_timeout=WORKFLOW_EXECUTION_TIMEOUT,
        )
        return workflow_id

    async def start_understanding_workflow(
        self,
        ticket_id: str,
        workflow_id: str,
        provider: str = "claude",
        local_path: str | None = None,
        remote: str | None = None,
        recheck: bool = False,
    ) -> str:
        """Start PR understanding for an ingested ticket; returns the workflow ID."""
        client = await self._ensure_connected()
        await client.start_workflow(
            UnderstandingWorkflow.run,
            UnderstandingInput(
                ticket_id=ticket_id,
                provider=provider,
                local_path=local_path,
                remote=remote,
                recheck=recheck,
            ),
            id=workflow_id,
            task_queue=TASK_QUEUE,
            execution_timeout=WORKFLOW_EXECUTION_TIMEOUT,
        )
        return workflow_id

    async def start_findings_workflow(
        self,
        ticket_id: str,
        workflow_id: str,
        provider: str = "claude",
        local_path: str | None = None,
        remote: str | None = None,
        mode: str = "grouped",
    ) -> str:
        """Start the AI review (bugs, gaps, edge cases); returns the workflow ID."""
        client = await self._ensure_connected()
        await client.start_workflow(
            FindingsWorkflow.run,
            FindingsInput(
                ticket_id=ticket_id,
                provider=provider,
                local_path=local_path,
                remote=remote,
                mode=mode,
            ),
            id=workflow_id,
            task_queue=TASK_QUEUE,
            execution_timeout=WORKFLOW_EXECUTION_TIMEOUT,
        )
        return workflow_id

    async def is_workflow_running(self, workflow_id: str) -> bool:
        """Whether Temporal still considers the workflow running."""
        client = await self._ensure_connected()

        description = await client.get_workflow_handle(workflow_id).describe()
        return description.status == WorkflowExecutionStatus.RUNNING


temporal_client = TemporalClient()
