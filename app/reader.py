"""Read a homework photo with Sarvam Document AI."""
import json
import os
import time

import requests

BASE = "https://api.sarvam.ai/doc-ai/v1/job"
FINISHED = {"completed", "partially_completed", "failed", "rejected"}
TIMEOUT = 180

_TEXT = {"type": "string"}
SCHEMA = {
    "type": "object",
    "properties": {
        "answers": {
            "type": "array",
            "description": "One entry for each maths question on the page, in every section",
            "items": {
                "type": "object",
                "properties": {
                    "question": _TEXT | {"description": "The question as written, e.g. 47 + 38, or 5 □ 7 for a box to fill"},
                    "student_answer": _TEXT | {"description": "The student's final answer exactly as written, even if it is wrong"},
                },
            },
        },
    },
}
INSTRUCTIONS = (
    "Copy what the student wrote. Never correct a wrong answer. Leave unreadable fields empty. "
    "For ordering questions, include the instruction, such as 'arrange in ascending order', in the question."
)


class ReadError(Exception):
    pass


def _call(method, path, **kwargs):
    key = os.environ.get("SARVAM_API_KEY")
    if not key:
        raise ReadError("SARVAM_API_KEY is not set")
    try:
        response = requests.request(method, BASE + path, timeout=60,
                                    headers={"api-subscription-key": key}, **kwargs)
        response.raise_for_status()
        return response.json()
    except (requests.RequestException, ValueError) as error:
        raise ReadError(f"Sarvam request failed: {error}") from error


def read_page(photo, media_type):
    """Return [{question, answer}]. The answers still need a teacher's check:
    Sarvam has been seen replacing a faint wrong answer with the right one."""
    name = "page.png" if media_type == "image/png" else "page.jpg"
    job = _call("POST", "/extract", files={"file": (name, photo, media_type)},
                data={"schema": json.dumps(SCHEMA), "instructions": INSTRUCTIONS,
                      "mode": "basic", "auto_orient": "true"})["job_id"]
    deadline = time.monotonic() + TIMEOUT
    while (status := _call("GET", f"/{job}/status")["status"]) not in FINISHED:
        if time.monotonic() > deadline:
            raise ReadError("Sarvam took too long")
        time.sleep(3)
    if status in ("failed", "rejected"):
        raise ReadError(f"Sarvam job {status}")
    result = _call("GET", f"/{job}/results").get("result") or {}
    return [{"question": a.get("question") or "", "answer": a.get("student_answer") or ""}
            for a in result.get("answers") or []]
