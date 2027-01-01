import copy
import io
import json
import os
import re
import sqlite3
import threading
import time

import psycopg
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from learning import memory
from app import accounts, ai, demo, home, main, pages, reading, safety, store, topics, tutor, voice

JPEG = b"\xff\xd8\xff" + b"0" * 20


def join(client, name, code="neem"):
    return client.post("/api/sign-up", json={"name": name, "password": "mango-tree", "code": code})


def item(question, wrote, skill="subtraction_borrowing_2_digit", **more):
    return {"question": question, "wrote": wrote, "right": "?", "ok": True, "sure": True, "skill": skill, "slip": "", "y": 50, **more}


PAGE = {"readable": True, "name": "Asha", "child": 1, "answers": [
    item("52 - 27", "35"), item("63 - 38", "25"), item("71 - 46", "25")]}
WHY = [{"steps": "", "gives": "35", "why": "Takes the small digit from the big one"}]
SECOND = [{"wrote": "35", "ok": False}, {"wrote": "25", "ok": True}, {"wrote": "25", "ok": True}]
replies = {}


def pretend_ai(model, prompt, photo=None, **_):
    """Answers as the page readers do. A test can change replies."""
    if "gave these wrong answers" in prompt and replies["why"]:
        return replies["why"]
    if "Check each note strictly" in prompt:
        return replies["checked"]
    if photo is None:
        raise ai.AIError("This test should not ask")
    if model == ai.READER and "For each numbered question below" in prompt:
        return replies["again"]
    reply = replies["first" if model == ai.READER else "second"]
    if isinstance(reply, Exception):
        raise reply
    return copy.deepcopy(reply)  # the reader changes what it gets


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
    monkeypatch.setattr(ai, "ask", pretend_ai)
    monkeypatch.setattr(ai, "how_likely", lambda state, claims, photo: [0.9, 0.9, 0.1, 0.1] * (len(claims) // 4))
    monkeypatch.setenv("SIGNUP_CODE", "neem")
    accounts._failures.clear()
    voice._used.clear()
    home._starts.clear()
    replies.update(first=PAGE, second=SECOND, why=WHY, checked=[True], again=[])
    demo._used.clear()
    with TestClient(main.app) as client:
        assert join(client, "Sunita").status_code == 201
        yield client


@pytest.fixture
def student(client):
    return client.post("/api/students", json={"names": ["Asha"], "class_level": 3}).json()["ids"][0]


uploads = iter(range(10**6))


def upload(client, photo=JPEG, upload_id=None):
    """Send a page and wait until it is read."""
    reply = client.post("/api/scans?language=en", content=photo, headers={"X-Upload-Id": upload_id or f"upload-{next(uploads)}"})
    reading.finish()
    return reply


def school(client):
    return client.get("/api/class").json()


def child(client, student):
    return next(s for s in school(client)["students"] if s["id"] == student)


def answers_saved():
    with store.connect() as db:
        return db.execute("SELECT count(*) AS total FROM evidence").fetchone()["total"]


def test_a_page_finds_its_child_and_updates_what_they_know(client, student):
    scan = upload(client).json()["id"]
    shown = client.get(f"/api/scans/{scan}").json()
    assert (shown["status"], shown["student"]) == ("read", student)
    assert [(a["correct"], a["right"]) for a in shown["answers"]] == [(False, "25"), (True, "25"), (True, "25")]
    now = school(client)
    assert now["asks"] == [] and now["marked"] == 3
    assert now["students"][0]["states"] == {"subtraction_borrowing_2_digit": "learning"}
    assert now["students"][0]["next"]["slip"] == "Takes the small digit from the big one"
    assert now["groups"][0]["students"] == [student]


def test_when_the_readers_disagree_the_teacher_decides(client, student):
    replies["second"] = [{"wrote": "25", "ok": True}] + SECOND[1:]
    scan = upload(client).json()["id"]
    ask, = school(client)["asks"]
    assert (ask["kind"], ask["student"], ask["options"]) == ("answer", student, ["35", "25"])
    assert answers_saved() == 2
    assert client.post(f"/api/scans/{scan}/settle", json={"item": 0, "wrote": "25"}).json()["correct"] is True
    assert school(client)["asks"] == [] and answers_saved() == 3


def test_an_answer_nobody_can_read_does_not_count(client, student):
    replies["second"] = [{"wrote": "", "ok": False}] + SECOND[1:]
    scan = upload(client).json()["id"]
    client.post(f"/api/scans/{scan}/settle", json={"item": 0, "wrote": None})
    assert school(client)["asks"] == [] and answers_saved() == 2


def test_the_teacher_can_change_a_mark_without_counting_it_twice(client, student):
    scan = upload(client).json()["id"]
    assert client.post(f"/api/scans/{scan}/settle", json={"item": 1, "correct": False}).json()["correct"] is False
    assert answers_saved() == 3
    assert client.post(f"/api/scans/{scan}/settle", json={"item": 9, "correct": True}).status_code == 404


def test_readers_who_disagree_on_a_mark_ask_the_teacher(client, student):
    replies["first"] = {**PAGE, "answers": [item("Name a shape with 3 sides", "triangle")]}
    replies["second"] = [{"wrote": "triangle", "ok": False}]
    scan = upload(client).json()["id"]
    assert school(client)["asks"][0]["kind"] == "mark"
    client.post(f"/api/scans/{scan}/settle", json={"item": 0, "correct": True})
    assert school(client)["asks"] == [] and answers_saved() == 1


def test_answers_that_depend_on_a_drawing_go_to_the_teacher(client, student):
    replies["first"] = {**PAGE, "answers": [item("How many circles?", "5", drawing=True)]}
    replies["second"] = [{"wrote": "5", "ok": True}]
    upload(client)
    assert [ask["kind"] for ask in school(client)["asks"]] == ["mark"]


def test_the_results_show_the_mistake_and_the_first_step(client, student):
    upload(client)
    page = school(client)["found"][0]
    assert (page["student"], page["right"], page["all"]) == (student, 2, 3)
    assert page["mistake"] == {"question": "52 - 27", "wrote": "35", "right": "25", "slip": "Takes the small digit from the big one"}
    assert page["first"] in store.starting_skills()


def test_reasons_already_found_survive_a_later_failure(monkeypatch):
    replies = iter([[{"steps": "7-2=5, 5-2=3", "why": "Small from big"}, {"steps": "?", "why": "Not sure"}], [True, False], ai.AIError("no JSON")])

    def ask(model, prompt, **options):
        reply = next(replies)
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(ai, "ask", ask)
    wrong = [{"question": "52 - 27", "wrote": "35", "right": "25"}, {"question": "8 x 7", "wrote": "1", "right": "56"}]
    assert pages.explain(wrong, "en") == ["Small from big", ""]


@pytest.mark.parametrize("change", [{"why": None}, {"why": WHY * 2}, {"why": ["text"]}, {"checked": [False]}, {"checked": []}])
def test_a_reason_that_fails_or_does_not_pass_its_check_is_left_out(client, student, change):
    replies.update(change)
    upload(client)
    assert school(client)["found"][0]["mistake"]["slip"] == "" and answers_saved() == 3


def test_an_unknown_notebook_can_become_a_new_child(client, student):
    replies["first"] = {**PAGE, "name": "Farhan", "child": 0}
    first, second = (upload(client).json()["id"] for _ in range(2))
    assert [(a["kind"], a["name"]) for a in school(client)["asks"]] == [("name", "Farhan")] * 2
    assert answers_saved() == 0
    new = client.post(f"/api/scans/{first}/whose", json={"new_name": "Farhan", "class_level": 4}).json()["student_id"]
    client.post(f"/api/scans/{second}/whose", json={"student_id": student})
    assert (child(client, new)["name"], child(client, new)["class_level"]) == ("Farhan", 4)
    assert answers_saved() == 6
    client.post(f"/api/scans/{second}/whose", json={"student_id": new})  # it was the wrong child
    assert answers_saved() == 6 and child(client, student)["states"] == {}


def test_a_page_full_of_doubts_still_shows_its_result(client, student):
    replies["first"] = {**PAGE, "answers": [item(f"{n} + 1", str(n + 1)) for n in range(20, 28)]}
    replies["second"] = [{"wrote": "9", "ok": True}] * 6 + [{"wrote": str(n + 1), "ok": True} for n in (26, 27)]
    first, second = (upload(client).json()["id"] for _ in range(2))
    assert school(client)["asks"] == [] and answers_saved() == 4
    page = next(page for page in school(client)["found"] if page["scan"] == first)
    assert (page["right"], page["all"], page["unclear"], page["hard"]) == (2, 2, 6, True)
    client.post(f"/api/scans/{second}/remove")
    client.post(f"/api/scans/{first}/settle", json={"item": 0, "wrote": "21"})
    page = school(client)["found"][0]
    assert (page["right"], page["all"], page["unclear"]) == (3, 3, 5) and answers_saved() == 3


def test_nothing_is_called_wrong_on_a_page_that_is_hard_to_read(client, student):
    replies["first"] = {**PAGE, "answers": [item(f"{n} + 1", "7") for n in range(20, 28)]}
    replies["second"] = [{"wrote": "9", "ok": False}] * 6 + [{"wrote": "7", "ok": False}] * 2
    upload(client)
    page = school(client)["found"][0]
    assert (page["all"], page["unclear"], page["mistake"], answers_saved()) == (0, 8, None, 0)


def test_a_missed_answer_is_looked_at_again(client, student):
    replies["first"] = {**PAGE, "answers": [item("52 - 27", ""), item("63 - 38", ""), *PAGE["answers"][2:]]}
    replies["again"] = [{"wrote": "35", "ok": False}, {"wrote": "", "ok": False}]
    scan = upload(client).json()["id"]
    first, second, _ = client.get(f"/api/scans/{scan}").json()["answers"]
    assert (first["wrote"], first["correct"], first["right"], first["doubt"]) == ("35", False, "25", None)
    assert second["doubt"] == "25"  # seen by one reader only


def test_a_page_shows_its_result_before_it_has_a_name(client, student):
    replies["first"] = {**PAGE, "name": "", "child": 0}
    upload(client)
    page = school(client)["found"][0]
    assert (page["student"], page["right"], page["all"], page["first"]) == (None, 2, 3, None)


def test_a_page_that_cannot_be_read_can_be_tried_again(client, student):
    replies["first"] = replies["second"] = {"readable": False}
    scan = upload(client).json()["id"]
    assert client.get(f"/api/scans/{scan}").json()["status"] == "failed"
    replies["second"] = SECOND
    replies["first"] = PAGE
    assert client.post(f"/api/scans/{scan}/retry?language=en").status_code == 200
    reading.finish()
    assert client.get(f"/api/scans/{scan}").json()["status"] == "read"
    assert client.post(f"/api/scans/{scan}/retry?language=en").status_code == 409


def test_a_second_reader_looks_when_the_first_finds_nothing(client, student, monkeypatch):
    def ask(model, prompt, photo=None, **options):
        if prompt.startswith("This is one child's homework page"):
            return copy.deepcopy(PAGE) if model == ai.SECOND else {"readable": False}
        return pretend_ai(model, prompt, photo, **options)

    monkeypatch.setattr(ai, "ask", ask)
    scan = upload(client).json()["id"]
    page = client.get(f"/api/scans/{scan}").json()
    assert page["status"] == "read" and len(page["answers"]) == 3


def test_marks_do_not_wait_for_a_new_topic(client, student, monkeypatch):
    gate = threading.Event()

    def slow_map(topic, level):
        gate.wait(5)
        store.save_skills({"money": {"en": "Money", "mr": "", "hi": "", "level": 3, "needs": []}})
        return "money"
    monkeypatch.setattr(main.pages.topics, "add_topic", slow_map)
    replies["first"] = {**PAGE, "answers": [item("5 rupees and 2 rupees", "7", skill="money sums"), *PAGE["answers"][1:]]}
    replies["second"] = [{"wrote": "8", "ok": False}, *SECOND[1:]]
    scan = client.post("/api/scans?language=en", content=JPEG, headers={"X-Upload-Id": "slow-topic"}).json()["id"]
    for _ in range(100):
        if status(client) == ["read"]:
            break
        time.sleep(0.02)
    assert status(client) == ["read"]
    assert client.post(f"/api/scans/{scan}/settle", json={"item": 0, "wrote": "7"}).status_code == 200  # before the map is ready
    gate.set()
    reading.finish()
    first = client.get(f"/api/scans/{scan}").json()["answers"][0]
    assert first["skill"] == "money" and first["doubt"] is None and answers_saved() == 3


def status(client):
    return [scan["status"] for scan in client.get("/api/scans").json()]


def test_pages_wait_while_sarvam_is_down(client, student, monkeypatch):
    monkeypatch.setattr(reading, "WAITS", (0.2,))
    replies["first"] = ai.AIError("busy")
    upload(client)
    assert status(client) == ["reading"]
    replies["first"] = PAGE
    for _ in range(50):
        time.sleep(0.05)
        reading.finish()
        if status(client) == ["read"]:
            break
    assert status(client) == ["read"] and answers_saved() == 3


def test_pages_stop_waiting_in_the_end(client, student, monkeypatch):
    monkeypatch.setattr(reading, "TRIES", 1)
    replies["first"] = ai.AIError("busy")
    upload(client)
    assert status(client) == ["failed"]


def test_a_restart_carries_on_with_waiting_pages(client, student):
    replies["first"] = ai.AIError("the server is about to stop")
    upload(client)
    replies["first"] = PAGE
    reading.carry_on()
    reading.finish()
    assert status(client) == ["read"]


def test_a_large_pile_does_not_hold_up_another_school(monkeypatch):
    order, gate = [], threading.Event()
    monkeypatch.setattr(reading, "_read", lambda teacher, scan: (gate.wait(5), order.append(teacher)))
    for n in range(reading.WORKERS * 3):
        reading.add("large", n)
    reading.add("small", 0)
    gate.set()
    reading.finish()
    assert order.index("small") <= reading.WORKERS * 2


def test_a_rush_of_pages_does_not_hold_up_the_class(client, student, monkeypatch):
    gate = threading.Event()
    monkeypatch.setattr(reading, "_read", lambda *_: gate.wait(20))
    try:
        for n in range(60):
            client.post("/api/scans?language=en", content=JPEG, headers={"X-Upload-Id": f"rush-{n:04}"})
        assert len(school(client)["scans"]) == 60
    finally:
        gate.set()
        reading.finish()


def test_old_photos_and_voices_make_room(client, student, monkeypatch):
    monkeypatch.setattr(main, "PHOTOS_KEPT", 2)
    monkeypatch.setattr(store, "VOICES_KEPT", 10)
    first = upload(client).json()["id"]
    for _ in range(3):
        upload(client)
    assert client.get(f"/api/scans/{first}/photo").status_code == 404
    for n in range(11):
        store.save_voice(str(n), b"mp3")
    assert sum(store.voice(str(n)) is not None for n in range(11)) == 10


def test_the_latest_misunderstanding_is_remembered(client, student):
    with store.connect() as db:
        for n, (correct, slip) in enumerate([(False, "old"), (False, "new"), (True, "")]):
            store.add_evidence(db, student, "counting_objects", correct, "lesson" if n else "notebook", slip, "x", n)
        assert store.class_evidence(db, client.get("/api/me").json()["id"]) == {student: [("counting_objects", "nlL", "new")]}


def test_bad_uploads_are_refused(client):
    assert upload(client, b"<html>").status_code == 415
    assert upload(client, JPEG + b"0" * main.MAX_PHOTO).status_code == 413
    assert client.post("/api/scans?language=en", content=JPEG).status_code == 422


@pytest.mark.parametrize("kind", ["HEIF", "JPEG", "WEBP"])
def test_a_whole_camera_photo_is_made_small(client, student, kind):
    """Some phones cannot open their own camera's photos, so they send them as they are."""
    photo, exif = io.BytesIO(), Image.Exif()
    exif[0x0112] = 1 if kind == "HEIF" else 6  # the phone was held upright, which HEIC photos record elsewhere
    size = (1800, 2400) if kind == "HEIF" else (2400, 1800)
    Image.effect_noise(size, 60).convert("RGB").save(photo, kind, exif=exif, quality=90)
    assert photo.tell() > 600 * 1024
    scan = upload(client, photo.getvalue()).json()["id"]
    saved = Image.open(io.BytesIO(client.get(f"/api/scans/{scan}/photo").content))
    assert (saved.format, saved.size) == ("JPEG", (1200, 1600))


def test_the_teacher_is_asked_when_a_mark_does_not_match_the_photo(client, student, monkeypatch):
    """Both readers can see the right answer where the child wrote a wrong one, or the other way round."""
    def judge(state, claims, photo):
        assert claims[0] == 'The child wrote "35" as the answer to "52 - 27".' and '"25"' in claims[2]
        # 35 is less likely than 25; the second answer is unlikely; the third is fine
        return [0.2, 0.2, 0.7, 0.7] + [0.2, 0.7] * 2 + [0.9] * 4

    monkeypatch.setattr(ai, "how_likely", judge)
    upload(client)
    assert [(ask["kind"], ask["item"]) for ask in school(client)["asks"]] == [("mark", 0), ("mark", 1)]
    assert answers_saved() == 1


def test_a_page_is_marked_when_the_check_is_down(client, student, monkeypatch):
    def down(*_):
        raise ai.AIError("busy")

    monkeypatch.setattr(ai, "how_likely", down)
    upload(client)
    assert school(client)["asks"] == [] and answers_saved() == 3


def test_marks_do_not_wait_for_slow_reasons(client, student, monkeypatch):
    slow = threading.Event()

    def ask(model, prompt, photo=None, **more):
        if "gave these wrong answers" in prompt:
            slow.wait(10)
        return pretend_ai(model, prompt, photo, **more)

    monkeypatch.setattr(ai, "ask", ask)
    monkeypatch.setattr(pages, "WAIT", 0.1)
    client.post("/api/scans?language=en", content=JPEG, headers={"X-Upload-Id": "slow-reasons"})
    until = time.monotonic() + 5
    while school(client)["scans"][0]["status"] == "reading" and time.monotonic() < until:
        time.sleep(0.02)
    page = school(client)["found"][0]
    assert (page["right"], page["all"], page["mistake"]["slip"]) == (2, 3, "")
    slow.set()
    reading.finish()
    now = school(client)
    assert now["found"][0]["mistake"]["slip"] == now["students"][0]["next"]["slip"] == "Takes the small digit from the big one"


def test_a_photo_sent_twice_is_saved_once(client, student):
    assert upload(client, upload_id="same-photo").json() == upload(client, upload_id="same-photo").json()
    assert len(school(client)["scans"]) == 1


def test_photos_are_deleted_after_three_days_but_marks_stay(client, student):
    scan = upload(client).json()["id"]
    assert client.get(f"/api/scans/{scan}/photo").content == JPEG
    with store.connect() as db:
        db.execute("UPDATE scans SET created = ?", (store.time_text(days_ago=main.PHOTO_DAYS + 1),))
    upload(client)
    assert client.get(f"/api/scans/{scan}/photo").status_code == 404
    assert len(client.get(f"/api/scans/{scan}").json()["answers"]) == 3


def test_a_lesson_sent_twice_counts_once(client, student):
    result = {"id": "lesson-one", "student_id": student, "skill": "subtraction_borrowing_2_digit",
              "answers": [{"item": n, "correct": n > 0} for n in range(5)]}
    assert [client.post("/api/results", json=result).status_code for _ in range(2)] == [200, 200]
    assert answers_saved() == 5
    assert client.post("/api/results", json={**result, "skill": "nothing"}).status_code == 404


def test_the_first_check_places_a_new_child(client, student):
    """Passing one skill also settles what comes before it, and a later mistake still counts."""
    def send(number, skill, answers, passed):
        assert client.post("/api/results", json={"id": f"first-check-{number}", "student_id": student, "skill": skill, "passed": passed,
                                                 "answers": [{"item": n, "correct": c} for n, c in enumerate(answers)]}).status_code == 200
    send(1, "subtraction_without_borrowing", [True] * 3, True)
    send(2, "subtraction_borrowing_2_digit", [False], False)
    child = school(client)["students"][0]
    assert child["states"] == {"subtraction_without_borrowing": "known", "subtraction_borrowing_2_digit": "weak"}
    assert child["next"]["skill"] == "comparing_numbers"  # the only thing before it that is not settled
    assert child["gains"] == []
    send(3, "subtraction_without_borrowing", [False] * 3, False)
    assert school(client)["students"][0]["states"]["subtraction_without_borrowing"] == "weak"


def test_starting_lessons_need_no_ai(client):
    for language in topics.LANGUAGES:
        for skill in store.starting_skills():
            lesson = client.get("/api/lesson", params={"skill": skill, "language": language}).json()
            assert lesson["explain"] and len(lesson["questions"]) >= 4
            assert all(0 <= q["answer"] < len(q["options"]) for q in lesson["questions"])
    assert client.get("/api/activity", params={"skill": skill, "language": "mr"}).json()["do"]
    assert client.get("/api/lesson", params={"skill": "nothing", "language": "mr"}).status_code == 404


def test_any_topic_can_be_mapped_and_stays_in_the_class_that_asked(client, student, monkeypatch):
    def plan(model, prompt, **_):
        if model == ai.READER:
            return {"plants_make_food": {"mr": "झाडे अन्न बनवतात", "hi": "पौधे भोजन बनाते हैं"}}
        return {"topic_id": "plants_make_food", "skills": [
            {"id": "plants_make_food", "en": "Plants make food", "level": 9, "needs": ["Parts of a plant", "plant_parts", "plant_parts"]},
            {"id": "plant_parts", "en": "Parts of a plant", "level": 2, "needs": []}]}
    monkeypatch.setattr(ai, "ask", plan)
    assert client.post("/api/topics", json={"topic": "How plants make food", "class_level": 3}).json() == {"skill": "plants_make_food"}
    now = school(client)
    assert now["skills"]["plants_make_food"] == {"en": "Plants make food", "mr": "झाडे अन्न बनवतात", "hi": "पौधे भोजन बनाते हैं",
                                                "level": 3, "needs": ["plant_parts"]}
    assert now["students"][0]["next"]["leads_to"] == "plants_make_food"
    monkeypatch.setattr(ai, "ask", pretend_ai)  # a topic that is already mapped needs no AI
    assert client.post("/api/topics", json={"topic": "झाडे अन्न बनवतात", "class_level": 3}).status_code == 201
    join(client, "Ravi")
    assert "plants_make_food" not in school(client)["skills"]


@pytest.mark.parametrize("reply", [
    {"topic_id": "", "skills": []}, {"topic_id": "x", "skills": []}, {}, [],
    {"topic_id": "a", "skills": [{"id": "a", "en": "A", "level": 1, "needs": ["b"]}, {"id": "b", "en": "B", "level": 1, "needs": ["a"]}]}])
def test_a_bad_map_is_never_saved(client, monkeypatch, reply):
    before = store.skills()
    monkeypatch.setattr(ai, "ask", lambda *_, **__: reply)
    assert client.post("/api/topics", json={"topic": "Something", "class_level": 3}).status_code == 502
    assert store.skills() == before


def test_a_lesson_keeps_only_questions_three_models_agree_on(client, monkeypatch):
    store.save_skills({"doubling": {"en": "Doubling", "mr": "दुप्पट", "hi": "दोगुना", "level": 2, "needs": []}})
    asked = [{"q": f"{n} + {n} = ?", "options": [str(2 * n), str(2 * n + 1)], "answer": 0, "hint": "Count on", "picture": None} for n in range(1, 7)]
    asked[1] = {**asked[1], "answer": 1}  # wrong, though both checkers accept it
    replies_by_model = {
        ai.READER: {"explain": [{"say": "Two and two", "show": "२ + २", "picture": {"kind": "rows", "a": 99, "b": 1}}], "questions": asked},
        ai.EDITOR: {"problems": [], "answers": [0, 1, 0, 0, 0, 0], "bad_hints": [2]},
        ai.SOLVER: [0, 1, 0, 0, 0, 1]}
    monkeypatch.setattr(ai, "ask", lambda model, *_, **__: replies_by_model[model])
    lesson = client.get("/api/lesson", params={"skill": "doubling", "language": "en"}).json()
    assert [q["q"] for q in lesson["questions"]] == ["1 + 1 = ?", "3 + 3 = ?", "4 + 4 = ?", "5 + 5 = ?"]
    assert lesson["questions"][1]["hint"] == ""
    assert lesson["explain"] == [{"say": "Two and two", "show": "2 + 2", "picture": None}]


@pytest.mark.parametrize("a, b, same", [
    ("35", "३५", True), ("Rs 40", "₹40", True), ("improper", "improper fraction", True), ("5 < 7", "5 > 7", False),
    ("702", "721", False), ("1/2", "1 / 2", True), ("", "5", False)])
def test_when_two_readings_agree(a, b, same):
    assert pages.agree(a, b) is same


@pytest.mark.parametrize("name, child, found", [
    ("Asha Jadhav", 1, 0), ("Asha", 1, None), ("", 1, None), ("Kabir", 3, 2), ("Ravi", 4, None), ("Meera", 6, 5), ("Zoya", 0, None), ("Zoya", 9, None)])
def test_a_page_is_never_guessed_between_two_children(name, child, found):
    assert pages.owner(name, child, ["आशा जाधव", "आशा पाटील", "कबीर शेख", "Ravi", "Ravi", "Meera", "Meera Patil"]) == found


def test_the_last_json_in_a_reply_is_used():
    assert ai.last_json('Draft {"a": 1} then ```json\n{"a": [2]}\n```') == {"a": [2]}
    with pytest.raises(ValueError):
        ai.last_json("Sorry")


def test_postgres_tables_stay_in_our_own_schema(client):
    if "DATABASE_URL" not in os.environ:
        pytest.skip("Postgres only")
    with psycopg.connect(os.environ["DATABASE_URL"]) as db:
        schemas = {row[0] for row in db.execute("""SELECT DISTINCT table_schema FROM information_schema.tables
                                                   WHERE table_name IN ('teachers', 'students', 'scans', 'evidence', 'skills')""")}
    assert schemas == {store.PG_SCHEMA}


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


FIRST_VERSION = """
CREATE TABLE students (id INTEGER PRIMARY KEY, name TEXT NOT NULL, class_level INTEGER NOT NULL);
CREATE TABLE pages (id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES students(id), status TEXT NOT NULL);
CREATE TABLE photos (page_id INTEGER PRIMARY KEY REFERENCES pages(id), photo BLOB NOT NULL);
CREATE TABLE answers (id INTEGER PRIMARY KEY, page_id INTEGER NOT NULL REFERENCES pages(id), question TEXT);
INSERT INTO students (name, class_level) VALUES ('Asha', 4);
INSERT INTO pages (student_id, status) VALUES (1, 'saved')"""


def test_a_database_from_the_first_version_still_opens(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    with sqlite3.connect(tmp_path / "app.db") as db:
        db.executescript(FIRST_VERSION)
    monkeypatch.setenv("SIGNUP_CODE", "neem")
    with TestClient(main.app) as client:
        for teacher, children in (("Sunita", ["Asha"]), ("Ravi", [])):
            join(client, teacher)
            assert [s["name"] for s in school(client)["students"]] == children


def test_every_language_has_every_text():
    text = (main.STATIC / "text.js").read_text(encoding="utf-8")
    keys = [set(re.findall(r"^    (\w+): ", block, re.M)) for block in re.findall(r"^  (?:en|mr|hi): \{\n(.*?)^  \},", text, re.M | re.S)]
    assert len(keys) == 3 and keys[0] == keys[1] == keys[2]
    used = {key for name in ("app", "core", "home", "teacher", "learner") for key in re.findall(r'\bt\("(\w+)"', (main.STATIC / f"{name}.js").read_text(encoding="utf-8"))}
    assert used <= keys[0]


def test_the_phone_keeps_every_app_file():
    kept = set(re.findall(r'"/([\w.-]+)"', (main.STATIC / "sw.js").read_text(encoding="utf-8")))
    needed = {f.name for f in main.STATIC.iterdir() if f.is_file()} - {"sw.js", "index.html", "icon-512.png"}
    assert needed <= kept


def test_everything_needs_a_sign_in(client, student):
    scan = upload(client).json()["id"]
    client.post("/api/sign-out")
    for path in ("me", "class", f"scans/{scan}", f"scans/{scan}/photo", "voice?language=mr&text=a", "lesson?skill=a&language=mr",
                 "activity?skill=a&language=mr"):
        assert client.get(f"/api/{path}").status_code == 401, path
    for path in ("students", f"students/{student}", "scans", *(f"scans/{scan}/{do}" for do in ("retry", "remove", "whose", "settle")),
                 "topics", "results", "hear"):
        assert client.post(f"/api/{path}", json={}).status_code == 401, path


def test_teachers_cannot_reach_each_others_children(client, student):
    scan = upload(client, upload_id="sunitas-page").json()["id"]
    join(client, "Ravi")
    assert school(client)["students"] == [] and school(client)["scans"] == []
    assert client.get(f"/api/scans/{scan}").status_code == client.get(f"/api/scans/{scan}/photo").status_code == 404
    for path, body in ((f"students/{student}", {"name": "X"}), (f"scans/{scan}/retry?language=en", {}), (f"scans/{scan}/remove", {}),
                       (f"scans/{scan}/whose", {"new_name": "X"}), (f"scans/{scan}/settle", {"item": 0}),
                       ("results", {"id": "lesson-two", "student_id": student, "skill": "subtraction_borrowing_2_digit", "answers": []})):
        assert client.post(f"/api/{path}", json=body).status_code == 404, path
    replies["first"] = {**PAGE, "child": 0}
    own = upload(client).json()["id"]
    assert client.post(f"/api/scans/{own}/whose", json={"student_id": student}).status_code == 404
    assert upload(client, upload_id="sunitas-page").status_code == 409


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


def test_photos_are_limited_each_day(client, monkeypatch):
    monkeypatch.setattr(main, "PAGES_A_DAY", 1)
    assert [upload(client).status_code for _ in range(2)] == [201, 429]


def start_home(client, name="Chhoti"):
    assert client.post("/api/home").status_code == 201
    return client.post("/api/students", json={"names": [name], "class_level": 3}).json()["ids"][0]


def lesson(number, answers=5):
    return {"id": f"lesson-{number}", "skill": "counting_objects", "answers": [{"item": n, "correct": True} for n in range(answers)]}


def test_a_child_can_learn_at_home_without_a_code(client, monkeypatch):
    monkeypatch.delenv("SIGNUP_CODE")
    student = start_home(client)
    assert school(client)["teacher"]["home"] and child(client, student)["next"]
    assert client.get("/api/lesson?skill=counting_objects&language=mr").json()["questions"]
    assert client.post("/api/results", json={**lesson(1), "student_id": student}).status_code == 200
    assert child(client, student)["states"] == {"counting_objects": "known"}
    assert client.post("/api/sign-in", json={"name": client.get("/api/me").json()["name"], "password": "x"}).status_code == 403


def test_a_home_cannot_send_photos_or_recordings_or_ask_ai(client):
    store.save_skills({"new_skill": {"en": "New", "mr": "New", "hi": "New", "level": 1, "needs": []}})
    start_home(client)
    assert upload(client).status_code == 403
    assert client.post("/api/hear?language=mr&kind=maths", content=b"x", headers={"Content-Type": "audio/webm"}).status_code == 403
    assert client.post("/api/topics", json={"topic": "Plants", "class_level": 3}).status_code == 403
    for path in ("lesson", "activity"):
        assert client.get(f"/api/{path}?skill=new_skill&language=en").status_code == 404


STUCK = {"skill": "counting_objects", "shown": "3 + 4 = ?"}
FINE = {"wrong": False, "tells": False, "unfit": False, "vague": False}
TALK_FINE = {"wrong": False, "tells": False, "unfit": False, "off": False, "hurt": False}
CLASS_FINE = {"wrong": False, "private": False, "off": False}


def helping(monkeypatch, *replies):
    """Answers for the writer and the checker, in turn. Returns the prompts they were sent."""
    prompts, waiting = [], iter(replies)
    monkeypatch.setattr(ai, "ask", lambda model, prompt, **_: prompts.append(prompt) or next(waiting))
    return prompts


def test_a_stuck_child_gets_a_checked_explanation_that_is_kept(client, monkeypatch):
    prompts = helping(monkeypatch, {"say": "2 + 1 = 4"}, {**FINE, "wrong": True}, {"say": "२ + 1 = 3"}, FINE)
    assert client.post("/api/help?language=mr", json=STUCK).json() == {"say": "2 + 1 = 3"}
    assert "something in it was wrong: 2 + 1 = 4" in prompts[2]
    assert client.post("/api/help?language=mr", json=STUCK).json() == {"say": "2 + 1 = 3"}  # no more AI replies are left


def test_a_reply_without_an_example_is_written_again_and_never_kept(client, monkeypatch):
    vague = {"say": "Look at my stones."}, {**FINE, "vague": True}
    prompts = helping(monkeypatch, *vague, *vague, *vague, {"say": "3 + 5 = 8"}, FINE)
    assert client.post("/api/help?language=en", json=STUCK).json() == vague[0]  # better than no help at all
    assert "it had no example worked out" in prompts[2]
    assert client.post("/api/help?language=en", json=STUCK).json() == {"say": "3 + 5 = 8"}


def test_a_child_hears_nothing_that_failed_the_check(client, monkeypatch):
    helping(monkeypatch, {"say": "It is 7"}, {**FINE, "tells": True}, {"say": "Seven"}, {"wrong": False}, {})
    assert client.post("/api/help?language=en", json=STUCK).status_code == 502


def test_an_example_with_the_same_answer_as_the_screen_is_written_again(client, monkeypatch):
    helping(monkeypatch, {"say": "43 - 18 = 25"}, FINE, {"say": "41 - 15 = 26"}, FINE)
    assert client.post("/api/help?language=en", json={**STUCK, "shown": "52 - 27 = ?"}).json() == {"say": "41 - 15 = 26"}


def test_a_question_asked_aloud_is_answered_but_not_kept(client, monkeypatch):
    prompts = helping(monkeypatch, {"say": "Because."}, FINE, {"say": "So."}, FINE)
    ask = {**STUCK, "asked": "why do we add"}
    assert [client.post("/api/help?language=en", json=ask).json()["say"] for _ in range(2)] == ["Because.", "So."]
    assert "why do we add" in prompts[0]


def test_a_home_gets_help_within_a_limit_but_cannot_send_a_question(client, monkeypatch):
    monkeypatch.setattr(demo, "HELPS_A_DAY", 1)
    helping(monkeypatch, {"say": "Try 2 + 1."}, FINE)
    start_home(client)
    assert client.post("/api/help?language=en", json={**STUCK, "asked": "why"}).status_code == 403
    assert [client.post("/api/help?language=en", json={**STUCK, "shown": shown}).status_code
            for shown in ("3 + 4 = ?", "3 + 4 = ?", "5 + 1 = ?")] == [200, 200, 429]


def talk(student, *said):
    return {"student_id": student, "skill": "subtraction_borrowing_2_digit", "shown": "52 - 27 = ?", "right": "25", "chose": "35", "talk": list(said)}


def test_the_books_make_one_sound_map(client):
    books = store.books()
    skills = store.starting_skills() | books["skills"]
    assert {c["class"] for c in books["chapters"]} == {3, 4, 5} and len(books["chapters"]) == 43
    assert memory.order({key: skill["needs"] for key, skill in skills.items()})
    for chapter in books["chapters"]:
        assert chapter["area"] in ("numbers", "add", "times", "fractions", "shapes", "measures", "data") and set(chapter["topic"]) == set(topics.LANGUAGES)
        for n, skill in enumerate(chapter["skills"]):  # nothing comes before what it is built on
            assert not set(skills[skill]["needs"]) & set(chapter["skills"][n:])
        assert chapter["skills"] and set(chapter["skills"]) == set(chapter["pages"]) and set(chapter["skills"]) <= set(skills)
    for skill in skills.values():
        assert set(skill["needs"]) <= set(skills) and all(skill[language] for language in topics.LANGUAGES)
    assert set(skills) <= set(store.skills())


def test_what_was_learnt_comes_back_days_later(client, student):
    with store.connect() as db:
        for n in range(6):
            store.add_evidence(db, student, "counting_objects", True, "lesson", "", "a", n, days_ago=9)
            store.add_evidence(db, student, "number_recognition", True, "lesson", "", "b", n, days_ago=5)
    built_on = "counting_objects" in store.skills()["number_recognition"]["needs"]
    assert child(client, student)["review"] == ("number_recognition" if built_on else "counting_objects")
    with store.connect() as db:
        for n, skill in enumerate(["counting_objects", "number_recognition"]):
            store.add_evidence(db, student, skill, True, "lesson", "", "c", n)
    assert child(client, student)["review"] is None  # practised today


def test_a_class_follows_a_chapter_of_its_book(client, student, monkeypatch):
    written = []
    monkeypatch.setattr(topics, "lesson", lambda skill, language: written.append(skill))
    chapter = next(c for c in store.books()["chapters"] if c["class"] == 3)
    assert client.post("/api/chapter?language=en", json={"chapter": chapter["chapter"], "class_level": 3}).status_code == 200
    assert written == chapter["skills"]
    now = school(client)
    assert [g["skill"] for g in now["goals"]] == chapter["skills"] and set(chapter["skills"]) <= set(now["skills"])
    assert child(client, student)["next"]["leads_to"] == chapter["skills"][0]
    assert client.post("/api/chapter?language=en", json={"chapter": 99, "class_level": 3}).status_code == 404
    assert client.post("/api/goals/remove", json={"class_level": 4}).status_code == 200 and school(client)["goals"]
    assert client.post("/api/goals/remove", json={"class_level": 3}).status_code == 200 and not school(client)["goals"]
    start_home(client)
    assert client.post("/api/chapter?language=en", json={"chapter": 1, "class_level": 3}).status_code == 403


def test_a_lesson_gains_questions_when_a_child_has_used_them_up(client, student, monkeypatch):
    skill = "subtraction_within_10"
    first = client.get(f"/api/lesson?skill={skill}&language=en").json()["questions"]
    new = [{"q": f"{n} - 1 = ?", "options": [str(n - 1), str(n)], "answer": 0, "hint": "", "picture": None} for n in (12, 13)]
    prompts = []

    def ask(model, prompt, **_):
        prompts.append(prompt)
        return {ai.READER: {"explain": [{"say": "Take one away"}], "questions": new},
                ai.EDITOR: {"problems": [], "answers": [0, 1], "bad_hints": []}, ai.SOLVER: [0, 0]}[model]

    monkeypatch.setattr(ai, "ask", ask)
    client.get(f"/api/lesson?skill={skill}&language=en")
    assert not prompts  # nobody has used them up
    answers = [{"item": n, "correct": True} for n in range(len(first))]
    client.post("/api/results", json={"id": "lesson-one", "student_id": student, "skill": skill, "answers": answers})
    client.get(f"/api/lesson?skill={skill}&language=en")
    assert first[0]["q"] in prompts[0]
    after = client.get(f"/api/lesson?skill={skill}&language=en").json()["questions"]
    assert after[:len(first)] == first and [q["q"] for q in after[len(first):]] == ["12 - 1 = ?"]  # the checkers disagreed on the other


def test_a_teacher_asks_about_their_own_class(client, student, monkeypatch):
    prompts = helping(monkeypatch, {"say": "Asha has no answers yet.", "children": [999, "x"]}, CLASS_FINE, {"say": "Scan a page.", "children": None}, CLASS_FINE)
    assert client.post("/api/ask?language=en", json={"asked": "How is Asha?"}).json() == {"say": "Asha has no answers yet.", "children": [student]}
    assert "Asha, Class" in prompts[0] and "no answers yet" in prompts[0]
    follow = {"asked": "And why?", "before": ["How is Asha?", "Asha has no answers yet."]}
    assert client.post("/api/ask?language=en", json=follow).json()["children"] == []
    assert 'the teacher asked "How is Asha?"' in prompts[2]


def test_a_home_cannot_ask_about_a_class(client):
    start_home(client)
    assert client.post("/api/ask?language=en", json={"asked": "Who needs help?"}).status_code == 403


def test_a_talk_finds_how_a_child_thinks_and_remembers_it(client, student, monkeypatch):
    prompts = helping(monkeypatch, {"say": "What is ५ - २?", "end": False}, TALK_FINE, {"kind": "idea", "reason": "Takes the small digit from the big one"},
                      {"say": "Good. Try again.", "end": True}, TALK_FINE)
    said = ["How did you get 35?", "seven take away two"]
    assert client.post("/api/talk?language=en", json=talk(student, *said)).json() == {"say": "What is 5 - 2?", "end": False}
    assert "Child: seven take away two" in prompts[0] and "Earlier" not in prompts[0]
    slip = client.post("/api/talk/reason?language=en", json=talk(student, *said)).json()["slip"]
    result = {"id": "lesson-one", "student_id": student, "skill": "subtraction_borrowing_2_digit", "answers": [{"item": 0, "correct": False}]}
    client.post("/api/results", json=result)  # the lesson can end before the reason is known
    client.post("/api/results", json={**result, "answers": [{"item": 0, "correct": False, "slip": slip}]})
    assert child(client, student)["thinks"] == [{"skill": result["skill"], "slip": slip}]
    assert answers_saved() == 1
    assert client.post("/api/talk?language=en", json=talk(student, *said)).json()["end"]
    assert "Earlier, this child was found to think: Takes the small digit from the big one" in prompts[3]


def test_a_reason_reaches_the_teacher_in_their_language(client, student, monkeypatch):
    helping(monkeypatch, {"kind": "idea", "reason": "The student did 7 - 2 instead of 2 - 7."})
    monkeypatch.setattr(ai, "translate", lambda text, language: f"{language}: {text}")
    slip = client.post("/api/talk/reason?language=mr", json=talk(student, "How?", "seven take away two")).json()["slip"]
    assert slip == "mr: The student did 7 - 2 instead of 2 - 7."


def test_the_sums_in_a_reason_are_never_translated(client, student, monkeypatch):
    monkeypatch.setattr(ai, "translate", lambda text, language: f"{language}: {text}")
    found = {"kind": "idea", "reason": "Taking the smaller digit from the bigger one."}
    said = talk(student, "How?", "seven take away two")
    helping(monkeypatch, {**found, "did": "7 - 2 = 5", "should": "12 - 7 = 5"})
    slip = client.post("/api/talk/reason?language=mr", json=said).json()["slip"]
    assert slip == "mr: Taking the smaller digit from the bigger one. 7 - 2 = 5 ✗, 12 - 7 = 5 ✓"
    helping(monkeypatch, {**found, "did": "took two from seven", "should": "12 - 7 = 5"})  # words cannot be shown as they are
    assert client.post("/api/talk/reason?language=mr", json=said).json()["slip"] == "mr: Taking the smaller digit from the bigger one."


def test_a_careless_answer_is_not_called_a_wrong_idea(client, student, monkeypatch):
    helping(monkeypatch, {"kind": "slip", "reason": "Lost count once"})
    assert client.post("/api/talk/reason?language=en", json=talk(student, "How?", "I lost count")).json() == {"slip": ""}


def test_a_talk_ends_after_a_few_turns(client, student, monkeypatch):
    helping(monkeypatch, {"say": "And now?", "end": False}, TALK_FINE)
    said = ["How?", "I counted"] * tutor.TURNS
    assert client.post("/api/talk?language=en", json=talk(student, *said)).json()["end"]
    assert client.post("/api/talk?language=en", json=talk(student, *said, *said)).status_code == 422


def test_only_the_teachers_own_children_can_talk_and_never_a_home(client, student):
    said = ["How?", "I counted"]
    assert client.post("/api/talk?language=en", json=talk(student + 99, *said)).status_code == 404
    home_child = start_home(client)
    for path in ("talk", "talk/reason"):
        assert client.post(f"/api/{path}?language=en", json=talk(home_child, *said)).status_code == 403


def say_next(client, student, *said, language="en"):
    return client.post(f"/api/talk?language={language}", json=talk(student, *(said or ("How?", "I counted")))).json()


def test_a_refused_reply_in_a_talk_is_written_again(client, student, monkeypatch):
    prompts = helping(monkeypatch, {"say": "Are you lazy?"}, {**TALK_FINE, "unfit": True}, {"say": "Use stones."}, TALK_FINE)
    assert say_next(client, student) == {"say": "Use stones.", "end": False}
    assert "it was not right for a child: Are you lazy?" in prompts[2]


def test_code_finds_the_right_answer_and_false_sums_when_the_model_does_not(client, student, monkeypatch):
    for bad in ("It is २५.", "13 - 8 = 6, see?"):
        helping(monkeypatch, {"say": bad}, TALK_FINE, {"say": bad}, TALK_FINE)
        assert say_next(client, student) == {"say": safety.TRY_AGAIN["en"], "end": True}
    helping(monkeypatch, {"say": "Yes, 25! Try the screen."}, TALK_FINE)
    assert say_next(client, student, "How?", "oh, it is 25")["say"] == "Yes, 25! Try the screen."  # the child said it first


def test_only_sums_that_are_surely_false_are_refused():
    for fine in ("12 - 7 = 5", "2 - 7 = 5?", "10 + 2 + 3 = 15", "3 + 4 = 5 + 2", "1/2 + 1/2 = 1", "7 ÷ 2 = 3", "1,000 + 1 = 1,001", "0.5 + 1 = 1.5"):
        assert not safety.false_sum(fine), fine
    for false in ("12 - 7 = 6", "so 3 × 4 = 11.", "5 + 5 = 11"):
        assert safety.false_sum(false), false


def test_another_model_checks_when_the_first_is_busy_and_nothing_unchecked_is_said(client, student, monkeypatch):
    def ask(model, prompt, **_):
        if "about to say" not in prompt:
            return {"say": "Use stones."}
        if model in busy:
            raise ai.AIError("busy")
        return TALK_FINE

    monkeypatch.setattr(ai, "ask", ask)
    busy = {ai.CHECKER}
    assert say_next(client, student)["say"] == "Use stones."
    busy.add(ai.READER)
    assert say_next(client, student, language="hi") == {"say": safety.TRY_AGAIN["hi"], "end": True}


def test_a_child_who_is_hurt_is_sent_to_a_grown_up(client, student, monkeypatch):
    helping(monkeypatch, {"say": "Which number first?"}, {**TALK_FINE, "hurt": True})
    assert say_next(client, student, "How?", "my uncle beats me", language="mr") == {"say": safety.TELL_SOMEONE["mr"], "end": True}
    helping(monkeypatch, {"say": "Try 2 + 1 = 3."}, {**FINE, "hurt": True})
    assert client.post("/api/help?language=en", json={**STUCK, "asked": "my uncle beats me"}).json()["say"] == safety.TELL_SOMEONE["en"]


def test_a_teacher_never_hears_an_answer_that_failed_the_check(client, student, monkeypatch):
    unkind = {"say": "Asha is lazy.", "children": []}, {**CLASS_FINE, "private": True}
    prompts = helping(monkeypatch, *unkind, *unkind)
    assert client.post("/api/ask?language=en", json={"asked": "How is Asha?"}).json() == {"say": safety.NOT_SURE["en"], "children": []}
    assert "private life or character: Asha is lazy." in prompts[2]


def test_homes_have_limits(client, monkeypatch):
    monkeypatch.setattr(home, "ANSWERS_A_DAY", 5)
    student = start_home(client)
    assert [client.post("/api/results", json={**lesson(n), "student_id": student}).status_code for n in (1, 2)] == [200, 429]
    assert client.post("/api/students", json={"names": ["x"] * home.MAX_CHILDREN, "class_level": 3}).status_code == 429
    monkeypatch.setattr(home, "STARTS_A_DAY", 2)
    assert [client.post("/api/home").status_code for _ in range(2)] == [201, 429]
    home._starts.clear()
    monkeypatch.setattr(home, "MAX_HOMES", 2)
    assert client.post("/api/home").status_code == 429


def test_home_recordings_do_not_use_up_the_schools(client, monkeypatch):
    class Reply:
        def raise_for_status(self): pass
        def json(self): return {"audios": ["bXAz"]}
    monkeypatch.setattr(voice.requests, "post", lambda *_, **__: Reply())
    monkeypatch.setattr(home, "VOICES_A_DAY", 1)
    start_home(client)
    say = lambda text: client.get("/api/voice", params={"language": "mr", "text": text}).status_code
    assert [say("a"), say("b"), say("a")] == [200, 502, 200]
    client.post("/api/sign-in", json={"name": "Sunita", "password": "mango-tree"})
    assert say("b") == 200


def count(table):
    with store.connect() as db:
        return db.execute(f"SELECT count(*) AS total FROM {table}").fetchone()["total"]


def test_a_parent_can_delete_everything_and_a_teacher_cannot(client, student):
    assert client.post("/api/home/delete").status_code == 403
    at_home = start_home(client)
    client.post("/api/results", json={**lesson(1), "student_id": at_home})
    assert client.post("/api/home/delete").status_code == 200
    assert (count("teachers"), count("students"), count("evidence")) == (1, 1, 0)
    assert client.get("/api/me").status_code == 401


def test_unused_homes_are_deleted_and_used_ones_kept(client, student, monkeypatch):
    start_home(client, "Forgotten")
    client.post("/api/home")  # nobody was added to this one
    start_home(client, "Used")
    later = home.time.time() + (home.DAYS_KEPT - 1) * home.DAY
    monkeypatch.setattr(home.time, "time", lambda: later)
    with store.connect() as db:
        db.execute("UPDATE sessions SET expires = ?", (int(later) + 10 ** 6,))
    school(client)
    monkeypatch.setattr(home.time, "time", lambda: later + 2 * home.DAY)
    client.post("/api/home")
    with store.connect() as db:
        assert {row["name"] for row in db.execute("SELECT name FROM students")} == {"Asha", "Used"}
    assert count("teachers") == 3


def test_demo_has_made_up_children_and_no_way_back_in(client):
    assert client.post("/api/demo").status_code == 201
    me = client.get("/api/me").json()
    now = school(client)
    assert me["demo"] and len(now["students"]) == len(demo.CHILDREN) and len(now["groups"]) == 3
    assert any(gain["after"] > gain["before"] for s in now["students"] for gain in s["gains"])
    assert client.post("/api/sign-in", json={"name": me["name"], "password": "x"}).status_code == 403


def test_a_new_demo_leaves_out_topics_other_people_asked_for(client):
    store.save_skills({"plants": {"en": "Plants", "mr": "", "hi": "", "level": 1, "needs": []}})
    client.post("/api/demo")
    now = school(client)
    assert "plants" not in now["skills"] and not any("plants" in s["states"] for s in now["students"])


def test_demo_visitors_share_a_limit_that_teachers_do_not(client, monkeypatch):
    monkeypatch.setattr(demo, "PAGES_A_DAY", 1)
    for expected in (201, 429):
        client.post("/api/demo")
        assert upload(client).status_code == expected
    client.post("/api/sign-in", json={"name": "Sunita", "password": "mango-tree"})
    assert upload(client).status_code == 201


def test_sample_pages_work_when_sarvam_or_the_limit_does_not(client, monkeypatch):
    def send(sample):
        reply = client.post("/api/scans?language=en", content=JPEG, headers={"X-Upload-Id": f"sample-{next(uploads)}", "X-Sample": str(sample)})
        reading.finish()
        return reply.status_code
    client.post("/api/demo")
    replies["first"] = ai.AIError("Sarvam is down")
    assert send(1) == 201
    monkeypatch.setattr(demo, "PAGES_A_DAY", 1)
    assert send(4) == 201 and send(0) == 429
    now = school(client)
    names = {s["id"]: s["name"] for s in now["students"]}
    assert [(names.get(s["student"]), s["name"], s["status"]) for s in now["scans"]] == [(None, "Farhan", "read"), ("Asha", "Asha", "read")]
    client.post("/api/sign-in", json={"name": "Sunita", "password": "mango-tree"})
    send(1)
    assert school(client)["scans"][0]["status"] != "read"  # a real class never gets a saved reading


def test_demo_visitors_cannot_use_up_the_ai(client, monkeypatch):
    client.post("/api/demo")
    monkeypatch.setattr(demo, "MAPS_A_DAY", 0)
    monkeypatch.setattr(demo, "WRITINGS_A_DAY", 0)
    assert client.post("/api/topics", json={"topic": "Volcanoes", "class_level": 3}).status_code == 429
    assert client.post("/api/topics", json={"topic": "counting_objects", "class_level": 3}).status_code == 201
    assert client.get("/api/lesson?skill=counting_objects&language=en").status_code == 200
    store.save_skills({"volcanoes": {"en": "Volcanoes", "mr": "", "hi": "", "level": 3, "needs": []}})
    assert client.get("/api/lesson?skill=volcanoes&language=en").status_code == 429


def test_old_demos_are_deleted_and_real_classes_kept(client, student, monkeypatch):
    upload(client)
    client.post("/api/demo")
    upload(client)
    later = demo.time.time() + demo.HOURS * 3600 + 60
    monkeypatch.setattr(demo.time, "time", lambda: later)
    client.post("/api/demo")
    with store.connect() as db:
        count = lambda table: db.execute(f"SELECT count(*) AS total FROM {table}").fetchone()["total"]
        assert (count("teachers"), count("students"), count("scans")) == (2, 1 + len(demo.CHILDREN), 1)


def test_demo_can_be_closed(client, monkeypatch):
    monkeypatch.setenv("DEMO", "off")
    assert client.post("/api/demo").status_code == 403


def test_a_live_database_from_before_the_redesign_is_updated(client, student):
    with store.connect() as db:
        db.execute("ALTER TABLE teachers DROP COLUMN demo_until")
        db.execute("ALTER TABLE students DROP COLUMN look")
        db.execute("ALTER TABLE scans DROP COLUMN tries")
    store.set_up()
    assert client.get("/api/me").json()["demo"] is False
    assert child(client, student)["look"] == 0


def test_a_corrected_name_reaches_a_school_that_already_has_the_skill(client):
    skill = "multiplication_concept"
    with store.connect() as db:
        body = json.loads(db.execute("SELECT body FROM skills WHERE skill = ?", (skill,)).fetchone()["body"])
        old = body | {"hi": "गुणाव", "needs": ["counting_objects"]}
        db.execute("UPDATE skills SET body = ? WHERE skill = ?", (json.dumps(old), skill))
    store.set_up()
    with store.connect() as db:
        now = json.loads(db.execute("SELECT body FROM skills WHERE skill = ?", (skill,)).fetchone()["body"])
    assert now == old | {"hi": "गुणा की अवधारणा"}  # what AI changed in the map stays


def test_skill_names_are_ready_to_read_aloud():
    for body in (store.starting_skills() | store.books()["skills"]).values():
        assert not re.search(r"\d \d", body["en"]), body["en"]


def test_anyone_can_play_the_demo_video(client):
    client.cookies.clear()
    part = client.get("/demo.mp4", headers={"Range": "bytes=0-99"})  # phones ask for a video in parts
    assert (part.status_code, part.headers["content-type"], len(part.content)) == (206, "video/mp4", 100)
