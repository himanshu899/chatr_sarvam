"""A throwaway class of made-up children, so a visitor can try the app without an account.

Each visitor gets their own copy, deleted after a day. Set DEMO=off to close it.
"""
import os
import secrets
import time
from collections import defaultdict

from fastapi import HTTPException

from learning.memory import order

from . import store

HOURS = 24
MAX_VISITORS = 200  # demo classes kept at once
PAGES_A_DAY = 120   # for all demo visitors together, about ₹30 of Sarvam credits
VOICES_A_DAY = 400  # each of new recordings made and heard, also for all of them together
MAPS_A_DAY = 40     # new topics, for all of them together
WRITINGS_A_DAY = 150  # new lessons and activities, for all of them together
TALKS_A_DAY = 500     # replies to a child in a spoken talk or to a teacher, for all demo visitors
HELPS_A_DAY = 300     # new answers to a child who is stuck, for demo visitors and homes together
_used = defaultdict(list)

# Made-up children: name, class, how many skills they know, and their answers on the next ones (1 right, 0 wrong).
CHILDREN = [("Asha", 3, 7, ["0010111"]), ("Kabir", 3, 5, ["00100"]), ("Meera", 4, 10, ["01"]), ("Zoya", 3, 5, ["010100"]),
            ("Rahul", 3, 7, ["0100"]), ("Sunita", 4, 10, ["10"]), ("Onkar", 3, 5, ["010"]), ("Priya", 4, 13, ["1011"])]


def spend(what, limit):
    """Count something that costs Sarvam credits, and stop when demo visitors have used their share for the day."""
    recent = _used[what] = [used for used in _used[what] if time.monotonic() - used < 86400]
    if len(recent) >= limit:
        raise HTTPException(429, "The demo has used its share for today")
    recent.append(time.monotonic())


def create():
    """Make a demo teacher with a class, and return the teacher's id."""
    if os.environ.get("DEMO", "on") == "off":
        raise HTTPException(403, "The demo is closed")
    skills = store.starting_skills()  # not the topics other people asked for
    road = order({skill: body["needs"] for skill, body in skills.items()}) or []
    road.sort(key=lambda skill: skills[skill]["level"])  # stays in map order within a class
    with store.connect() as db:
        store.delete_accounts(db, "demo_until > 0 AND demo_until < ?", (int(time.time()),))
        if db.execute("SELECT count(*) AS total FROM teachers WHERE demo_until > 0").fetchone()["total"] >= MAX_VISITORS:
            raise HTTPException(429, "Too many demo visitors today")
        # An empty password never matches, so nobody can sign in to a demo by name.
        teacher_id = db.execute(
            "INSERT INTO teachers (name, salt, password, demo_until) VALUES (?, ?, ?, ?) RETURNING id",
            (f"demo-{secrets.token_hex(8)}", b"0" * 16, b"", int(time.time()) + HOURS * 3600)).fetchone()["id"]
        for look, (name, level, knows, tries) in enumerate(CHILDREN):
            student = db.execute("INSERT INTO students (teacher_id, name, class_level, look) VALUES (?, ?, ?, ?) RETURNING id",
                                 (teacher_id, name, level, look)).fetchone()["id"]
            answers = [(skill, right) for skill in road[:knows]
                       for right in ("001111" if look % 2 else "0111")]
            answers += [(skill, right) for skill, results in zip(road[knows:], tries) for right in results]
            for n, (skill, right) in enumerate(answers):
                store.add_evidence(db, student, skill, right == "1", "notebook", "", f"demo-{student}", n, days_ago=7 - n // 6 % 7)
    return teacher_id
