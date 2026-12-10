"""Run summary.

The summary is the only thing most operators look at, so it stays small and
flat: counters plus the three busiest codecs.  Every field is deterministic
for a given run -- no wall clock readings, no floating point values -- and
the rendered text is canonical JSON (sorted keys, compact separators), so
two identical batches produce byte identical hand-over notes.
"""

from __future__ import annotations

import json

VERSION = "1"


def build(state):
    """Collect the counters for a run."""
    stats = state["stats"]

    per_codec = {}
    for record in state["records"]:
        name = record["codec"]
        per_codec[name] = per_codec.get(name, 0) + 1
    busiest = sorted(per_codec.items(), key=lambda item: (-item[1], item[0]))[:3]

    accepted = int(stats.get("accepted", 0))
    rejected = int(stats.get("rejected", 0))
    cache_stats = state["cache"].stats()
    return {
        "clips": accepted,
        "rejected": rejected,
        "reject_reasons": dict(sorted(stats.get("reject_reasons", {}).items())),
        "total": accepted + rejected,
        "indexed": int(state["index"]["indexed"]),
        "plans": int(stats.get("plans", 0)),
        "candidates": int(stats.get("candidates", 0)),
        "cache_hits": int(cache_stats["hits"]),
        "cache_misses": int(cache_stats["misses"]),
        "top_codecs": [[name, count] for name, count in busiest],
        "version": VERSION,
    }


def render(report):
    """Render a summary as canonical deterministic text."""
    return json.dumps(report, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
