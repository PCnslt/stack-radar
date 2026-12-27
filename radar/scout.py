"""Find open issues in other projects that welcome outside help.

python -m radar.scout            update the files only
python -m radar.scout --commit   also commit when the list changed

It only reads. It never comments, forks or opens pull requests.
"""
import json
import re
import sys
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlencode

from . import sources
from .__main__ import ROOT, commit

LABELS = ("good first issue", "good-first-issue", "help wanted",
          "contributions welcome", "status: ideal-for-contribution")
GUIDES = ("CONTRIBUTING.md", ".github/CONTRIBUTING.md", "docs/CONTRIBUTING.md",
          "CONTRIBUTING.adoc", "CONTRIBUTING.rst", "AI_POLICY.md", "AGENTS.md")
MENTIONS_AI = re.compile(r"\b(AI|LLMs?|Copilot|ChatGPT|Claude)\b")
BATCH = 10
ACTIVE_DAYS = 90


def query(projects, today):
    since = today - timedelta(days=ACTIVE_DAYS)
    labels = ",".join(f'"{label}"' for label in LABELS)
    scope = " ".join(f"repo:{project}" for project in projects)
    return f"is:issue is:open no:assignee -linked:pr updated:>={since} label:{labels} {scope}"


def parse_issues(document):
    return [
        {
            "project": item["repository_url"].split("/repos/")[1],
            "number": item["number"],
            "title": " ".join(item["title"].split()),
            "url": item["html_url"],
            "opened": item["created_at"][:10],
            "comments": item["comments"],
        }
        for item in document["items"]
    ]


def search(projects, today):
    found = []
    for start in range(0, len(projects), BATCH):
        q = query(projects[start:start + BATCH], today)
        url = "https://api.github.com/search/issues?" + urlencode({"q": q, "per_page": 100})
        found += parse_issues(sources.fetch_json(url, sources.github_headers()))
    return sorted(found, key=lambda i: (i["project"].lower(), -i["number"]))


def ai_guides(project):
    """Contribution guides that mention AI tools, so they get read before any work starts."""
    links = []
    for name in GUIDES:
        try:
            text = sources.fetch_text(f"https://raw.githubusercontent.com/{project}/HEAD/{name}")
        except urllib.error.HTTPError as error:
            if error.code != 404:
                links.append(f"{name} could not be read")
            continue
        if MENTIONS_AI.search(text):
            links.append(f"[{name}](https://github.com/{project}/blob/HEAD/{name})")
    return links


def _cell(text):
    return re.sub(r"([\\|<>\[\]`*_@])", r"\\\1", text)


def page(issues, guides):
    lines = [
        "# Open issues looking for help",
        "",
        "Unassigned issues with no linked pull request, labelled for outside contributors and active in the last "
        f"{ACTIVE_DAYS} days, from the projects in [`projects.json`](projects.json). Updated automatically.",
        "",
    ]
    if not issues:
        return "\n".join(lines + ["None right now.", ""])
    lines += ["| Project | Issue | Opened | Comments | Guides that mention AI |", "| --- | --- | --- | --- | --- |"]
    for i in issues:
        links = ", ".join(guides[i["project"]]) or "none found"
        lines.append(f"| {i['project']} | [#{i['number']}]({i['url']}) {_cell(i['title'])} "
                     f"| {i['opened']} | {i['comments']} | {links} |")
    return "\n".join(lines) + "\n"


def summary(before, after):
    old, new = ({i["url"] for i in issues} for issues in (before, after))
    return f"Open issues: {len(new - old)} new, {len(old - new)} gone, {len(new)} listed"


def run(root, today, save=lambda message: None):
    projects = json.loads((root / "projects.json").read_text())
    path = root / "data" / "issues.json"
    before = json.loads(path.read_text()) if path.exists() else None
    after = search(projects, today)
    if before is not None and {i["url"] for i in before} == {i["url"] for i in after}:
        print(f"{len(after)} issues, no change")
        return
    names = sorted({i["project"] for i in after})
    with ThreadPoolExecutor(4) as pool:
        guides = dict(zip(names, pool.map(ai_guides, names)))
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(after, indent=2, ensure_ascii=False) + "\n")
    (root / "OPPORTUNITIES.md").write_text(page(after, guides))
    message = summary(before or [], after)
    print(message)
    save(message)


if __name__ == "__main__":
    run(ROOT, date.today(), (lambda m: commit(ROOT, m)) if "--commit" in sys.argv[1:] else (lambda m: None))
