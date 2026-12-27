"""Compare versions such as 1.4.0 and 2.0.0-rc.1."""
import re
from functools import total_ordering

PATTERN = re.compile(r"(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?$")


@total_ordering
class Version:
    def __init__(self, text):
        match = PATTERN.match(text)
        if not match:
            raise ValueError(f"not a version: {text!r}")
        self.text = text
        self.numbers = tuple(int(part) for part in match.group(1, 2, 3))
        self.pre = match.group(4)

    def _key(self):
        # A release comes after all of its pre-releases.
        return self.numbers, self.pre is None, self.pre or ""

    def __eq__(self, other):
        return self._key() == other._key()

    def __lt__(self, other):
        return self._key() < other._key()

    def __hash__(self):
        return hash(self._key())

    def __repr__(self):
        return f"Version({self.text!r})"


def latest(texts, allow_pre=False):
    """Return the text of the newest version, or None when there is none."""
    versions = [Version(text) for text in texts]
    if not allow_pre:
        versions = [version for version in versions if version.pre is None]
    return max(versions).text if versions else None
