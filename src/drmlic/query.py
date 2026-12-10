"""Request validation and result assembly.

A request is accepted only when it is a dict carrying exactly the three
documented keys with values of the documented types and inside the documented
bands; anything else is refused before state is touched, so a rejected request
never changes the counters, the cache or the index.

Assembly walks the policy's posting list, which is already ordered best first.
Each examined asset costs one unit.  The walk stops as soon as the score floor
can no longer be met, so a tight limit or a high floor only touches a short
prefix instead of the whole table.
"""

from __future__ import annotations

from . import Meter
from . import index as index_mod

SCORE_MAX = 1000
LIMIT_MAX = 50

_FIELDS = frozenset(("policy", "min_score", "limit"))


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def validate(spec):
    """Return ``(ok, reason)`` for a request."""
    if not isinstance(spec, dict):
        return False, "bad_spec"
    if set(spec) != _FIELDS:
        return False, "bad_keys"
    policy = spec["policy"]
    if not isinstance(policy, str) or policy not in index_mod.POLICY_BY_NAME:
        return False, "bad_target"
    floor = spec["min_score"]
    if not _is_int(floor) or not 0 <= floor <= SCORE_MAX:
        return False, "bad_floor"
    limit = spec["limit"]
    if not _is_int(limit) or not 1 <= limit <= LIMIT_MAX:
        return False, "bad_limit"
    return True, ""


def _hit(record, name, score):
    return {
        "id": record["asset"],
        "policy": name,
        "quality": int(score),
        "days": record["days"],
    }


def run(index, cache, spec, meter=None):
    """Assemble the hits for one request."""
    ok, _reason = validate(spec)
    if not ok:
        return []
    meter = meter if meter is not None else Meter()
    name = spec["policy"]
    limit = spec["limit"]
    floor = spec["min_score"]
    tgt = index_mod.POLICY_BY_NAME[name]

    cached = cache.get(spec)
    if cached is not None:
        return cached

    records = index["records"]
    by_id = {record["id"]: record for record in records}
    hits = []
    for record_id in index["postings"][name]:
        record = by_id[record_id]
        meter.charge(1)
        score = index_mod.score_of(record, tgt)
        if score < floor:
            break
        hits.append(_hit(record, name, score))
        if len(hits) >= limit:
            break
    cache.put(spec, hits)
    return [dict(hit) for hit in hits]
