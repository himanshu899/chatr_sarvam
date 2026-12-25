import re

import pytest
from fastapi.testclient import TestClient

from app import main, reader, store, voice
from learning.concepts import CONCEPTS

JPEG = b"\xff\xd8\xff" + b"0" * 20


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setattr(reader, "read_page", lambda photo, media_type: [
        {"question": "4/12 + 5/12", "answer": "7/12"},
        {"question": "7 hundreds and 2 ones", "answer": "702"},
    ])
    with TestClient(main.app) as client:
        yield client


@pytest.fixture
def student(client):
    return client.post("/api/students", json={"name": "Asha", "class_level": 4}).json()["id"]


def upload(client, student, photo=JPEG):
    return client.post(f"/api/students/{student}/pages", content=photo)


def test_nothing_counts_until_the_teacher_confirms(client, student):
    page = upload(client, student).json()["id"]
    shown = client.get(f"/api/pages/{page}").json()
    assert shown["status"] == "ready"
    assert [a["correct"] for a in shown["answers"]] == [False, None]
    topics = client.get(f"/api/students/{student}").json()["topics"]
    assert {t["state"] for t in topics} == {"unknown"}


def test_teacher_corrections_are_marked_and_saved_once(client, student):
    page = upload(client, student).json()["id"]
    answers = [{"question": "1/8 + 2/8", "answer": a, "correct": True} for a in ("4/8", "4/16", "5/8")]
    answers += [{"question": "7 hundreds and 2 ones", "answer": "721", "correct": False},
                {"question": "Draw a square", "answer": ""}]
    saved = client.post(f"/api/pages/{page}/confirm", json={"answers": answers})
    assert (saved.json()["saved"], saved.json()["right"]) == (4, 0)
    topics = {t["name"]: t["state"] for t in client.get(f"/api/students/{student}").json()["topics"]}
    assert topics["Fractions with the same denominator"] == "weak"
    assert client.post(f"/api/pages/{page}/confirm", json={"answers": answers}).status_code == 409


def test_failed_reading_can_be_retried(client, student, monkeypatch):
    def fail(*_):
        raise reader.ReadError("no network")
    monkeypatch.setattr(reader, "read_page", fail)
    page = upload(client, student).json()["id"]
    assert client.get(f"/api/pages/{page}").json()["status"] == "failed"
    monkeypatch.setattr(reader, "read_page", lambda *_: [])
    assert client.post(f"/api/pages/{page}/retry").status_code == 200
    assert client.get(f"/api/pages/{page}").json()["status"] == "ready"


def test_bad_uploads_are_refused(client, student):
    assert upload(client, student, b"not a photo").status_code == 415
    assert upload(client, student, JPEG + b"0" * main.MAX_PHOTO).status_code == 413
    assert upload(client, 999).status_code == 404
    assert client.post("/api/students", json={"name": "  ", "class_level": 4}).status_code == 422


def test_a_photo_sent_twice_is_saved_once(client, student):
    first, second = (client.post(f"/api/students/{student}/pages", content=JPEG, headers={"X-Upload-Id": "abc"}).json()
                     for _ in range(2))
    assert first["id"] == second["id"]
    assert len(client.get(f"/api/students/{student}").json()["pages"]) == 1
    assert upload(client, student).json()["id"] != upload(client, student).json()["id"]


def test_voice_is_paid_for_once(client, monkeypatch):
    calls = []

    class Reply:
        def raise_for_status(self): pass
        def json(self): return {"audios": ["bXAz"]}

    monkeypatch.setattr(voice.requests, "post", lambda *a, **k: calls.append(k["json"]) or Reply())
    for _ in range(2):
        reply = client.get("/api/voice", params={"language": "mr", "text": "ऐका"})
        assert (reply.status_code, reply.content) == (200, b"mp3")
    assert len(calls) == 1 and calls[0]["language_code"] == "mr-IN"
    assert client.get("/api/voice", params={"language": "fr", "text": "a"}).status_code == 422


def test_a_database_from_the_first_version_still_opens(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    with store.connect() as db:
        db.executescript(store.SCHEMA.replace(" upload_id TEXT,", ""))
    with TestClient(main.app) as client:
        assert client.get("/api/students").json() == []
    with store.connect() as db:
        assert "upload_id" in {row["name"] for row in db.execute("PRAGMA table_info(pages)")}


def test_every_language_has_every_text():
    source = (main.STATIC / "text.js").read_text(encoding="utf-8")
    text, topics = source.split("const TOPICS")[0], source.split("const TOPICS")[1].split("const SPOKEN")[0]
    for part, minimum in ((text.split("const TEXT")[1], 40), (topics, len(CONCEPTS))):
        blocks = re.split(r"\n  (?:en|mr|hi): \{", part)[1:]
        keys = [set(re.findall(r'(?:^|[\s,])(\w+): "', block)) for block in blocks]
        assert len(keys) == 3 and keys[0] == keys[1] == keys[2] and len(keys[0]) >= minimum
    assert keys[0] == set(CONCEPTS)
