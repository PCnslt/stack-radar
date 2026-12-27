import io
import json
import tempfile
import unittest
import urllib.error
from datetime import date
from pathlib import Path
from unittest import mock

from radar import notes


class Notes(unittest.TestCase):
    def test_matches_the_exact_version(self):
        releases = [{"tag_name": t} for t in ("v11.2.0", "langgraph==1.2.0", "v1.2.0-rc1")]
        self.assertEqual(notes.matching_release(releases, "1.2.0")["tag_name"], "langgraph==1.2.0")
        self.assertIsNone(notes.matching_release(releases, "2.0"))

    def test_drops_claims_missing_from_the_source(self):
        source = "Adds `page.wait()` and drops Node 18.1 support"
        answer = "Sure!\n- Adds `page.wait()`\n- Adds `page.magic()`\n- Drops 18.1\n- Requires 99.1\n* Thanks @bob"
        self.assertEqual(notes.checked_bullets(answer, source),
                         ["Adds `page.wait()`", "Drops 18.1", r"Thanks \@bob"])

    def test_cleans_credits_and_links(self):
        text = "* Fix retry by @bob in https://github.com/o/r/pull/1\n* Add [flag](https://x.y) by @al in #22"
        self.assertEqual(notes.clean(text), "* Fix retry\n* Add flag")

    def test_tries_the_next_model_then_gives_up(self):
        env = {"LLM_API_KEY": "k", "LLM_BASE_URL": "https://example.com/v1/", "LLM_MODELS": "first second"}
        reply = io.BytesIO(json.dumps({"choices": [{"message": {"content": "- Hi"}}]}).encode())
        busy = urllib.error.HTTPError("u", 429, "", {}, None)
        with mock.patch.dict(notes.os.environ, env), \
                mock.patch.object(notes.urllib.request, "urlopen", side_effect=[busy, reply, busy, busy]) as opened:
            self.assertEqual(notes.ask("x"), ("- Hi", "second"))
            self.assertEqual(opened.call_args.args[0].full_url, "https://example.com/v1/chat/completions")
            with self.assertRaises(notes.Unavailable):
                notes.ask("x")

    def test_writes_once_and_biggest_first(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "data/pypi").mkdir(parents=True)
            items = []
            for name, new in (("a", "1.0.1"), ("b", "2.0.0"), ("c", "1.1.0")):
                items.append({"source": "pypi", "id": name, "name": name.upper(), "repo": f"o/{name}"})
                (root / f"data/pypi/{name}.json").write_text(json.dumps({"releases": [
                    {"version": new, "date": "2026-01-10", "url": "u"}, {"version": "1.0.0", "date": "2026-01-01"}]}))
            (root / "watchlist.json").write_text(json.dumps({"T": items}))
            listing = [{"tag_name": f"v{v}", "body": "word " * 100, "html_url": "h"} for v in ("1.0.1", "2.0.0", "1.1.0")]
            saved = []
            with mock.patch.object(notes.sources, "fetch_json", return_value=listing), \
                    mock.patch.object(notes, "ask", return_value=("- One\n- Two", "test-model")):
                notes.run(root, date(2026, 1, 14), saved.append)
                self.assertEqual(saved, ["Summarize B 2.0.0", "Summarize C 1.1.0", "Summarize A 1.0.1"])
                notes.run(root, date(2026, 1, 14), saved.append)
                self.assertEqual(len(saved), 3)
            self.assertIn("written automatically", (root / "notes/b/2.0.0.md").read_text())


if __name__ == "__main__":
    unittest.main()
