"""Public checks for the DRM license planning pipeline.

The batch below is generated deterministically so a failure is reproducible.
Nothing here measures a budget; it pins the contract the counted targets are
built on: what a batch reports about itself, what a hit looks like, how the
score floor narrows a result, that the payload round-trips and that the summary
carries the documented fields.
"""

from __future__ import annotations

import json
import random
import re

from drmlic import cache, index, pipeline, query

CODECS = ('widevine', 'playready', 'fairplay', 'clearkey')
POOLS = (
    (1, 2, 3),
    (1, 7, 30, 90, 180, 365, 730, 3650),
    (1, 2, 4, 6, 8, 16, 32, 64),
    (1000, 5000, 30000, 120000, 600000, 3600000)
)
LEVEL_MIN, LEVEL_MAX = 1, 3
DAYS_MIN, DAYS_MAX = 1, 3650
DEVICES_MIN, DEVICES_MAX = 1, 64
MS_MIN, MS_MAX = 1000, 3600000
LEVELS = index.POLICIES
LEVEL_BY_NAME = index.POLICY_BY_NAME

_KEY = re.compile(r"[a-z][a-z0-9_-]{1,15}\Z")
_DIGITS = re.compile(r"[0-9]{1,7}\Z")


def make_lines(seed, n):
    """Deterministic batch of well formed manifest lines."""
    rng = random.Random(seed)
    lines = []
    for position in range(n):
        key = "c%04d" % (position + 1)
        codec = rng.choice(CODECS)
        if rng.random() < 0.15:
            codec = codec.upper()
        values = [rng.choice(pool) for pool in POOLS]
        lines.append("|".join([key, codec] + [str(value) for value in values]))
    return lines


def bad_lines():
    """Twenty malformed manifest lines, covering every rejection reason."""
    return ["not-a-license-line", "a0001|widevine|1|30|4", "a0001|widevine|1|30|4|60000|extra", "", "A0001|widevine|1|30|4|60000", "0001|widevine|1|30|4|60000", "a|widevine|1|30|4|60000", "a0001|marlin|1|30|4|60000", "a0001||1|30|4|60000", "a0001|widevinex|1|30|4|60000", "a0001|widevine|0|30|4|60000", "a0001|widevine|4|30|4|60000", "a0001|widevine|one|30|4|60000", "a0001|widevine|1|0|4|60000", "a0001|widevine|1|3651|4|60000", "a0001|widevine|1|30|0|60000", "a0001|widevine|1|30|65|60000", "a0001|widevine|1|30|4|999", "a0001|widevine|1|30|4|3600001", "a0001|widevine|1|30|4|1h"]


def parse_reference(lines):
    """Independent reading of a batch, used as ground truth."""
    records = []
    for line in lines:
        parts = line.strip().split("|")
        if len(parts) != 6:
            continue
        asset, codec, level_text, days_text, devices_text, ms_text = parts
        if not _KEY.match(asset):
            continue
        codec = codec.lower()
        if codec not in CODECS:
            continue
        if not _DIGITS.match(level_text):
            continue
        level = int(level_text)
        if not LEVEL_MIN <= level <= LEVEL_MAX:
            continue
        if not _DIGITS.match(days_text):
            continue
        days = int(days_text)
        if not DAYS_MIN <= days <= DAYS_MAX:
            continue
        if not _DIGITS.match(devices_text):
            continue
        devices = int(devices_text)
        if not DEVICES_MIN <= devices <= DEVICES_MAX:
            continue
        if not _DIGITS.match(ms_text):
            continue
        ms = int(ms_text)
        if not MS_MIN <= ms <= MS_MAX:
            continue
        records.append(
            {
                "id": len(records),
                "asset": asset,
                "codec": codec,
                "asset": asset,
                "codec": codec,
                "level": level,
                "days": days,
                "devices": devices,
                "ms": ms,
            }
        )
    return records


def reference_score(record, target):
    score = 200 + 6 * ((min(record["days"] - target["days"], 5000) // 100) + (min(record["devices"], target["devices"]) * 2) + (target["level"] - record["level"]) * 5 + target["robust"] // 20)
    return min(1000, max(0, score))


def reference_feeds(record, target):
    return record["level"] <= target["level"] and record["days"] >= target["days"]


def reference_hits(records, spec):
    target = LEVEL_BY_NAME[spec["policy"]]
    rows = []
    for record in records:
        if not reference_feeds(record, target):
            continue
        score = reference_score(record, target)
        if score < spec["min_score"]:
            continue
        rows.append((score, record))
    rows.sort(key=lambda pair: (-pair[0], pair[1]["asset"]))
    return [
        {
            "id": record["asset"],
            "policy": target["name"],
            "quality": score,
            "days": record["days"],
        }
        for score, record in rows[: spec["limit"]]
    ]


def test_batch_counts_clean_and_malformed():
    lines = make_lines(11, 40) + bad_lines()
    state = pipeline.build(lines)
    report = pipeline.summarize(state)
    assert report["clips"] == 40
    assert report["rejected"] == len(bad_lines())
    assert report["total"] == len(lines)
    assert sum(report["reject_reasons"].values()) == len(bad_lines())


def test_request_shape_and_order():
    lines = make_lines(12, 60)
    state = pipeline.build(lines)
    spec = {"policy": "d1", "min_score": 300, "limit": 5}
    answer = pipeline.plan(state, spec)
    assert answer["ok"] is True
    hits = answer["hits"]
    assert isinstance(hits, list) and 0 < len(hits) <= spec["limit"]
    for hit in hits:
        assert set(hit) == {"id", "policy", "quality", "days"}
        assert isinstance(hit["id"], str)
        assert hit["policy"] == spec["policy"]
        assert isinstance(hit["quality"], int) and not isinstance(hit["quality"], bool)
        assert isinstance(hit["days"], int) and not isinstance(hit["days"], bool)
    order = [(-hit["quality"], hit["id"]) for hit in hits]
    assert order == sorted(order)


def test_score_floor_narrows_result():
    lines = make_lines(13, 80)
    records = parse_reference(lines)
    state = pipeline.build(lines)
    for spec in ([
        {"policy": "d1", "min_score": 400, "limit": 4},
        {"policy": "d2", "min_score": 350, "limit": 3},
        {"policy": "d3", "min_score": 300, "limit": 6},
    ]):
        got = [hit["id"] for hit in pipeline.plan(state, spec)["hits"]]
        want = [hit["id"] for hit in reference_hits(records, spec)]
        assert got == want, spec


def test_serialized_payload_roundtrips():
    lines = make_lines(14, 60) + bad_lines()
    records = parse_reference(lines)
    state = pipeline.build(lines)
    data = index.serialize(state["index"])
    assert isinstance(data, bytes) and data
    restored = index.deserialize(data)
    assert index.serialize(restored) == data
    for spec in ([
        {"policy": "d1", "min_score": 300, "limit": 4},
        {"policy": "d3", "min_score": 350, "limit": 3},
        {"policy": "d4", "min_score": 250, "limit": 6},
    ]):
        from_copy = query.run(restored, cache.Cache(8), spec)
        assert [hit["id"] for hit in from_copy] == [
            hit["id"] for hit in reference_hits(records, spec)
        ], spec


def test_summary_schema_and_rendered_text():
    lines = make_lines(15, 50)
    state = pipeline.build(lines)
    assert pipeline.plan(state, {"policy": "d2", "min_score": 300, "limit": 3})["ok"] is True
    report = pipeline.summarize(state)
    expected = {
        "clips",
        "rejected",
        "reject_reasons",
        "total",
        "indexed",
        "plans",
        "candidates",
        "cache_hits",
        "cache_misses",
        "top_codecs",
        "version",
    }
    assert set(report) == expected
    assert report["version"] == "1"
    assert report["plans"] == 1
    assert report["clips"] == 50
    rendered = pipeline.text(state)
    parsed = json.loads(rendered)
    assert parsed == report
    assert parsed["top_codecs"]
    for entry in parsed["top_codecs"]:
        assert isinstance(entry, list) and len(entry) == 2
        assert isinstance(entry[0], str) and isinstance(entry[1], int)