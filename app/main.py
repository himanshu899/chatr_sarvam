"""The app's web server. Phones keep a copy of the class and send their work here when they have internet."""
import asyncio
import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import accounts, ai, ask, awake, classroom, demo, helper, home, pages, photos, reading, store, topics, tutor, voice

MAX_PHOTO = 15 * 1024 * 1024  # a whole photo from the camera, when the phone could not make it smaller
MAX_SPEECH = 512 * 1024  # the app records at most 20 seconds
PAGES_A_DAY = 200  # for each teacher, so one account cannot use up the Sarvam credits
PHOTO_DAYS = 3     # a teacher can look back at a page for this long
PHOTOS_KEPT = 1000  # for everyone together, about 200 MB, because the free database holds 1 GB
STATIC = Path(__file__).parent / "static"
Language = Literal["mr", "hi", "en"]
log = logging.getLogger(__name__)
_uploads = asyncio.Semaphore(8)  # so that many large photos at once do not fill the memory


@asynccontextmanager
async def lifespan(_):
    store.set_up()
    reading.carry_on()
    awake.start()
    yield
    store.close()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(GZipMiddleware, minimum_size=1000)
Teacher = Annotated[dict, Depends(accounts.signed_in)]  # a teacher, a demo visitor or a home
School = Annotated[dict, Depends(accounts.in_school)]


class SignIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    password: str = Field(min_length=1, max_length=200)


class SignUp(SignIn):
    password: str = Field(min_length=8, max_length=200)
    code: str = Field(max_length=100)


class Stuck(BaseModel):
    skill: str = Field(max_length=80)
    shown: str = Field(min_length=1, max_length=400)
    asked: str = Field("", max_length=200)


class Talk(BaseModel):
    """What the teacher and the child have said about a wrong answer, in turn. The teacher speaks first."""
    student_id: int
    skill: str = Field(max_length=80)
    shown: str = Field(min_length=1, max_length=400)
    right: str = Field(max_length=100)
    chose: str = Field(max_length=100)
    talk: list[Annotated[str, Field(max_length=400)]] = Field(min_length=2, max_length=2 * tutor.TURNS + 1)


class Question(BaseModel):
    asked: str = Field(min_length=2, max_length=300)
    before: tuple[Annotated[str, Field(max_length=300)], Annotated[str, Field(max_length=600)]] | None = None  # the last question and answer


class NewStudents(BaseModel):
    names: list[str] = Field(min_length=1, max_length=80)
    class_level: int = Field(ge=1, le=8)


class StudentChange(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=60)
    class_level: int | None = Field(None, ge=1, le=8)
    look: int | None = Field(None, ge=0, le=99)


class Whose(BaseModel):
    student_id: int | None = None
    new_name: str | None = Field(None, min_length=1, max_length=60)
    class_level: int = Field(3, ge=1, le=8)


class Settled(BaseModel):
    item: int = Field(ge=0)
    wrote: str | None = Field(None, max_length=200)  # None: the teacher cannot tell either
    correct: bool | None = None  # the teacher changes a mark


class Topic(BaseModel):
    topic: str = Field(min_length=2, max_length=100)
    class_level: int = Field(ge=1, le=8)


class Chapter(BaseModel):
    chapter: int
    class_level: int


class ClassLevel(BaseModel):
    class_level: int


class LessonAnswer(BaseModel):
    item: int = Field(ge=0, le=50)
    correct: bool
    slip: str = Field("", max_length=200)  # how the child was thinking, found by talking with them


class LessonResult(BaseModel):
    id: str = Field(min_length=8, max_length=64)
    student_id: int
    skill: str = Field(max_length=80)
    answers: list[LessonAnswer] = Field(max_length=30)
    passed: bool = False  # a skill the child passed in the first check


def find_student(db, teacher, student_id):
    """A child in this teacher's class. Another teacher's child looks the same as a missing one."""
    row = db.execute("SELECT * FROM students WHERE id = ? AND teacher_id = ?", (student_id, teacher["id"])).fetchone()
    if row is None:
        raise HTTPException(404, "Not found")
    return row


def find_scan(db, teacher, scan_id):
    row = db.execute("SELECT * FROM scans WHERE id = ? AND teacher_id = ?", (scan_id, teacher["id"])).fetchone()
    if row is None:
        raise HTTPException(404, "Not found")
    return row


def find_skill(skill, teacher):
    # The starting skills have all their lessons, so a home never makes AI write a new one.
    if skill not in (store.starting_skills() if teacher["home"] else store.skills()):
        raise HTTPException(404, "Not found")


def add_students(db, teacher, names, level):
    return [db.execute("INSERT INTO students (teacher_id, name, class_level, look) VALUES (?, ?, ?, ?) RETURNING id",
                       (teacher["id"], name, level, n)).fetchone()["id"]
            for n, name in enumerate(name.strip()[:60] for name in names if name.strip())]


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


@app.post("/api/home", status_code=201)
def start_home(request: Request, response: Response):
    accounts.start_session(request, response, home.create(request.client.host if request.client else ""), days=365)
    return {}


@app.post("/api/home/delete")
def delete_home(teacher: Teacher, response: Response):
    home.delete(teacher)
    response.delete_cookie(accounts.COOKIE)
    return {}


@app.post("/api/sign-out")
def sign_out(request: Request, response: Response):
    accounts.end_session(request, response)
    return {}


@app.get("/api/me")
def me(teacher: Teacher):
    return teacher


@app.get("/api/class")
def show_class(teacher: Teacher):
    if teacher["home"]:
        home.seen(teacher)
    return classroom.snapshot(teacher)


@app.post("/api/students", status_code=201)
def new_students(body: NewStudents, teacher: Teacher):
    with store.connect() as db:
        if teacher["home"]:
            home.check_children(db, teacher, len(body.names))
        added = add_students(db, teacher, body.names, body.class_level)
    if not added:
        raise HTTPException(422, "Names are empty")
    return {"ids": added}


@app.post("/api/students/{student_id}")
def change_student(student_id: int, body: StudentChange, teacher: Teacher):
    with store.connect() as db:
        student = find_student(db, teacher, student_id)
        new = {**dict(student), **body.model_dump(exclude_none=True)}
        db.execute("UPDATE students SET name = ?, class_level = ?, look = ? WHERE id = ?",
                   (new["name"].strip() or student["name"], new["class_level"], new["look"], student_id))
    return {}


async def read_body(request, most):
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > most:
            raise HTTPException(413, "This file is too large")
    return bytes(body)


@app.post("/api/scans", status_code=201)
async def add_scan(request: Request, teacher: School, language: Language,
                   x_upload_id: str = Header(min_length=8, max_length=64), x_sample: int = Header(0, ge=0, le=4)):
    """Save a photo of any child's page. A phone that never heard our reply can safely send it again with the same id."""
    async with _uploads:
        try:
            photo = await run_in_threadpool(photos.small, await read_body(request, MAX_PHOTO))
        except photos.NotAPhoto as error:
            log.warning("Could not open a photo: %s", error)
            raise HTTPException(415, "This is not a photo we can open") from error
    scan, new = await run_in_threadpool(save_scan, teacher, photo, x_upload_id, language, x_sample if teacher["demo"] else 0)
    if new:
        reading.add(teacher["id"], scan)
    return {"id": scan}


def save_scan(teacher, photo, upload_id, language, sample):
    with store.connect() as db:
        db.execute("UPDATE scans SET photo = NULL WHERE created < ? AND photo IS NOT NULL", (store.time_text(days_ago=PHOTO_DAYS),))
        db.execute("""UPDATE scans SET photo = NULL WHERE photo IS NOT NULL AND status = 'read'
                      AND id <= (SELECT id FROM scans WHERE photo IS NOT NULL ORDER BY id DESC LIMIT 1 OFFSET ?)""", (PHOTOS_KEPT,))
        if row := db.execute("SELECT id, teacher_id FROM scans WHERE upload_id = ?", (upload_id,)).fetchone():
            if row["teacher_id"] != teacher["id"]:
                raise HTTPException(409, "This upload id is in use")
            return row["id"], False
        whose, values = ("teacher_id = ?", [teacher["id"]]) if not teacher["demo"] else (
            "teacher_id IN (SELECT id FROM teachers WHERE demo_until > 0)", [])
        today = db.execute(f"SELECT count(*) AS total FROM scans WHERE created > ? AND {whose}",
                           (store.time_text(days_ago=1), *values)).fetchone()["total"]
        if today >= (demo.PAGES_A_DAY if teacher["demo"] else PAGES_A_DAY):
            if not sample:
                raise HTTPException(429, "Too many photos today")
            sample = -sample  # the saved reading is used, which costs nothing
        row = db.execute("""INSERT INTO scans (teacher_id, upload_id, status, photo, language, created, sample)
                            VALUES (?, ?, 'reading', ?, ?, ?, ?)
                            ON CONFLICT (upload_id) DO UPDATE SET upload_id = excluded.upload_id RETURNING id""",
                         (teacher["id"], upload_id, photo, language, store.time_text(), sample)).fetchone()
    return row["id"], True


@app.get("/api/scans")
def show_scans(teacher: Teacher):
    """The newest pages and whose they are. The phone asks for this often while pages are being read."""
    with store.connect() as db:
        return classroom.recent_scans(db, teacher["id"])


@app.get("/api/scans/{scan_id}")
def show_scan(scan_id: int, teacher: Teacher):
    with store.connect() as db:
        scan = find_scan(db, teacher, scan_id)
    return {"id": scan_id, "student": scan["student_id"], "name": scan["name"], "status": scan["status"],
            "answers": json.loads(scan["answers"]), "photo": scan["photo"] is not None}


@app.get("/api/scans/{scan_id}/photo")
def show_photo(scan_id: int, teacher: Teacher):
    with store.connect() as db:
        photo = find_scan(db, teacher, scan_id)["photo"]
    if photo is None:
        raise HTTPException(404, "The photo was deleted")
    photo = bytes(photo)
    return Response(photo, media_type="image/png" if photo.startswith(b"\x89PNG") else "image/jpeg",
                    headers={"Cache-Control": "private, max-age=3600"})


@app.post("/api/scans/{scan_id}/retry")
def retry_scan(scan_id: int, teacher: School, language: Language):
    with store.connect() as db:
        find_scan(db, teacher, scan_id)
        changed = db.execute("UPDATE scans SET status = 'reading', tries = 0, language = ? WHERE id = ? AND status = 'failed' AND photo IS NOT NULL",
                             (language, scan_id))
        if not changed.rowcount:
            raise HTTPException(409, "Only a page that failed can be read again")
    reading.add(teacher["id"], scan_id)
    return {}


@app.post("/api/scans/{scan_id}/remove")
def remove_scan(scan_id: int, teacher: Teacher):
    with store.connect() as db:
        find_scan(db, teacher, scan_id)
        db.execute("DELETE FROM evidence WHERE origin = ?", (f"scan-{scan_id}",))
        db.execute("DELETE FROM scans WHERE id = ?", (scan_id,))
    return {}


@app.post("/api/scans/{scan_id}/whose")
def whose_scan(scan_id: int, body: Whose, teacher: Teacher):
    """The teacher says whose notebook this is, or adds a new child."""
    with store.connect() as db:
        store.hold_scan(db, scan_id)
        scan = find_scan(db, teacher, scan_id)
        if body.student_id:
            find_student(db, teacher, body.student_id)
            student_id = body.student_id
        elif body.new_name and body.new_name.strip():
            student_id = add_students(db, teacher, [body.new_name], body.class_level)[0]
        else:
            raise HTTPException(422, "Choose a child or give a name")
        db.execute("DELETE FROM evidence WHERE origin = ?", (f"scan-{scan_id}",))
        db.execute("UPDATE scans SET student_id = ? WHERE id = ?", (student_id, scan_id))
        pages.save_evidence(db, scan_id, student_id, json.loads(scan["answers"]))
    return {"student_id": student_id}


@app.post("/api/scans/{scan_id}/settle")
def settle(scan_id: int, body: Settled, teacher: Teacher):
    """The teacher settles a doubtful answer, or changes a mark."""
    with store.connect() as db:
        store.hold_scan(db, scan_id)
        scan = find_scan(db, teacher, scan_id)
        answers = json.loads(scan["answers"])
        if body.item >= len(answers):
            raise HTTPException(404, "Not found")
        item = answers[body.item]
        if body.correct is not None:
            item["correct"] = body.correct
        elif body.wrote is None:
            item["blank"] = True
        elif body.wrote != item["wrote"]:
            item["wrote"] = body.wrote.strip()
            item["correct"], item["right"] = pages.judge(item["question"], item["wrote"], item["right"],
                                                         pages.same(item["wrote"]) == pages.same(item["right"]))
        item["doubt"], item["unsure"] = None, False
        db.execute("UPDATE scans SET answers = ? WHERE id = ?", (json.dumps(answers, ensure_ascii=False), scan_id))
        if scan["student_id"]:
            pages.save_evidence(db, scan_id, scan["student_id"], answers)
    return item


@app.post("/api/topics", status_code=201)
def teach_topic(body: Topic, teacher: School):
    """The teacher names any topic. AI maps it if it is new, and the class works towards it."""
    if teacher["demo"] and body.topic not in store.skills():
        demo.spend("maps", demo.MAPS_A_DAY)
    try:
        skill = body.topic if body.topic in store.skills() else topics.add_topic(body.topic, body.class_level)
    except ai.AIError:
        log.exception("Could not map a topic")
        raise HTTPException(502, "The topic could not be mapped") from None
    with store.connect() as db:
        db.execute("DELETE FROM goals WHERE teacher_id = ? AND class_level = ?", (teacher["id"], body.class_level))
        db.execute("INSERT INTO goals (teacher_id, skill, class_level) VALUES (?, ?, ?)", (teacher["id"], skill, body.class_level))
    return {"skill": skill}


@app.post("/api/chapter")
def teach_chapter(body: Chapter, teacher: School, language: Language, later: BackgroundTasks):
    """The class works towards everything a chapter of its textbook teaches, in the book's order."""
    skills = next((c["skills"] for c in store.books()["chapters"] if (c["class"], c["chapter"]) == (body.class_level, body.chapter)), None)
    if not skills:
        raise HTTPException(404, "Not found")
    with store.connect() as db:
        db.execute("DELETE FROM goals WHERE teacher_id = ? AND class_level = ?", (teacher["id"], body.class_level))
        for skill in skills:
            db.execute("INSERT INTO goals (teacher_id, skill, class_level) VALUES (?, ?, ?)", (teacher["id"], skill, body.class_level))
    later.add_task(write_lessons, teacher, skills, language)
    return {}


@app.post("/api/goals/remove")
def stop_teaching(body: ClassLevel, teacher: School):
    """The class stops working towards its chapter or topic. What the children have learnt stays."""
    with store.connect() as db:
        db.execute("DELETE FROM goals WHERE teacher_id = ? AND class_level = ?", (teacher["id"], body.class_level))
    return {}


def write_lessons(teacher, skills, language):
    """Have a chapter's lessons ready before a child opens them, because a new one takes about half a minute."""
    try:
        for skill in skills:
            allow_writing(teacher, "lesson", skill, language)
            topics.lesson(skill, language)
    except (ai.AIError, HTTPException):  # a child's phone asks again when the lesson is needed
        log.exception("Not all lessons of a chapter are ready")


def allow_writing(teacher, kind, skill, language):
    if teacher["demo"] and not store.writing(kind, skill, language):
        demo.spend("writings", demo.WRITINGS_A_DAY)


@app.get("/api/lesson")
def show_lesson(teacher: Teacher, skill: str, language: Language, later: BackgroundTasks):
    find_skill(skill, teacher)
    allow_writing(teacher, "lesson", skill, language)
    try:
        lesson = topics.lesson(skill, language)
    except ai.AIError:
        log.exception("Could not write a lesson")
        raise HTTPException(502, "The lesson is not ready") from None
    count = len(lesson["questions"])
    if not teacher["demo"] and not teacher["home"] and count < topics.MOST_QUESTIONS and store.most_answers(teacher["id"], skill) >= count:
        later.add_task(topics.add_questions, skill, language, count)
    return lesson


@app.post("/api/help")
def help_child(body: Stuck, teacher: Teacher, language: Language):
    """Say it another way to a child who is stuck, or answer what they asked. What they asked is not kept."""
    find_skill(body.skill, teacher)
    if body.asked and teacher["home"]:
        raise HTTPException(403, "A home does not send what a child says")
    if not body.asked and (say := helper.saved(body.skill, body.shown, language)):
        return {"say": say}
    if teacher["demo"] or teacher["home"]:
        demo.spend("helps", demo.HELPS_A_DAY)
    try:
        return {"say": helper.explain(body.skill, body.shown, body.asked, language)}
    except ai.AIError:
        log.exception("Could not help a child")
        raise HTTPException(502, "No help is ready") from None


@app.post("/api/ask")
def ask_about_class(body: Question, teacher: School, language: Language):
    """Answer a teacher's question from the class's own results. The question is not kept."""
    if teacher["demo"]:
        demo.spend("talks", demo.TALKS_A_DAY)
    try:
        return ask.answer(classroom.snapshot(teacher), body.asked, body.before, language)
    except ai.AIError:
        log.exception("Could not answer a teacher")
        raise HTTPException(502, "No answer") from None


@app.post("/api/talk")
def talk(body: Talk, teacher: School, language: Language):
    """The teacher's next words to a child who chose a wrong answer. The talk itself is not kept."""
    find_skill(body.skill, teacher)
    with store.connect() as db:
        find_student(db, teacher, body.student_id)
        before = store.last_slip(db, body.student_id, body.skill)
    if teacher["demo"]:
        demo.spend("talks", demo.TALKS_A_DAY)
    try:
        return tutor.reply(body.skill, body.shown, body.right, body.chose, body.talk, before, language)
    except ai.AIError:
        log.exception("Could not talk with a child")
        raise HTTPException(502, "The talk stopped") from None


@app.post("/api/talk/reason")
def talk_reason(body: Talk, teacher: School, language: Language):
    """Why the child went wrong. Empty when the talk showed no wrong idea."""
    find_skill(body.skill, teacher)
    with store.connect() as db:
        find_student(db, teacher, body.student_id)
    if teacher["demo"]:
        demo.spend("talks", demo.TALKS_A_DAY)
    try:
        found = tutor.reason(body.skill, body.shown, body.right, body.chose, body.talk, language)
    except ai.AIError:
        log.exception("Could not find a reason")
        raise HTTPException(502, "No reason was found") from None
    return {"slip": found["reason"] if found["kind"] in ("idea", "new") else ""}


@app.get("/api/activity")
def show_activity(teacher: Teacher, skill: str, language: Language, slip: str = Query("", max_length=200)):
    find_skill(skill, teacher)
    allow_writing(teacher, "activity", skill, language)
    try:
        return topics.activity(skill, language, slip)
    except ai.AIError:
        log.exception("Could not write an activity")
        raise HTTPException(502, "The activity is not ready") from None


@app.post("/api/results")
def save_result(body: LessonResult, teacher: Teacher):
    """First tries from a lesson done on the phone. Sending the same lesson twice counts it once."""
    find_skill(body.skill, teacher)
    with store.connect() as db:
        find_student(db, teacher, body.student_id)
        if teacher["home"]:
            home.check_answers(db, teacher)
        for answer in body.answers:
            store.add_evidence(db, body.student_id, body.skill, answer.correct, "check" if body.passed else "lesson", "" if answer.correct else answer.slip,
                               f"lesson-{teacher['id']}-{body.id}", answer.item)
    return {}


@app.get("/api/voice")
def speak(teacher: Teacher, language: Language, text: str = Query(min_length=1, max_length=400)):
    try:
        shared = {"demo": demo.VOICES_A_DAY, "home": home.VOICES_A_DAY}
        who = next((who for who in shared if teacher[who]), None)
        sound = voice.speak(language, text, who, shared[who]) if who else voice.speak(language, text)
    except voice.VoiceError:
        log.exception("Could not make speech")
        raise HTTPException(502, "Voice is not available") from None
    return Response(sound, media_type="audio/mpeg", headers={"Cache-Control": "private, max-age=31536000"})


@app.post("/api/hear")
async def hear(teacher: School, request: Request, language: Language, kind: Literal["name", "maths"]):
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


@app.get("/demo.mp4")
def demo_video():
    """The demo plays here in the browser, because GitHub doesn't play a video of this size."""
    return FileResponse(STATIC.parent.parent / "docs" / "demo.mp4", media_type="video/mp4", headers={"Cache-Control": "public, max-age=3600"})


app.mount("/", StaticFiles(directory=STATIC, html=True))
