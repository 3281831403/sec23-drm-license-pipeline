"""Bounded store for assembled request results.

The key of an entry is the whole request triple -- policy, score floor and
limit -- because any of the three changes the answer.  When the store is full
the least recently used resident is evicted: eviction is deterministic, so a
replayed batch produces the same residents and the same answers.

Values are copied on the way in and on the way out, so callers can never
mutate a resident and make two identical requests disagree.
"""

from __future__ import annotations

from collections import OrderedDict


class Cache:
    """A small key/value store with a bounded resident count."""

    def __init__(self, capacity=8):
        self.capacity = int(capacity)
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
            return [dict(hit) for hit in self._data[key]]
        self.misses += 1
        return None

    def put(self, spec, value):
        key = self.key_of(spec)
        stored = [dict(hit) for hit in value]
        if key in self._data:
            self._data[key] = stored
            self._data.move_to_end(key)
            return
        if self.capacity <= 0:
            return
        if len(self._data) >= self.capacity:
            self._data.pop(next(iter(self._data)))
        self._data[key] = stored

    def stats(self):
        return {"hits": self.hits, "misses": self.misses, "size": len(self._data)}

    def keys(self):
        return sorted(self._data, key=repr)
