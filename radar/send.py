"""Decide what happens to a drafted fix: send it, or hold it for a person.

python -m radar.send DRAFT_FOLDER --commit

A pull request is opened only in a project whose written rules allow automated ones,
and only while that rule is still published. Everything else becomes an issue in this
repository with the patch and a link to send it. This part holds the GitHub token, so
it never runs the other project's code.
"""
import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote, urlencode

from . import sources
from .__main__ import ROOT, commit
from .fix import check_patch

MONTHLY = 4  # pull requests in 30 days, over all projects
AUTHOR = ("Shawn R", "97403801+PCnslt@users.noreply.github.com")


class Hold(Exception):
    """This fix needs a person. The message says why."""


def api(method, path, token, body=None):
    request = urllib.request.Request(
        f"https://api.github.com{path}", method=method, data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                 "User-Agent": "stack-radar"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def clone_url(repo):
    return f"https://github.com/{repo}.git"


def git(folder, *args, token=None, given=None):
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    env.setdefault("GIT_COMMITTER_NAME", AUTHOR[0])
    env.setdefault("GIT_COMMITTER_EMAIL", AUTHOR[1])
    if token:  # passed in the environment so that it cannot show up in an error or a process list
        login = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        env.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="http.https://github.com/.extraheader",
                   GIT_CONFIG_VALUE_0=f"Authorization: Basic {login}")
    done = subprocess.run(["git", *args], cwd=folder, env=env, input=given, capture_output=True, text=True)
    if done.returncode:
        raise Hold(f"git {args[0]} failed: {done.stderr.strip()[-300:]}")
    return done.stdout


def plain(text):
    """Model text without links, mentions, issue references or HTML."""
    text = re.sub(r"https?://\S+|<[a-z/!][^>]*>|#\d+", "", text)
    return " ".join(text.replace("@", "").split())


def branch_name(draft):
    return f"fix-issue-{draft['number']}"


def push_branch(target, draft, patch, settings):
    """Commit the fix on the person's fork and return the fork's name."""
    token = settings["send_token"]
    fork = api("POST", f"/repos/{target['repo']}/forks", token, {"default_branch_only": True})["full_name"]
    with tempfile.TemporaryDirectory() as folder:
        for attempt in range(6):  # a new fork takes a moment to fill
            try:
                git(folder, "clone", "-q", "--filter=blob:none", "--single-branch", "--branch", target["base"],
                    clone_url(fork), "work", token=token)
                break
            except Hold:
                if attempt == 5:
                    raise
                time.sleep(10)
        work = Path(folder) / "work"
        head = git(work, "rev-parse", "HEAD").strip()
        compared = api("GET", f"/repos/{target['repo']}/compare/{head}...{target['base']}", token)
        if compared.get("status") in ("diverged", "behind"):
            raise Hold("the fork has commits of its own on the main branch")
        # An older fork is fine: the change is the same, and updating it could need wider permissions.
        git(work, "apply", "--index", "-", given=patch, token=token)
        message = f"{plain(draft['title'])}\n\n{plain(draft['why'])}\n\nAssisted-by: {', '.join(draft['models'])}\n"
        author = f"{AUTHOR[0]} <{AUTHOR[1]}>"
        if target.get("sign_off") and settings["sign_off"]:
            message += f"Signed-off-by: {settings['sign_off']}\n"
            author = settings["sign_off"]
        git(work, "commit", "-q", "--author", author, "-F", "-", given=message)
        git(work, "push", "-q", "origin", f"HEAD:refs/heads/{branch_name(draft)}", token=token)
    return fork


def check_may_send(target, draft, tried, settings, today):
    """Raise Hold unless this fix may go out with no person looking at it."""
    if target["send"] != "auto":
        raise Hold(target.get("held_because", "this project wants a person to send it"))
    if draft.get("local"):
        raise Hold("the small built-in model wrote it, and a person should check that model's work")
    if not settings["send_token"]:
        raise Hold("the SEND_TOKEN secret is not set")
    if target.get("sign_off") and not re.fullmatch(r"[^<>\n]+ <[^<>\s]+@[^<>\s]+>", settings["sign_off"]):
        raise Hold("the SIGN_OFF variable is not set, and this project needs a signed-off commit")
    rule = target["rule"]
    text = sources.fetch_github_file(target["repo"], rule["file"])
    if " ".join(rule["quote"].split()) not in " ".join(text.split()):
        raise Hold("the rules changed: the sentence that allowed automated pull requests is gone")
    sent = [entry for entry in tried if entry.get("result") == "sent"]
    since = (today - timedelta(days=30)).isoformat()
    if sum(entry["date"] >= since for entry in sent) >= MONTHLY:
        raise Hold(f"the monthly limit of {MONTHLY} pull requests is reached")
    token = settings["send_token"]
    for entry in sent:
        if entry["repo"] == target["repo"]:
            pull = api("GET", f"/repos/{target['repo']}/pulls/{entry['pull']}", token)
            if pull["state"] == "closed" and not pull["merged_at"]:
                raise Hold(f"an earlier automated pull request (number {entry['pull']}) was closed without merging")
    query = quote(f"repo:{target['repo']} is:pr is:open author:{settings['user']}")
    if api("GET", f"/search/issues?q={query}", token)["total_count"]:
        raise Hold("one is open there already, so this one waits")


def agent_body(draft, settings):
    return "\n".join([
        f"- Closes: #{draft['number']}", "", plain(draft["why"]), "",
        f"This is an agent PR. An automated job in [{settings['home']}](https://github.com/{settings['home']}) wrote "
        f"it with {', '.join(draft['models'])}, and no person reviewed it before it was opened. The new test fails "
        "without the fix and passes with it.", "",
        f"Responsible person: @{settings['user']}"])


def hold(target, draft, patch, reason, fork, settings):
    """Open an issue here that has everything a person needs to send the fix."""
    number, repo = draft["number"], target["repo"]
    # This address opens the issue without posting a notice on it.
    link = f"https://redirect.github.com/{repo}/issues/{number}"
    lines = [f"A fix for [issue {number} in {repo}]({link}) is ready. It was not sent because {reason}.", "",
             f"**{plain(draft['title'])}.** {plain(draft['why'])}", "",
             f"The new test failed before the fix and passed after it, and the project's own tests passed. "
             f"Written by {', '.join(draft['models'])}.", ""]
    if target.get("rule"):
        lines += [f"Read [the project's rules]({target['rule']['url']}) first.", ""]
    if fork:
        prefilled = urlencode({"expand": 1, "title": plain(draft["title"]), "body": (
            f"Closes #{number}\n\n(Say in your own words why this change is right.)\n\n"
            f"AI disclosure: written with {', '.join(draft['models'])}.")})
        compare = f"https://github.com/{repo}/compare/{target['base']}...{fork.split('/')[0]}:{branch_name(draft)}"
        lines += [f"To send it, read the change, then [open the pull request]({compare}?{prefilled}).", ""]
    else:
        lines += ["The change is not on a fork yet, so it has to be applied from the patch below.", ""]
    lines += ["Close this issue to drop it.", "", "````diff", patch[:50000].rstrip(), "````"]
    issue = api("POST", f"/repos/{settings['home']}/issues", settings["home_token"], {
        "title": f"Fix ready: {repo} issue {number}", "body": "\n".join(lines),
        "labels": ["fix-ready"], "assignees": [settings["user"]]})
    return issue["html_url"]


def deliver(target, draft, patch, tried, settings, today):
    """Send or hold one draft and return the line to record."""
    entry = {"url": draft["url"], "repo": draft["repo"], "date": today.isoformat(), "models": draft["models"]}
    if draft["outcome"] != "fixed":
        return {**entry, "result": draft["outcome"], "reason": plain(draft.get("reason", ""))[:300]}
    check_patch(patch)
    fork = None
    try:
        check_may_send(target, draft, tried, settings, today)
        fork = push_branch(target, draft, patch, settings)
        try:
            pull = api("POST", f"/repos/{target['repo']}/pulls", settings["send_token"], {
                "title": plain(draft["title"]), "head": f"{fork.split('/')[0]}:{branch_name(draft)}",
                "base": target["base"], "body": agent_body(draft, settings), "maintainer_can_modify": True})
        except OSError as error:
            raise Hold(f"sending failed: {error}") from None
        return {**entry, "result": "sent", "pull": pull["number"], "link": pull["html_url"]}
    except (Hold, OSError) as problem:
        reason = str(problem) if isinstance(problem, Hold) else f"GitHub did not answer as expected ({problem})"
    if not fork and settings["send_token"]:
        try:
            fork = push_branch(target, draft, patch, settings)
        except (Hold, OSError) as problem:
            print(f"warning: the branch could not be pushed: {problem}", file=sys.stderr)
    return {**entry, "result": "held", "reason": reason,
            "link": hold(target, draft, patch, reason, fork, settings)}


def main(folder, save):
    if not (folder / "fix.json").exists():
        print("Nothing was drafted.")
        return
    draft = json.loads((folder / "fix.json").read_text())
    target = next(t for t in json.loads((ROOT / "targets.json").read_text()) if t["repo"] == draft["repo"])
    state = ROOT / "data" / "fixes.json"
    tried = json.loads(state.read_text()) if state.exists() else []
    home = os.environ["GITHUB_REPOSITORY"]
    settings = {"home": home, "user": home.split("/")[0], "home_token": os.environ["GITHUB_TOKEN"],
                "send_token": os.environ.get("SEND_TOKEN", ""), "sign_off": os.environ.get("SIGN_OFF", "").strip()}
    entry = deliver(target, draft, (folder / "fix.patch").read_text(), tried, settings, date.today())
    print(json.dumps(entry, indent=2))
    state.write_text(json.dumps(tried + [entry], indent=2, ensure_ascii=False) + "\n")
    save(f"Record fix attempt: {entry['repo']}, {entry['result']}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), (lambda m: commit(ROOT, m)) if "--commit" in sys.argv[2:] else (lambda m: None))
