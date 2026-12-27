import unittest

from boundcache import Cache


class Hidden(unittest.TestCase):
    def test_update_keeps_the_others(self):
        cache = Cache(2)
        cache.set("a", 1)
        cache.set("b", 2)
        cache.set("b", 3)
        self.assertEqual((cache.get("a"), cache.get("b"), len(cache)), (1, 3, 2))

    def test_update_counts_as_use(self):
        cache = Cache(2)
        cache.set("a", 1)
        cache.set("b", 2)
        cache.set("a", 5)
        cache.set("c", 3)
        self.assertEqual((cache.get("a"), cache.get("b"), cache.get("c")), (5, None, 3))

    def test_size_one(self):
        cache = Cache(1)
        cache.set("a", 1)
        cache.set("a", 2)
        self.assertEqual(cache.get("a"), 2)
        cache.set("b", 3)
        self.assertEqual((cache.get("a"), cache.get("b"), len(cache)), (None, 3, 1))
