import pytest
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient
from uuid import uuid4


def test_create_review_ticket_success(client: TestClient) -> None:
    """Test creating a new review ticket."""
    with patch("review_pilot.api.routes.review_tickets.temporal_client") as mock_temporal:
        mock_temporal.start_pr_analysis_workflow = AsyncMock(return_value=str(uuid4()))

        response = client.post(
            "/review-tickets",
            json={
                "pr_url": "https://github.com/owner/repo/pull/123",
                "priority": "high",
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert "id" in data
        assert data["pr_url"] == "https://github.com/owner/repo/pull/123"
        assert data["priority"] == "high"
        assert data["status"] == "not-started"


def test_create_review_ticket_duplicate(client: TestClient) -> None:
    """Test creating a duplicate review ticket returns existing ticket."""
    # Create first ticket
    with patch("review_pilot.api.routes.review_tickets.temporal_client") as mock_temporal:
        mock_temporal.start_pr_analysis_workflow = AsyncMock(return_value=str(uuid4()))

        response1 = client.post(
            "/review-tickets",
            json={
                "pr_url": "https://github.com/owner/repo/pull/123",
                "priority": "high",
            },
        )
        ticket_id = response1.json()["id"]

        # Try to create same ticket again
        response2 = client.post(
            "/review-tickets",
            json={
                "pr_url": "https://github.com/owner/repo/pull/123",
                "priority": "low",  # Different priority should be ignored
            },
        )

        assert response2.status_code == 200
        data = response2.json()
        assert data["id"] == ticket_id  # Same ticket ID returned


def test_get_review_ticket(client: TestClient) -> None:
    """Test getting a review ticket by ID."""
    with patch("review_pilot.api.routes.review_tickets.temporal_client") as mock_temporal:
        mock_temporal.start_pr_analysis_workflow = AsyncMock(return_value=str(uuid4()))

        # Create ticket
        create_response = client.post(
            "/review-tickets",
            json={
                "pr_url": "https://github.com/owner/repo/pull/123",
                "priority": "standard",
            },
        )
        ticket_id = create_response.json()["id"]

        # Get ticket
        get_response = client.get(f"/review-tickets/{ticket_id}")
        assert get_response.status_code == 200
        data = get_response.json()
        assert data["id"] == ticket_id
        assert data["pr_url"] == "https://github.com/owner/repo/pull/123"


def test_get_review_ticket_not_found(client: TestClient) -> None:
    """Test getting non-existent review ticket returns 404."""
    fake_id = str(uuid4())
    response = client.get(f"/review-tickets/{fake_id}")
    assert response.status_code == 404


def test_list_review_tickets(client: TestClient) -> None:
    """Test listing all review tickets."""
    with patch("review_pilot.api.routes.review_tickets.temporal_client") as mock_temporal:
        mock_temporal.start_pr_analysis_workflow = AsyncMock(return_value=str(uuid4()))

        # Create multiple tickets
        for i in range(3):
            client.post(
                "/review-tickets",
                json={
                    "pr_url": f"https://github.com/owner/repo/pull/{100 + i}",
                    "priority": "standard",
                },
            )

        # List tickets
        response = client.get("/review-tickets")
        assert response.status_code == 200
        data = response.json()
        assert len(data) >= 3
        assert all("id" in ticket for ticket in data)
        assert all("pr_url" in ticket for ticket in data)


def test_create_review_ticket_missing_pr_url(client: TestClient) -> None:
    """Test creating a review ticket without pr_url returns 422."""
    response = client.post(
        "/review-tickets",
        json={"priority": "high"},
    )
    assert response.status_code == 422


def test_create_review_ticket_temporal_error(client: TestClient) -> None:
    """Test that workflow initiation error doesn't fail ticket creation."""
    with patch("review_pilot.api.routes.review_tickets.temporal_client") as mock_temporal:
        mock_temporal.start_pr_analysis_workflow = AsyncMock(
            side_effect=Exception("Temporal unavailable")
        )

        response = client.post(
            "/review-tickets",
            json={
                "pr_url": "https://github.com/owner/repo/pull/123",
                "priority": "standard",
            },
        )

        # Ticket should still be created even if workflow initiation fails
        assert response.status_code == 200
        data = response.json()
        assert "id" in data
