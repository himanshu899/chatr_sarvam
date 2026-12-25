"""Read a notebook page: whose it is, what the child wrote, and what is behind each mistake.

Two AI models read every page. The teacher is asked only when they disagree or the name is unclear.
"""
import base64
import json
import logging
import re
import unicodedata

from learning.marking import mark

from . import ai, store, topics

log = logging.getLogger(__name__)

READ = """This is one child's homework page from an Indian primary school. First copy, then judge.
Children in this class: {roster}
Known skills: {skills}
Reply with only JSON: {{"readable":true,"name":"","child":0,"answers":[{{"question":"","wrote":"","right":"","ok":true,"sure":true,"skill":"","slip":"","y":50}}]}}
"readable": false if the photo is too blurred or dark to read. "name": the child's name if it is written on the page, else "". "child": the number of the child in the class list, matching across scripts and spelling, or 0 if none fits or more than one could.
For every question on the page: "question" as written, with its instruction if it needs one; "wrote": exactly the final answer the child wrote, without the working, even if wrong (never fix it; "" if blank); "right": your own correct answer; "ok": is the child right; "sure": false if the writing is faint or unclear; "skill": the id of the known skill it tests, or if none fits, a new skill in up to 5 English words; "slip": if wrong, the likely misunderstanding in simple {language}, under 12 words, else ""; "y": how far down the photo the question is, 0 to 100."""

SECOND = """This is a child's homework page. The child may have made mistakes. For each numbered question below, find it on the page and copy exactly the final answer the child wrote, even if it is wrong. Never correct it. Use "" if it is blank or you cannot read it. Then solve the question yourself and say whether the child is right.
{questions}
Reply with only JSON: a list with one item for each question, in order: [{{"wrote":"","ok":true}}]"""


def same(text):
    """One way of writing an answer, so that small differences between readers do not matter."""
    text = unicodedata.normalize("NFKC", str(text)).lower()
    text = "".join(str(unicodedata.digit(c)) if c.isdigit() else c for c in text)
    return re.sub(r"[\s,.।₹]+|rs", "", text)


def agree(a, b):
    """Whether two readings say the same thing, as "improper" and "improper fraction" do."""
    if same(a) == same(b):
        return True
    if not same(a) or not same(b):
        return False
    numbers = [re.findall(r"\d+(?:[./]\d+)?", unicodedata.normalize("NFKC", text).replace(",", ", ")) for text in (a, b)]
    signs = [re.findall(r"[<>=]", text) for text in (a, b)]
    if all(numbers):
        return numbers[0] == numbers[1] and signs[0] == signs[1]
    if any(signs):
        return signs[0] == signs[1]
    return not any(numbers) and (same(a) in same(b) or same(b) in same(a))


def owner(name, child, roster):
    """The place in the roster of the child the reader chose, or None if the name on the page could mean someone else."""
    if type(child) is not int or not 0 < child <= len(roster):
        return None
    chosen = roster[child - 1]
    if [same(other) for other in roster].count(same(chosen)) > 1:
        return None  # two children have this very name
    first = [other.split()[:1] for other in roster]
    if len(name.split()) < 2 and same(name) != same(chosen) and first.count(chosen.split()[:1]) > 1:
        return None  # the page says only "Asha", and there are two
    return child - 1


def judge(question, wrote, right, ok):
    """Exact arithmetic overrules the AI wherever it can mark the sum."""
    if exact := mark(question, wrote):
        return exact.correct, exact.expected
    return bool(ok), str(right)


def read(photo, media_type, roster, language):
    """Return {"name", "child", "answers"}. An answer has "doubt", the other possible reading, when the readers disagree."""
    url = f"data:{media_type};base64,{base64.b64encode(photo).decode()}"
    skills = store.skills()
    first = ai.ask(ai.READER, READ.format(
        roster="; ".join(f"{n + 1}. {name}" for n, name in enumerate(roster)) or "none yet",
        skills="; ".join(f"{key} ({skill['en']})" for key, skill in skills.items()) or "none yet",
        language=topics.LANGUAGES[language]), photo=url)
    items = [item for item in first.get("answers") or [] if str(item.get("question") or "").strip()][:60]
    if not first.get("readable", True) or not items:
        raise ValueError("The photo cannot be read")
    second = ai.ask(ai.SECOND, SECOND.format(questions="\n".join(f"{n + 1}. {i['question']}" for n, i in enumerate(items))),
                    photo=url, effort="none")
    if len(second) != len(items):
        second = [None] * len(items)  # it lost its place, so nothing is confirmed
    answers = []
    for item, other in zip(items, second):
        question, wrote = str(item["question"]).strip()[:300], str(item.get("wrote") or "").strip()[:200]
        verdict = other.get("ok") if isinstance(other, dict) else None
        other = str(other.get("wrote") or "").strip()[:200] if isinstance(other, dict) else None
        correct, right = judge(question, wrote, item.get("right", ""), item.get("ok"))
        differs = other is not None and not agree(other, wrote)
        answers.append({
            "question": question, "wrote": wrote, "right": right, "correct": correct,
            "skill": str(item.get("skill") or "").strip()[:80], "slip": str(item.get("slip") or "").strip()[:200],
            "y": item.get("y"),
            "blank": not wrote and not other,
            "doubt": other if differs else wrote if other is None or item.get("sure") is False else None,
            # The readers agree on what is written, but not on whether it is right.
            "unsure": mark(question, wrote) is None and bool(wrote) and verdict is not None and bool(verdict) != correct})
    # Models often lose track of heights; then the question's place in the list is a fair guess.
    if len({a["y"] for a in answers}) < len(answers) / 3 or not all(type(a["y"]) in (int, float) and 0 <= a["y"] <= 100 for a in answers):
        for n, item in enumerate(answers):
            item["y"] = round(100 * (n + 0.5) / len(answers))
    name = str(first.get("name") or "").strip()[:60]
    return {"name": name, "child": owner(name, first.get("child"), roster), "answers": answers}


def _place_skills(answers, level):
    """Put each answer on the map. A skill the map does not have yet gets its own small map."""
    saved, new = store.skills(), {}
    for item in answers:
        name = item["skill"]
        if name in saved or not name:
            continue
        if name not in new and len(new) < 3:  # one odd page cannot start a flood of maps
            try:
                new[name] = topics.add_topic(name.replace("_", " "), level)
            except ai.AIError:
                log.exception("Could not map %s", name)
                new[name] = ""
        item["skill"] = new.get(name, "")


def save_evidence(db, scan_id, student_id, answers):
    for n, item in enumerate(answers):
        if item["skill"] and not item["blank"] and item["doubt"] is None and not item["unsure"]:
            store.add_evidence(db, student_id, item["skill"], item["correct"], "notebook",
                               "" if item["correct"] else item["slip"], f"scan-{scan_id}", n)


def read_scan(scan_id, last_try=True):
    """Read a saved photo. Returns False if Sarvam was busy or down, and it is worth trying again later."""
    with store.connect() as db:
        scan = db.execute("SELECT * FROM scans WHERE id = ?", (scan_id,)).fetchone()
        students = db.execute("SELECT id, name, class_level FROM students WHERE teacher_id = ? ORDER BY id",
                              (scan["teacher_id"],)).fetchall()
    photo = bytes(scan["photo"])
    try:
        result = read(photo, "image/png" if photo.startswith(b"\x89PNG") else "image/jpeg", [s["name"] for s in students], scan["language"])
        student = None if result["child"] is None else students[result["child"]]
        _place_skills(result["answers"], student["class_level"] if student else 4)
    except Exception as error:
        log.exception("Could not read scan %s", scan_id)
        if isinstance(error, ai.AIError) and not last_try:
            return False
        with store.connect() as db:
            db.execute("UPDATE scans SET status = 'failed' WHERE id = ?", (scan_id,))
        return True
    with store.connect() as db:
        saved = db.execute("UPDATE scans SET status = 'read', name = ?, student_id = ?, answers = ? WHERE id = ?",
                           (result["name"], student and student["id"], json.dumps(result["answers"], ensure_ascii=False), scan_id))
        if student and saved.rowcount:  # the teacher may have removed the page while it was read
            save_evidence(db, scan_id, student["id"], result["answers"])
    return True


def questions(scan):
    """What the teacher must settle about a page that has been read: [{kind, ...}]."""
    if scan["status"] != "read":
        return []
    asks = []
    if scan["student_id"] is None:
        asks.append({"kind": "name", "scan": scan["id"], "name": scan["name"]})
    answers = json.loads(scan["answers"])
    if sum(item["doubt"] is not None or item["unsure"] for item in answers) > max(4, len(answers) / 3):
        return [{"kind": "page", "scan": scan["id"], "student": scan["student_id"], "name": scan["name"]}]  # a new photo is quicker
    for n, item in enumerate(answers):
        if item["doubt"] is not None:
            asks.append({"kind": "answer", "scan": scan["id"], "student": scan["student_id"], "item": n, "question": item["question"],
                         "options": list(dict.fromkeys([item["wrote"], item["doubt"]])), "y": item["y"]})
        elif item["unsure"] and not item["blank"]:
            asks.append({"kind": "mark", "scan": scan["id"], "student": scan["student_id"], "item": n, "question": item["question"],
                         "options": [item["wrote"]], "y": item["y"]})
    return asks
