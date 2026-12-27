import unittest

from fetchall import collect


def listing(total):
    return lambda page, size: list(range(total))[(page - 1) * size:page * size]


class Collect(unittest.TestCase):
    def test_all_pages(self):
        self.assertEqual(collect(listing(25), size=10), list(range(25)))

    def test_exact_page(self):
        self.assertEqual(collect(listing(20), size=10), list(range(20)))

    def test_limit(self):
        self.assertEqual(collect(listing(50), size=10, limit=12), list(range(12)))
