"""Count tokens from Claude Code session transcripts.

Both benchmark arms are measured with this one function, reading the raw
transcripts every Claude Code session writes, so neither arm's own accounting
can make it look cheaper than it was.
"""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

FIELDS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")


def usage_by_model(root: Path) -> dict[str, dict[str, int]]:
    """Sum usage per model over every *.jsonl transcript under root.

    Claude Code can write one assistant message across several lines (one per
    content block), all carrying the same message id and usage, so each id is
    counted once.
    """
    seen: set[str] = set()
    totals: dict[str, dict[str, int]] = {}
    sessions = 0
    for path in sorted(root.rglob("*.jsonl")):
        sessions += 1
        with path.open(encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if event.get("type") != "assistant":
                    continue
                msg = event.get("message") or {}
                usage = msg.get("usage")
                if not usage:
                    continue
                key = msg.get("id") or event.get("uuid")
                if key in seen:
                    continue
                seen.add(key)
                model = msg.get("model") or "unknown"
                bucket = totals.setdefault(model, dict.fromkeys(FIELDS, 0))
                for f in FIELDS:
                    bucket[f] += int(usage.get(f) or 0)
    if totals:
        totals.setdefault("_meta", {})["transcripts"] = sessions
    return totals


def load_prices(path: Path) -> dict[str, dict[str, float]]:
    return tomllib.loads(path.read_text(encoding="utf-8")).get("models", {})


def _price_for(model: str, prices: dict[str, dict[str, float]]) -> dict[str, float] | None:
    if model in prices:
        return prices[model]
    # Tolerate provider prefixes and dated suffixes, e.g. anthropic/claude-x-1-20260101.
    for name, price in prices.items():
        if name in model:
            return price
    return None


def summarize(usage: dict[str, dict[str, int]], prices: dict[str, dict[str, float]]) -> dict:
    out = {"input_tokens": 0, "output_tokens": 0, "cache_write_tokens": 0,
           "cache_read_tokens": 0, "cost_usd": 0.0, "unpriced_models": [],
           "transcripts": usage.get("_meta", {}).get("transcripts", 0)}
    for model, u in usage.items():
        if model.startswith("_") or model == "<synthetic>":
            continue
        out["input_tokens"] += u["input_tokens"]
        out["output_tokens"] += u["output_tokens"]
        out["cache_write_tokens"] += u["cache_creation_input_tokens"]
        out["cache_read_tokens"] += u["cache_read_input_tokens"]
        price = _price_for(model, prices)
        if price is None:
            out["unpriced_models"].append(model)
            continue
        out["cost_usd"] += (
            u["input_tokens"] * price["input"]
            + u["output_tokens"] * price["output"]
            + u["cache_creation_input_tokens"] * price["cache_write"]
            + u["cache_read_input_tokens"] * price["cache_read"]
        ) / 1_000_000
    out["total_tokens"] = (out["input_tokens"] + out["output_tokens"]
                           + out["cache_write_tokens"] + out["cache_read_tokens"])
    out["cost_usd"] = round(out["cost_usd"], 4)
    return out
