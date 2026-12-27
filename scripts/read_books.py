#!/usr/bin/env python3
"""Work out what NCERT's maths books teach, and save it in app/books.json as a map of skills.

  mkdir books && cd books       # keep the PDFs outside this repository
  curl -O https://ncert.nic.in/textbook/pdf/cemm101.pdf   # ce = Class 3, de = Class 4, ee = Class 5; 01 = chapter
  SARVAM_API_KEY=... python3 scripts/read_books.py ../books

The books are NCERT's copyright. Nothing from them is saved except chapter names and page numbers. What a chapter
teaches is written in new words, and refused if it repeats more than a few words of the book.
A person may correct app/books.json by hand; running this again writes all of it anew but each chapter's area and topic.
Run it again to add a chapter that failed. It needs pdftotext (poppler).
"""
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parents[1]))
os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ.pop("DATABASE_URL", None)
from app import ai, store, topics  # noqa: E402
from learning.memory import order  # noqa: E402

BOOKS = {"ce": 3, "de": 4, "ee": 5}
COPIED = 8  # this many words in a row, the same as in the book, count as copied
NOTES = Path(sys.argv[1]) / "notes.json"  # kept beside the PDFs, so a second run asks only for what is missing

READ = """This is the text of one chapter of a Class {level} maths book from NCERT, India. Pictures are missing.
<chapter>
{text}
</chapter>
List the 2 to 6 main maths skills this chapter TEACHES, in its order. A skill must be something that a short spoken question with three answer choices can check, without the picture in the book. Say the size of the numbers. Join activities that practise the same skill. Leave out stories, crafts, drawing, games, discussion and what is only revised.
"name": up to 7 plain words, such as "Add 3-digit numbers with carrying". "page": the printed page where it starts. "how": one or two sentences IN YOUR OWN WORDS on the method the book uses to teach it, such as the objects, drawings or steps. Never copy a sentence, a question, a character's name or a story from the book.
Reply with only JSON: {{"title":"the chapter's name as printed","skills":[{{"name":"","page":0,"how":""}}]}}"""

JOIN = """You keep one map of the maths skills for Classes 1 to 5 in India. A Class {level} chapter, "{title}", teaches these, in order:
{lines}
After each line are the closest skills already on the map.

For each line choose "same" when a skill on the map is really the same: the same kind of sum, with numbers of the same size. Otherwise it is new, with a short snake_case id. Lines that are one skill share one id.
"needs" of a new skill: 1 to 3 DIRECT prerequisites, by id, from the map or from earlier lines here. A child who cannot do the needed skill would certainly fail this one. Use [] only for something that needs no other maths.
Reply with only JSON: [{{"line":1,"id":"","new":true or false,"needs":["id"]}}]

The whole map now:
{saved}"""


def words(text):
    return re.findall(r"\w+", text.lower())


def copied(note, book):
    note = words(note)
    return any(" ".join(note[n:n + COPIED]) in book for n in range(len(note) - COPIED + 1))


def read(pdf):
    level, chapter = BOOKS[pdf.stem[:2]], int(pdf.stem[-2:])
    try:
        text = subprocess.run(["pdftotext", "-layout", pdf, "-"], capture_output=True, check=True, text=True).stdout
    except subprocess.CalledProcessError:
        print("Not a whole PDF, download it again:", pdf.stem, flush=True)
        return pdf.stem, None
    text = re.sub(r"[ \t]+", " ", re.sub(r"\n\s*\n+", "\n", text))
    book = " ".join(words(text))
    problem = "no reply"
    for _ in range(4):
        try:
            found = ai.ask(ai.CHECKER, READ.format(level=level, text=text[:60000]), effort="low", tries=6)
            skills = [{"name": str(s["name"]).strip()[:80], "page": int(s["page"]), "how": str(s["how"]).strip()[:400]} for s in found["skills"]]
            if not 1 <= len(skills) <= 10:
                raise ValueError("too few or too many skills")
            if any(copied(s["how"], book) for s in skills):
                raise ValueError("it copied the book")
            return pdf.stem, {"class": level, "chapter": chapter, "title": str(found["title"]).strip()[:80], "skills": skills}
        except (ValueError, KeyError, TypeError, ai.AIError) as error:
            problem = error
    print("Not read:", pdf.stem, problem, flush=True)
    return pdf.stem, None


def vectors(texts):
    response = requests.post("https://api.sarvam.ai/v2/embeddings", timeout=60,
                             headers={"api-subscription-key": os.environ["SARVAM_API_KEY"]},
                             json={"model": "embeddinggemma-2", "input": [f"task: sentence similarity | query: {text}" for text in texts]})
    response.raise_for_status()
    return [[x / math.hypot(*row["embedding"]) for x in row["embedding"]] for row in response.json()["data"]]


def join(note, skills, places):
    """Put one chapter's skills on the map. Returns [(skill id, line of the note)]."""
    known = list(skills)
    lines = []
    for n, (line, at) in enumerate(zip(note["skills"], vectors([s["name"] for s in note["skills"]])), 1):
        near = sorted(known, key=lambda key: -sum(a * b for a, b in zip(at, places[key])))[:5]
        lines.append(f"{n}. {line['name']} ({line['how']})\n   closest: " + "; ".join(f"{key} = {skills[key]['en']}, Class {skills[key]['level']}" for key in near))
    prompt = JOIN.format(level=note["class"], title=note["title"], lines="\n".join(lines),
                         saved="\n".join(f"{key}: {s['en']} (Class {s['level']})" for key, s in skills.items()))
    problem = None
    for _ in range(4):
        try:
            new, placed = {}, []
            for item in ai.ask(ai.CHECKER, prompt, effort="low", tries=6):
                line = note["skills"][int(item["line"]) - 1]
                key = re.sub(r"[^a-z0-9]+", "_", str(item["id"]).lower()).strip("_")[:60]
                if key not in skills and key not in new:
                    needs = [n for n in dict.fromkeys(item["needs"]) if n != key]
                    if missing := [n for n in needs if n not in skills and n not in new]:
                        raise ValueError(f"{key} needs {missing}, which is not on the map")
                    new[key] = {"en": line["name"], "level": note["class"], "needs": needs[:3]}
                placed.append((key, line))
            if {id(line) for _, line in placed} != {id(line) for line in note["skills"]}:
                raise ValueError("a line was skipped")
            if order({key: s["needs"] for key, s in (skills | new).items()}) is None:
                raise ValueError("the map goes round in a circle")
            if new:
                topics.name_skills(new)
                places |= zip(new, vectors([s["en"] for s in new.values()]))
                skills |= new
            return placed
        except (ValueError, KeyError, TypeError, IndexError, ai.AIError) as error:
            problem = error
    raise SystemExit(f"{note['title']} could not be joined: {problem}")


notes = json.loads(NOTES.read_text()) if NOTES.exists() else {}
with ThreadPoolExecutor(8) as pool:
    for stem, note in pool.map(read, [p for p in sorted(Path(sys.argv[1]).glob("??mm1??.pdf")) if p.stem not in notes]):
        if note:
            notes[stem] = note
            NOTES.write_text(json.dumps(notes, ensure_ascii=False, indent=1))
print(len(notes), "chapters read", flush=True)

skills = dict(store.starting_skills())
places = dict(zip(skills, vectors([s["en"] for s in skills.values()])))
# The area and the topic of each chapter were chosen by hand, so they are kept.
chosen = {(c["class"], c["chapter"]): {"area": c["area"], "topic": c["topic"]} for c in store.books()["chapters"]}
chapters, how = [], {}
for note in sorted(notes.values(), key=lambda n: (n["class"], n["chapter"])):
    placed = join(note, skills, places)
    chapters.append({"class": note["class"], "chapter": note["chapter"], "title": note["title"], **chosen[note["class"], note["chapter"]],
                     "skills": list(dict.fromkeys(key for key, _ in placed)), "pages": {key: line["page"] for key, line in reversed(placed)}})
    for key, line in placed:
        how.setdefault(key, []).append(line["how"])
    print(note["class"], note["chapter"], note["title"], [key for key, _ in placed], flush=True)
store.BOOKS.write_text(json.dumps({
    "book": "Maths Mela, NCERT", "chapters": chapters, "how": {key: " ".join(lines[:2]) for key, lines in how.items()},
    "skills": {key: s for key, s in skills.items() if key not in store.starting_skills()}}, ensure_ascii=False, indent=1), encoding="utf-8")
