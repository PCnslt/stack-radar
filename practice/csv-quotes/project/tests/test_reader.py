import unittest

from tinycsv import parse_line, read


class Reader(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(parse_line("a,b,c"), ["a", "b", "c"])

    def test_separator_inside_quotes(self):
        self.assertEqual(parse_line('"a,b",c'), ["a,b", "c"])

    def test_read(self):
        self.assertEqual(read("x,y\n1,2\n"), [{"x": "1", "y": "2"}])
