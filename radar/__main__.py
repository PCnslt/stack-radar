"""Check every watched project and commit each update.

python -m radar            update the files only
python -m radar --commit   also make one git commit per updated project
"""
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from . import render, sources, versions

ROOT = Path(__file__).resolve().parent.parent


def load_watchlist(root):
    watchlist = json.loads((root / "watchlist.json").read_text())
    return [{**item, "topic": topic} for topic, items in watchlist.items() for item in items]


def data_path(root, item):
    slug = re.sub(r"[^a-z0-9.]+", "-", item["id"].lower()).strip("-")
    return root / "data" / item["source"] / f"{slug}.json"


def fetch(item):
    try:
        releases = sources.FETCHERS[item["source"]](item["id"])
        if not releases:
            raise ValueError("no stable releases found")
        return releases
    except Exception as error:  # one broken registry must not stop the others
        print(f"warning: {item['source']} {item['id']}: {error}", file=sys.stderr)
        return None


def is_newer(new, old):
    return versions.key(new["version"]) > versions.key(old["version"])


def commit(root, message):
    subprocess.run(["git", "add", "--all"], cwd=root, check=True)
    changed = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=root).returncode
    if changed:
        subprocess.run(["git", "commit", "--quiet", "-m", message], cwd=root, check=True)
        print(f"commit: {message}")


def run(root, today, save=lambda message: None):
    items = load_watchlist(root)
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(fetch, items))
    failed = results.count(None)

    packages, added, updates = [], [], []
    for item, releases in zip(items, results):
        path = data_path(root, item)
        stored = json.loads(path.read_text())["releases"] if path.exists() else None
        if stored is None and releases is None:
            continue
        package = {**item, "releases": stored or releases}
        packages.append(package)
        if stored is None:
            added.append(package)
        elif releases and is_newer(releases[0], stored[0]):
            updates.append((package, releases))

    def write(changed):
        for package in changed:
            path = data_path(root, package)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(package, indent=2, ensure_ascii=False) + "\n")
        readme = root / "README.md"
        readme.write_text(render.update_readme(readme.read_text(), render.readme_section(packages, today)))

    if added:
        write(added)
        save(f"Start tracking {len(added)} project{'s' if len(added) > 1 else ''}")
    for package, releases in updates:
        old, new = package["releases"][0], releases[0]
        package["releases"] = releases
        write([package])
        size = versions.bump(old["version"], new["version"])
        save(f"{package['name']} {old['version']} -> {new['version']} ({size})")

    name, text = render.digest(packages, render.last_full_week(today))
    path = root / "digests" / name
    if packages and not path.exists():
        path.parent.mkdir(exist_ok=True)
        path.write_text(text)
        save(f"Add release digest for {name.removesuffix('.md')}")

    print(f"{len(items)} watched, {len(added)} added, {len(updates)} updated, {failed} failed")
    return 1 if failed > len(items) // 2 else 0


if __name__ == "__main__":
    save = (lambda message: commit(ROOT, message)) if "--commit" in sys.argv[1:] else (lambda message: None)
    sys.exit(run(ROOT, date.today(), save))
