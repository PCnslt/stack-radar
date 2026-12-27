import json
import tempfile
import unittest
import urllib.error
from datetime import date
from pathlib import Path
from unittest import mock

from radar import __main__ as app
from radar import render, sources, versions


def release(version, day="2026-01-05"):
    return {"version": version, "date": day, "url": f"https://example.com/{version}"}


class Versions(unittest.TestCase):
    def test_orders_numerically(self):
        self.assertGreater(versions.key("1.10.0"), versions.key("1.9.9"))
        self.assertEqual(versions.key("v4.0"), versions.key("4.0.0"))

    def test_skips_prereleases(self):
        for text in ("4.0.0-M1", "4.0.0-RC2", "2.0.0rc1", "1.0.0b3", "19.0.0-next.1", "7.0.0.Beta4",
                     "1.0.0-alpha01", "0.1.dev3", "3.0.0-canary-abc", "7.0.0.CR1", "notes"):
            self.assertFalse(versions.is_stable(text), text)
        for text in ("4.0.0", "v1.15.4", "6.6.1.Final", "1.2.3.post1", "2.0.0.RELEASE"):
            self.assertTrue(versions.is_stable(text), text)

    def test_names_the_bump(self):
        self.assertEqual(versions.bump("1.9.0", "2.0.0"), "major")
        self.assertEqual(versions.bump("1.9.0", "1.10.0"), "minor")
        self.assertEqual(versions.bump("1.9", "1.9.1"), "patch")


class Parsers(unittest.TestCase):
    def test_pypi_ignores_yanked_and_empty(self):
        file = {"upload_time_iso_8601": "2026-01-02T03:04:05Z", "yanked": False}
        found = sources.parse_pypi("x", {"releases": {
            "1.0.0": [file], "1.1.0": [{**file, "yanked": True}], "1.2.0": []}})
        self.assertEqual([(r["version"], r["date"]) for r in found], [("1.0.0", "2026-01-02")])

    def test_npm_ignores_deprecated(self):
        found = sources.parse_npm("x", {
            "time": {"1.0.0": "2026-01-02T00:00:00Z", "1.0.1": "2026-01-03T00:00:00Z"},
            "versions": {"1.0.0": {}, "1.0.1": {"deprecated": "broken"}}})
        self.assertEqual([r["version"] for r in found], ["1.0.0"])

    def test_maven(self):
        xml = "<metadata><versioning><versions><version>3.9.0</version><version>4.0.0-M1</version>" \
              "<version>3.10.0</version></versions></versioning></metadata>"
        self.assertEqual([r["version"] for r in sources.parse_maven("g:a", xml)], ["3.10.0", "3.9.0"])

    def test_github_ignores_prereleases(self):
        base = {"published_at": "2026-01-02T00:00:00Z", "html_url": "u", "draft": False}
        found = sources.parse_github("o/r", [
            {**base, "tag_name": "v1.0.0", "prerelease": False},
            {**base, "tag_name": "v1.1.0", "prerelease": True}])
        self.assertEqual([r["version"] for r in found], ["v1.0.0"])


class Retry(unittest.TestCase):
    def test_retries_a_busy_server_but_not_a_missing_page(self):
        def error(code):
            return urllib.error.HTTPError("u", code, "", {}, None)
        with mock.patch.object(sources.time, "sleep"), \
                mock.patch.object(sources.urllib.request, "urlopen", side_effect=[error(503), "page"]) as opened:
            self.assertEqual(sources._open("https://example.com"), "page")
            self.assertEqual(opened.call_count, 2)
            opened.side_effect = [error(404)]
            with self.assertRaises(urllib.error.HTTPError):
                sources._open("https://example.com")


class Run(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "README.md").write_text(f"top\n{render.START}\n{render.END}\nbottom\n")
        (self.root / "watchlist.json").write_text(json.dumps(
            {"T": [{"source": "pypi", "id": "a", "name": "A"}, {"source": "npm", "id": "b", "name": "B"}]}))
        self.messages = []

    def go(self, a, b, today=date(2026, 1, 14)):
        self.messages.clear()
        with mock.patch.dict(sources.FETCHERS, {"pypi": lambda _: a, "npm": lambda _: b}):
            return app.run(self.root, today, self.messages.append)

    def test_one_commit_per_release_and_none_without_news(self):
        self.go([release("1.0.0")], [release("1.0.0")])
        self.assertEqual(self.messages, ["Start tracking 2 projects", "Add release digest for 2026-W02"])
        self.go([release("1.0.0")], [release("1.0.0")])
        self.assertEqual(self.messages, [])
        self.go([release("1.1.0"), release("1.0.0")], [release("2.0.0"), release("1.0.0")])
        self.assertEqual(self.messages, ["A 1.0.0 -> 1.1.0 (minor)", "B 1.0.0 -> 2.0.0 (major)"])
        readme = (self.root / "README.md").read_text()
        self.assertIn("2.0.0", readme)
        self.assertTrue(readme.startswith("top") and readme.endswith("bottom\n"))

    def test_broken_or_older_answers_change_nothing(self):
        self.go([release("2.0.0")], [release("1.0.0")])
        self.assertEqual(self.go([release("1.0.0")], []), 0)
        self.assertEqual(self.messages, [])
        self.assertEqual(self.go([], []), 1)

    def test_digest_covers_only_the_finished_week(self):
        packages = [{"name": "A", "topic": "T", "releases": [
            release("1.2.0", "2026-01-12"), release("1.1.0", "2026-01-11"), release("1.0.0", "2026-01-04")]}]
        name, text = render.digest(packages, render.last_full_week(date(2026, 1, 14)))
        self.assertEqual(name, "2026-W02.md")
        self.assertIn("1.1.0", text)
        self.assertNotIn("1.2.0", text)
        self.assertNotIn("1.0.0", text)


if __name__ == "__main__":
    unittest.main()
