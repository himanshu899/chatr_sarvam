"""Speak with Sarvam Bulbul, keeping each recording so it is paid for once, and listen with Saaras."""
import base64
import hashlib
import os
import re
import tempfile
import time
from collections import defaultdict

import requests

from . import store

LANGUAGES = {"mr": "mr-IN", "hi": "hi-IN", "en": "en-IN"}
URL = "https://api.sarvam.ai"
NEW_A_DAY = 1000  # each of recordings made and heard, so nobody can use up the Sarvam credits
_used = defaultdict(list)

# Saaras writes "47 + 38" for some spoken sums and "62 वजा 27" for others.
SIGNS = {sign: words.split() for sign, words in {
    "+": "plus अधिक प्लस जमा धन",
    "-": "minus वजा मायनस माइनस घटा ऋण",
    "×": "times into गुणिले गुणा गुना",
    "÷": "divide भागिले भाग भागा",
    "/": "over by upon छेद बटा बटे",
}.items()}
SIGN_OF = {word: sign for sign, words in SIGNS.items() for word in words}


class VoiceError(Exception):
    pass


def _count(what, who, limit):
    """Teachers and demo visitors have separate daily limits."""
    recent = _used[what, who] = [used for used in _used[what, who] if time.monotonic() - used < 86400]
    if len(recent) >= limit:
        raise VoiceError(f"Too many recordings {what} today")
    recent.append(time.monotonic())


def speak(language, text, who="teachers", limit=NEW_A_DAY):
    """Return the path of an MP3 of the text."""
    voices = store.folder() / "voice"
    voices.mkdir(exist_ok=True)
    path = voices / (hashlib.sha256(f"{language}:{text}".encode()).hexdigest() + ".mp3")
    if path.exists():
        return path
    _count("made", who, limit)
    try:
        response = requests.post(
            URL + "/text-to-speech", timeout=30,
            headers={"api-subscription-key": os.environ.get("SARVAM_API_KEY", "")},
            json={"text": text, "language_code": LANGUAGES[language], "model": "bulbul:v4-flash",
                  "output_audio_codec": "mp3"})
        response.raise_for_status()
        audio = base64.b64decode(response.json()["audios"][0])
    except (requests.RequestException, ValueError, KeyError, IndexError) as error:
        raise VoiceError(f"Sarvam request failed: {error}") from error
    with tempfile.NamedTemporaryFile(dir=voices, delete=False) as part:
        part.write(audio)
    os.replace(part.name, path)  # never leave a half-written recording
    return path


def as_maths(text):
    """Turn "62 minus 27." into "62 - 27". Empty if no number was said, because Saaras can return a stray word for silence."""
    text = re.sub(r"\bdivided by\b", "÷", text, flags=re.IGNORECASE)
    text = " ".join(SIGN_OF.get(word.lower(), word) for word in text.split())
    text = re.sub(r"\s*/\s*", "/", text)
    return text if re.search(r"\d", text) else ""


def hear(language, audio, media_type, maths, who="teachers", limit=NEW_A_DAY):
    """Return what was said: a sum or number when maths is true, otherwise a name. The recording is not kept."""
    _count("heard", who, limit)
    try:
        response = requests.post(
            URL + "/speech-to-text", timeout=30,
            headers={"api-subscription-key": os.environ.get("SARVAM_API_KEY", "")},
            files={"file": ("speech", audio, media_type)},
            data={"model": "saaras:v4", "mode": "transcribe", "language_code": LANGUAGES[language]})
        response.raise_for_status()
        text = response.json()["transcript"]
    except (requests.RequestException, ValueError, KeyError) as error:
        raise VoiceError(f"Sarvam request failed: {error}") from error
    text = text.strip().rstrip(".।?!").strip()
    return as_maths(text) if maths else text
