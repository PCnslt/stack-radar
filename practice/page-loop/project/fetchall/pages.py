"""Read every page of a listing."""
from .retry import retry


def collect(fetch, size=100, limit=None):
    """Return all items from fetch(page, size), or the first `limit` items.

    Pages start at 1. A page with fewer than `size` items is the last one.
    """
    items = []
    page = 1
    while True:
        batch = retry(lambda: fetch(page, size))
        items.extend(batch)
        if len(batch) < size:
            return items
        if limit is not None and len(items) >= limit:
            return items[:limit]
        page += 1
