"""Filing and scoring for assets.

An asset can be served under a policy only when its security level is no
higher than the policy's and its licence term covers the policy term.  Every
feasible asset is filed on the policy's posting, which is stored already
ordered best first (score descending, asset id ascending as the tie break),
so a request walks a short prefix instead of scanning the whole table.

The score is the contract estimate shared with the reference parser::

    score = clamp(0, 1000,
                  200 + 6 * ((min(days - target.days, 5000) // 100)
                             + min(devices, target.devices) * 2
                             + (target.level - level) * 5
                             + target.robust // 20))

One unit is charged per accepted record while the postings are built.

Serialisation is a compact, deterministic binary document (magic header,
varint columns, two-bit codec ids) containing only the records; postings are
derived again on load, which keeps the byte budget small and makes two
serialisation runs of the same data byte identical.
"""

from __future__ import annotations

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
_CODEC_ID = {name: position for position, name in enumerate(CODECS)}
_CODEC_NAME = {position: name for position, name in enumerate(CODECS)}


def score_of(record, tgt):
    """Predicted score for one asset at one policy."""
    score = 200 + 6 * (
        (min(record["days"] - tgt["days"], 5000) // 100)
        + (min(record["devices"], tgt["devices"]) * 2)
        + (tgt["level"] - record["level"]) * 5
        + tgt["robust"] // 20
    )
    return min(SCORE_MAX, max(0, score))


def feeds(record, tgt):
    """True when the asset's level and term are acceptable to the policy."""
    return record["level"] <= tgt["level"] and record["days"] >= tgt["days"]


def _structure(records, postings):
    return {
        "records": list(records),
        "levels": [dict(tgt) for tgt in POLICIES],
        "postings": postings,
        "indexed": sum(len(ids) for ids in postings.values()),
    }


def build(records, meter=None):
    """File every feasible asset under each policy; one unit per record."""
    meter = meter if meter is not None else Meter()
    postings = {tgt["name"]: [] for tgt in POLICIES}
    for record in records:
        meter.charge(1)
        for tgt in POLICIES:
            if feeds(record, tgt):
                postings[tgt["name"]].append(
                    (score_of(record, tgt), record["id"], record["asset"])
                )
    for name in postings:
        postings[name].sort(key=lambda row: (-row[0], row[2]))
    return _structure(records, postings)


def _encode_varint(value):
    chunks = bytearray()
    while value >= 0x80:
        chunks.append((value & 0x7F) | 0x80)
        value >>= 7
    chunks.append(value)
    return bytes(chunks)


def _decode_varint(data, pos):
    value = 0
    shift = 0
    while True:
        if pos >= len(data):
            raise ValueError("truncated index payload")
        byte = data[pos]
        pos += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return value, pos
        shift += 7
        if shift > 35:
            raise ValueError("varint too long in index payload")


def serialize(index):
    """Write the index out as deterministic compact bytes."""
    records = index["records"]
    out = bytearray()
    out += _MAGIC
    out += _encode_varint(len(records))
    for record in records:
        codec_id = _CODEC_ID[record["codec"]]
        packed = (
            (codec_id & 0x03)
            | ((record["level"] - 1) & 0x03) << 2
            | ((record["devices"] - 1) & 0x3F) << 4
        )
        out += _encode_varint(packed)
        out += _encode_varint(record["days"])
        out += _encode_varint(record["ms"])
        out += record["asset"].encode("ascii")
        out += b"\x00"
    return bytes(out)


def deserialize(data):
    """Rebuild an index from :func:`serialize` output."""
    if not data.startswith(_MAGIC):
        raise ValueError("unknown index payload")
    pos = len(_MAGIC)
    count, pos = _decode_varint(data, pos)
    records = []
    for _ in range(count):
        packed, pos = _decode_varint(data, pos)
        days, pos = _decode_varint(data, pos)
        ms, pos = _decode_varint(data, pos)
        end = data.find(b"\x00", pos)
        if end < 0:
            raise ValueError("truncated asset key in index payload")
        asset = data[pos:end].decode("ascii")
        pos = end + 1
        codec_id = packed & 0x03
        level = ((packed >> 2) & 0x03) + 1
        devices = ((packed >> 4) & 0x3F) + 1
        if codec_id not in _CODEC_NAME:
            raise ValueError("unknown codec in index payload")
        records.append(
            {
                "id": len(records),
                "asset": asset,
                "codec": _CODEC_NAME[codec_id],
                "level": level,
                "days": days,
                "devices": devices,
                "ms": ms,
            }
        )
    if pos != len(data):
        raise ValueError("trailing bytes in index payload")
    return build(records)
