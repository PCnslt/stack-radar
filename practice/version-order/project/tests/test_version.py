import unittest

from semver_lite import Version, latest


class Order(unittest.TestCase):
    def test_numbers(self):
        self.assertLess(Version("1.9.0"), Version("1.10.0"))

    def test_release_after_pre_release(self):
        self.assertLess(Version("1.0.0-rc.1"), Version("1.0.0"))
        self.assertLess(Version("1.0.0-alpha"), Version("1.0.0-beta"))

    def test_latest(self):
        self.assertEqual(latest(["1.0.0", "1.1.0", "2.0.0-rc.1"]), "1.1.0")
        self.assertIsNone(latest([]))
