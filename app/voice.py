"""Read text aloud with Sarvam Bulbul, keeping each recording so it is paid for once."""
import base64
import hashlib
import os
import tempfile
import time

import requests

from . import store

LANGUAGES = {"mr": "mr-IN", "hi": "hi-IN", "en": "en-IN"}


NEW_A_DAY = 1000  # recordings, so nobody can use up the Sarvam credits
_made = {"teachers": [], "demo": []}


class VoiceError(Exception):
    pass


def speak(language, text, who="teachers", limit=NEW_A_DAY):
    """Return the path of an MP3 of the text. Teachers and demo visitors have separate daily limits."""
    voices = store.folder() / "voice"
    voices.mkdir(exist_ok=True)
    path = voices / (hashlib.sha256(f"{language}:{text}".encode()).hexdigest() + ".mp3")
    if path.exists():
        return path
    recent = _made[who] = [made for made in _made[who] if time.monotonic() - made < 86400]
    if len(recent) >= limit:
        raise VoiceError("Too many new recordings today")
    recent.append(time.monotonic())
    try:
        response = requests.post(
            "https://api.sarvam.ai/text-to-speech", timeout=30,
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
