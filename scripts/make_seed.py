#!/usr/bin/env python3
"""Ask AI for the maps and lessons a new school starts with, and save them in app/seed.json.
Also saves a reading of each sample page in app/samples.json, for days when the demo cannot ask Sarvam.

  SARVAM_API_KEY=... python3 scripts/make_seed.py

Run it again to add what is missing. A person may correct the wording in seed.json by hand.
"""
import json
import sys
import tempfile
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ.pop("DATABASE_URL", None)
from app import demo, pages, store, topics  # noqa: E402

START = [("Subtraction with borrowing, 2-digit numbers", 3), ("Multiplication tables up to 10", 3),
         ("Long division by a one-digit number", 4), ("Adding fractions with different denominators", 5)]


def write(job):
    kind, skill, language = job
    try:
        (topics.lesson if kind == "lesson" else topics.activity)(skill, language)
    except Exception as error:
        return f"{job}: {error}"


if not store.SEED.exists():
    store.SEED.write_text('{"skills": {}, "writings": []}', encoding="utf-8")
store.set_up()
if not store.skills():
    for topic, level in START:
        print(topic, "->", topics.add_topic(topic, level), flush=True)
jobs = [(kind, skill, language) for skill in store.skills() for language in topics.LANGUAGES for kind in ("lesson", "activity")]
with ThreadPoolExecutor(14) as pool:
    problems = [problem for problem in pool.map(write, jobs) if problem]
with store.connect() as db:
    writings = [[r["kind"], r["skill"], r["language"], json.loads(r["body"])]
                for r in db.execute("SELECT * FROM writings ORDER BY kind, skill, language")]
store.SEED.write_text(json.dumps({"skills": store.skills(), "writings": writings}, ensure_ascii=False, indent=1), encoding="utf-8")
print(len(store.skills()), "skills,", len(writings), "of", len(jobs), "lessons and activities")
print("\n".join(problems))


if not pages.SAMPLES.exists():
    names = [child[0] for child in demo.CHILDREN]
    photos = [(Path("app/static/samples") / f"{n}.jpg").read_bytes() for n in range(1, 5)]
    pages.WAIT = 600  # every reason is wanted here
    with ThreadPoolExecutor(6) as pool:
        readings = {language: list(pool.map(lambda photo: pages.read(photo, "image/jpeg", names, language), photos))
                    for language in topics.LANGUAGES}
    for reading in sum(readings.values(), []):
        del reading["late"]
    pages.SAMPLES.write_text(json.dumps(readings, ensure_ascii=False, indent=1), encoding="utf-8")
