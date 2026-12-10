"""Filing and scoring for assets.

An asset is filed under a policy only when the policy can actually serve it:
its security level must be no higher than the policy level and its licence term
must cover the policy term.  Every posting list is kept in best-first order
(score descending, asset id ascending), so a request can walk a short prefix
and stop as soon as the score floor or the limit stops admitting entries.

The on-disk form is a compact, deterministic binary payload.  Nothing wall
clock based is written, so the same state always serialises to the same bytes
and a round trip rebuilds an identical index.

One unit is charged per accepted asset while the index is built.
"""

from __future__ import annotations

import struct

from . import Meter
from .ingest import CODECS

POLICIES = (
    {"name": "d1", "level": 1, "days": 30, "devices": 4, "robust": 800},
    {"name": "d2", "level": 2, "days": 180, "devices": 6, "robust": 600},
    {"name": "d3", "level": 3, "days": 365, "devices": 8, "robust": 400},
    {"name": "d4", "level": 3, "days": 3650, "devices": 16, "robust": 200},
)

POLICY_BY_NAME = {tgt["name"]: tgt for tgt in POLICIES}

SCORE_MAX = 1000

_MAGIC = b"DRM1"
_CODEC_ID = {name: index for index, name in enumerate(CODECS)}
_ID_CODEC = {index: name for name, index in _CODEC_ID.items()}


def score_of(record, tgt):
    """Predicted score for one asset at one policy.

    The score is an integer clipped to the documented 0..1000 band.
    """
    score = 200 + 6 * (
        (min(record["days"] - tgt["days"], 5000) // 100)
        + (min(record["devices"], tgt["devices"]) * 2)
        + (tgt["level"] - record["level"]) * 5
        + tgt["robust"] // 20
    )
    return min(SCORE_MAX, max(0, score))


def feeds(record, tgt):
    """True when the policy can serve the asset at all."""
    return record["level"] <= tgt["level"] and record["days"] >= tgt["days"]


def _structure(records, postings):
    return {
        "records": list(records),
        "levels": [dict(tgt) for tgt in POLICIES],
        "postings": postings,
        "indexed": sum(len(ids) for ids in postings.values()),
    }


def build(records, meter=None):
    """File each asset under every policy that can serve it."""
    meter = meter if meter is not None else Meter()
    records = list(records)
    by_id = {record["id"]: record for record in records}
    postings = {tgt["name"]: [] for tgt in POLICIES}
    for record in records:
        meter.charge(1)
        for tgt in POLICIES:
            if feeds(record, tgt):
                postings[tgt["name"]].append(record["id"])
    for tgt in POLICIES:
        name = tgt["name"]
        postings[name].sort(
            key=lambda rid: (-score_of(by_id[rid], tgt), by_id[rid]["asset"])
        )
    return _structure(records, postings)


# ---------------------------------------------------------------------------
# Deterministic compact binary form
#
#   magic "DRM1", big-endian
#   uint16 record count
#   per record:
#       uint8  codec id
#       uint8  level
#       uint16 days
#       uint8  devices
#       uint24 ms (3 bytes, big endian)
#       uint8  asset byte length, then raw ascii bytes
#
# Postings are rebuilt on load, so the payload stores each asset exactly once.
# ---------------------------------------------------------------------------


def serialize(index):
    """Write the index out as deterministic bytes."""
    out = [_MAGIC, struct.pack(">H", len(index["records"]))]
    for record in index["records"]:
        asset = record["asset"].encode("ascii")
        out.append(
            struct.pack(
                ">BBHB3sB",
                _CODEC_ID[record["codec"]],
                record["level"],
                record["days"],
                record["devices"],
                record["ms"].to_bytes(3, "big"),
                len(asset),
            )
        )
        out.append(asset)
    return b"".join(out)


def deserialize(data):
    """Rebuild an index from :func:`serialize` output."""
    if data[:4] != _MAGIC:
        raise ValueError("unknown index payload")
    offset = 4
    (count,) = struct.unpack_from(">H", data, offset)
    offset += 2
    records = []
    for position in range(count):
        codec_id, level, days, devices, ms_bytes, asset_len = struct.unpack_from(
            ">BBHB3sB", data, offset
        )
        offset += 9
        asset = data[offset:offset + asset_len].decode("ascii")
        offset += asset_len
        records.append(
            {
                "id": position,
                "asset": asset,
                "codec": _ID_CODEC[codec_id],
                "level": level,
                "days": days,
                "devices": devices,
                "ms": int.from_bytes(ms_bytes, "big"),
            }
        )
    if offset != len(data):
        raise ValueError("truncated index payload")
    return build(records)
