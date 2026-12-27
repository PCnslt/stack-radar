import unittest

from tinycsv import format_line, parse_line


class Hidden(unittest.TestCase):
    def test_round_trip(self):
        for fields in (['say "hi"', "b"], ['"'], ['""', ""], ["", "a"], ['a"b,c"', 'd'], ["", "", ""]):
            self.assertEqual(parse_line(format_line(fields)), fields)

    def test_empty_quoted_field(self):
        self.assertEqual(parse_line('"",a'), ["", "a"])

    def test_other_separator(self):
        self.assertEqual(parse_line('"a""b;c";d', ";"), ['a"b;c', "d"])
