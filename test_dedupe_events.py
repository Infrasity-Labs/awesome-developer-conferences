import tempfile
import unittest
from pathlib import Path

import dedupe_events

TABLE_HEAD = (
    "| Event Name | Date | Location | Register |\n"
    "|------------|------|----------|----------|\n"
)
# A non-event table in the same file: rows here must never be deduplicated.
REGION_TABLE = (
    "| Region | Upcoming | New | |\n"
    "|:--|--:|--:|:--|\n"
    "| [Europe](events/europe.md) | **10** | +1 | bar |\n"
    "| [Europe](events/europe.md) | **10** | +1 | bar |\n"
)


class CleanFileTest(unittest.TestCase):
    def clean(self, rows):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "events.md"
        path.write_text(TABLE_HEAD + rows + "\n" + REGION_TABLE, encoding="utf-8")
        removed = dedupe_events.clean_file(str(path))
        return removed, path.read_text(encoding="utf-8")

    def test_true_duplicate_row_is_removed(self):
        rows = (
            "| PyCon 2027 | 2027-04-10 | Berlin, Germany | [↗](https://a.example) |\n"
            "| PyCon Conference 2027 | 2027-04-12 | Berlin (Germany) | [↗](https://b.example) |\n"
        )
        removed, result = self.clean(rows)

        self.assertEqual(removed, 1)
        self.assertEqual(result.count("PyCon"), 1)

    def test_same_series_different_city_is_kept(self):
        rows = (
            "| PyCon 2027 | 2027-04-10 | Berlin, Germany | [↗](https://a.example) |\n"
            "| PyCon 2027 | 2027-04-10 | Paris, France | [↗](https://b.example) |\n"
        )
        removed, result = self.clean(rows)

        self.assertEqual(removed, 0)
        self.assertIn("Berlin, Germany", result)
        self.assertIn("Paris, France", result)

    def test_same_series_different_month_is_kept(self):
        rows = (
            "| PyCon 2027 | 2027-04-10 | Berlin, Germany | [↗](https://a.example) |\n"
            "| PyCon 2027 | 2027-09-10 | Berlin, Germany | [↗](https://b.example) |\n"
        )
        removed, result = self.clean(rows)

        self.assertEqual(removed, 0)

    def test_inline_html_badge_does_not_hide_duplicate(self):
        rows = (
            '| PyCon 2027 | 2027-04-10 | Berlin, Germany | [↗](https://a.example) |\n'
            '| PyCon 2027 <img src="./.github/assets/new.svg" height="16" alt="new"> '
            '| 2027-04-10 | Berlin, Germany | [↗](https://b.example) |\n'
        )
        removed, _ = self.clean(rows)

        self.assertEqual(removed, 1)

    def test_non_event_tables_are_not_deduplicated(self):
        removed, result = self.clean("")

        self.assertEqual(removed, 0)
        self.assertEqual(result.count("| [Europe](events/europe.md)"), 2)


if __name__ == "__main__":
    unittest.main()
