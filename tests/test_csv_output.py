import csv
import io
import unittest

from scripts.collect_external_oss_prs import csv_bytes, safe_csv_cell


class CsvOutputTests(unittest.TestCase):
    def test_formula_prefixes(self):
        for prefix in "=+-@＝＋－＠\t\r\n":
            for padding in ("", "  ", "\ufeff", "\u200b", "\u3000"):
                value = padding + prefix + "1+2"
                with self.subTest(value=value):
                    escaped = safe_csv_cell(value)
                    self.assertEqual(escaped, "[text] " + value)
                    self.assertEqual(safe_csv_cell(escaped), escaped)

    def test_csv_round_trip(self):
        row = {
            "title": '=1,"quoted"\r\n@next',
            "repository": "+repo",
            "pr_number": 42,
            "note": "修正: a+b=c",
            "empty": "",
        }
        original = row.copy()
        data = csv_bytes([row], list(row))
        self.assertTrue(data.startswith(b"\xef\xbb\xbf"))
        self.assertTrue(data.endswith(b"\r\n"))
        parsed = list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline="")))
        self.assertEqual(
            parsed,
            [
                {
                    **original,
                    "title": "[text] " + original["title"],
                    "repository": "[text] +repo",
                    "pr_number": "42",
                }
            ],
        )
        self.assertEqual(row, original)
        self.assertEqual(safe_csv_cell(42), 42)
