"""A throwaway class of made-up children, so a visitor can try the app without an account.

Each visitor gets their own copy, deleted after a day. Set DEMO=off to close it.
"""
import os
import secrets
import time

from fastapi import HTTPException

from learning.memory import order

from . import store

HOURS = 24
MAX_VISITORS = 200  # demo classes kept at once
PAGES_A_DAY = 120   # for all demo visitors together, about ₹30 of Sarvam credits
VOICES_A_DAY = 400  # each of new recordings made and heard, also for all of them together

# Made-up children: name, class, how many skills they know, and their answers on the next ones (1 right, 0 wrong).
CHILDREN = [("Asha", 3, 7, ["0010111"]), ("Kabir", 3, 5, ["00100"]), ("Meera", 4, 10, ["01"]), ("Zoya", 3, 5, ["0001"]),
            ("Rahul", 3, 7, ["0100"]), ("Sunita", 4, 10, ["10"]), ("Onkar", 3, 5, ["010"]), ("Priya", 4, 13, ["1011"])]


def _delete_old(db):
    old = "SELECT id FROM teachers WHERE demo_until > 0 AND demo_until < ?"
    now = (int(time.time()),)
    db.execute(f"DELETE FROM evidence WHERE student_id IN (SELECT id FROM students WHERE teacher_id IN ({old}))", now)
    for table in ("scans", "goals", "students", "sessions"):
        db.execute(f"DELETE FROM {table} WHERE teacher_id IN ({old})", now)
    db.execute("DELETE FROM teachers WHERE demo_until > 0 AND demo_until < ?", now)


def create():
    """Make a demo teacher with a class, and return the teacher's id."""
    if os.environ.get("DEMO", "on") == "off":
        raise HTTPException(403, "The demo is closed")
    skills = store.skills()
    road = order({skill: body["needs"] for skill, body in skills.items()}) or []
    road.sort(key=lambda skill: skills[skill]["level"])  # stays in map order within a class
    with store.connect() as db:
        _delete_old(db)
        if db.execute("SELECT count(*) AS total FROM teachers WHERE demo_until > 0").fetchone()["total"] >= MAX_VISITORS:
            raise HTTPException(429, "Too many demo visitors today")
        # An empty password never matches, so nobody can sign in to a demo by name.
        teacher_id = db.execute(
            "INSERT INTO teachers (name, salt, password, demo_until) VALUES (?, ?, ?, ?) RETURNING id",
            (f"demo-{secrets.token_hex(8)}", b"0" * 16, b"", int(time.time()) + HOURS * 3600)).fetchone()["id"]
        for look, (name, level, knows, tries) in enumerate(CHILDREN):
            student = db.execute("INSERT INTO students (teacher_id, name, class_level, look) VALUES (?, ?, ?, ?) RETURNING id",
                                 (teacher_id, name, level, look)).fetchone()["id"]
            answers = [(skill, right) for skill in road[:knows] for right in "0111"]
            answers += [(skill, right) for skill, results in zip(road[knows:], tries) for right in results]
            for n, (skill, right) in enumerate(answers):
                store.add_evidence(db, student, skill, right == "1", "notebook", "", f"demo-{student}", n)
    return teacher_id
