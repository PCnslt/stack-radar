import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from radar import llm, practice, send
from tests.test_fix import HostSandbox, Script

TEST = ("import unittest\nfrom fetchall import collect\n\n\nclass T(unittest.TestCase):\n    def test_short(self):\n"
        "        self.assertEqual(collect(lambda p, s: [1, 2, 3], limit=2), [1, 2])\n")
HALF = [{"action": "create", "path": "tests/test_short.py", "text": TEST},
        {"action": "done", "test": "tests.test_short"},
        {"action": "edit", "path": "fetchall/pages.py", "old": "return items\n", "new": "return items[:limit]\n"},
        {"action": "done", "title": "Apply limit", "why": "It was skipped."}, {"ok": True}]


class Practice(unittest.TestCase):
    def test_every_answer_passes_and_every_bug_is_caught(self):
        for task in practice.tasks():
            with self.subTest(task.name), tempfile.TemporaryDirectory() as folder:
                work = Path(folder) / "work"
                shutil.copytree(task / "project", work)
                shutil.copy(task / "hidden_check.py", work)

                def passes(*what):
                    return subprocess.run([sys.executable, "-B", "-m", "unittest", *what], cwd=work,
                                          capture_output=True).returncode == 0
                self.assertTrue(passes("discover"))
                self.assertFalse(passes("hidden_check"))
                subprocess.run(["git", "apply", str((task / "answer.patch").resolve())], cwd=work, check=True)
                self.assertTrue(passes("discover"))
                self.assertTrue(passes("hidden_check"))

    def attempt(self, *actions):
        task = next(t for t in practice.tasks() if t.name == "page-loop")
        return practice.attempt(task, lambda target, tree: HostSandbox(tree), Script(*actions))["outcome"]

    def test_a_partial_fix_counts_as_wrong(self):
        self.assertEqual(self.attempt(*HALF), "wrong")
        rest = {"action": "edit", "path": "fetchall/pages.py", "old": "    items = []\n",
                "new": "    if limit == 0:\n        return []\n    items = []\n"}
        self.assertEqual(self.attempt(*HALF[:3], rest, *HALF[3:]), "right")
        self.assertEqual(self.attempt(), "gave up")


class Keyless(unittest.TestCase):
    def test_fixes_from_the_built_in_model_are_always_held(self):
        with mock.patch.object(send, "api") as api:
            with self.assertRaisesRegex(send.Hold, "built-in model"):
                send.check_may_send({"repo": "o/r", "send": "auto"}, {"local": True}, [], {"send_token": "t"}, None)
        api.assert_not_called()

    def test_local_token_limit_can_be_raised(self):
        with mock.patch.dict(os.environ, {"LLM_LOCAL": "m", "LLM_LOCAL_TOKENS": "5000"}, clear=True):
            self.assertEqual(list(llm._choices())[0][3], {"max_tokens": 5000})


if __name__ == "__main__":
    unittest.main()
