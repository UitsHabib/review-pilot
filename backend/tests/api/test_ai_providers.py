import sys

import pytest

from review_pilot.providers.ai.custom_agent import CustomCLIAgent, split_command


def test_provider_crud(client):
    listed = client.get("/ai-providers").json()
    assert [p["key"] for p in listed[:2]] == ["claude", "copilot"]
    assert all(p["builtin"] for p in listed[:2])

    created = client.post(
        "/ai-providers",
        json={
            "name": "Claude Personal",
            "kind": "claude",
            "command": "claude-personal",
            "env": {"CLAUDE_CONFIG_DIR": "/tmp/x"},
        },
    )
    assert created.status_code == 201
    key = created.json()["key"]
    assert key == "claude-personal"

    again = client.post(
        "/ai-providers",
        json={"name": "Claude Personal", "kind": "custom", "command": "foo {prompt}"},
    )
    assert again.json()["key"] == "claude-personal-2"

    updated = client.put(
        f"/ai-providers/{key}",
        json={"name": "Personal", "kind": "claude", "command": "claude", "env": {}},
    )
    assert updated.json()["name"] == "Personal"

    assert client.delete(f"/ai-providers/{key}").status_code == 204
    assert client.delete(f"/ai-providers/{key}").status_code == 404


def test_reserved_name_gets_distinct_key(client):
    response = client.post(
        "/ai-providers", json={"name": "Claude", "kind": "claude", "command": "claude"}
    )
    assert response.json()["key"] == "claude-2"


def test_unparseable_command_rejected(client):
    response = client.post(
        "/ai-providers", json={"name": "Bad", "kind": "custom", "command": 'echo "unclosed'}
    )
    assert response.status_code == 422


def test_provider_test_endpoint(client):
    client.post(
        "/ai-providers",
        json={"name": "Echo", "kind": "custom", "command": f'{sys.executable} -c "print(42)"'},
    )
    result = client.post("/ai-providers/echo/test").json()
    assert result == {"ok": True, "output": "42", "error": None}
    assert client.post("/ai-providers/missing/test").status_code == 404


@pytest.mark.asyncio
async def test_custom_agent_placeholder_and_stdin():
    script = "import sys; print('got:' + (sys.argv[1] if len(sys.argv) > 1 else sys.stdin.read()))"
    via_arg = CustomCLIAgent([sys.executable, "-c", script, "{prompt}"])
    assert (await via_arg.analyze("hello")).content.strip() == "got:hello"

    via_stdin = CustomCLIAgent([sys.executable, "-c", script])
    assert (await via_stdin.analyze("hello")).content.strip() == "got:hello"


def test_split_command_keeps_quoted_args():
    assert split_command('claude-personal --model "a b"') == ["claude-personal", "--model", "a b"]
