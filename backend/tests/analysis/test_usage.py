import json

from review_pilot.providers.ai.usage import extract_claude_usage, extract_copilot_usage


def test_claude_usage_reads_cost_and_tokens() -> None:
    stdout = json.dumps(
        {
            "type": "result",
            "result": "{}",
            "total_cost_usd": 0.0421,
            "usage": {
                "input_tokens": 12,
                "output_tokens": 340,
                "cache_read_input_tokens": 1000,
                "cache_creation_input_tokens": 50,
            },
            "modelUsage": {
                "claude-haiku": {"costUSD": 0.001},
                "claude-sonnet": {"costUSD": 0.04},
            },
        }
    )
    usage = extract_claude_usage(stdout)
    assert usage.cost_usd == 0.0421
    assert (usage.input_tokens, usage.output_tokens) == (12, 340)
    assert (usage.cache_read_tokens, usage.cache_write_tokens) == (1000, 50)
    assert usage.model == "claude-sonnet"
    assert usage.aic is None
    assert usage.source == "native"


def test_claude_usage_is_partial_or_unavailable_when_missing() -> None:
    partial = extract_claude_usage(json.dumps({"result": "x", "total_cost_usd": 0.01}))
    assert partial.source == "partial"
    assert extract_claude_usage("not json").source == "unavailable"


def test_copilot_usage_reads_aic_from_usage_file() -> None:
    text = json.dumps(
        {
            "totalNanoAiu": 2_500_000_000,
            "totalPremiumRequestCost": 1,
            "tokenDetails": {
                "input": {"tokenCount": 900},
                "output": {"tokenCount": 80},
                "cache_read": {"tokenCount": 5},
            },
            "modelMetrics": {"gpt-5": {"totalNanoAiu": 2_500_000_000}},
        }
    )
    usage = extract_copilot_usage(text)
    assert usage.aic == 2.5
    assert usage.premium_requests == 1
    assert (usage.input_tokens, usage.output_tokens, usage.cache_read_tokens) == (900, 80, 5)
    assert usage.cost_usd is None
    assert usage.model == "gpt-5"
    assert usage.source == "native"


def test_copilot_usage_missing_file_is_unavailable() -> None:
    assert extract_copilot_usage(None).source == "unavailable"
    assert extract_copilot_usage("{").source == "unavailable"
