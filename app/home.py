"""Learning at home, for a child whose parent has no teacher or school code to ask.

Anyone can start, so a home costs almost nothing and holds almost nothing: a nickname, a class, a drawn face
and the child's answers. It has no photos, no recordings of the child, and no new AI writing.
"""
import secrets
import time

from fastapi import HTTPException

from . import store

MAX_HOMES = 5000        # for everyone together, so nobody can fill the database
STARTS_A_DAY = 30       # from one internet address, which many families can share on a mobile network
MAX_CHILDREN = 8
ANSWERS_A_DAY = 1000    # for each home
VOICES_A_DAY = 400      # new recordings for all homes together. Lessons already recorded are not counted
DAYS_KEPT = 90          # a home nobody opens for this long is deleted
DAY = 86400
_starts = {}  # address: times of recent starts, kept in memory for the single server


def _limit(address):
    now = time.monotonic()
    for old in [a for a, times in _starts.items() if now - times[-1] > DAY]:
        del _starts[old]
    recent = [t for t in _starts.get(address, []) if now - t < DAY]
    if len(recent) >= STARTS_A_DAY:
        raise HTTPException(429, "Too many starts from here today")
    _starts[address] = [*recent, now]


def create(address):
    """Make an empty home, and return its account id."""
    _limit(address)
    with store.connect() as db:
        now = int(time.time())
        store.delete_accounts(db, "home_seen > 0 AND home_seen < ?", (now - DAYS_KEPT * DAY,))
        store.delete_accounts(db, "home_seen > 0 AND home_seen < ? AND id NOT IN (SELECT teacher_id FROM students WHERE teacher_id IS NOT NULL)",
                              (now - DAY,))  # started, but no child was added
        if db.execute("SELECT count(*) AS total FROM teachers WHERE home_seen > 0").fetchone()["total"] >= MAX_HOMES:
            raise HTTPException(429, "No room for more homes")
        # An empty password never matches, so nobody can sign in to a home by name.
        return db.execute("INSERT INTO teachers (name, salt, password, home_seen) VALUES (?, ?, ?, ?) RETURNING id",
                          (f"home-{secrets.token_hex(8)}", b"0" * 16, b"", now)).fetchone()["id"]


def seen(account):
    """Note that this home is in use, once a day."""
    now = int(time.time())
    with store.connect() as db:
        db.execute("UPDATE teachers SET home_seen = ? WHERE id = ? AND home_seen > 0 AND home_seen < ?", (now, account["id"], now - DAY))


def check_answers(db, account):
    today = db.execute("""SELECT count(*) AS total FROM evidence JOIN students ON students.id = student_id
                          WHERE teacher_id = ? AND created > ?""", (account["id"], store.time_text(days_ago=1))).fetchone()["total"]
    if today >= ANSWERS_A_DAY:
        raise HTTPException(429, "Too many answers today")


def check_children(db, account, adding):
    now = db.execute("SELECT count(*) AS total FROM students WHERE teacher_id = ?", (account["id"],)).fetchone()["total"]
    if now + adding > MAX_CHILDREN:
        raise HTTPException(429, "Too many children in one home")


def delete(account):
    """Delete a home and everything in it, at once."""
    if not account["home"]:
        raise HTTPException(403, "Only a home can be deleted here")
    with store.connect() as db:
        store.delete_accounts(db, "id = ?", (account["id"],))
