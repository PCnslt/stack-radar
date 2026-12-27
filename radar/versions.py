"""Version parsing shared by every source."""
import re

_NUMBERS = re.compile(r"\d+(?:\.\d+)+")
_PRERELEASE = re.compile(
    r"(alpha|beta|canary|nightly|snapshot|preview|next|dev|incubating|(?<![a-z])(rc|cr|ea|m|a|b)[-.]?\d)",
    re.IGNORECASE,
)


def key(version):
    """Numeric sort key, or None when the text holds no dotted version."""
    match = _NUMBERS.search(version)
    if not match:
        return None
    parts = [int(p) for p in match.group().split(".")]
    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def is_stable(version):
    match = _NUMBERS.search(version)
    return bool(match) and not _PRERELEASE.search(version[match.end():])


def bump(old, new):
    """Name the size of an update: major, minor or patch."""
    a, b = (list(key(v)) + [0, 0, 0] for v in (old, new))
    if a[0] != b[0]:
        return "major"
    return "minor" if a[1] != b[1] else "patch"
