#!/usr/bin/env python3
"""Step 1 checks against the live Sarvam API.

  python3 sarvam_check.py homework photo1.jpg photo2.jpg   # read handwritten maths
  python3 sarvam_check.py speech hi-IN mr-IN               # speak a sentence, transcribe it back
  python3 sarvam_check.py transcribe recording.wav         # a real recording, under 30 s

Reads SARVAM_API_KEY from the environment. Needs: pip install requests
"""
import base64
import json
import mimetypes
import os
import sys
import time

import requests

BASE = "https://api.sarvam.ai"
HEADERS = {"api-subscription-key": os.environ.get("SARVAM_API_KEY", "unset")}
TERMINAL = {"completed", "partially_completed", "failed", "rejected"}

HOMEWORK_SCHEMA = {
    "type": "object",
    "properties": {
        "student_name": {"type": "string", "description": "Student's name written on the page"},
        "answers": {
            "type": "array",
            "description": "One entry for each maths question on the page",
            "items": {
                "type": "object",
                "properties": {
                    "question": {"type": "string", "description": "The question exactly as written, e.g. 47 + 38"},
                    "working": {"type": "string", "description": "The student's working, including carried digits, exactly as written"},
                    "student_answer": {"type": "string", "description": "The student's final answer exactly as written, even if it is wrong"},
                },
            },
        },
    },
}
INSTRUCTIONS = "Copy what the student wrote. Never correct a wrong answer. Leave unreadable fields empty."

SENTENCES = {
    "hi-IN": "सैंतालीस और अड़तीस को जोड़ो।",
    "mr-IN": "सत्तेचाळीस आणि अडतीस यांची बेरीज करा.",
    "bn-IN": "সাতচল্লিশ আর আটত্রিশ যোগ করো।",
    "ta-IN": "நாற்பத்தி ஏழையும் முப்பத்தி எட்டையும் கூட்டு.",
    "te-IN": "నలభై ఏడు, ముప్పై ఎనిమిది కూడండి.",
}


def call(method, path, **kwargs):
    response = requests.request(method, BASE + path, headers=HEADERS, timeout=60, **kwargs)
    if not response.ok:
        raise SystemExit(f"{method} {path}: HTTP {response.status_code} {response.text[:400]}")
    return response.json()


def read_homework(path):
    with open(path, "rb") as photo:
        job = call(
            "POST", "/doc-ai/v1/job/extract",
            files={"file": (os.path.basename(path), photo, mimetypes.guess_type(path)[0])},
            data={"schema": json.dumps(HOMEWORK_SCHEMA), "instructions": INSTRUCTIONS,
                  "mode": "basic", "auto_orient": "true"},
        )["job_id"]
    deadline = time.time() + 300
    while (status := call("GET", f"/doc-ai/v1/job/{job}/status")["status"]) not in TERMINAL:
        if time.time() > deadline:
            raise SystemExit(f"{path}: still {status} after 5 minutes")
        time.sleep(5)
    if status in ("failed", "rejected"):
        raise SystemExit(f"{path}: job {status}")
    return call("GET", f"/doc-ai/v1/job/{job}/results")["result"]


def transcribe(name, audio, language=None):
    kind = mimetypes.guess_type(name)[0] or "application/octet-stream"
    return call("POST", "/speech-to-text", files={"file": (name, audio, kind)},
                data={"model": "saaras:v4", "mode": "transcribe",
                      **({"language_code": language} if language else {})})["transcript"]


def speak(language):
    # No speaker is set, so this also shows whether the default voice works for the language.
    reply = call("POST", "/text-to-speech", json={
        "text": SENTENCES[language], "language_code": language, "model": "bulbul:v4-flash"})
    return base64.b64decode(reply["audios"][0])


def main():
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    command, items = sys.argv[1], sys.argv[2:]
    for item in items:
        started = time.time()
        if command == "homework":
            output = read_homework(item)
        elif command == "speech":
            output = {"said": SENTENCES[item], "heard": transcribe("speech.wav", speak(item), item)}
        elif command == "transcribe":
            with open(item, "rb") as audio:
                output = {"heard": transcribe(os.path.basename(item), audio)}
        else:
            raise SystemExit(__doc__)
        print(f"== {item} ({time.time() - started:.1f}s)")
        print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
