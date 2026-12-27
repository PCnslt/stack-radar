"""Ask a free AI model, moving on to the next service when one fails.

Each service is used only when its key is set. All of them speak the OpenAI chat
format. Set LLM_LOCAL to a model's display name to use a server on this machine
instead, and LLM_LOCAL_TOKENS to change how long its answers may be. LLM_LOCAL_JSON=1 makes it answer in JSON.
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

LONGEST_WAIT = 60  # seconds to sit out a per-minute limit

# Tried from top to bottom. <NAME>_API_KEY holds the key and <NAME>_MODELS overrides the models.
SERVICES = (
    # These models think before they answer, and that counts toward the token limit.
    ("GEMINI", "https://generativelanguage.googleapis.com/v1beta/openai",
     "gemini-helium gemini-4-hydrogen gemini-3.8-flash", {"max_tokens": 8000, "reasoning_effort": "low"}),
    # The free plan allows 8,000 tokens a minute, and max_tokens counts toward it.
    ("GROQ", "https://api.groq.com/openai/v1",
     "openai/gpt-oss-120b", {"max_tokens": 4000, "reasoning_effort": "low"}),
    ("OPENROUTER", "https://openrouter.ai/api/v1",
     "z-ai/glm-5.3:free nvidia/nemotron-3-ultra-550b-a55b:free openrouter/free", {"max_tokens": 8000}),
)
LOCAL_URL = "http://127.0.0.1:8080/v1"


class Unavailable(Exception):
    """No configured model could answer."""


def _choices():
    """(base URL, key, model, options) for every model worth trying, in order."""
    local = os.environ.get("LLM_LOCAL")
    if local:
        options = {"max_tokens": int(os.environ.get("LLM_LOCAL_TOKENS", 2000))}
        if os.environ.get("LLM_LOCAL_JSON"):
            options["response_format"] = {"type": "json_object"}
        yield LOCAL_URL, None, local, options
        return
    for name, base, models, options in SERVICES:
        key = os.environ.get(f"{name}_API_KEY")
        if not key:
            continue
        for model in (os.environ.get(f"{name}_MODELS") or models).split():
            if name == "OPENROUTER" and not model.endswith((":free", "/free")):
                print(f"warning: {model} is not a free model, skipped", file=sys.stderr)
                continue
            yield base, key, model, options


def _wait(error):
    """Seconds until a per-minute limit resets, or None when waiting will not help."""
    if error.code != 429:
        return None
    text = error.read().decode("utf-8", "replace")
    if "PerDay" in text:
        return None
    # Google puts the time in the reply, the others in a header.
    found = re.search(r"(\d+)(?:\.\d+)?s?$", error.headers.get("Retry-After", "")) \
        or re.search(r'"retryDelay":\s*"(\d+)', text)
    return int(found.group(1)) + 1 if found and int(found.group(1)) <= LONGEST_WAIT else None


def _post(base, key, body):
    headers = {"Content-Type": "application/json", "User-Agent": "stack-radar"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    request = urllib.request.Request(f"{base}/chat/completions", data=json.dumps(body).encode(), headers=headers)
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(request, timeout=900) as response:
                return json.load(response)["choices"][0]["message"].get("content")
        except urllib.error.HTTPError as error:
            wait = _wait(error)
            if attempt == 2 or wait is None:
                raise
            time.sleep(wait)


def chat(messages):
    """Return the answer and the name of the model that wrote it."""
    for base, key, model, options in _choices():
        try:
            answer = _post(base, key, {"model": model, **options, "messages": messages})
        except (OSError, ValueError, KeyError, IndexError) as error:
            print(f"warning: {model}: {error}", file=sys.stderr)
            continue
        if answer:
            return answer, model
        print(f"warning: {model}: empty answer", file=sys.stderr)
    raise Unavailable
