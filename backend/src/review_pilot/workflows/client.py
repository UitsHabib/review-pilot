import uuid
from temporalio.client import Client
from review_pilot.core.config import settings
from review_pilot.workflows.definitions import PRAnalysisWorkflow, PRAnalysisResult


class TemporalClient:
    def __init__(self) -> None:
        self.client: Client | None = None

    async def connect(self) -> None:
        """Connect to Temporal server."""
        self.client = await Client.connect(
            f"{settings.temporal_host}:{settings.temporal_port}"
        )

    async def disconnect(self) -> None:
        """Disconnect from Temporal server."""
        if self.client:
            await self.client.aclose()

    async def start_pr_analysis_workflow(self, pr_url: str) -> str:
        """Start PR analysis workflow and return workflow ID immediately."""
        if not self.client:
            raise RuntimeError("Temporal client not connected")

        workflow_id = str(uuid.uuid4())
        await self.client.start_workflow(
            PRAnalysisWorkflow.run,
            pr_url,
            id=workflow_id,
            task_queue="default",
            namespace=settings.temporal_namespace,
        )
        return workflow_id

    async def get_workflow_status(self, workflow_id: str) -> str:
        """Get workflow execution status."""
        if not self.client:
            raise RuntimeError("Temporal client not connected")

        handle = self.client.get_workflow_handle(workflow_id)
        try:
            await handle.result()
            return "COMPLETED"
        except Exception:
            return "RUNNING"


temporal_client = TemporalClient()
