"""Teacher accounts: a user name, a password and a cookie that stays signed in."""
import hashlib
import hmac
import os
import secrets
import time
from typing import Annotated

from fastapi import Depends, HTTPException, Request

from . import store

COOKIE = "session"
SESSION_DAYS = 60
MAX_FAILURES = 10
WINDOW = 15 * 60
_failures = {}  # name tried: times of recent wrong attempts, kept in memory for the single server


def _hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)


def _token_hash(token):
    # Only the hash is stored, so a leaked database cannot be used to sign in.
    return hashlib.sha256(token.encode()).hexdigest()


def limit(key):
    now = time.monotonic()
    for name in [n for n, times in _failures.items() if now - times[-1] > WINDOW]:
        del _failures[name]
    if len([t for t in _failures.get(key, []) if now - t < WINDOW]) >= MAX_FAILURES:
        raise HTTPException(429, "Too many tries. Wait 15 minutes")


def failed(key):
    _failures.setdefault(key, []).append(time.monotonic())


def sign_up(name, password, code):
    """Create an account. The school code keeps strangers from using up the Sarvam credits."""
    expected = os.environ.get("SIGNUP_CODE")
    limit("code")
    if not expected or not hmac.compare_digest(code.strip().encode(), expected.encode()):
        failed("code")
        raise HTTPException(403, "Wrong school code")
    salt = secrets.token_bytes(16)
    with store.connect() as db:
        row = db.execute("INSERT INTO teachers (name, salt, password) VALUES (?, ?, ?) ON CONFLICT DO NOTHING RETURNING id",
                         (name, salt, _hash(password, salt))).fetchone()
        if row is None:
            raise HTTPException(409, "This name is taken")
        # Children added before there were accounts go to the first teacher.
        db.execute("UPDATE students SET teacher_id = ? WHERE teacher_id IS NULL", (row["id"],))
        return row["id"]


def check_password(name, password):
    key = f"name:{name.lower()}"
    limit(key)
    with store.connect() as db:
        row = db.execute("SELECT * FROM teachers WHERE lower(name) = lower(?)", (name,)).fetchone()
    # Hash even for an unknown name, so timing does not reveal which names exist.
    given = _hash(password, row["salt"] if row else b"0" * 16)
    if row is None or not hmac.compare_digest(given, row["password"]):
        failed(key)
        raise HTTPException(403, "Wrong name or password")
    return row["id"]


def start_session(request, response, teacher_id, days=SESSION_DAYS):
    token = secrets.token_urlsafe(32)
    with store.connect() as db:
        db.execute("DELETE FROM sessions WHERE expires < ?", (int(time.time()),))
        db.execute("INSERT INTO sessions (token, teacher_id, expires) VALUES (?, ?, ?)",
                   (_token_hash(token), teacher_id, int(time.time()) + days * 86400))
    secure = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
    response.set_cookie(COOKIE, token, max_age=days * 86400, httponly=True, secure=secure, samesite="lax")


def end_session(request, response):
    with store.connect() as db:
        db.execute("DELETE FROM sessions WHERE token = ?", (_token_hash(request.cookies.get(COOKIE, "")),))
    response.delete_cookie(COOKIE)


def signed_in(request: Request):
    """The teacher making this request."""
    with store.connect() as db:
        row = db.execute("""SELECT teachers.id, teachers.name, demo_until, home_seen FROM sessions JOIN teachers ON teachers.id = teacher_id
                            WHERE token = ? AND expires > ?""",
                         (_token_hash(request.cookies.get(COOKIE, "")), int(time.time()))).fetchone()
    if row is None:
        raise HTTPException(401, "Please sign in")
    return {"id": row["id"], "name": row["name"], "demo": row["demo_until"] > 0, "home": row["home_seen"] > 0}


def in_school(teacher: Annotated[dict, Depends(signed_in)]):
    """A signed-in teacher, and not a home, which may not send photos or recordings or ask AI for anything new."""
    if teacher["home"]:
        raise HTTPException(403, "Only for schools")
    return teacher
