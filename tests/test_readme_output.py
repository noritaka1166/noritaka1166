import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import update_readme as readme


def page(repos, cursor=None):
    return {
        "data": {
            "search": {
                "issueCount": len(repos),
                "nodes": [
                    {"repository": repo, "id": str(i), "mergedAt": "2026-04-01T00:00:00Z"}
                    for i, repo in enumerate(repos)
                ],
                "pageInfo": {"hasNextPage": cursor is not None, "endCursor": cursor},
            }
        }
    }


class ReadmeTests(unittest.TestCase):
    @patch("update_readme.fetch_search_page")
    def test_only_unique_public_external_repos_across_pages(self, fetch):
        public = {"visibility": "PUBLIC", "owner": {"login": "org"}, "nameWithOwner": "org/lib"}
        own = {
            **public,
            "owner": {"login": readme.USERNAME},
            "nameWithOwner": f"{readme.USERNAME}/own",
        }
        fetch.side_effect = [
            page(
                [public, own, None, {}, {"visibility": "PRIVATE"}, {"visibility": "INTERNAL"}],
                "next",
            ),
            page([public, {**public, "nameWithOwner": "org/app"}]),
        ]
        self.assertEqual(
            sorted(repo for repo, _ in readme.fetch_contributions()), ["org/app", "org/lib"]
        )
        self.assertIn("is:public", fetch.call_args.args[1]["query"])
        self.assertEqual(fetch.call_args.args[1]["after"], "next")

    @patch("update_readme.fetch_search_page")
    def test_reject_truncated_search(self, fetch):
        response = page([])
        response["data"]["search"]["issueCount"] = 1001
        fetch.return_value = response
        with self.assertRaisesRegex(RuntimeError, "search limit"):
            readme.fetch_contributions()

    def test_dashboard_counts_at_jst_boundary(self):
        now = readme.timestamp("2026-04-01T12:00:00Z")
        entries = [
            ("old/lib", readme.timestamp("2026-03-31T14:59:59Z")),
            ("org/lib", readme.timestamp("2026-03-31T15:00:00Z")),
            ("org/lib", now),
            ("org/app", now),
        ]
        result = readme.render_impact(entries, now)
        self.assertIn("| All time | **4** | 3 | 2 |", result)
        self.assertIn("| FY 2026 | **3** | 2 | 1 |", result)
        self.assertIn("| FY 2025 | **1** | 1 | 1 |", result)

    def test_dashboard_shows_contributing_years_in_descending_order(self):
        now = readme.timestamp("2026-06-01T00:00:00Z")
        entries = [
            ("old/lib", readme.timestamp("2025-06-01T00:00:00Z")),
            ("new/lib", readme.timestamp("2027-04-01T00:00:00Z")),
            ("new/app", readme.timestamp("2027-04-02T00:00:00Z")),
        ]
        result = readme.render_impact(entries, now)
        self.assertIn("| FY 2027 | **2** | 2 | 1 |", result)
        self.assertIn("| FY 2026 | **0** | 0 | 0 |", result)
        self.assertIn("| FY 2025 | **1** | 1 | 1 |", result)
        self.assertLess(result.index("FY 2027"), result.index("FY 2026"))
        self.assertLess(result.index("FY 2026"), result.index("FY 2025"))
        self.assertNotIn("FY 2024", result)

    def test_replace_only_generated_section_and_repeat(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "README.md"
            path.write_text(
                f"{readme.IMPACT_START}\nstale\n{readme.IMPACT_END}\nbefore\n{readme.MARKER_START}\nold\n{readme.MARKER_END}\nafter\n"
            )
            with patch.object(readme, "README_PATH", path):
                readme.update_readme([("org/lib", readme.datetime.now(readme.JST))])
                result = path.read_text()
                self.assertIn(f"{readme.IMPACT_END}\nbefore\n{readme.MARKER_START}", result)
                self.assertIn("| All time | **1** | 1 | 1 |", result)
                self.assertNotIn("stale", result)
                self.assertTrue(result.endswith(f"{readme.MARKER_END}\nafter\n"))
                self.assertNotIn("old", result)
                self.assertIn("https://github.com/org/lib/pulls", result)
                readme.update_readme([("org/lib", readme.datetime.now(readme.JST))])
                self.assertEqual(path.read_text(), result)
