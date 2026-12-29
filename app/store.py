"""Storage: SQLite on your own computer, or Postgres when DATABASE_URL is set.

Online, the database is shared with another app, so everything here stays in its own
Postgres schema and nothing outside that schema is read or changed.
"""
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from functools import cache
from pathlib import Path

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

PG_SCHEMA = "chatr_sarvam"
VOICES_KEPT = 2500  # about 220 MB, because the free database holds 1 GB
SEED = Path(__file__).parent / "seed.json"  # maps and lessons AI wrote earlier, so a new school starts with some
BOOKS = Path(__file__).with_name("books.json")  # what each textbook chapter teaches, from scripts/read_books.py
TABLES = """
CREATE TABLE IF NOT EXISTS teachers (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, salt BLOB NOT NULL, password BLOB NOT NULL,
    demo_until INTEGER NOT NULL DEFAULT 0, home_seen INTEGER NOT NULL DEFAULT 0);
CREATE UNIQUE INDEX IF NOT EXISTS one_teacher_per_name ON teachers (lower(name));
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY, teacher_id INTEGER NOT NULL REFERENCES teachers(id), expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS students (
    id INTEGER PRIMARY KEY, teacher_id INTEGER REFERENCES teachers(id), name TEXT NOT NULL, class_level INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS skills (
    skill TEXT PRIMARY KEY, body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS writings (
    kind TEXT NOT NULL, skill TEXT NOT NULL, language TEXT NOT NULL, body TEXT NOT NULL,
    PRIMARY KEY (kind, skill, language));
CREATE TABLE IF NOT EXISTS goals (
    teacher_id INTEGER NOT NULL REFERENCES teachers(id), skill TEXT NOT NULL, class_level INTEGER NOT NULL,
    PRIMARY KEY (teacher_id, skill, class_level));
CREATE TABLE IF NOT EXISTS scans (
    id INTEGER PRIMARY KEY, teacher_id INTEGER NOT NULL REFERENCES teachers(id), student_id INTEGER REFERENCES students(id),
    upload_id TEXT NOT NULL UNIQUE, status TEXT NOT NULL, name TEXT NOT NULL DEFAULT '', answers TEXT NOT NULL DEFAULT '[]',
    photo BLOB, created TEXT NOT NULL, language TEXT NOT NULL DEFAULT 'en', tries INTEGER NOT NULL DEFAULT 0,
    sample INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS evidence (
    id INTEGER PRIMARY KEY, student_id INTEGER NOT NULL REFERENCES students(id), skill TEXT NOT NULL,
    correct INTEGER NOT NULL, source TEXT NOT NULL, slip TEXT NOT NULL DEFAULT '',
    origin TEXT NOT NULL, item INTEGER NOT NULL, created TEXT NOT NULL, UNIQUE (origin, item));
CREATE INDEX IF NOT EXISTS evidence_by_student ON evidence (student_id);
CREATE TABLE IF NOT EXISTS voices (
    voice TEXT PRIMARY KEY, sound BLOB NOT NULL, made TEXT NOT NULL DEFAULT '')
"""

_pools = {}


def folder():
    path = Path(os.environ.get("DATA_DIR", "data"))
    path.mkdir(parents=True, exist_ok=True)
    return path


class _Postgres:
    """Lets the same SQL, written with ? marks, run on Postgres."""

    def __init__(self, connection):
        self.connection = connection

    def execute(self, sql, values=()):
        return self.connection.execute(sql.replace("?", "%s"), values)


def _pool(url):
    # Opening a connection takes several round trips, so a few are kept open.
    if url not in _pools:
        _pools[url] = ConnectionPool(url, min_size=1, max_size=5, open=True, check=ConnectionPool.check_connection, kwargs={
            "row_factory": dict_row, "connect_timeout": 10, "options": f"-c search_path={PG_SCHEMA}"})
    return _pools[url]


def close():
    while _pools:
        _pools.popitem()[1].close()


@contextmanager
def connect():
    """One transaction: saved if the block finishes, undone if it fails."""
    if url := os.environ.get("DATABASE_URL"):
        with _pool(url).connection() as connection:
            yield _Postgres(connection)
        return
    db = sqlite3.connect(folder() / "app.db", timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    try:
        with db:
            yield db
    finally:
        db.close()


def _columns(db, table):
    if isinstance(db, _Postgres):
        rows = db.execute("SELECT column_name AS name FROM information_schema.columns WHERE table_schema = ? AND table_name = ?",
                          (PG_SCHEMA, table))
    else:
        rows = db.execute(f"PRAGMA table_info({table})")
    return {row["name"] for row in rows}


def set_up():
    with connect() as db:
        tables = TABLES
        if isinstance(db, _Postgres):
            db.execute(f"CREATE SCHEMA IF NOT EXISTS {PG_SCHEMA}")
            tables = tables.replace(" id INTEGER PRIMARY KEY,", " id SERIAL PRIMARY KEY,").replace("BLOB", "BYTEA")
        for statement in tables.split(";"):
            db.execute(statement)
        # Columns added since the first version.
        for table, column, kind in (("students", "teacher_id", "INTEGER REFERENCES teachers(id)"),
                                    ("students", "look", "INTEGER NOT NULL DEFAULT 0"),
                                    ("teachers", "demo_until", "INTEGER NOT NULL DEFAULT 0"),
                                    ("teachers", "home_seen", "INTEGER NOT NULL DEFAULT 0"),
                                    ("scans", "language", "TEXT NOT NULL DEFAULT 'en'"),
                                    ("scans", "tries", "INTEGER NOT NULL DEFAULT 0"),
                                    ("scans", "sample", "INTEGER NOT NULL DEFAULT 0"),
                                    ("voices", "made", "TEXT NOT NULL DEFAULT ''")):
            if column not in _columns(db, table):
                db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {kind}")
        db.execute("CREATE INDEX IF NOT EXISTS students_by_teacher ON students (teacher_id)")
        db.execute("CREATE INDEX IF NOT EXISTS scans_by_teacher ON scans (teacher_id, id)")
        # The first version kept its answers in three tables that nothing uses now. They stay, except for
        # demo children, whose rows would stop an old demo from being deleted.
        if _columns(db, "pages"):
            pages = """SELECT pages.id FROM pages JOIN students ON students.id = student_id
                       JOIN teachers ON teachers.id = teacher_id WHERE demo_until > 0"""
            db.execute(f"DELETE FROM photos WHERE page_id IN ({pages})")
            db.execute(f"DELETE FROM answers WHERE page_id IN ({pages})")
            db.execute(f"DELETE FROM pages WHERE id IN ({pages})")
        if not db.execute("SELECT 1 AS found FROM skills LIMIT 1").fetchone():
            seed = json.loads(SEED.read_text(encoding="utf-8"))
            _save_skills(db, seed["skills"])
            for kind, skill, language, body in seed["writings"]:
                _save_writing(db, kind, skill, language, body)
        saved = {row["skill"]: json.loads(row["body"]) for row in db.execute("SELECT skill, body FROM skills")}
        _save_skills(db, {skill: body for skill, body in books()["skills"].items() if skill not in saved})
        for skill, body in (starting_skills() | books()["skills"]).items():  # a corrected name reaches the schools already here
            names = {language: body[language] for language in ("en", "mr", "hi")}
            if skill in saved and saved[skill] != saved[skill] | names:
                db.execute("UPDATE skills SET body = ? WHERE skill = ?", (_text(saved[skill] | names), skill))


def delete_accounts(db, which, values):
    """Delete the accounts that match, with their children and everything about them."""
    old = f"SELECT id FROM teachers WHERE {which}"
    db.execute(f"DELETE FROM evidence WHERE student_id IN (SELECT id FROM students WHERE teacher_id IN ({old}))", values)
    for table in ("scans", "goals", "students", "sessions"):
        db.execute(f"DELETE FROM {table} WHERE teacher_id IN ({old})", values)
    db.execute(f"DELETE FROM teachers WHERE {which}", values)


def time_text(days_ago=0):
    return (datetime.now(timezone.utc) - timedelta(days=days_ago)).strftime("%Y-%m-%d %H:%M:%S")


def _text(value):
    return json.dumps(value, ensure_ascii=False)


@cache
def starting_skills():
    return json.loads(SEED.read_text(encoding="utf-8"))["skills"]


@cache
def books():
    """{chapters: [{class, chapter, title, area, topic, skills, pages}], how: {skill: how the book teaches it}, skills: {...}}"""
    found = json.loads(BOOKS.read_text(encoding="utf-8"))
    needs = {skill: body["needs"] for skill, body in (starting_skills() | found["skills"]).items()}
    for chapter in found["chapters"]:
        chapter["skills"] = _needed_first(chapter["skills"], needs)
    return found


def _needed_first(skills, needs):
    """The skills in the order given, but each one after whatever it is built on, so that a chapter can be taught from top to bottom."""
    done = []

    def add(skill, wanted):
        for need in needs[skill]:
            add(need, need in skills)
        if wanted and skill not in done:
            done.append(skill)

    for skill in skills:
        add(skill, True)
    return done


def skills():
    """Every skill on the map: {id: {mr, hi, en, level, needs}}."""
    with connect() as db:
        return {row["skill"]: json.loads(row["body"]) for row in db.execute("SELECT * FROM skills")}


def _save_skills(db, new):
    for skill, body in new.items():
        db.execute("INSERT INTO skills (skill, body) VALUES (?, ?) ON CONFLICT DO NOTHING", (skill, _text(body)))


def save_skills(new):
    with connect() as db:
        _save_skills(db, new)


def writing(kind, skill, language):
    with connect() as db:
        row = db.execute("SELECT body FROM writings WHERE kind = ? AND skill = ? AND language = ?",
                         (kind, skill, language)).fetchone()
    return json.loads(row["body"]) if row else None


def _save_writing(db, kind, skill, language, body):
    db.execute("INSERT INTO writings (kind, skill, language, body) VALUES (?, ?, ?, ?) ON CONFLICT DO NOTHING",
               (kind, skill, language, _text(body)))


def change_writing(kind, skill, language, body):
    with connect() as db:
        db.execute("UPDATE writings SET body = ? WHERE kind = ? AND skill = ? AND language = ?", (_text(body), kind, skill, language))


def most_answers(teacher_id, skill):
    """How many lesson questions on this skill the busiest child in a class has answered."""
    with connect() as db:
        row = db.execute("""SELECT count(*) AS n FROM evidence JOIN students ON students.id = student_id
                            WHERE teacher_id = ? AND skill = ? AND source = 'lesson' GROUP BY student_id ORDER BY n DESC LIMIT 1""",
                         (teacher_id, skill)).fetchone()
    return row["n"] if row else 0


def save_writing(kind, skill, language, body):
    with connect() as db:
        _save_writing(db, kind, skill, language, body)


def voice(key):
    with connect() as db:
        row = db.execute("SELECT sound FROM voices WHERE voice = ?", (key,)).fetchone()
    return bytes(row["sound"]) if row else None


def save_voice(key, sound):
    with connect() as db:
        db.execute("INSERT INTO voices (voice, sound, made) VALUES (?, ?, ?) ON CONFLICT DO NOTHING", (key, sound, time_text()))
        if db.execute("SELECT count(*) AS total FROM voices").fetchone()["total"] > VOICES_KEPT:
            # The oldest go first. Phones keep their own copy, and one that is needed again is made again.
            db.execute("DELETE FROM voices WHERE voice IN (SELECT voice FROM voices ORDER BY made LIMIT ?)", (VOICES_KEPT // 10,))


def hold_scan(db, scan_id):
    """The page, kept from other changes until this transaction ends. None if it was removed."""
    return db.execute("UPDATE scans SET status = status WHERE id = ? RETURNING *", (scan_id,)).fetchone()


def add_evidence(db, student_id, skill, correct, source, slip, origin, item, days_ago=0):
    """Save one answer. The same answer sent twice counts once, and a changed mark replaces the old one."""
    db.execute("""INSERT INTO evidence (student_id, skill, correct, source, slip, origin, item, created)
                  VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                  ON CONFLICT (origin, item) DO UPDATE SET correct = excluded.correct, slip = excluded.slip""",
               (student_id, skill, int(correct), source, slip, origin, item, time_text(days_ago)))


def last_slip(db, student_id, skill):
    """The latest wrong idea this child was found to have about a skill, if any."""
    row = db.execute("SELECT slip FROM evidence WHERE student_id = ? AND skill = ? AND correct = 0 AND slip <> '' ORDER BY id DESC LIMIT 1",
                     (student_id, skill)).fetchone()
    return row["slip"] if row else ""


def last_tried(db, teacher_id):
    """When each child last answered something on each skill: {student: {skill: time}}."""
    result = {}
    for row in db.execute("""SELECT student_id, skill, max(created) AS latest FROM evidence JOIN students ON students.id = student_id
                             WHERE teacher_id = ? GROUP BY student_id, skill""", (teacher_id,)):
        result.setdefault(row["student_id"], {})[row["skill"]] = row["latest"]
    return result


def class_evidence(db, teacher_id):
    """Every answer from every child: {student: [(skill, marks, latest slip)]}. marks is one letter for each answer, oldest first."""
    result, slips = {}, {}
    ours = "FROM evidence JOIN students ON students.id = student_id WHERE teacher_id = ?"
    for row in db.execute(f"""SELECT student_id, skill, slip FROM evidence WHERE id IN (
                                  SELECT max(evidence.id) {ours} AND correct = 0 AND slip <> '' GROUP BY student_id, skill)""", (teacher_id,)):
        slips[row["student_id"], row["skill"]] = row["slip"]
    # Joined in the database, because a year of answers is slow to fetch one by one.
    for row in db.execute(f"""SELECT student_id, skill, string_agg(
                                  CASE WHEN source = 'check' AND correct = 1 THEN 'C'
                                       WHEN source IN ('lesson', 'check') THEN CASE correct WHEN 1 THEN 'L' ELSE 'l' END
                                       ELSE CASE correct WHEN 1 THEN 'N' ELSE 'n' END END, '' ORDER BY evidence.id) AS marks
                              {ours} GROUP BY student_id, skill ORDER BY min(evidence.id)""", (teacher_id,)):
        result.setdefault(row["student_id"], []).append((row["skill"], row["marks"], slips.get((row["student_id"], row["skill"]), "")))
    return result
