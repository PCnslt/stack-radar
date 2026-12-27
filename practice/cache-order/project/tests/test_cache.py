import unittest
from unittest import mock

from boundcache import Cache, clock


class Basics(unittest.TestCase):
    def test_get_and_set(self):
        cache = Cache(2)
        cache.set("a", 1)
        self.assertEqual(cache.get("a"), 1)
        self.assertEqual(cache.get("b", 9), 9)

    def test_drops_the_least_recently_used(self):
        cache = Cache(2)
        cache.set("a", 1)
        cache.set("b", 2)
        cache.get("a")
        cache.set("c", 3)
        self.assertIsNone(cache.get("b"))
        self.assertEqual(cache.get("a"), 1)

    def test_lifetime(self):
        cache = Cache(2, lifetime=10)
        with mock.patch.object(clock, "now", return_value=0):
            cache.set("a", 1)
        with mock.patch.object(clock, "now", return_value=10):
            self.assertIsNone(cache.get("a"))
