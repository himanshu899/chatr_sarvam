"""Read a notebook page: whose it is, what the child wrote, and what is behind each mistake.

Two AI models read every page, a third checks what they agree on against the photo, and a fourth works out how each wrong answer came about. The teacher is asked only when they disagree, the check fails or the name is unclear.
"""
import base64
import json
import logging
import re
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from learning.marking import mark

from . import ai, store, topics

log = logging.getLogger(__name__)
WAIT = 20  # seconds to hold the marks of a page back for its reasons
mapping = ThreadPoolExecutor(1)  # maps are made one after another, so they never hold up the pages still to be read
SAMPLES = Path(__file__).parent / "samples.json"  # made by scripts/make_seed.py

READ = """This is one child's homework page from an Indian primary school. First copy, then judge.
Children in this class: {roster}
Known skills: {skills}
Reply with only JSON: {{"readable":true,"name":"","child":0,"answers":[{{"question":"","wrote":"","right":"","ok":true,"sure":true,"skill":"","drawing":false,"y":50}}]}}
"readable": false if the photo is too blurred or dark to read. "name": the child's name if it is written on the page, else "". "child": the number of the child in the class list, matching across scripts and spelling, or 0 if none fits or more than one could.
For every question on the page: "question" as written, with its instruction if it needs one; "wrote": exactly the final answer the child wrote, without the working, even if wrong (never fix it; "" if blank); "right": your own correct answer; "ok": is the child right; "sure": false if the writing is faint or unclear; "skill": the id of the known skill it tests, or if none fits, a new skill in up to 5 English words; "drawing": true if the right answer depends on a drawing, such as counting shapes or a shaded part; "y": how far down the photo the question is, 0 to 100."""

SECOND = """This is a child's homework page. The child may have made mistakes. For each numbered question below, find it on the page and copy exactly the final answer the child wrote, even if it is wrong. Never correct it. Use "" if it is blank or you cannot read it. Then solve the question yourself and say whether the child is right.
{questions}
Reply with only JSON: a list with one item for each question, in order: [{{"wrote":"","ok":true}}]"""


WHY = """Children in an Indian primary school gave these wrong answers. For each one, find what the child did.
{mistakes}
Try the mistakes children commonly make, and keep only one whose steps give exactly the child's answer. In subtraction, for example, a child may take the smaller digit from the bigger one in a column, or borrow a ten and forget to make the tens one less. In tables, a child may recall a different fact, such as 6 × 9.
Reply with only a JSON list with one object for each, in order: [{{"steps":"the child's steps, column by column, with numbers","gives":"the answer those steps give","why":"what the child did, for their teacher, in one short sentence of simple English, using the numbers in the sum"}}]
Digits as 0-9. If no steps give the child's answer, "gives" is "" and "why" says what the child may not know yet. Never write only "calculation mistake"."""

CHECK = """A teacher will read these notes about how a child got a wrong answer. The child's method is of course wrong. Check each note strictly on something else: is every calculation in it true, and do the steps really lead to what the child wrote?
{notes}
Reply with only a JSON list of true or false, one for each note, in order."""

SAY = """Say each of these notes about a child's mistake in simple spoken {language}, for a village school teacher. Keep every number exactly, as digits 0-9. Call the child "{child}". {words}
{notes}
Reply with only a JSON list with one string for each, in order."""


def same(text):
    """One way of writing an answer, so that small differences between readers do not matter."""
    text = unicodedata.normalize("NFKC", str(text)).lower()
    text = "".join(str(unicodedata.digit(c)) if c.isdigit() else c for c in text)
    return re.sub(r"[\s,.।₹]+|rs", "", text)


def agree(a, b):
    """Whether two readings say the same thing, as "improper" and "improper fraction", or "530" and "607 - 77 = 530" do."""
    a, b = (re.sub(r"^.*=(?=\s*\d)", "", str(text)) for text in (a, b))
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


def _listed(answers, words):
    return "\n".join(f"{n + 1}. {words.format(**answer)}" for n, answer in enumerate(answers))


def explain(answers, language):
    """What is behind each wrong answer, or "" where no reason passes a check by a second model.

    The page is still useful without this, so a failure is not passed on.
    """
    wrong = [{"sum": a["question"], "wrote": a["wrote"], "right": a["right"], "why": ""} for a in answers]
    for _ in range(2):  # one more try for the reasons that did not pass
        if not (left := [a for a in wrong if not a["why"]]):
            break
        try:
            _find_reasons(left)
        except (ai.AIError, ValueError, KeyError, TypeError):  # the reasons found so far are kept
            log.exception("Could not explain the mistakes")
    found = [a for a in wrong if a["why"]]
    if found and language != "en":  # the model that finds the reason best does not write these languages best
        try:
            said = ai.ask(ai.READER, SAY.format(language=topics.LANGUAGES[language], child={"mr": "मुलाने", "hi": "बच्चे ने"}[language],
                                                words=topics.WORDS[language], notes=json.dumps([a["why"] for a in found], ensure_ascii=False)))
            for answer, words in zip(found, said, strict=True):
                answer["why"] = topics.plain_digits(words)[:200] if isinstance(words, str) else ""
        except (ai.AIError, ValueError, TypeError):
            log.exception("Could not translate the reasons")
            return [""] * len(answers)
    return [a["why"] for a in wrong]


def _find_reasons(left):
    """Fill in "why" for each wrong answer whose reason a second model agrees with. It sees the steps too, not only the short reason."""
    reasons = ai.ask(ai.CHECKER, WHY.format(mistakes=_listed(left, "{sum} The child wrote {wrote}. Right: {right}")), effort="low", tries=2)
    notes = [{**a, "steps": topics.plain_digits(str(r["steps"])), "why": topics.plain_digits(r["why"])[:200]}
             for a, r in zip(left, reasons, strict=True)]
    passed = ai.ask(ai.READER, CHECK.format(notes=_listed(notes, "Sum: {sum}. The child wrote {wrote}. Steps: {steps}. Note: {why}")))
    for answer, note, good in zip(left, notes, passed, strict=True):
        answer["why"] = note["why"] if good is True else ""


def _look_again(items, second, url):
    """On a blurry page the first reader often misses an answer. It looks once more at the ones the readers do not agree on,
    and takes the second reader's answer if it now sees the same."""
    left = [(item, other) for item, other in zip(items, second)
            if isinstance(other, dict) and str(other.get("wrote") or "").strip() and not agree(str(other["wrote"]), item["wrote"])]
    if not left:
        return
    try:
        third = ai.ask(ai.READER, SECOND.format(questions="\n".join(f"{n + 1}. {item['question']}" for n, (item, _) in enumerate(left))), photo=url)
        if len(third) != len(left):
            return
        for (item, other), seen in zip(left, third):
            wrote = str(other["wrote"]).strip()[:200]
            if agree(str(seen.get("wrote") or ""), wrote):
                item["wrote"], item["sure"], item["slip"] = wrote, True, ""
                item["correct"], item["right"] = judge(item["question"], wrote, item["right"], seen.get("ok"))
    except (ai.AIError, AttributeError, TypeError):
        log.exception("Could not look again")  # the teacher is asked instead


LIKELY = 0.5  # in tests, a right answer the child had not written got 0.37 or less, and most answers that were read correctly got 0.7 or more
CLAIMS = ('The child wrote "{1}" as the answer to "{0}".', 'For the question "{0}", the child\'s handwritten answer is exactly "{1}".')  # two wordings are steadier than one


def _check_marks(answers, url):
    """Readers tend to see the right answer where a child wrote a wrong one, and two readers can make the same mistake.
    So a model that only judges, and never writes, compares each settled answer with the photo. The teacher gets those it doubts."""
    settled = [item for item in answers if counts(item)]
    if not settled:
        return
    try:
        likely = ai.how_likely(
            "A photo of a child's handwritten homework page. The child may have made mistakes, so the right answer may not be what is written.",
            [claim.format(item["question"], item[key]) for item in settled for key in ("wrote", "right") for claim in CLAIMS], url)
    except ai.AIError:
        log.exception("Could not check the marks")  # the two readers agreed, so the marks still stand
        return
    likely = [(a + b) / 2 for a, b in zip(likely[::2], likely[1::2])]
    for item, wrote, right in zip(settled, likely[::2], likely[1::2]):
        item["unsure"] = wrote < LIKELY if item["correct"] else right > wrote


def read(photo, media_type, roster, language):
    """Return {"name", "child", "answers"}. An answer has "doubt", the other possible reading, when the readers disagree."""
    url = f"data:{media_type};base64,{base64.b64encode(photo).decode()}"
    skills = store.skills()
    prompt = READ.format(roster="; ".join(f"{n + 1}. {name}" for n, name in enumerate(roster)) or "none yet",
                         skills="; ".join(f"{key} ({skill['en']})" for key, skill in skills.items()) or "none yet")
    for model in (ai.READER, ai.SECOND):  # the second one looks only if the first finds nothing
        first = ai.ask(model, prompt, photo=url)
        items = [item for item in first.get("answers") or [] if str(item.get("question") or "").strip()][:60]
        if items:
            break
    if not items:  # a page the reader calls unreadable may still have clear answers
        raise ValueError("The photo cannot be read")
    for item in items:
        item["question"], item["wrote"] = str(item["question"]).strip()[:300], str(item.get("wrote") or "").strip()[:200]
        item["correct"], item["right"] = judge(item["question"], item["wrote"], item.get("right", ""), item.get("ok"))
    # The readers often miscount drawings, so there is no guess at a reason before the teacher has looked.
    wrong = [item for item in items if item["wrote"] and not item["correct"] and item.get("drawing") is not True]
    side, late = ThreadPoolExecutor(1), None  # both take a few seconds, so they run together
    try:
        asked = [dict(item) for item in wrong]  # a copy, because the answers may be read again before the reasons come
        reasons = side.submit(explain, asked, language)
        started = time.monotonic()
        second = ai.ask(ai.SECOND, SECOND.format(questions="\n".join(f"{n + 1}. {i['question']}" for n, i in enumerate(items))),
                        photo=url, effort="none")
        try:
            for item, reason in zip(wrong, reasons.result(timeout=max(0, WAIT - (time.monotonic() - started)))):
                item["slip"] = reason
        except TimeoutError:  # the teacher gets the marks now
            late = lambda: [(item["question"], item["wrote"], reason) for item, reason in zip(asked, reasons.result())]
    finally:
        side.shutdown(wait=False)
    if len(second) != len(items):
        second = [None] * len(items)  # it lost its place, so nothing is confirmed
    _look_again(items, second, url)
    answers = []
    for item, other in zip(items, second):
        question, wrote, correct = item["question"], item["wrote"], item["correct"]
        verdict = other.get("ok") if isinstance(other, dict) else None
        other = str(other.get("wrote") or "").strip()[:200] if isinstance(other, dict) else None
        differs = other is not None and not agree(other, wrote)
        answers.append({
            "question": question, "wrote": wrote, "right": item["right"], "correct": correct,
            "skill": str(item.get("skill") or "").strip()[:80], "slip": item.get("slip", ""),
            "y": item.get("y"),
            "blank": not wrote and not other,
            "doubt": other if differs else wrote if other is None or item.get("sure") is False else None,
            # The readers agree on what is written, but not on whether it is right. Both often miscount drawings.
            "unsure": mark(question, wrote) is None and bool(wrote) and (
                item.get("drawing") is True or verdict is not None and bool(verdict) != correct)})
    if hard(answers):  # the printed question may be misread too, so nothing is called wrong before the teacher looks
        for item in answers:
            item["unsure"] = item["unsure"] or bool(item["wrote"]) and not item["correct"] and item["doubt"] is None
    _check_marks(answers, url)
    # Models often lose track of heights; then the question's place in the list is a fair guess.
    if len({a["y"] for a in answers}) < len(answers) / 3 or not all(type(a["y"]) in (int, float) and 0 <= a["y"] <= 100 for a in answers):
        for n, item in enumerate(answers):
            item["y"] = round(100 * (n + 0.5) / len(answers))
    name = str(first.get("name") or "").strip()[:60]
    return {"name": name, "child": owner(name, first.get("child"), roster), "answers": answers, "late": late}


def _put_aside(answers):
    """Take out the skills the map does not have yet, and return them. Placing them is slow and changes no mark."""
    saved, new = store.skills(), []
    for item in answers:
        if item["skill"] and item["skill"] not in saved:
            item["topic"], item["skill"] = item["skill"], ""
            new.append(item["topic"])
    return list(dict.fromkeys(new))[:3]  # one odd page cannot start a flood of maps


def _place_skills(scan_id, names, level):
    """Give each new skill of a page its own small map, and count the answers there too."""
    try:
        placed = {}
        for name in names:
            try:
                placed[name] = topics.add_topic(name.replace("_", " "), level)
            except ai.AIError:
                log.exception("Could not map %s", name)
        with store.connect() as db:
            scan = store.hold_scan(db, scan_id)  # the teacher may have settled answers, or removed the page
            if scan is None or not placed:
                return
            answers = json.loads(scan["answers"])
            for item in answers:
                item["skill"] = item["skill"] or placed.get(item.get("topic"), "")
            db.execute("UPDATE scans SET answers = ? WHERE id = ?", (json.dumps(answers, ensure_ascii=False), scan_id))
            if scan["student_id"]:
                save_evidence(db, scan_id, scan["student_id"], answers)
    except Exception:
        log.exception("Could not place the skills of scan %s", scan_id)


def _add_reasons(scan_id, late):
    """Add reasons that came after the marks were saved, to the answers that are still the same."""
    reasons = {(question, wrote): reason for question, wrote, reason in late() if reason}
    with store.connect() as db:
        scan = store.hold_scan(db, scan_id)
        if scan is None or not reasons:
            return
        answers = json.loads(scan["answers"])
        for item in answers:
            if not item["correct"] and not item["slip"]:
                item["slip"] = reasons.get((item["question"], item["wrote"]), "")
        db.execute("UPDATE scans SET answers = ? WHERE id = ?", (json.dumps(answers, ensure_ascii=False), scan_id))
        if scan["student_id"]:
            save_evidence(db, scan_id, scan["student_id"], answers)


def counts(item):
    """Whether an answer is settled, so it says something about the child."""
    return not item["blank"] and item["doubt"] is None and not item["unsure"]


def unclear(item):
    """Whether the teacher still has to look at an answer."""
    return item["doubt"] is not None or item["unsure"] and not item["blank"]


def hard(answers):
    return sum(map(unclear, answers)) > max(4, len(answers) / 3)


def save_evidence(db, scan_id, student_id, answers):
    for n, item in enumerate(answers):
        if item["skill"] and counts(item):
            store.add_evidence(db, student_id, item["skill"], item["correct"], "notebook",
                               "" if item["correct"] else item["slip"], f"scan-{scan_id}", n)


def _sample(scan, names):
    """The saved reading of a sample page, made earlier with read()."""
    result = json.loads(SAMPLES.read_text(encoding="utf-8"))[scan["language"]][abs(scan["sample"]) - 1]
    return {**result, "child": next((n for n, name in enumerate(names) if name == result["name"]), None)}


def _read_page(scan, names):
    """Sample pages are read like any other, but a visitor never has to wait for Sarvam to come back."""
    photo = bytes(scan["photo"])
    if scan["sample"] < 0:
        return _sample(scan, names)
    try:
        return read(photo, "image/png" if photo.startswith(b"\x89PNG") else "image/jpeg", names, scan["language"])
    except (ai.AIError, ValueError):
        if not scan["sample"]:
            raise
        log.exception("Used the saved reading of a sample page")
        return _sample(scan, names)


def read_scan(scan_id, last_try=True):
    """Read a saved photo. Returns False if Sarvam was busy or down, and it is worth trying again later."""
    with store.connect() as db:
        scan = db.execute("SELECT * FROM scans WHERE id = ?", (scan_id,)).fetchone()
        students = db.execute("SELECT id, name, class_level FROM students WHERE teacher_id = ? ORDER BY id",
                              (scan["teacher_id"],)).fetchall()
    try:
        result = _read_page(scan, [s["name"] for s in students])
        student = None if result["child"] is None else students[result["child"]]
        new = _put_aside(result["answers"])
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
    if new:
        mapping.submit(_place_skills, scan_id, new, student["class_level"] if student else 4)
    if result.get("late"):
        _add_reasons(scan_id, result["late"])
    return True


def questions(scan):
    """What the teacher must settle about a page that has been read: [{kind, ...}]."""
    if scan["status"] != "read":
        return []
    asks = []
    if scan["student_id"] is None:
        asks.append({"kind": "name", "scan": scan["id"], "name": scan["name"]})
    answers = json.loads(scan["answers"])
    if hard(answers):
        return asks  # one question after another would be slow, so its result shows the unclear answers together
    for n, item in enumerate(answers):
        if item["doubt"] is not None:
            asks.append({"kind": "answer", "scan": scan["id"], "student": scan["student_id"], "item": n, "question": item["question"],
                         "options": list(dict.fromkeys([item["wrote"], item["doubt"]])), "y": item["y"]})
        elif item["unsure"] and not item["blank"]:
            asks.append({"kind": "mark", "scan": scan["id"], "student": scan["student_id"], "item": n, "question": item["question"],
                         "options": [item["wrote"]], "y": item["y"]})
    return asks
