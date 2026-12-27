import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from radar import fix, send
from tests.test_fix import BUGGY, git

TARGET = {"repo": "o/toy", "base": "main", "send": "auto", "sign_off": True,
          "rule": {"file": "AI.md", "quote": "Agents may open pull requests.", "url": "https://x/AI.md"}}
PATCH = """diff --git a/calc.py b/calc.py
--- a/calc.py
+++ b/calc.py
@@ -1,2 +1,2 @@
 def add(a, b):
-    return a - b
+    return a + b
"""
DRAFT = {"outcome": "fixed", "repo": "o/toy", "number": 7, "url": "https://github.com/o/toy/issues/7",
         "title": "Fix add", "why": "It subtracted, see @bob at https://evil.example.", "models": ["m1"],
         "base_commit": "c"}
SETTINGS = {"home": "PCnslt/stack-radar", "user": "PCnslt", "send_token": "t", "home_token": "h",
            "sign_off": "Real Name <real@example.com>"}


class GitHub:
    """Stands in for the GitHub API and records what would be written."""

    def __init__(self, rule=TARGET["rule"]["quote"], open_prs=0, old_state=None, fail=()):
        self.rule, self.open_prs, self.old_state, self.fail = rule, open_prs, old_state, fail
        self.writes = []

    def __call__(self, method, path, token, body=None):
        if any(part in path for part in self.fail) and method == "POST":
            raise OSError("refused")
        if method == "POST":
            self.writes.append((path, body))
            if path.endswith("/forks"):
                return {"full_name": "PCnslt/toy"}
            return {"html_url": f"https://github.com{path}/99", "number": 99}
        if path.startswith("/search/issues"):
            return {"total_count": self.open_prs}
        if "/pulls/" in path:
            return self.old_state
        return {}


class Send(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.fork = self.root / "fork"
        self.fork.mkdir()
        git(self.fork, "init", "-q", "-b", "main")
        (self.fork / "calc.py").write_text(BUGGY)
        git(self.fork, "add", ".")
        git(self.fork, "commit", "-qm", "start")

    def deliver(self, github, target=TARGET, tried=(), settings=SETTINGS, patch=PATCH):
        with mock.patch.object(send, "api", github), \
                mock.patch.object(send, "clone_url", lambda repo: str(self.fork)), \
                mock.patch.object(send.sources, "fetch_github_file", return_value=f"text {github.rule} text"):
            return send.deliver(target, dict(DRAFT), patch, list(tried), settings, date(2026, 12, 27))

    def paths(self, github):
        return [path for path, _ in github.writes]

    def test_sends_where_the_rules_allow_it(self):
        github = GitHub()
        entry = self.deliver(github)
        self.assertEqual((entry["result"], entry["pull"]), ("sent", 99))
        path, body = github.writes[-1]
        self.assertEqual((path, body["head"], body["base"]), ("/repos/o/toy/pulls", "PCnslt:fix-issue-7", "main"))
        self.assertIn("- Closes: #7", body["body"])
        self.assertIn("agent PR", body["body"])
        self.assertIn("m1", body["body"])
        self.assertNotIn("@bob", body["body"])
        self.assertNotIn("evil", body["body"])
        log = send.git(self.fork, "log", "-1", "--format=%an <%ae>|%B", "fix-issue-7")
        self.assertIn("Real Name <real@example.com>|", log)  # sign-off checks compare it with the author
        self.assertIn("Signed-off-by: Real Name <real@example.com>", log)
        self.assertIn("Assisted-by: m1", log)
        self.assertIn("a + b", send.git(self.fork, "show", "fix-issue-7:calc.py"))

    def test_holds_instead_of_sending(self):
        recent = [{"url": str(i), "repo": "o/x", "result": "sent", "date": "2026-12-20", "pull": i}
                  for i in range(send.MONTHLY)]
        rejected = [{"url": "1", "repo": "o/toy", "result": "sent", "date": "2026-01-01", "pull": 5}]
        cases = {
            "rules changed": dict(github=GitHub(rule="No bots.")),
            "one is open": dict(github=GitHub(open_prs=1)),
            "monthly limit": dict(github=GitHub(old_state={"state": "open"}), tried=recent),
            "was closed": dict(github=GitHub(old_state={"state": "closed", "merged_at": None}), tried=rejected),
            "person to send": dict(github=GitHub(), target={**TARGET, "send": "hold"}),
            "needs a real name": dict(github=GitHub(), target={**TARGET, "send": "hold", "held_because": "it needs a real name"}),
            "SIGN_OFF": dict(github=GitHub(), settings={**SETTINGS, "sign_off": ""}),
            "SEND_TOKEN": dict(github=GitHub(), settings={**SETTINGS, "send_token": ""}),
            "sending failed": dict(github=GitHub(fail=("/pulls",))),
        }
        for reason, case in cases.items():
            with self.subTest(reason):
                entry = self.deliver(**case)
                github = case["github"]
                self.assertEqual(entry["result"], "held")
                self.assertNotIn("/repos/o/toy/pulls", self.paths(github))
                path, body = github.writes[-1]
                self.assertEqual(path, "/repos/PCnslt/stack-radar/issues")
                self.assertIn(reason, body["body"])
                self.assertIn("a + b", body["body"])
                self.assertNotIn("https://github.com/o/toy/issues/7", body["body"])
                git(self.fork, "branch", "-f", "fix-issue-7", "main")

    def test_a_merged_pull_request_does_not_stop_the_next(self):
        merged = [{"url": "1", "repo": "o/toy", "result": "sent", "date": "2026-01-01", "pull": 5}]
        github = GitHub(old_state={"state": "closed", "merged_at": "2026-01-03"})
        self.assertEqual(self.deliver(github, tried=merged)["result"], "sent")

    def test_checks_the_patch_again(self):
        github = GitHub()
        with self.assertRaises(fix.Refused):
            self.deliver(github, patch=PATCH.replace("calc.py", ".github/x.yml"))
        self.assertEqual(github.writes, [])

    def test_failed_drafts_are_only_recorded(self):
        github = GitHub()
        with mock.patch.object(send, "api", github):
            entry = send.deliver(TARGET, {**DRAFT, "outcome": "gave up", "reason": "unclear"}, "", [], SETTINGS,
                                 date(2026, 12, 27))
        self.assertEqual((entry["result"], github.writes), ("gave up", []))

    def test_an_old_fork_that_conflicts_is_held(self):
        (self.fork / "calc.py").write_text("something else\n")
        git(self.fork, "commit", "-qam", "drift")
        self.assertEqual(self.deliver(GitHub())["result"], "held")


if __name__ == "__main__":
    unittest.main()
