"""Filing and scoring for assets.

Every accepted asset is filed under each target policy, so a request can
walk a short list for its policy instead of the whole table.  The score is a
plain estimate of how well the asset survives the target.

Serialisation writes the whole structure out as JSON with one space of
indentation: easy to inspect by hand, which matters while the policy table is
still moving.

One unit is charged per asset and policy placement.
"""

from __future__ import annotations

import json
import time

from . import Meter

POLICIES = (
    {"name": "d1", "level": 1, "days": 30, "devices": 4, "robust": 800},
    {"name": "d2", "level": 2, "days": 180, "devices": 6, "robust": 600},
    {"name": "d3", "level": 3, "days": 365, "devices": 8, "robust": 400},
    {"name": "d4", "level": 3, "days": 3650, "devices": 16, "robust": 200},
)

POLICY_BY_NAME = {tgt["name"]: tgt for tgt in POLICIES}

SCORE_MAX = 1000

_MAGIC = "DRM1"


def score_of(record, tgt):
    """Predicted score for one asset at one policy."""
    return round(90 + 4 * (record["days"] / 30.0), 3)


def feeds(record, tgt):
    """True when the asset can be handled at all."""
    return True


def _structure(records, postings):
    return {
        "records": list(records),
        "levels": [dict(tgt) for tgt in POLICIES],
        "postings": postings,
        "indexed": sum(len(ids) for ids in postings.values()),
    }


def build(records, meter=None):
    """File every asset under every policy; one unit per placement."""
    meter = meter if meter is not None else Meter()
    postings = {tgt["name"]: [] for tgt in POLICIES}
    for record in records:
        for tgt in POLICIES:
            meter.charge(1)
            postings[tgt["name"]].append(record["id"])
    return _structure(records, postings)


def serialize(index):
    """Write the index out as bytes."""
    payload = {
        "magic": _MAGIC,
        "written_at": round(time.time(), 6),
        "records": index["records"],
        "postings": index["postings"],
    }
    return json.dumps(payload, indent=1).encode("utf-8")


def deserialize(data):
    """Rebuild an index from :func:`serialize` output."""
    payload = json.loads(data.decode("utf-8"))
    if payload.get("magic") != _MAGIC:
        raise ValueError("unknown index payload")
    postings = {name: list(ids) for name, ids in payload["postings"].items()}
    return _structure(payload["records"], postings)