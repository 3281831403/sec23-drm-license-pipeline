"""DRM license planning pipeline

A licence service keeps a handful of release policies with their own
security level, licence term, device cap and robustness budget.  Every
asset is filed against the policies it can be served under, and a request
picks the assets that suit one policy best.

Stages talk to each other through plain dicts.  The shapes below are part of the
public contract and must stay stable:

    Record = {"id": int, "asset": str, "codec": str, "level": int, "days": int, "devices": int, "ms": int}
    Hit    = {"id": str, "policy": str, "quality": int, "days": int}
    Request = {"policy": str, "min_score": int, "limit": int}
    State  = see :mod:`drmlic.pipeline`

Target policies are ``d1``, ``d2``, ``d3``, ``d4``; the policy table
lives in :mod:`drmlic.index`.

Work is accounted in abstract units.  Every stage charges a unit for each item
it touches (a manifest line, a filed asset, a posting entry, an emitted hit).
When a caller supplies a meter the stage charges that one, otherwise it charges
a throw-away meter; that keeps the accounting free of module level state and
reproducible from run to run.
"""

__all__ = ["Meter", "__version__"]

__version__ = "1"


class Meter:
    """Accumulates abstract work units."""

    __slots__ = ("ops",)

    def __init__(self):
        self.ops = 0

    def charge(self, units=1):
        units = int(units)
        if units > 0:
            self.ops += units

    def reset(self):
        self.ops = 0

    def __repr__(self):  # pragma: no cover - debugging aid
        return "Meter(ops=%d)" % self.ops