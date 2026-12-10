from temporalio.worker.workflow_sandbox import SandboxedWorkflowRunner, SandboxRestrictions


def create_workflow_runner() -> SandboxedWorkflowRunner:
    """Sandbox runner that passes the app package through (it loads settings and the DB layer)."""
    return SandboxedWorkflowRunner(
        restrictions=SandboxRestrictions.default.with_passthrough_modules("review_pilot")
    )
