import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from radar import scout


def item(number, title="Fix it"):
    return {"repository_url": "https://api.github.com/repos/o/r", "number": number, "title": title,
            "html_url": f"https://github.com/o/r/issues/{number}", "created_at": "2026-01-02T00:00:00Z",
            "comments": 3}


class Scout(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "projects.json").write_text('["o/r"]')

    def go(self, *items):
        messages = []
        with mock.patch.object(scout.sources, "fetch_json", return_value={"items": list(items)}), \
                mock.patch.object(scout, "ai_guides", return_value=["[AI_POLICY.md](u)"]):
            scout.run(self.root, date(2026, 1, 14), messages.append)
        return messages

    def test_commits_only_when_the_list_changes(self):
        self.assertEqual(self.go(item(1), item(2)), ["Open issues: 2 new, 0 gone, 2 listed"])
        self.assertEqual(self.go(item(2), item(1)), [])
        self.assertEqual(self.go(item(2), item(3)), ["Open issues: 1 new, 1 gone, 2 listed"])
        self.assertEqual(self.go(), ["Open issues: 0 new, 2 gone, 0 listed"])
        self.assertEqual(json.loads((self.root / "data/issues.json").read_text()), [])

    def test_titles_cannot_break_the_table(self):
        self.go(item(1, "a | b @someone <img>"))
        text = (self.root / "OPPORTUNITIES.md").read_text()
        self.assertIn(r"a \| b \@someone \<img\>", text)
        self.assertIn("AI_POLICY.md", text)

    def test_query_excludes_claimed_issues(self):
        q = scout.query(["o/r"], date(2026, 4, 1))
        for part in ("is:open", "no:assignee", "-linked:pr", "updated:>=2026-01-01", "repo:o/r"):
            self.assertIn(part, q)


if __name__ == "__main__":
    unittest.main()
