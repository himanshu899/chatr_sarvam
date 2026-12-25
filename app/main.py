"""The teacher's app: a class list, homework photos and a check before anything counts."""
import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from typing import Annotated, Literal

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from learning.concepts import CONCEPTS
from learning.marking import mark
from learning.practice import practice
from learning.progress import before_and_after, next_concept, status

from . import accounts, demo, reader, store, voice

MAX_PHOTO = 8 * 1024 * 1024
MAX_SPEECH = 512 * 1024  # the app records at most 10 seconds
PAGES_A_DAY = 150  # for each teacher, so one account cannot use up the Sarvam credits
STATIC = Path(__file__).parent / "static"
log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_):
    store.set_up()
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
Teacher = Annotated[dict, Depends(accounts.signed_in)]


class SignIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    password: str = Field(min_length=1, max_length=200)


class SignUp(SignIn):
    password: str = Field(min_length=8, max_length=200)
    code: str = Field(max_length=100)


class NewStudent(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    class_level: int = Field(ge=3, le=5)


class Answer(BaseModel):
    question: str = Field(max_length=500)
    answer: str = Field(max_length=500)
    correct: bool | None = None  # the teacher's tick, used only when we cannot mark it


class Answers(BaseModel):
    answers: list[Answer] = Field(max_length=100)


def find_student(db, teacher, student_id):
    """A child in this teacher's class. Another teacher's child looks the same as a missing one."""
    row = db.execute("SELECT * FROM students WHERE id = ? AND teacher_id = ?", (student_id, teacher["id"])).fetchone()
    if row is None:
        raise HTTPException(404, "Not found")
    return row


def find_page(db, teacher, page_id):
    row = db.execute("""SELECT pages.*, students.name AS student FROM pages JOIN students ON students.id = student_id
                        WHERE pages.id = ? AND teacher_id = ?""", (page_id, teacher["id"])).fetchone()
    if row is None:
        raise HTTPException(404, "Not found")
    return row


def marked(question, answer):
    result = mark(question, answer)
    return {"question": question, "answer": answer,
            "correct": result.correct if result else None,
            "expected": result.expected if result else None}


@app.get("/health")
def health():
    return {}


@app.post("/api/sign-up", status_code=201)
def sign_up(body: SignUp, request: Request, response: Response):
    if not body.name.strip():
        raise HTTPException(422, "Name is empty")
    accounts.start_session(request, response, accounts.sign_up(body.name.strip(), body.password, body.code))
    return {"name": body.name.strip()}


@app.post("/api/sign-in")
def sign_in(body: SignIn, request: Request, response: Response):
    accounts.start_session(request, response, accounts.check_password(body.name.strip(), body.password))
    return {"name": body.name.strip()}


@app.post("/api/demo", status_code=201)
def try_demo(request: Request, response: Response):
    accounts.start_session(request, response, demo.create())
    return {}


@app.post("/api/sign-out")
def sign_out(request: Request, response: Response):
    accounts.end_session(request, response)
    return {}


@app.get("/api/me")
def me(teacher: Teacher):
    return teacher


@app.get("/api/students")
def list_students(teacher: Teacher):
    with store.connect() as db:
        return [dict(row) for row in db.execute(
            "SELECT id, name, class_level FROM students WHERE teacher_id = ? ORDER BY class_level, name", (teacher["id"],))]


@app.post("/api/students", status_code=201)
def add_student(student: NewStudent, teacher: Teacher):
    if not student.name.strip():
        raise HTTPException(422, "Name is empty")
    with store.connect() as db:
        row = db.execute("INSERT INTO students (teacher_id, name, class_level) VALUES (?, ?, ?) RETURNING id",
                         (teacher["id"], student.name.strip(), student.class_level)).fetchone()
        return {"id": row["id"], "name": student.name.strip(), "class_level": student.class_level}


@app.get("/api/students/{student_id}")
def show_student(student_id: int, teacher: Teacher):
    with store.connect() as db:
        student = dict(find_student(db, teacher, student_id))
        history = store.history(db, student_id)
        pages = [dict(row) for row in db.execute(
            "SELECT id, status, created FROM pages WHERE student_id = ? ORDER BY id DESC", (student_id,))]
    states, scores = status(history), before_and_after(history)
    step = next_concept(history, student["class_level"])
    return student | {
        "pages": pages,
        "topics": [{"id": c, "name": CONCEPTS[c][0], "state": state, "score": scores.get(c)} for c, state in states.items()
                   if CONCEPTS[c][1] <= student["class_level"]],
        "next": step and {"id": step[0], "reason": step[1], "weak": step[2],
                          "practice": practice(step[0], seed=f"{student_id}-{len(history)}")},
    }


@app.get("/api/progress")
def class_progress(teacher: Teacher):
    """For each topic with evidence: who has learnt it, who needs help, and early against latest scores."""
    topics = {c: {"id": c, "learnt": [], "weak": [], "before": [], "after": []} for c in CONCEPTS}
    with store.connect() as db:
        students = db.execute("SELECT id, name FROM students WHERE teacher_id = ? ORDER BY name", (teacher["id"],)).fetchall()
        histories = store.class_history(db, teacher["id"])
    for student in students:
        history = histories.get(student["id"], [])
        for concept, state in status(history).items():
            if state != "unknown":
                topics[concept][state].append(student["name"])
        for concept, (before, after, size) in before_and_after(history).items():
            topics[concept]["before"].append(before / size)
            topics[concept]["after"].append(after / size)

    def percent(shares):
        return round(100 * sum(shares) / len(shares)) if shares else None

    seen = [t for t in topics.values() if t["learnt"] or t["weak"]]
    return [t | {"measured": len(t["before"]), "before": percent(t["before"]), "after": percent(t["after"])}
            for t in sorted(seen, key=lambda t: -len(t["weak"]))]


async def read_body(request, most):
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > most:
            raise HTTPException(413, "This file is too large")
    return bytes(body)


def read_photo(page_id, media_type):
    try:
        readings = reader.read_page(store.photo(page_id), media_type)
    except Exception:
        log.exception("Could not read page %s", page_id)
        store.finish_reading(page_id, "failed")
    else:
        store.finish_reading(page_id, "ready", readings)


@app.post("/api/students/{student_id}/pages", status_code=201)
async def add_page(student_id: int, request: Request, tasks: BackgroundTasks, teacher: Teacher,
                   x_upload_id: str | None = Header(None, max_length=64)):
    """Save a photo. A phone that never heard our reply can safely send it again with the same id."""
    photo = await read_body(request, MAX_PHOTO)
    if photo.startswith(b"\xff\xd8\xff"):
        media_type = "image/jpeg"
    elif photo.startswith(b"\x89PNG\r\n\x1a\n"):
        media_type = "image/png"
    else:
        raise HTTPException(415, "Send a JPEG or PNG photo")
    with store.connect() as db:
        find_student(db, teacher, student_id)
        whose = "teacher_id IN (SELECT id FROM teachers WHERE demo_until > 0)" if teacher["demo"] else "teacher_id = ?"
        today = db.execute(f"""SELECT count(*) AS total FROM pages JOIN students ON students.id = student_id
                               WHERE created > ? AND {whose}""",
                           (store.time_text(days_ago=1), *([] if teacher["demo"] else [teacher["id"]]))).fetchone()["total"]
        if today >= (demo.PAGES_A_DAY if teacher["demo"] else PAGES_A_DAY):
            raise HTTPException(429, "Too many photos today")
        row = db.execute("""INSERT INTO pages (student_id, media_type, status, upload_id, created)
                            VALUES (?, ?, 'reading', ?, ?) ON CONFLICT (upload_id) DO NOTHING RETURNING id""",
                         (student_id, media_type, x_upload_id, store.time_text())).fetchone()
        if row is None:
            page = db.execute("SELECT id, status FROM pages WHERE upload_id = ? AND student_id = ?",
                              (x_upload_id, student_id)).fetchone()
            if page is None:
                raise HTTPException(409, "This upload id is in use")
            return dict(page)
        page_id = row["id"]
        db.execute("INSERT INTO photos (page_id, photo) VALUES (?, ?)", (page_id, photo))
    tasks.add_task(read_photo, page_id, media_type)
    return {"id": page_id, "status": "reading"}


@app.post("/api/pages/{page_id}/retry")
def retry_page(page_id: int, tasks: BackgroundTasks, teacher: Teacher):
    with store.connect() as db:
        page = find_page(db, teacher, page_id)
        changed = db.execute("UPDATE pages SET status = 'reading' WHERE id = ? AND status = 'failed'", (page_id,))
        if not changed.rowcount:
            raise HTTPException(409, "Only a failed page can be read again")
    tasks.add_task(read_photo, page_id, page["media_type"])
    return {"id": page_id, "status": "reading"}


@app.get("/api/pages/{page_id}")
def show_page(page_id: int, teacher: Teacher):
    with store.connect() as db:
        page = find_page(db, teacher, page_id)
    return {"id": page_id, "student_id": page["student_id"], "student": page["student"], "status": page["status"],
            "answers": [marked(r["question"], r["answer"]) for r in json.loads(page["readings"])]}


@app.get("/api/pages/{page_id}/photo")
def show_photo(page_id: int, teacher: Teacher):
    with store.connect() as db:
        page = find_page(db, teacher, page_id)
    photo = store.photo(page_id)
    if photo is None:
        raise HTTPException(404, "The photo was deleted")
    return Response(photo, media_type=page["media_type"], headers={"Cache-Control": "private, no-store"})


@app.post("/api/mark")
def mark_answer(answer: Answer, _: Teacher):
    return marked(answer.question, answer.answer)


@app.post("/api/pages/{page_id}/confirm")
def confirm_page(page_id: int, body: Answers, teacher: Teacher):
    """Save the answers the teacher has checked. Unmarked ones without a tick are left out.

    The photo is deleted here: it has done its job, and it may show a child's name."""
    with store.connect() as db:
        page = find_page(db, teacher, page_id)
        changed = db.execute("UPDATE pages SET status = 'checked' WHERE id = ? AND status IN ('ready', 'failed')",
                             (page_id,))
        if not changed.rowcount:
            raise HTTPException(409, "This page is still being read or was already checked")
        saved = right = 0
        for item in body.answers:
            result = mark(item.question, item.answer)
            correct = result.correct if result else item.correct
            if correct is None:
                continue
            db.execute("INSERT INTO answers (student_id, page_id, question, answer, concept, correct) VALUES (?, ?, ?, ?, ?, ?)",
                       (page["student_id"], page_id, item.question, item.answer,
                        result.concept if result else None, int(correct)))
            saved, right = saved + 1, right + correct
        db.execute("DELETE FROM photos WHERE page_id = ?", (page_id,))
    return {"student_id": page["student_id"], "saved": saved, "right": right}


@app.get("/api/voice")
def speak(teacher: Teacher, language: Literal["mr", "hi", "en"], text: str = Query(min_length=1, max_length=400)):
    try:
        path = (voice.speak(language, text, "demo", demo.VOICES_A_DAY) if teacher["demo"]
                else voice.speak(language, text))
    except voice.VoiceError:
        log.exception("Could not make speech")
        raise HTTPException(502, "Voice is not available") from None
    return FileResponse(path, media_type="audio/mpeg")


@app.post("/api/hear")
async def hear(teacher: Teacher, request: Request, language: Literal["mr", "hi", "en"], kind: Literal["name", "maths"]):
    """Turn a short recording into text for the teacher to check. Empty text means nothing was understood."""
    media_type = request.headers.get("content-type", "").split(";")[0]
    if media_type not in ("audio/webm", "audio/mp4", "audio/ogg"):
        raise HTTPException(415, "Send a WebM, MP4 or Ogg recording")
    audio = await read_body(request, MAX_SPEECH)
    who = ("demo", demo.VOICES_A_DAY) if teacher["demo"] else ()
    try:
        text = await run_in_threadpool(voice.hear, language, audio, media_type, kind == "maths", *who)
    except voice.VoiceError:
        log.exception("Could not hear speech")
        raise HTTPException(502, "Listening is not available") from None
    return {"text": text}


app.mount("/", StaticFiles(directory=STATIC, html=True))
