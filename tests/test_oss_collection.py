import unittest
from datetime import date
from unittest.mock import Mock

from scripts.collect_external_oss_prs import collect, search_window, timestamp


class CollectionTests(unittest.TestCase):
    def setUp(self):
        self.api = Mock()
        self.start = timestamp("2026-03-31T15:00:00Z")  # 4月1日 00:00 JST
        url = "https://github.com/org/lib/pull/1"
        self.search = {"total_count": 1, "items": [{"id": 1, "html_url": url}]}
        self.pr = {
            "base": {"repo": {"full_name": "org/lib"}},
            "user": {"login": "author"},
            "merged": True,
            "merged_at": "2026-03-31T15:00:00Z",
            "created_at": "2026-03-31T14:59:59Z",
            "closed_at": "2026-03-31T15:00:00Z",
            "title": "Fix",
            "state": "closed",
            "html_url": url,
        }
        self.repo = {"private": False, "owner": {"login": "org"}, "fork": False}
        self.api.get.side_effect = [self.search, self.pr, self.repo]

    def test_merge_at_japanese_fiscal_year_start(self):
        rows, summary, report = collect(self.api, "author", 2026, self.start)
        self.assertEqual([row["repository"] for row in rows], ["org/lib"])
        self.assertEqual(summary[0]["created_before_fy_pr_count"], 1)
        self.assertEqual(summary[0]["created_in_fy_pr_count"], 0)
        self.assertEqual(report["pr_count"], 1)

    def test_previous_year_merge_excluded(self):
        self.pr["merged_at"] = "2026-03-31T14:59:59Z"
        rows, summary, _ = collect(self.api, "author", 2026, self.start)
        self.assertEqual((rows, summary), ([], []))

    def test_private_repository_stops_export(self):
        self.repo["private"] = True
        with self.assertRaisesRegex(RuntimeError, "private repository"):
            collect(self.api, "author", 2026, self.start)

    def test_duplicate_search_results_rejected(self):
        day = date(2026, 4, 1)
        self.search.update(total_count=2, items=[{"id": 1}, {"id": 1}])
        with self.assertRaisesRegex(RuntimeError, "duplicates"):
            search_window(self.api, "author", day, day, [])
