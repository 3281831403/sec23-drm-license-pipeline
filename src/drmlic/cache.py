"""Bounded store for assembled request results.

The key of an entry is the whole request shape (policy, score floor, limit):
all three decide which hits belong in the answer, so two requests that
differ in any field must never share a resident.

The store never exceeds its capacity.  At capacity the least recently used
resident is evicted; reads and writes both refresh residency, which makes
admission and eviction fully deterministic instead of relying on a random
victim.  A capacity of zero keeps nothing at all.

Values are handed back exactly as they were stored.
"""

from __future__ import annotations

from collections import OrderedDict


class Cache:
    """A small key/value store with a bounded resident count."""

    def __init__(self, capacity=8):
        self.capacity = max(0, int(capacity))
        self._data = OrderedDict()
        self.hits = 0
        self.misses = 0

    @staticmethod
    def key_of(spec):
        return (spec["policy"], spec["min_score"], spec["limit"])

    def get(self, spec):
        key = self.key_of(spec)
        if key in self._data:
            self.hits += 1
            self._data.move_to_end(key)
            return self._data[key]
        self.misses += 1
        return None

    def put(self, spec, value):
        if self.capacity == 0:
            return
        key = self.key_of(spec)
        if key in self._data:
            self._data.move_to_end(key)
        else:
            if len(self._data) >= self.capacity:
                self._data.pop(next(iter(self._data)))
        self._data[key] = value

    def stats(self):
        return {"hits": self.hits, "misses": self.misses, "size": len(self._data)}

    def keys(self):
        return sorted(self._data, key=repr)
