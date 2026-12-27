"""Call a function again when it fails."""


class GaveUp(Exception):
    """All attempts failed."""


def retry(function, attempts=3, errors=(OSError,)):
    """Return function(), trying up to `attempts` times."""
    last = None
    for _ in range(attempts):
        try:
            return function()
        except errors as error:
            last = error
    raise GaveUp(f"failed {attempts} times") from last
