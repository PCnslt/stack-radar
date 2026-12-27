"""See whether a model can fix known bugs before trusting it with real ones.

python -m radar.practice NAME...   the folders in practice/, or all of them

Each folder has a small project, a bug report and a hidden check. The model never
sees the hidden check, so a fix that only looks right is counted as wrong.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import llm
from .__main__ import ROOT
from .fix import Sandbox, Workspace, draft

TARGET = {
    "base": "main", "image": "python:3.13-slim", "setup": ["true"],
    "test": "python3 -B -m unittest {args}", "args": r"(?P<target>tests\.\w+)(\.\w+)*", "example": "tests.test_name",
    "failed": r"FAILED \(failures=", "passed": r"Ran [1-9]\d* tests?[\s\S]*OK",
    "full": "python3 -B -m unittest discover", "checks": [],
}


def tasks():
    return sorted(path.parent for path in (ROOT / "practice").glob("*/issue.md"))


def attempt(task, make=Sandbox, chat=llm.chat):
    """Let the model work on one practice bug. The outcome is right, wrong, or the reason there is no fix."""
    target = {**TARGET, "repo": f"practice/{task.name}"}
    title, body = (task / "issue.md").read_text().split("\n", 1)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        origin = Path(folder) / "origin"
        shutil.copytree(task / "project", origin)
        for command in (["init", "-q", "-b", "main"], ["add", "."],
                        ["-c", "user.name=practice", "-c", "user.email=practice@localhost", "commit", "-qm", "start"]):
            subprocess.run(["git", *command], cwd=origin, check=True)
        work = Workspace(Path(folder) / "job", origin.as_uri(), "main")
        box = make(target, work.tree)
        result = draft(target, {"title": title.lstrip("# "), "body": body}, work, box, chat)
        if result["outcome"] == "fixed":
            shutil.copy(task / "hidden_check.py", work.tree)
            code, output = box.run("python3 -B -m unittest hidden_check")
            result["outcome"] = "wrong" if code else "right"
            if code:
                print(output)
    return result


def main(names):
    lines = []
    for task in tasks():
        if names and task.name not in names:
            continue
        started = time.monotonic()
        result = attempt(task)
        minutes = (time.monotonic() - started) / 60
        print(json.dumps({key: value for key, value in result.items() if key != "patch"}, indent=2))
        print(result.get("patch", ""))
        lines.append(f"| {task.name} | {result['outcome']} | {minutes:.0f} min | {', '.join(result['models'])} |")
        print(lines[-1], flush=True)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as summary:
            summary.write("\n".join(["| Bug | Outcome | Time | Model |", "| --- | --- | --- | --- |", *lines]) + "\n")


if __name__ == "__main__":
    main(sys.argv[1:])
