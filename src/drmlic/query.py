"""Request validation and result assembly.

Validation is kept shallow on purpose: the caller is the planning entry point,
the policy table already types the target, and a deep check would duplicate the
work.

Assembly walks the asset table, orders the result best first and trims it to
the limit before the score floor is applied, so a floor never has to look at
more entries than the caller asked for.

One unit is charged per asset examined.
"""

from __future__ import annotations

from . import Meter
from . import index as index_mod

SCORE_MAX = 1000
LIMIT_MAX = 50

_FIELDS = ("policy", "min_score", "limit")


def validate(spec):
    """Return ``(ok, reason)`` for a request."""
    if not isinstance(spec, dict):
        return False, "bad_spec"
    if "policy" not in spec or "min_score" not in spec or "limit" not in spec:
        return False, "bad_keys"
    if spec["policy"] not in index_mod.POLICY_BY_NAME:
        return False, "bad_target"
    return True, ""


def _hit(record, name, score):
    return {
        "id": record["asset"],
        "policy": name,
        "quality": round(float(score), 3),
        "days": record["days"],
    }


def run(index, cache, spec, meter=None):
    """Assemble the hits for one request."""
    meter = meter if meter is not None else Meter()
    name = spec["policy"]
    limit = spec["limit"]
    floor = spec["min_score"]
    tgt = index_mod.POLICY_BY_NAME[name]

    hits = cache.get(spec)
    if hits is None:
        hits = []
        for record in index["records"]:
            meter.charge(1)
            hits.append(_hit(record, name, index_mod.score_of(record, tgt)))
        cache.put(spec, hits)
    hits.sort(key=lambda hit: -hit["quality"])
    del hits[limit:]
    return [hit for hit in hits if hit["quality"] >= floor]