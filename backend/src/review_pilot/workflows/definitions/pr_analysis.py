from datetime import timedelta
from dataclasses import dataclass
from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from review_pilot.workflows.activities import fetch_pr_metadata


@dataclass
class PRAnalysisResult:
    pr_url: str
    title: str
    author: str
    pr_number: int
    repository: str
    files_count: int
    commits_count: int


@workflow.defn
class PRAnalysisWorkflow:
    @workflow.run
    async def run(self, pr_url: str) -> PRAnalysisResult:
        """Workflow to analyze a GitHub PR."""
        retry_policy = RetryPolicy(
            initial_interval=timedelta(seconds=1),
            maximum_interval=timedelta(minutes=1),
            maximum_attempts=3,
        )

        metadata = await workflow.execute_activity(
            fetch_pr_metadata,
            pr_url,
            start_to_close_timeout=timedelta(minutes=5),
            retry_policy=retry_policy,
        )

        return PRAnalysisResult(
            pr_url=pr_url,
            title=metadata.title,
            author=metadata.author,
            pr_number=metadata.pr_number,
            repository=metadata.repository,
            files_count=len(metadata.files),
            commits_count=len(metadata.commits),
        )
