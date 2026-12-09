"""Intake for raw asset manifest lines.

The collector that hands these lines over already drops most of the junk
upstream, so intake stays forgiving: a line that splits into six segments is
kept, and a number that does not parse becomes zero rather than costing the
whole asset.  Downstream stages assume the six documented segments are
present.

Each line is charged one unit for the split plus one unit per segment
normalised, so a normal line costs three units.
"""

from __future__ import annotations

from . import Meter

CODECS = ('widevine', 'playready', 'fairplay', 'clearkey')


def clean_codec(codec):
    """Normalise a codec spelling for display."""
    return codec.strip()


def _bump(reasons, code):
    reasons[code] = reasons.get(code, 0) + 1


def _number(text):
    try:
        return int(text)
    except ValueError:
        return 0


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
        text = line.strip()
        parts = text.split("|")
        if len(parts) != 6:
            _bump(reasons, "bad_fields")
            continue
        meter.charge(2)
        asset, codec, level_text, days_text, devices_text, ms_text = parts
        records.append(
            {
                "id": len(records),
                                "id": len(records),
                "asset": asset,
                "codec": clean_codec(codec),
                "level": _number(level_text),
                "days": _number(days_text),
                "devices": _number(devices_text),
                "ms": _number(ms_text),
            }
        )
    return records, reasons