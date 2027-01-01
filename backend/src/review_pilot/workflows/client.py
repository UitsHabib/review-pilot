import uuid

from review_pilot.workflows.definitions import (
    FileAnalysisInput,
    FindingsInput,
    PRAnalysisInput,
    UnderstandingInput,
    run_file_analysis,
    run_findings,
    run_pr_analysis,
    run_understanding,
)
from review_pilot.workflows.runner import runner


class WorkflowClient:
    """Starts orchestration jobs in the backend process; jobs persist their own status in the DB."""

    @staticmethod
    def new_workflow_id(ticket_id: str) -> str:
        return f"pr-analysis-{ticket_id}-{uuid.uuid4()}"

    async def start_pr_analysis_workflow(
        self, ticket_id: str, pr_url: str, workflow_id: str | None = None
    ) -> str:
        workflow_id = workflow_id or self.new_workflow_id(ticket_id)
        runner.start(
            workflow_id,
            run_pr_analysis(PRAnalysisInput(ticket_id=ticket_id, pr_url=pr_url), workflow_id),
        )
        return workflow_id

    async def start_file_analysis_workflow(
        self, ticket_id: str, workflow_id: str, failed_only: bool = False, provider: str = "claude"
    ) -> str:
        runner.start(
            workflow_id,
            run_file_analysis(
                FileAnalysisInput(
                    ticket_id=ticket_id, failed_only=failed_only, provider=provider
                ),
                workflow_id,
            ),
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
        runner.start(
            workflow_id,
            run_understanding(
                UnderstandingInput(
                    ticket_id=ticket_id,
                    provider=provider,
                    local_path=local_path,
                    remote=remote,
                    recheck=recheck,
                ),
                workflow_id,
            ),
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
        runner.start(
            workflow_id,
            run_findings(
                FindingsInput(
                    ticket_id=ticket_id,
                    provider=provider,
                    local_path=local_path,
                    remote=remote,
                    mode=mode,
                ),
                workflow_id,
            ),
        )
        return workflow_id

    async def is_workflow_running(self, workflow_id: str) -> bool:
        return runner.is_running(workflow_id)

    async def disconnect(self) -> None:
        await runner.shutdown()


workflow_client = WorkflowClient()
