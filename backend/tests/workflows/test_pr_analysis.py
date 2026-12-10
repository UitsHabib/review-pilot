import pytest
from review_pilot.workflows.definitions import PRAnalysisWorkflow, PRAnalysisResult


@pytest.mark.asyncio
async def test_pr_analysis_workflow_basic():
    """Test basic PR analysis workflow structure."""
    # Verify workflow is properly defined
    assert hasattr(PRAnalysisWorkflow, 'run')
    assert callable(PRAnalysisWorkflow.run)


def test_pr_analysis_result_dataclass():
    """Test PRAnalysisResult structure."""
    result = PRAnalysisResult(
        pr_url="https://github.com/owner/repo/pull/1",
        title="Test PR",
        author="user",
        pr_number=1,
        repository="owner/repo",
        files_count=3,
        commits_count=5,
    )
    assert result.pr_url == "https://github.com/owner/repo/pull/1"
    assert result.title == "Test PR"
    assert result.files_count == 3
