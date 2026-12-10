"""Run summary.

The summary is the only thing most operators look at, so it stays small and
flat: counters plus the busiest codecs.  It carries no wall clock reading and
no floating point values, and it is rendered as canonical JSON (sorted keys,
the tightest separators), so the same state always renders to the same text.
"""

from __future__ import annotations

import json


def build(state):
    """Collect the counters for a run."""
    stats = state["stats"]

    per_codec = {}
    for record in state["records"]:
        name = record["codec"]
        per_codec[name] = per_codec.get(name, 0) + 1
    busiest = sorted(per_codec.items())[:3]

    cache = state["cache"]
    accepted = int(stats.get("accepted", 0))
    rejected = int(stats.get("rejected", 0))
    return {
        "clips": accepted,
        "rejected": rejected,
        "reject_reasons": dict(sorted(stats.get("reject_reasons", {}).items())),
        "total": accepted + rejected,
        "indexed": int(state["index"].get("indexed", 0)),
        "plans": int(stats.get("plans", 0)),
        "candidates": int(stats.get("candidates", 0)),
        "cache_hits": int(cache.hits),
        "cache_misses": int(cache.misses),
        "top_codecs": [[name, int(count)] for name, count in busiest],
        "version": "1",
    }


def render(report):
    """Render a summary as canonical JSON text."""
    return json.dumps(report, sort_keys=True, separators=(",", ":"))
