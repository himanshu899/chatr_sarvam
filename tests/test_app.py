import os
import re

import psycopg
import pytest
from fastapi.testclient import TestClient

from app import accounts, demo, main, reader, store, voice
from learning.concepts import CONCEPTS

JPEG = b"\xff\xd8\xff" + b"0" * 20


def join(client, name, code="neem"):
    return client.post("/api/sign-up", json={"name": name, "password": "mango-tree", "code": code})


@pytest.fixture(params=["sqlite", "postgres"])
def client(request, tmp_path, monkeypatch):
    """Runs each test on both databases. Set TEST_DATABASE_URL to an empty database for the second."""
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    if request.param == "postgres":
        if not (url := os.environ.get("TEST_DATABASE_URL")):
            pytest.skip("TEST_DATABASE_URL is not set")
        with psycopg.connect(url) as db:
            db.execute(f"DROP SCHEMA IF EXISTS {store.PG_SCHEMA} CASCADE")
        monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setattr(reader, "read_page", lambda photo, media_type: [
        {"question": "4/12 + 5/12", "answer": "7/12"},
        {"question": "7 hundreds and 2 ones", "answer": "702"},
    ])
    monkeypatch.setenv("SIGNUP_CODE", "neem")
    accounts._failures.clear()
    voice._used.clear()
    with TestClient(main.app) as client:
        assert join(client, "Sunita").status_code == 201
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


def test_the_photo_is_deleted_once_checked(client, student):
    page = upload(client, student).json()["id"]
    assert client.get(f"/api/pages/{page}/photo").content == JPEG
    client.post(f"/api/pages/{page}/confirm", json={"answers": []})
    assert client.get(f"/api/pages/{page}/photo").status_code == 404


def test_postgres_tables_stay_in_our_own_schema(client):
    if "DATABASE_URL" not in os.environ:
        pytest.skip("Postgres only")
    with psycopg.connect(os.environ["DATABASE_URL"]) as db:
        schemas = {row[0] for row in db.execute("""SELECT DISTINCT table_schema FROM information_schema.tables
                                                   WHERE table_name IN ('teachers', 'students', 'pages', 'photos')""")}
    assert schemas == {store.PG_SCHEMA}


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


@pytest.mark.parametrize("said, maths", [
    ("47 + 38", "47 + 38"), ("62 वजा 27", "62 - 27"), ("6 गुणिले 7", "6 × 7"), ("12 भाग 3", "12 ÷ 3"),
    ("3 छेद 4", "3/4"), ("12 divided by 3", "12 ÷ 3"), ("3 over 4 Plus 1 over 4", "3/4 + 1/4"), ("1,205", "1,205"), ("आणि", ""),
])
def test_spoken_sums_become_written_sums(said, maths):
    assert voice.as_maths(said) == maths


def test_speech_becomes_text_within_a_daily_limit(client, monkeypatch):
    calls = []

    class Reply:
        def raise_for_status(self): pass
        def json(self): return {"transcript": "47 plus 38।"}

    monkeypatch.setattr(voice.requests, "post", lambda *a, **k: calls.append(k) or Reply())

    def hear(kind="maths", media_type="audio/webm;codecs=opus", audio=b"speech"):
        return client.post("/api/hear", params={"language": "hi", "kind": kind}, content=audio, headers={"Content-Type": media_type})

    assert hear().json() == {"text": "47 + 38"}
    assert hear("name").json() == {"text": "47 plus 38"}
    assert calls[0]["files"]["file"] == ("speech", b"speech", "audio/webm")
    assert calls[0]["data"]["language_code"] == "hi-IN"
    assert hear(media_type="text/html").status_code == 415
    assert hear(audio=b"0" * (main.MAX_SPEECH + 1)).status_code == 413
    monkeypatch.setattr(demo, "VOICES_A_DAY", 1)
    client.post("/api/demo")
    assert [hear().status_code for _ in range(2)] == [200, 502]
    client.post("/api/sign-out")
    assert hear().status_code == 401


def test_a_database_from_the_first_version_still_opens(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    with store.connect() as db:
        db.executescript(store.TABLES.replace(" upload_id TEXT,", "").replace(",\n    demo_until INTEGER NOT NULL DEFAULT 0", "").replace(" teacher_id INTEGER REFERENCES teachers(id),", ""))
        db.execute("INSERT INTO students (name, class_level) VALUES ('Asha', 4)")
    monkeypatch.setenv("SIGNUP_CODE", "neem")
    with TestClient(main.app) as client:
        for teacher, children in (("Sunita", ["Asha"]), ("Ravi", [])):
            join(client, teacher)
            assert [s["name"] for s in client.get("/api/students").json()] == children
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


def test_everything_needs_a_sign_in(client, student):
    page = upload(client, student).json()["id"]
    client.post("/api/sign-out")
    for path in ("me", "students", f"students/{student}", f"pages/{page}", f"pages/{page}/photo", "voice?language=mr&text=a", "progress"):
        assert client.get(f"/api/{path}").status_code == 401, path
    for path in ("students", f"students/{student}/pages", f"pages/{page}/retry", f"pages/{page}/confirm", "mark"):
        assert client.post(f"/api/{path}", json={}).status_code == 401, path


def test_teachers_cannot_reach_each_others_children(client, student):
    page = client.post(f"/api/students/{student}/pages", content=JPEG, headers={"X-Upload-Id": "abc"}).json()["id"]
    join(client, "Ravi")
    assert client.get("/api/students").json() == []
    for path in (f"students/{student}", f"pages/{page}", f"pages/{page}/photo"):
        assert client.get(f"/api/{path}").status_code == 404, path
    assert upload(client, student).status_code == 404
    assert client.post(f"/api/pages/{page}/retry").status_code == 404
    assert client.post(f"/api/pages/{page}/confirm", json={"answers": []}).status_code == 404
    own = client.post("/api/students", json={"name": "Om", "class_level": 3}).json()["id"]
    assert client.post(f"/api/students/{own}/pages", content=JPEG, headers={"X-Upload-Id": "abc"}).status_code == 409


def test_sign_in_and_out(client):
    old = client.cookies["session"]
    client.post("/api/sign-out")
    client.cookies.set("session", old)
    assert client.get("/api/me").status_code == 401
    client.cookies.clear()
    assert client.post("/api/sign-in", json={"name": "Sunita", "password": "wrong"}).status_code == 403
    reply = client.post("/api/sign-in", json={"name": "sunita", "password": "mango-tree"},
                        headers={"X-Forwarded-Proto": "https"})
    assert reply.status_code == 200
    cookie = reply.headers["set-cookie"].lower()
    assert "httponly" in cookie and "secure" in cookie and "samesite=lax" in cookie


def test_sign_up_needs_the_code_and_a_new_name(client, monkeypatch):
    assert join(client, "Ravi", "guess").status_code == 403
    assert join(client, "SUNITA").status_code == 409
    monkeypatch.delenv("SIGNUP_CODE")
    assert join(client, "Ravi", "").status_code == 403


def test_guessing_is_slowed_down(client):
    for _ in range(accounts.MAX_FAILURES):
        client.post("/api/sign-in", json={"name": "Sunita", "password": "guess"})
    assert client.post("/api/sign-in", json={"name": "Sunita", "password": "mango-tree"}).status_code == 429


def test_photos_are_limited_each_day(client, student, monkeypatch):
    monkeypatch.setattr(main, "PAGES_A_DAY", 1)
    assert upload(client, student).status_code == 201
    assert upload(client, student).status_code == 429


def test_class_progress_covers_only_this_teachers_class(client, student):
    def check(child, *results):
        page = upload(client, child).json()["id"]
        client.post(f"/api/pages/{page}/confirm", json={"answers": [
            {"question": "12 + 13", "answer": "25" if right else "24"} for right in results]})

    other = client.post("/api/students", json={"name": "Om", "class_level": 3}).json()["id"]
    check(student, False, False, True)
    check(student, True, True, True)
    check(other, False, False, False)
    assert client.get("/api/progress").json() == [{"id": "add_basic", "learnt": ["Asha"], "weak": ["Om"],
                                                   "before": 33, "after": 100, "measured": 1}]
    topics = {t["id"]: t["score"] for t in client.get(f"/api/students/{student}").json()["topics"]}
    assert topics["add_basic"] == [1, 3, 3] and topics["sub_basic"] is None
    join(client, "Ravi")
    assert client.get("/api/progress").json() == []


def test_demo_has_made_up_children_and_no_way_back_in(client):
    assert client.post("/api/demo").status_code == 201
    me = client.get("/api/me").json()
    assert me["demo"] and len(client.get("/api/students").json()) == len(demo.CHILDREN)
    progress = client.get("/api/progress").json()
    assert any(topic["measured"] and topic["after"] > topic["before"] for topic in progress)
    assert client.post("/api/sign-in", json={"name": me["name"], "password": "x"}).status_code == 403


def test_demo_answers_match_their_marks():
    for _, _, topics in demo.CHILDREN:
        for concept, results in topics.items():
            for question, answer, correct in demo._answers(concept, results):
                result = main.mark(question, answer)
                assert (result.concept, result.correct) == (concept, bool(correct)), (question, answer)


def test_demo_visitors_share_a_limit_that_teachers_do_not(client, student, monkeypatch):
    monkeypatch.setattr(demo, "PAGES_A_DAY", 1)
    for expected in (201, 429):
        client.post("/api/demo")
        child = client.get("/api/students").json()[0]["id"]
        assert upload(client, child).status_code == expected
    client.post("/api/sign-in", json={"name": "Sunita", "password": "mango-tree"})
    assert upload(client, student).status_code == 201


def test_old_demos_are_deleted_and_real_classes_kept(client, student, monkeypatch):
    upload(client, student)
    client.post("/api/demo")
    upload(client, client.get("/api/students").json()[0]["id"])
    later = demo.time.time() + demo.HOURS * 3600 + 60
    monkeypatch.setattr(demo.time, "time", lambda: later)
    client.post("/api/demo")
    with store.connect() as db:
        count = lambda table: db.execute(f"SELECT count(*) AS total FROM {table}").fetchone()["total"]
        assert (count("teachers"), count("students"), count("photos")) == (2, 1 + len(demo.CHILDREN), 1)


def test_demo_can_be_closed(client, monkeypatch):
    monkeypatch.setenv("DEMO", "off")
    assert client.post("/api/demo").status_code == 403


def test_a_live_postgres_from_before_the_demo_is_updated(client):
    with store.connect() as db:
        db.execute("ALTER TABLE teachers DROP COLUMN demo_until")
    store.set_up()
    assert client.get("/api/me").json()["demo"] is False
