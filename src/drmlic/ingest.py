"""Intake for raw asset manifest lines.

A well formed line has exactly six pipe separated segments::

    asset|codec|level|days|devices|ms

Validation mirrors the ground truth parser used by the measurement script:
the asset key matches ``[a-z][a-z0-9_-]{1,15}``, the codec is one of the four
known DRMs (case insensitive), and every numeric segment is one to seven
digits inside its documented range.  Any failure drops the whole line and is
booked under one short reason code; nothing is silently coerced to zero.

Each consumed line is charged one unit, whether it is kept or rejected, so
the intake cost of a batch is exactly its line count.
"""

from __future__ import annotations

import re

from . import Meter

CODECS = ('widevine', 'playready', 'fairplay', 'clearkey')
_CODEC_BY_NAME = {name: name for name in CODECS}

LEVEL_MIN, LEVEL_MAX = 1, 3
DAYS_MIN, DAYS_MAX = 1, 3650
DEVICES_MIN, DEVICES_MAX = 1, 64
MS_MIN, MS_MAX = 1000, 3600000

_KEY = re.compile(r"[a-z][a-z0-9_-]{1,15}\Z")
_DIGITS = re.compile(r"[0-9]{1,7}\Z")


def clean_codec(codec):
    """Normalise a codec spelling to its canonical lower case name."""
    return codec.strip().lower()


def _bump(reasons, code):
    reasons[code] = reasons.get(code, 0) + 1


def _bounded_number(text, low, high):
    """Return the int behind ``text`` or ``None`` if it is out of contract."""
    if not _DIGITS.match(text):
        return None
    value = int(text)
    if not low <= value <= high:
        return None
    return value


def parse_lines(lines, meter=None):
    """Split raw lines into records.

    Returns ``(records, reasons)``.  ``reasons`` maps a short code to the
    number of lines dropped for it; records keep the acceptance order and
    carry an ``id`` starting at zero.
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
            _bump(reasons, "bad_key")
            continue
        codec = clean_codec(codec_text)
        if codec not in _CODEC_BY_NAME:
            _bump(reasons, "bad_codec")
            continue
        level = _bounded_number(level_text, LEVEL_MIN, LEVEL_MAX)
        if level is None:
            _bump(reasons, "bad_level")
            continue
        days = _bounded_number(days_text, DAYS_MIN, DAYS_MAX)
        if days is None:
            _bump(reasons, "bad_days")
            continue
        devices = _bounded_number(devices_text, DEVICES_MIN, DEVICES_MAX)
        if devices is None:
            _bump(reasons, "bad_devices")
            continue
        ms = _bounded_number(ms_text, MS_MIN, MS_MAX)
        if ms is None:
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
