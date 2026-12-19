import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import update_readme as readme


def page(repos, cursor=None):
    return {
        "data": {
            "search": {
                "nodes": [{"repository": repo} for repo in repos],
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
        self.assertEqual(readme.fetch_all_contributed_repos_via_search(), ["org/app", "org/lib"])
        self.assertIn("is:public", fetch.call_args.args[1]["query"])
        self.assertEqual(fetch.call_args.args[1]["after"], "next")

    def test_replace_only_generated_section_and_repeat(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "README.md"
            path.write_text(f"before\n{readme.MARKER_START}\nold\n{readme.MARKER_END}\nafter\n")
            with patch.object(readme, "README_PATH", path):
                readme.update_readme(["org/lib"])
                result = path.read_text()
                self.assertTrue(result.startswith(f"before\n{readme.MARKER_START}\n"))
                self.assertTrue(result.endswith(f"{readme.MARKER_END}\nafter\n"))
                self.assertNotIn("old", result)
                self.assertIn("https://github.com/org/lib/pulls", result)
                readme.update_readme(["org/lib"])
                self.assertEqual(path.read_text(), result)
