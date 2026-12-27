import io
import json
import unittest
import urllib.error
from unittest import mock

from radar import llm

ASK = [{"role": "user", "content": "x"}]


def reply(text):
    return io.BytesIO(json.dumps({"choices": [{"message": {"content": text}}]}).encode())


def refused(code, headers=None, body=""):
    return urllib.error.HTTPError("u", code, "", headers or {}, io.BytesIO(body.encode()))


class Chat(unittest.TestCase):
    def call(self, env, *answers):
        """Run one chat against scripted answers. Returns the result and the (host, model) of each request."""
        self.waits = []
        with mock.patch.dict(llm.os.environ, env, clear=True), \
                mock.patch.object(llm.time, "sleep", self.waits.append), \
                mock.patch.object(llm.urllib.request, "urlopen", side_effect=answers) as opened:
            try:
                result = llm.chat(ASK)
            except llm.Unavailable:
                result = None
        requests = [call.args[0] for call in opened.call_args_list]
        return result, [(r.host, json.loads(r.data)["model"]) for r in requests]

    def test_falls_through_the_services_in_order(self):
        env = {"GEMINI_API_KEY": "a", "GEMINI_MODELS": "g", "GROQ_API_KEY": "b", "GROQ_MODELS": "q",
               "OPENROUTER_API_KEY": "c", "OPENROUTER_MODELS": "o:free"}
        result, asked = self.call(env, refused(401), refused(500), reply("hi"))
        self.assertEqual(result, ("hi", "o:free"))
        self.assertEqual(asked, [("generativelanguage.googleapis.com", "g"), ("api.groq.com", "q"),
                                 ("openrouter.ai", "o:free")])

    def test_skips_services_without_a_key(self):
        result, asked = self.call({"GEMINI_API_KEY": "", "GROQ_API_KEY": "b", "GROQ_MODELS": "q"}, reply("hi"))
        self.assertEqual((result, asked), (("hi", "q"), [("api.groq.com", "q")]))

    def test_never_asks_openrouter_for_a_paid_model(self):
        _, asked = self.call({"OPENROUTER_API_KEY": "c", "OPENROUTER_MODELS": "paid/model free/one:free"}, reply("hi"))
        self.assertEqual(asked, [("openrouter.ai", "free/one:free")])

    def test_waits_out_a_short_limit_once(self):
        env = {"GROQ_API_KEY": "b", "GROQ_MODELS": "q"}
        result, asked = self.call(env, refused(429, {"Retry-After": "7"}), reply("hi"))
        self.assertEqual((result[0], len(asked), self.waits), ("hi", 2, [8]))
        result, asked = self.call(env, refused(429, {"Retry-After": "7000"}))
        self.assertEqual((result, len(asked), self.waits), (None, 1, []))

    def test_reads_geminis_own_wait_time(self):
        env = {"GEMINI_API_KEY": "a", "GEMINI_MODELS": "g"}
        _, asked = self.call(env, refused(429, body='{"retryDelay": "11.5s"}'), reply("hi"))
        self.assertEqual((len(asked), self.waits), (2, [12]))
        _, asked = self.call(env, refused(429, body='{"quotaId": "RequestsPerDay", "retryDelay": "11s"}'))
        self.assertEqual((len(asked), self.waits), (1, []))

    def test_empty_or_broken_answers_move_on(self):
        env = {"GEMINI_API_KEY": "a", "GEMINI_MODELS": "one two three"}
        result, _ = self.call(env, reply(""), io.BytesIO(b"<html>"), reply("hi"))
        self.assertEqual(result, ("hi", "three"))

    def test_local_mode_can_require_json(self):
        with mock.patch.dict(llm.os.environ, {"LLM_LOCAL": "m", "LLM_LOCAL_JSON": "1"}, clear=True):
            self.assertEqual(list(llm._choices())[0][3]["response_format"], {"type": "json_object"})

    def test_no_service_left_is_unavailable(self):
        self.assertEqual(self.call({}), (None, []))

    def test_local_mode_ignores_keys(self):
        env = {"LLM_LOCAL": "Small model", "GEMINI_API_KEY": "a"}
        result, asked = self.call(env, reply("hi"))
        self.assertEqual((result, asked), (("hi", "Small model"), [("127.0.0.1:8080", "Small model")]))


if __name__ == "__main__":
    unittest.main()
