import unittest

from fetchall import collect


class Hidden(unittest.TestCase):
    def test_limit(self):
        calls = []

        def fetch(page, size):
            calls.append(page)
            return list(range(30))[(page - 1) * size:page * size]

        self.assertEqual(collect(fetch, size=100, limit=5), [0, 1, 2, 3, 4])
        self.assertEqual(collect(fetch, size=10, limit=25), list(range(25)))
        self.assertEqual(collect(fetch, size=10, limit=99), list(range(30)))
        self.assertEqual(collect(fetch, size=10), list(range(30)))
        calls.clear()
        self.assertEqual(collect(fetch, limit=0), [])
        self.assertEqual(calls, [])
