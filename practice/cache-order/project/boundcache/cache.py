"""A small cache with a size limit and an optional lifetime."""
from . import clock


class Cache:
    """Keep up to `size` entries and drop the least recently used one when full."""

    def __init__(self, size, lifetime=None):
        if size < 1:
            raise ValueError("size must be at least 1")
        self.size = size
        self.lifetime = lifetime
        self._entries = {}

    def __len__(self):
        return len(self._entries)

    def _expired(self, stored):
        return self.lifetime is not None and clock.now() - stored >= self.lifetime

    def get(self, key, default=None):
        if key not in self._entries:
            return default
        value, stored = self._entries[key]
        if self._expired(stored):
            del self._entries[key]
            return default
        self._entries[key] = self._entries.pop(key)
        return value

    def set(self, key, value):
        if len(self._entries) >= self.size:
            oldest = next(iter(self._entries))
            del self._entries[oldest]
        self._entries[key] = (value, clock.now())
