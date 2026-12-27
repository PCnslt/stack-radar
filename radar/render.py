"""Turn the stored data into the README table and the weekly digest."""
from datetime import date, timedelta

from . import versions

START, END = "<!-- radar:start -->", "<!-- radar:end -->"


def _link(release):
    return f"[{release['version']}]({release['url']})"


def recent(packages, since, until):
    """Releases dated since <= date < until, newest first, with their update size."""
    rows = []
    for package in packages:
        releases = package["releases"]
        for index, release in enumerate(releases):
            day = release["date"]
            if day and since.isoformat() <= day < until.isoformat():
                older = releases[index + 1] if index + 1 < len(releases) else None
                size = versions.bump(older["version"], release["version"]) if older else "other"
                rows.append((day, package, release, size))
    rows.sort(key=lambda row: (row[1]["name"].lower(), row[2]["version"]))
    rows.sort(key=lambda row: row[0], reverse=True)
    return rows


def readme_section(packages, today):
    rows = recent(packages, today - timedelta(days=7), today + timedelta(days=1))
    lines = ["### Released in the last 7 days", ""]
    if rows:
        lines += ["| Date | Project | Version | Update |", "| --- | --- | --- | --- |"]
        lines += [f"| {d} | {p['name']} | {_link(r)} | {s} |" for d, p, r, s in rows]
    else:
        lines.append("Nothing new this week.")
    topics = {}
    for package in packages:
        topics.setdefault(package["topic"], []).append(package)
    for topic, members in topics.items():
        lines += ["", f"### {topic}", "", "| Project | Latest stable | Released |", "| --- | --- | --- |"]
        lines += [
            f"| {p['name']} | {_link(p['releases'][0])} | {p['releases'][0]['date'] or 'unknown'} |"
            for p in members
        ]
    return "\n".join(lines)


def update_readme(text, section):
    head, rest = text.split(START, 1)
    tail = rest.split(END, 1)[1]
    return f"{head}{START}\n{section}\n{END}{tail}"


def last_full_week(today):
    """Monday of the most recent week that has ended."""
    return today - timedelta(days=today.weekday() + 7)


def digest(packages, monday):
    end = monday + timedelta(days=7)
    year, week, _ = monday.isocalendar()
    rows = recent(packages, monday, end)
    lines = [f"# Week {week}, {year}", "", f"{monday} to {end - timedelta(days=1)}: {len(rows)} releases.", ""]
    for size, title in (("major", "Major"), ("minor", "Minor"), ("patch", "Patch"), ("other", "Other")):
        picked = [row for row in rows if row[3] == size]
        if picked:
            lines += [f"## {title}", ""]
            lines += [f"- **{p['name']}** {_link(r)} ({p['topic']}, {d})" for d, p, r, _ in picked]
            lines.append("")
    return f"{year}-W{week:02d}.md", "\n".join(lines).rstrip() + "\n"
