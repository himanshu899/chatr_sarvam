"""Reads waiting pages on its own threads, so a rush of photos never holds up the phones asking for other things.

A page stays marked "reading" in the database until it is done, so nothing is lost if the server stops.
"""
import logging
import threading
from collections import deque

from . import pages, store

WORKERS = 8  # Sarvam calls at once for pages; app/ai.py keeps a few more for lessons and maps
TRIES = 4
WAITS = (30, 120, 600)  # seconds before each new try, when Sarvam is busy or down

log = logging.getLogger(__name__)
_changed = threading.Condition()
_waiting = {}  # teacher: pages to read. Teachers take turns, so one large pile cannot hold up another school
_busy = 0
_started = False


def _work():
    global _busy
    while True:
        with _changed:
            while not _waiting:
                _changed.wait()
            teacher = next(iter(_waiting))
            pile = _waiting.pop(teacher)
            scan = pile.popleft()
            if pile:
                _waiting[teacher] = pile  # now last in line
            _busy += 1
        try:
            _read(teacher, scan)
        except Exception:
            log.exception("Could not read scan %s", scan)  # the page is tried again when the server starts
        finally:
            with _changed:
                _busy -= 1
                _changed.notify_all()


def _read(teacher, scan):
    with store.connect() as db:
        # Counted first, so a page that brings the server down is not tried for ever.
        row = db.execute("UPDATE scans SET tries = tries + 1 WHERE id = ? AND status = 'reading' RETURNING tries", (scan,)).fetchone()
    if row is None:
        return  # removed while it waited
    if pages.read_scan(scan, last_try=row["tries"] >= TRIES):
        return
    later = threading.Timer(WAITS[min(row["tries"], len(WAITS)) - 1], add, (teacher, scan))
    later.daemon = True
    later.start()


def add(teacher, scan):
    global _started
    with _changed:
        if not _started:
            _started = True
            for _ in range(WORKERS):
                threading.Thread(target=_work, daemon=True).start()
        _waiting.setdefault(teacher, deque()).append(scan)
        _changed.notify()


def carry_on():
    """Go back to the pages that were waiting when the server last stopped."""
    with store.connect() as db:
        rows = db.execute("SELECT id, teacher_id FROM scans WHERE status = 'reading' ORDER BY id").fetchall()
    for row in rows:
        add(row["teacher_id"], row["id"])


def finish():
    """Wait until nothing is being read."""
    with _changed:
        _changed.wait_for(lambda: not _waiting and not _busy, timeout=30)
    pages.mapping.submit(int).result(timeout=30)
