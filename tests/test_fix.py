import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from radar import fix

BUGGY = "def add(a, b):\n    return a - b\n"
TEST = ("import unittest\nfrom calc import add\n\n\nclass T(unittest.TestCase):\n"
        "    def test_add(self):\n        self.assertEqual(add(2, 2), 4)\n")
TARGET = {
    "repo": "o/toy", "base": "main", "test": "python3 -B -m unittest {args}", "args": r"(?P<target>test_\w+)",
    "failed": r"FAILED \(failures=", "passed": r"Ran [1-9]\d* tests?[\s\S]*OK", "full": "python3 -B -m unittest",
    "checks": [],
}
ISSUE = {"number": 7, "title": "add subtracts", "body": "add(2, 2) returns 0", "url": "u"}


def git(folder, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=folder, check=True,
                   capture_output=True)


class HostSandbox:
    """Runs the toy project's commands directly. Real runs use fix.Sandbox, which is a container."""

    def __init__(self, folder):
        self.folder = folder

    def run(self, command):
        done = subprocess.run(["sh", "-c", command], cwd=self.folder, capture_output=True, text=True)
        return done.returncode, done.stdout + done.stderr


class Script:
    """A model that replies with prepared actions."""

    def __init__(self, *actions):
        self.actions = list(actions)
        self.seen = []

    def __call__(self, messages):
        self.seen.append(messages[-1]["content"])
        if not self.actions:
            return json.dumps({"action": "give_up", "reason": "script over"}), "fake"
        action = self.actions.pop(0)
        return (action if isinstance(action, str) else json.dumps(action)), "fake"


CREATE_TEST = {"action": "create", "path": "test_add.py", "text": TEST}
TEST_DONE = {"action": "done", "test": "test_add"}
FIX = {"action": "edit", "path": "calc.py", "old": "a - b", "new": "a + b"}
FIX_DONE = {"action": "done", "title": "Fix add", "why": "It subtracted."}
APPROVE = {"ok": True, "reason": "good"}


class Toy(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        origin = root / "origin"
        origin.mkdir()
        git(origin, "init", "-q", "-b", "main")
        (origin / "calc.py").write_text(BUGGY)
        (origin / "uv.lock").write_text("x\n")
        git(origin, "add", ".")
        git(origin, "commit", "-qm", "start")
        self.work = fix.Workspace(root / "job", str(origin), "main")

    def draft(self, *actions):
        self.model = Script(*actions)
        return fix.draft(TARGET, ISSUE, self.work, HostSandbox(self.work.tree), self.model)


class Draft(Toy):
    def test_a_proven_fix_is_accepted(self):
        result = self.draft(CREATE_TEST, TEST_DONE, FIX, FIX_DONE, APPROVE)
        self.assertEqual((result["outcome"], result["title"], result["models"]), ("fixed", "Fix add", ["fake"]))
        self.assertIn("+    return a + b", self.work.patch())
        self.assertIn("test_add.py", self.work.patch())

    def test_a_test_that_passes_before_the_fix_is_refused(self):
        useless = {**CREATE_TEST, "text": TEST.replace("4)", "0)")}
        result = self.draft(useless, TEST_DONE)
        self.assertEqual(result["outcome"], "gave up")
        self.assertIn("must fail", self.model.seen[-1])

    def test_a_test_that_crashes_is_not_a_reproduction(self):
        self.draft({**CREATE_TEST, "text": "import nothing_here\n"}, TEST_DONE)
        self.assertIn("must fail", self.model.seen[-1])

    def test_weakening_the_test_is_refused(self):
        cheat = {"action": "edit", "path": "test_add.py", "old": "4)", "new": "0)"}
        result = self.draft(CREATE_TEST, TEST_DONE, cheat, FIX_DONE)
        self.assertEqual(result["outcome"], "gave up")
        self.assertIn("must stay", self.model.seen[-1])

    def test_a_fix_that_does_not_work_is_refused(self):
        wrong = {**FIX, "new": "a * b + 1"}
        result = self.draft(CREATE_TEST, TEST_DONE, wrong, FIX_DONE)
        self.assertEqual(result["outcome"], "gave up")

    def test_a_fix_that_breaks_other_tests_is_refused(self):
        (self.work.tree / "test_old.py").write_text(TEST.replace("4)", "0)"))
        self.assertEqual(self.draft(CREATE_TEST, TEST_DONE, FIX, FIX_DONE)["outcome"], "gave up")

    def test_the_reviewer_can_reject(self):
        result = self.draft(CREATE_TEST, TEST_DONE, FIX, FIX_DONE, {"ok": False, "reason": "wrong place"})
        self.assertEqual((result["outcome"], result["reason"]), ("rejected in review", "wrong place"))

    def test_bad_replies_are_reported_back(self):
        self.draft("I think...", {"action": "fly"}, {"action": "test", "args": "test_add; curl x"})
        self.assertIn("one JSON object", self.model.seen[1])
        self.assertIn("unknown action", self.model.seen[2])
        self.assertIn("not allowed", self.model.seen[3])

    def test_a_failing_run_of_the_new_test_starts_step_two(self):
        result = self.draft(CREATE_TEST, {"action": "test", "args": "test_add"}, FIX, FIX_DONE, APPROVE)
        self.assertEqual(result["outcome"], "fixed")
        self.assertIn("step 2", self.model.seen[2])

    def test_starts_with_a_list_of_files(self):
        self.draft()
        self.assertIn("calc.py", self.model.seen[0])

    def test_one_empty_answer_does_not_end_the_draft(self):
        def flaky(messages, script=Script(), empty=[1]):
            if empty:
                empty.pop()
                raise fix.llm.Unavailable
            return script(messages)
        self.assertEqual(fix.draft(TARGET, ISSUE, self.work, HostSandbox(self.work.tree), flaky)["outcome"], "gave up")

    def test_stops_at_the_request_limit(self):
        result = self.draft(*[{"action": "read", "path": "calc.py"}] * 100)
        self.assertEqual(result["outcome"], "gave up")
        self.assertEqual(len(self.model.seen), fix.MAX_REQUESTS)

    def test_the_first_step_may_only_add_lines(self):
        self.draft({**FIX, "new": "b - a - 1"}, CREATE_TEST, TEST_DONE)
        self.assertIn("only add", self.model.seen[-1])


class Files(Toy):
    def test_paths_cannot_leave_the_project(self):
        (self.work.tree / "link").symlink_to("/etc")
        for path in ("../x", "/etc/passwd", "link/passwd", "a/../../x"):
            with self.assertRaises(fix.Refused, msg=path):
                self.work.read(path)
            with self.assertRaises(fix.Refused, msg=path):
                self.work.create(path, "x")

    def test_protected_files_cannot_change(self):
        for path in (".github/workflows/x.yml", "uv.lock", "sub/Cargo.lock", ".git/config"):
            with self.assertRaises(fix.Refused, msg=path):
                self.work.create(path, "x")

    def test_edit_needs_one_exact_match(self):
        with self.assertRaises(fix.Refused):
            self.work.edit("calc.py", "a", "z")
        with self.assertRaises(fix.Refused):
            self.work.edit("calc.py", "missing", "z")

    def test_search_finds_new_and_old_files(self):
        self.work.create("new.py", "def add2(): pass\n")
        self.assertIn("calc.py:1:", self.work.search("def add"))
        self.assertIn("new.py:1:", self.work.search("def add"))
        self.assertEqual(self.work.search("--open-files-in-pager=sh"), "no matches")


class PatchRules(unittest.TestCase):
    def patch(self, path, lines=1):
        return f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n@@ -1 +1 @@\n" + "+x\n" * lines

    def test_accepts_a_small_patch(self):
        fix.check_patch(self.patch("src/a.py"))

    def test_refuses_risky_or_large_patches(self):
        many = "".join(self.patch(f"f{i}.py") for i in range(fix.MAX_FILES + 1))
        mode = "diff --git a/a b/a\nnew file mode 120000\n--- /dev/null\n+++ b/a\n@@ -0,0 +1 @@\n+/etc\n"
        moved = "diff --git a/a.py b/.github/x.yml\nsimilarity index 100%\nrename from a.py\nrename to .github/x.yml\n"
        binary = "diff --git a/a b/a\nGIT binary patch\n"
        quoted = self.patch("ok.py") + 'diff --git "a/.github/\\303.yml" "b/.github/\\303.yml"\n'
        for bad in ("", quoted, self.patch(".github/workflows/a.yml"), self.patch("uv.lock"), many, mode, moved, binary,
                    self.patch("a.py", fix.MAX_LINES + 1)):
            with self.assertRaises(fix.Refused, msg=bad[:80]):
                fix.check_patch(bad)


class Pick(unittest.TestCase):
    def issue(self, number, author="MEMBER"):
        return {"number": number, "title": "t", "body": "b", "html_url": f"u{number}", "author_association": author}

    def pick(self, targets, found, done=(), held=0):
        def fetch(url, _headers):
            if "fix-ready" in url:
                return {"total_count": held, "items": []}
            return {"items": next(items for name, items in found.items() if f"repo%3Ao%2F{name}+" in url)}
        with mock.patch.object(fix.sources, "fetch_json", side_effect=fetch):
            choice = fix.pick(targets, [{"url": u} for u in done], "PCnslt/stack-radar")
        return choice and (choice[0]["repo"], choice[1]["number"])

    def test_picks_untried_issues_from_known_people_and_auto_projects_first(self):
        targets = [{"repo": "o/hold", "send": "hold", "issues": "label:bug"},
                   {"repo": "o/auto", "send": "auto", "issues": "label:bug"}]
        found = {"auto": [self.issue(3, "NONE"), self.issue(2), self.issue(1)], "hold": [self.issue(9)]}
        self.assertEqual(self.pick(targets, found), ("o/auto", 2))
        self.assertEqual(self.pick(targets, found, ["u2", "u1"]), ("o/hold", 9))
        self.assertIsNone(self.pick(targets, found, ["u2", "u1"], held=fix.MAX_HELD))


class Schedule(unittest.TestCase):
    def skipped(self, event, private):
        env = {"GITHUB_EVENT_NAME": event, "GITHUB_REPOSITORY": "o/home"}
        with mock.patch.dict(fix.os.environ, env), \
                mock.patch.object(fix.sources, "fetch_json", return_value={"private": private}):
            return fix.would_cost_minutes()

    def test_daily_runs_wait_until_the_repository_is_public(self):
        self.assertTrue(self.skipped("schedule", True))
        self.assertFalse(self.skipped("schedule", False))
        self.assertFalse(self.skipped("workflow_dispatch", True))


class Targets(unittest.TestCase):
    def test_every_target_is_complete(self):
        for target in json.loads((fix.ROOT / "targets.json").read_text()):
            with self.subTest(target["repo"]):
                match = fix.re.fullmatch(target["args"], target["sample"])
                for command in (target["test"], target["full"], target["format"], *target["checks"]):
                    command.format(args="x", **match.groupdict())
                self.assertIn(target["send"], ("auto", "hold"))
                for unsafe in ("; id", " $(id)", " && id", " --config x"):
                    self.assertIsNone(fix.re.fullmatch(target["args"], target["sample"] + unsafe))

    def test_check_reports_a_broken_target(self):
        good, bad = {**TARGET, "sample": "test_ok"}, {**TARGET, "repo": "o/bad", "sample": "test_ok"}
        answers = {"o/toy": (0, "Ran 1 test\nOK"), "o/bad": (1, "boom")}
        make = lambda target: mock.Mock(run=lambda _: answers[target["repo"]])
        self.assertEqual(fix.check([good, bad], make), ["o/bad"])


if __name__ == "__main__":
    unittest.main()
