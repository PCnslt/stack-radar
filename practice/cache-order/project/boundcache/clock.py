"""Time source, separate so that tests can replace it."""
import time


def now():
    return time.monotonic()
