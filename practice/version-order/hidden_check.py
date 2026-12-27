import random
import unittest

from semver_lite import Version, latest

ORDER = ["1.0.0-1", "1.0.0-2", "1.0.0-10", "1.0.0-alpha", "1.0.0-alpha.1", "1.0.0-alpha.beta", "1.0.0-beta",
         "1.0.0-beta.2", "1.0.0-beta.11", "1.0.0-rc.1", "1.0.0", "1.0.1-0"]


class Hidden(unittest.TestCase):
    def test_full_order(self):
        mixed = ORDER[:]
        random.Random(1).shuffle(mixed)
        self.assertEqual([v.text for v in sorted(map(Version, mixed))], ORDER)

    def test_latest_and_hash(self):
        self.assertEqual(latest(["1.0.0-rc.2", "1.0.0-rc.10"], allow_pre=True), "1.0.0-rc.10")
        self.assertEqual(len({Version("1.0.0-rc.1"), Version("1.0.0-rc.1"), Version("1.0.0")}), 2)
