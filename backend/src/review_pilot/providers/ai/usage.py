"""Per-call AI usage in each CLI's native units: Claude reports USD, Copilot reports AIC.

The two are never converted into each other. Extraction never raises; anything unreadable
yields an `unavailable` usage.
"""

import json
from dataclasses import dataclass
from typing import Any

NANO = 1e9


@dataclass
class Usage:
    cli: str
    model: str | None = None
    cost_usd: float | None = None
    aic: float | None = None
    premium_requests: float | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    cache_read_tokens: int | None = None
    cache_write_tokens: int | None = None
    source: str = "unavailable"  # native | partial | unavailable


def _num(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _int(value: Any) -> int | None:
    number = _num(value)
    return int(number) if number is not None else None


def _source(required: tuple[Any, ...], others: tuple[Any, ...]) -> str:
    if all(v is not None for v in required):
        return "native"
    if any(v is not None for v in (*required, *others)):
        return "partial"
    return "unavailable"


def _load(text: str | None) -> Any:
    try:
        return json.loads(text) if text else None
    except ValueError:
        return None


def extract_claude_usage(stdout: str, requested_model: str | None = None) -> Usage:
    """Read the `claude --output-format json` result object."""
    usage = Usage(cli="claude", model=requested_model)
    try:
        data = _load(stdout)
        if not isinstance(data, dict):
            return usage
        per_model: dict[str, Any] = data.get("modelUsage") or {}
        top: dict[str, Any] = data.get("usage") or {}
        usage.cost_usd = _num(data.get("total_cost_usd"))
        usage.input_tokens = _int(top.get("input_tokens"))
        usage.output_tokens = _int(top.get("output_tokens"))
        usage.cache_read_tokens = _int(top.get("cache_read_input_tokens"))
        usage.cache_write_tokens = _int(top.get("cache_creation_input_tokens"))
        if per_model:
            # The busiest model is the one worth showing when sub-agents used several.
            usage.model = max(
                per_model, key=lambda name: _num((per_model[name] or {}).get("costUSD")) or 0
            )
        usage.source = _source(
            (usage.cost_usd, usage.input_tokens, usage.output_tokens),
            (usage.cache_read_tokens, usage.cache_write_tokens),
        )
    except Exception:
        return Usage(cli="claude", model=requested_model)
    return usage


def extract_copilot_usage(usage_file_text: str | None, requested_model: str | None = None) -> Usage:
    """Read the JSON written by `copilot --usage-output-file`."""
    usage = Usage(cli="copilot", model=requested_model)
    try:
        data = _load(usage_file_text)
        if not isinstance(data, dict):
            return usage
        nano = _num(data.get("totalNanoAiu"))
        usage.aic = nano / NANO if nano is not None else None
        usage.premium_requests = _num(data.get("totalPremiumRequestCost"))
        details: dict[str, Any] = data.get("tokenDetails") or {}

        def tokens(name: str) -> int | None:
            item = details.get(name)
            return _int(item.get("tokenCount")) if isinstance(item, dict) else None

        usage.input_tokens, usage.output_tokens = tokens("input"), tokens("output")
        usage.cache_read_tokens, usage.cache_write_tokens = tokens("cache_read"), tokens("cache_write")
        metrics: dict[str, Any] = data.get("modelMetrics") or {}
        if metrics:
            usage.model = max(
                metrics, key=lambda name: _num((metrics[name] or {}).get("totalNanoAiu")) or 0
            )
        usage.source = _source(
            (usage.aic, usage.premium_requests), (usage.input_tokens, usage.output_tokens)
        )
        if data.get("aiCreditsStatus") not in (None, "complete") and usage.source == "native":
            usage.source = "partial"
    except Exception:
        return Usage(cli="copilot", model=requested_model)
    return usage
