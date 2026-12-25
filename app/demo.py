"""A throwaway class of made-up children, so a visitor can try the app without an account.

Each visitor gets their own copy, deleted after a day. Set DEMO=off to close it.
"""
import os
import secrets
import time

from fastapi import HTTPException

from learning.marking import mark
from learning.practice import practice

from . import store

HOURS = 24
MAX_VISITORS = 200  # demo classes kept at once
PAGES_A_DAY = 40    # for all demo visitors together, about ₹40 of Sarvam credits
VOICES_A_DAY = 60   # each of new recordings made and heard, also for all of them together

# Made-up children: 1 is a right answer and 0 a wrong one, oldest first.
CHILDREN = [
    ("Asha", 3, {"compare_whole": "11111", "add_basic": "11011", "sub_basic": "1111", "add_carry": "0010101111", "sub_borrow": "0100"}),
    ("Kabir", 3, {"compare_whole": "1111", "add_basic": "0101111111", "add_carry": "00100"}),
    ("Meera", 4, {"compare_whole": "11111", "add_basic": "11111", "sub_basic": "11111", "add_carry": "0110111111",
                  "sub_borrow": "0001011011", "mul_tables": "1010111101"}),
    ("Zoya", 4, {"compare_whole": "1111", "add_basic": "1111", "sub_basic": "0111", "add_carry": "1111", "sub_borrow": "00010010"}),
]


def _delete_old(db):
    old = "SELECT id FROM teachers WHERE demo_until > 0 AND demo_until < ?"
    children = f"SELECT id FROM students WHERE teacher_id IN ({old})"
    pages = f"SELECT id FROM pages WHERE student_id IN ({children})"
    now = (int(time.time()),)
    db.execute(f"DELETE FROM photos WHERE page_id IN ({pages})", now)
    db.execute(f"DELETE FROM answers WHERE student_id IN ({children})", now)
    db.execute(f"DELETE FROM pages WHERE student_id IN ({children})", now)
    db.execute(f"DELETE FROM students WHERE teacher_id IN ({old})", now)
    db.execute(f"DELETE FROM sessions WHERE teacher_id IN ({old})", now)
    db.execute("DELETE FROM teachers WHERE demo_until > 0 AND demo_until < ?", now)


def _answers(concept, results):
    """Real questions with right or wrong answers. Every demo topic has whole-number or sign answers."""
    for question, result in zip(practice(concept, count=len(results), seed=concept), results):
        expected = mark(question, "0").expected if "□" not in question else mark(question, "=").expected
        if result == "0":
            expected = str(int(expected) + 10) if expected.isdigit() else "="
        yield question, expected, int(result)


def create():
    """Make a demo teacher with a class, and return the teacher's id."""
    if os.environ.get("DEMO", "on") == "off":
        raise HTTPException(403, "The demo is closed")
    with store.connect() as db:
        _delete_old(db)
        if db.execute("SELECT count(*) AS total FROM teachers WHERE demo_until > 0").fetchone()["total"] >= MAX_VISITORS:
            raise HTTPException(429, "Too many demo visitors today")
        # An empty password never matches, so nobody can sign in to a demo by name.
        teacher_id = db.execute(
            "INSERT INTO teachers (name, salt, password, demo_until) VALUES (?, ?, ?, ?) RETURNING id",
            (f"demo-{secrets.token_hex(8)}", b"0" * 16, b"", int(time.time()) + HOURS * 3600)).fetchone()["id"]
        for name, level, topics in CHILDREN:
            student_id = db.execute("INSERT INTO students (teacher_id, name, class_level) VALUES (?, ?, ?) RETURNING id",
                                    (teacher_id, name, level)).fetchone()["id"]
            # Dated earlier, so it does not count towards today's photos.
            page_id = db.execute("""INSERT INTO pages (student_id, media_type, status, created)
                                    VALUES (?, 'image/jpeg', 'checked', ?) RETURNING id""",
                                 (student_id, store.time_text(days_ago=7))).fetchone()["id"]
            for concept, results in topics.items():
                for question, answer, correct in _answers(concept, results):
                    db.execute("""INSERT INTO answers (student_id, page_id, question, answer, concept, correct)
                                  VALUES (?, ?, ?, ?, ?, ?)""", (student_id, page_id, question, answer, concept, correct))
    return teacher_id
