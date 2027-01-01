"""Ask an AI model on Sarvam's Token Factory for JSON."""
import json
import logging
import os
import re
import threading
import time
from collections import defaultdict

import requests

URL = "https://api.sarvam.ai/v2/chat/completions"
DECIDE = "https://api.sarvam.ai/v2/systemone"
TRANSLATE = "https://api.sarvam.ai/translate"
READER = "gemma4"          # reads pages and writes lessons
SECOND = "qwen38-27b"      # reads each page again, so doubts can go to the teacher
PLANNER = "glm5.3"         # maps topics
EDITOR = "glm5.3"          # checks lessons
JUDGE = "clef"             # says how likely a statement about a photo is
SOLVER = "sarvam-105b"     # solves every lesson question again
CHECKER = "glm5.3-flash"   # quick checks, and what is behind a wrong answer
CALLS_A_DAY = 3000         # for everyone together, so nobody can use up the Sarvam credits

log = logging.getLogger(__name__)
_slots = threading.Semaphore(12)
_used = defaultdict(int)


class AIError(Exception):
    pass


def last_json(text):
    """The last complete JSON object or list in a reply, since a model may write notes or correct itself first."""
    found, at, decoder = None, 0, json.JSONDecoder()
    while start := re.compile(r"[{\[]").search(text, at):
        try:
            found, at = decoder.raw_decode(text, start.start())
        except ValueError:
            at = start.start() + 1
    if found is None:
        raise ValueError("no JSON in the reply")
    return found


def ask(model, prompt, photo=None, effort=None, max_tokens=6000, tries=5, timeout=90):
    """Return the JSON in the model's reply. Tries again if the model is busy or the reply is not JSON."""
    content = prompt if photo is None else [
        {"type": "text", "text": prompt}, {"type": "image_url", "image_url": {"url": photo}}]
    body = {"model": model, "messages": [{"role": "user", "content": content}],
            "max_tokens": max_tokens, "temperature": 0.2}
    if effort:
        body["reasoning_effort"] = effort
    problem = None
    for attempt in range(tries):
        today = time.strftime("%Y-%m-%d")
        if _used[today] >= CALLS_A_DAY:
            raise AIError("Too many AI calls today")
        _used[today] += 1
        try:
            with _slots:
                response = requests.post(URL, json=body, timeout=timeout,
                                         headers={"api-subscription-key": os.environ.get("SARVAM_API_KEY", "")})
            if response.status_code < 500 and response.status_code != 429:
                response.raise_for_status()
                text = response.json()["choices"][0]["message"]["content"] or ""
                return last_json(text)
            problem = f"HTTP {response.status_code}"
        except requests.HTTPError as error:
            raise AIError(f"{model}: {error}") from error
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError) as error:
            problem = error
        if attempt + 1 < tries:
            time.sleep(1.5 * (attempt + 1))
    raise AIError(f"{model}: {problem}")


def how_likely(state, claims, photo):
    """How likely each claim about a photo is, from 0 to 1. One try, because it only adds care to work that is already done."""
    today = time.strftime("%Y-%m-%d")
    if _used[today] >= CALLS_A_DAY:
        raise AIError("Too many AI calls today")
    _used[today] += 1
    body = {"model": JUDGE, "state": state, "images": [photo],
            "questions": {str(n): {"type": "noul", "instructions": claim} for n, claim in enumerate(claims)}}
    try:
        with _slots:
            response = requests.post(DECIDE, json=body, timeout=20,
                                     headers={"api-subscription-key": os.environ.get("SARVAM_API_KEY", "")})
        response.raise_for_status()
        answers = response.json()["answers"]
        return [float(answers[str(n)]["noul"]) for n in range(len(claims))]
    except (requests.RequestException, ValueError, KeyError, TypeError) as error:
        raise AIError(f"{JUDGE}: {error}") from error


def translate(text, language):
    """English into Marathi or Hindi."""
    try:
        response = requests.post(TRANSLATE, timeout=20, headers={"api-subscription-key": os.environ.get("SARVAM_API_KEY", "")},
                                 json={"input": text, "source_language_code": "en-IN", "target_language_code": f"{language}-IN",
                                       "model": "sarvam-translate:v1"})
        response.raise_for_status()
        return response.json()["translated_text"]
    except (requests.RequestException, ValueError, KeyError) as error:
        raise AIError(f"translate: {error}") from error
