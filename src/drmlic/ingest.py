"""Intake for raw asset manifest lines.

A line is kept only when it carries the six documented segments and every
segment satisfies the published contract:

* ``asset`` matches ``[a-z][a-z0-9_-]{1,15}``;
* ``codec`` is one of the four known schemes (case insensitive on the wire,
  normalised to lower case);
* ``level`` is an integer in 1..3;
* ``days`` is an integer in 1..3650;
* ``devices`` is an integer in 1..64;
* ``ms`` is an integer in 1000..3600000.

The first failed check gives the rejection reason, so every dropped line is
accounted under exactly one code and nothing is silently coerced to zero.

Each manifest line costs one unit, whether it is kept or dropped.
"""

from __future__ import annotations

import re

from . import Meter

CODECS = ('widevine', 'playready', 'fairplay', 'clearkey')

LEVEL_MIN, LEVEL_MAX = 1, 3
DAYS_MIN, DAYS_MAX = 1, 3650
DEVICES_MIN, DEVICES_MAX = 1, 64
MS_MIN, MS_MAX = 1000, 3600000

_KEY = re.compile(r"[a-z][a-z0-9_-]{1,15}\Z")
_DIGITS = re.compile(r"[0-9]{1,7}\Z")


def clean_codec(codec):
    """Normalise a codec spelling for display."""
    return codec.lower()


def _bump(reasons, code):
    reasons[code] = reasons.get(code, 0) + 1


def _parse_int(text):
    """Strict non-negative integer parse; ``None`` when not plain digits."""
    if not _DIGITS.match(text):
        return None
    return int(text)


def parse_lines(lines, meter=None):
    """Split raw lines into records.

    Returns ``(records, reasons)``.  ``reasons`` maps a short code to the number
    of lines dropped for it; ids are assigned in acceptance order starting at 0.
    """
    meter = meter if meter is not None else Meter()
    records = []
    reasons = {}
    for line in lines:
        meter.charge(1)
        parts = line.strip().split("|")
        if len(parts) != 6:
            _bump(reasons, "bad_fields")
            continue
        asset, codec_text, level_text, days_text, devices_text, ms_text = parts

        if not _KEY.match(asset):
            _bump(reasons, "bad_asset")
            continue

        codec = clean_codec(codec_text)
        if codec not in CODECS:
            _bump(reasons, "bad_codec")
            continue

        level = _parse_int(level_text)
        if level is None or not LEVEL_MIN <= level <= LEVEL_MAX:
            _bump(reasons, "bad_level")
            continue

        days = _parse_int(days_text)
        if days is None or not DAYS_MIN <= days <= DAYS_MAX:
            _bump(reasons, "bad_days")
            continue

        devices = _parse_int(devices_text)
        if devices is None or not DEVICES_MIN <= devices <= DEVICES_MAX:
            _bump(reasons, "bad_devices")
            continue

        ms = _parse_int(ms_text)
        if ms is None or not MS_MIN <= ms <= MS_MAX:
            _bump(reasons, "bad_ms")
            continue

        records.append(
            {
                "id": len(records),
                "asset": asset,
                "codec": codec,
                "level": level,
                "days": days,
                "devices": devices,
                "ms": ms,
            }
        )
    return records, reasons
