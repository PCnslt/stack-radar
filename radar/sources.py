"""Read published versions from the official registries.

Each source returns up to KEEP stable releases, highest version first:
[{"version": "1.2.3", "date": "2026-01-31", "url": "https://..."}]
"""
import json
import os
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from urllib.parse import quote

from . import versions

KEEP = 10
ATTEMPTS = 4


def _open(url, method="GET", headers=None):
    request = urllib.request.Request(
        url, method=method, headers={"User-Agent": "stack-radar", **(headers or {})}
    )
    for attempt in range(1, ATTEMPTS + 1):
        try:
            return urllib.request.urlopen(request, timeout=60)
        except urllib.error.HTTPError as error:
            busy = error.code == 429 or error.code >= 500
            if not busy or attempt == ATTEMPTS:
                raise
            time.sleep(3 ** attempt)


def fetch_json(url, headers=None):
    with _open(url, headers=headers) as response:
        return json.load(response)


def github_headers():
    token = os.environ.get("GITHUB_TOKEN")
    return {"Authorization": f"Bearer {token}"} if token else {}


def _top(releases):
    stable = [r for r in releases if versions.is_stable(r["version"])]
    stable.sort(key=lambda r: versions.key(r["version"]), reverse=True)
    return stable[:KEEP]


def parse_pypi(package, document):
    found = []
    for version, files in document["releases"].items():
        live = [f for f in files if not f.get("yanked")]
        if live:
            found.append({
                "version": version,
                "date": min(f["upload_time_iso_8601"] for f in live)[:10],
                "url": f"https://pypi.org/project/{package}/{version}/",
            })
    return _top(found)


def parse_npm(package, document):
    times = document["time"]
    return _top([
        {
            "version": version,
            "date": times[version][:10],
            "url": f"https://www.npmjs.com/package/{package}/v/{version}",
        }
        for version, details in document["versions"].items()
        if version in times and not details.get("deprecated")
    ])


def parse_maven(package, xml_text):
    group, artifact = package.split(":")
    return _top([
        {
            "version": node.text,
            "date": None,
            "url": f"https://central.sonatype.com/artifact/{group}/{artifact}/{node.text}",
        }
        for node in ET.fromstring(xml_text).iter("version")
    ])


def parse_github(_package, document):
    return _top([
        {
            "version": release["tag_name"],
            "date": release["published_at"][:10],
            "url": release["html_url"],
        }
        for release in document
        if not release["prerelease"] and not release["draft"]
    ])


def fetch_pypi(package):
    return parse_pypi(package, fetch_json(f"https://pypi.org/pypi/{package}/json"))


def fetch_npm(package):
    return parse_npm(package, fetch_json(f"https://registry.npmjs.org/{quote(package, safe='@')}"))


def fetch_maven(package):
    group, artifact = package.split(":")
    base = f"https://repo1.maven.org/maven2/{group.replace('.', '/')}/{artifact}"
    with _open(f"{base}/maven-metadata.xml") as response:
        releases = parse_maven(package, response.read())
    # Maven metadata has no per-version dates, so read them from the POM files.
    for release in releases:
        version = release["version"]
        with _open(f"{base}/{version}/{artifact}-{version}.pom", method="HEAD") as response:
            modified = response.headers.get("Last-Modified")
        if modified:
            release["date"] = parsedate_to_datetime(modified).date().isoformat()
    return releases


def fetch_github(package):
    url = f"https://api.github.com/repos/{package}/releases?per_page=50"
    return parse_github(package, fetch_json(url, github_headers()))


def fetch_github_file(project, path):
    headers = {**github_headers(), "Accept": "application/vnd.github.raw+json"}
    with _open(f"https://api.github.com/repos/{project}/contents/{path}", headers=headers) as response:
        return response.read().decode("utf-8", "replace")


FETCHERS = {
    "pypi": fetch_pypi,
    "npm": fetch_npm,
    "maven": fetch_maven,
    "github": fetch_github,
}
