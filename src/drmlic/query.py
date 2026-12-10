"""Request validation and result assembly.

Validation is strict: a request must be a dict holding exactly the three
documented keys, ``policy`` must name a known policy, ``min_score`` must be
an int (bools rejected) in ``[0, 1000]`` and ``limit`` must be an int in
``[1, 50]``.  Anything else is refused before the index or cache is touched,
so a rejected request leaves no trace in the counters or the payload.

Assembly walks the policy posting, which is already ordered best first.  The
walk stops as soon as ``limit`` qualifying hits are collected or the score
drops below the floor, so the floor is applied while scanning rather than
after trimming; each posting entry examined costs one unit.  A cached answer
costs nothing on the meter.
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
    if spec["policy"] not in index_mod.POLICY_BY_NAME:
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
        "quality": score,
        "days": record["days"],
    }


def run(index, cache, spec, meter=None):
    """Assemble the hits for one validated request."""
    meter = meter if meter is not None else Meter()
    name = spec["policy"]
    limit = spec["limit"]
    floor = spec["min_score"]

    cached = cache.get(spec)
    if cached is not None:
        return cached

    records = index["records"]
    hits = []
    for score, record_id, _asset in index["postings"][name]:
        meter.charge(1)
        if score < floor:
            break
        hits.append(_hit(records[record_id], name, score))
        if len(hits) >= limit:
            break
    cache.put(spec, hits)
    return hits
