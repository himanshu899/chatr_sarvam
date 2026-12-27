"""Maps of what must be learnt before what, and the lessons for each skill. AI writes both, once.

A new map joins the skills already saved, so knowledge about a child carries over between topics.
"""
import json
import logging
import re
import threading
import unicodedata

from learning.marking import mark
from learning.memory import order

from . import ai, store

log = logging.getLogger(__name__)

LANGUAGES = {"mr": "Marathi", "hi": "Hindi", "en": "English"}
_locks = {}

MAP = """Topic: "{topic}", for Class {level} children in India (NCERT order).
List the 6 to 12 smallest skills a child needs, from the most basic up to this topic.
"needs" holds only DIRECT prerequisites: a child who cannot do the needed skill would certainly fail this one. Most skills need 1 to 3. Do not simply chain the list in order.
These skills are already saved. Use the same id when one means the same thing, and do not repeat it under a new id:
{saved}
Reply with only JSON: {{"topic_id":"id of the topic itself","skills":[{{"id":"snake_case","en":"up to 5 plain words","level":1,"needs":["id"]}}]}}
If this is not something a school could teach a Class {level} child, reply {{"topic_id":"","skills":[]}}.
"level" is the class in which Indian schools first teach that skill, from 1 to {level}. The topic itself is level {level}."""

NAMES = """Translate the name of each school skill. For "mr" use the short name that Maharashtra (Balbharati) textbooks use in Marathi, and for "hi" the one NCERT textbooks use in Hindi. Borrowing and carrying are "हातचा" in Marathi. Write digits as 0-9.
{names}
Reply with only JSON, keeping every id: {{"some_id":{{"mr":"","hi":""}}}}"""

LESSON = """You write lessons for a Class {level} child in an Indian village who has no teacher nearby. Skill: {name}.
{before}Write all text in very simple spoken {language}: short sentences, examples from village life, digits as 0-9. Speak to the child kindly. Every fact and number must be right. Subtract mangoes from mangoes, not from baskets.
{words}
Reply with only JSON: {{"explain":[3 or 4 of {{"say":"one short step","show":"the sum or key words, up to 20 characters, or empty","picture":{picture}}}],
"questions":[8 of {{"q":"the question","options":["","",""],"answer":0,"hint":"one short line that helps without giving the answer","picture":{picture}}}]}}
The explanation works through one example: first real things a child can hold or see, then a picture of them, then the sum. Questions go from easy to harder. Exactly one option is right, "answer" is its index, and the wrong options are mistakes children really make. Vary the position of the right option.
"picture" is null, or one of: {{"kind":"sticks","a":52}} for a number up to 99 as bundles of ten; {{"kind":"parts","a":3,"b":8}} for 3 of 8 equal parts, b up to 12; {{"kind":"rows","a":3,"b":4}} for 3 rows of 4 things, up to 10 by 10. Use one only when it helps to picture this question, and never to give away the answer."""
PICTURE = "null or a picture"
BOOK = """The children's NCERT textbook teaches it like this: {how}
Teach it the same way, so the lesson and the book agree, but with your own words, numbers and examples.
"""
MOST_QUESTIONS = 40  # saved for one lesson. New ones are written until then, when a child has used the old ones up
WORDS = {"mr": "Use the maths words of Balbharati textbooks: एकक, दशक, शतक, हातचा, वजा करणे, मिळवणे, गुणिले, भागिले, पाढा, अंश, छेद.",
         "hi": "Use the maths words of NCERT textbooks: इकाई, दहाई, सैकड़ा, हासिल, उधार, घटाना, जोड़ना, गुणा, भाग, पहाड़ा, अंश, हर.",
         "en": "Use words a child who is new to English knows."}

CHECK = """Solve each question yourself. Reply with only a JSON list holding the index (from 0) of the right option for each question, or -1 if none is right or more than one is right.
{questions}"""

REVIEW = """You check a {language} lesson for Class {level} children before it is used.
Explanation: {explain}
Questions: {questions}
Reply with only JSON: {{"problems":["every false statement, wrong number, or number that does not match the rest of the explanation"],"answers":[your own answer to each question as an index from 0, or -1 if none is right or more than one is right],"bad_hints":[the index from 0 of each question whose hint is wrong, confusing or gives the answer]}}
Ignore style."""

ACTIVITY = """A village school teacher has 10 minutes with a small group who struggle with: {name} (Class {level}).{slip}
Reply with only JSON: {{"why":"what these children probably misunderstand, up to 25 words","do":["3 or 4 short steps for one hands-on activity, with things found in a village school such as sticks, stones or chalk, no printing"]}}
Write in simple spoken {language}, with digits as 0-9. Check every number. {words}"""


def _one_at_a_time(key):
    return _locks.setdefault(key, threading.Lock())


def clean_map(reply, saved, level):
    """Check an AI map before it is saved. Raises ValueError if it cannot be trusted."""
    skills = {}
    for item in reply["skills"]:
        key = re.sub(r"[^a-z0-9]+", "_", str(item["id"]).lower()).strip("_")[:60]
        name = str(item["en"]).strip()[:80]
        if not key or not name:
            raise ValueError("a skill has no name")
        skills[key] = {"en": name, "level": min(max(int(item["level"]), 1), level), "needs": [str(n) for n in item["needs"]]}
    topic = str(reply["topic_id"])
    if topic not in skills and topic not in saved:
        raise ValueError("the topic is not on its own map")
    for key, skill in skills.items():
        skill["needs"] = [n for n in dict.fromkeys(skill["needs"]) if n != key and (n in skills or n in saved)]
    new = {key: skill for key, skill in skills.items() if key not in saved}
    if order({key: s["needs"] for key, s in saved.items()} | {key: s["needs"] for key, s in new.items()}) is None:
        raise ValueError("the map goes round in a circle")
    return topic, new


def add_topic(topic, level):
    """Return the id of a topic, asking AI for its map if it is new."""
    with _one_at_a_time("map"):  # maps share skills, so they are added one after another
        saved = store.skills()
        for key, skill in saved.items():
            if topic.strip().lower() in (skill["en"].lower(), skill["hi"], skill["mr"]):
                return key
        listed = "\n".join(f"{key}: {skill['en']}" for key, skill in saved.items()) or "none"
        for attempt in range(3):
            try:
                reply = ai.ask(ai.PLANNER, MAP.format(topic=topic, level=level, saved=listed), effort="low")
                if reply == {"topic_id": "", "skills": []}:
                    raise ai.AIError(f"Not a school topic: {topic}")
                found, new = clean_map(reply, saved, level)
                break
            except (ValueError, KeyError, TypeError) as error:
                if attempt == 2:
                    raise ai.AIError(f"No usable map for {topic}: {error}") from error
        if new:
            name_skills(new)
            store.save_skills(new)
        return found


def name_skills(skills):
    """Add the Marathi and Hindi names, or keep the English one where AI gives none."""
    names = ai.ask(ai.READER, NAMES.format(names=json.dumps({key: s["en"] for key, s in skills.items()})))
    for key, skill in skills.items():
        found = names.get(key) if isinstance(names, dict) else None
        for language in ("mr", "hi"):
            skill[language] = plain_digits((found or {}).get(language) or skill["en"])[:80]


def plain_digits(text):
    return "".join(str(unicodedata.digit(c)) if c.isdigit() else c for c in str(text)).strip()


def _picture(picture):
    if not isinstance(picture, dict):
        return None
    kind, a, b = picture.get("kind"), picture.get("a"), picture.get("b", 0)
    if not all(type(n) is int for n in (a, b)):
        return None
    fits = {"sticks": 0 < a < 100, "parts": 0 <= a <= b <= 12 and b, "rows": 0 < a <= 10 and 0 < b <= 10}
    return {"kind": kind, "a": a, "b": b} if fits.get(kind) else None


def _clean(reply):
    """The explanation and the well-formed questions from an AI lesson."""
    explain = [{"say": plain_digits(e["say"]), "show": plain_digits(e.get("show") or "")[:30],
                "picture": _picture(e.get("picture"))} for e in reply["explain"]][:5]
    questions = []
    for item in reply["questions"]:
        options = [plain_digits(option) for option in item["options"]]
        if len(options) in (2, 3, 4) and len(set(options)) == len(options) and item["answer"] in range(len(options)):
            questions.append({"q": plain_digits(item["q"]), "options": options, "answer": item["answer"],
                              "hint": plain_digits(item.get("hint") or ""), "picture": _picture(item.get("picture"))})
    if not explain or not questions:
        raise ValueError("the lesson is empty")
    return explain, questions


def _review(explain, questions, level, language):
    """Have two other models solve the questions. Returns the good questions, and whether the explanation is right."""
    shown = json.dumps([{key: q[key] for key in ("q", "options", "hint")} for q in questions], ensure_ascii=False)
    review = ai.ask(ai.EDITOR, REVIEW.format(language=LANGUAGES[language], level=level, questions=shown,
                                             explain=json.dumps(explain, ensure_ascii=False)), effort="low")
    solved = ai.ask(ai.SOLVER, CHECK.format(questions="\n".join(
        f"{n + 1}. {q['q']} Options: {json.dumps(q['options'], ensure_ascii=False)}" for n, q in enumerate(questions))), effort="low")
    if len(review["answers"]) != len(questions) or len(solved) != len(questions):
        raise ValueError("a checker skipped a question")
    good = []
    for n, item in enumerate(questions):
        if not review["answers"][n] == solved[n] == item["answer"]:
            continue
        exact = mark(re.sub(r"=\s*(\?|_+)?\s*$", "", item["q"]), item["options"][item["answer"]])
        if exact is None or exact.correct:
            good.append(item | ({"hint": ""} if n in review["bad_hints"] else {}))
    return good, not review["problems"]


def _book(skill):
    how = store.books()["how"].get(skill)
    return BOOK.format(how=how) if how else ""


def _prompt(skill, language):
    skills = store.skills()
    info = skills[skill]
    needs = ", ".join(skills[n]["en"] for n in info["needs"] if n in skills)
    return LESSON.format(level=info["level"], name=info["en"], language=LANGUAGES[language], picture=PICTURE, words=WORDS[language],
                         before=(f"The child already knows: {needs}.\n" if needs else "") + _book(skill))


def add_questions(skill, language, seen):
    """Write more questions for a saved lesson. Old ones keep their places, because a child's answers point to them."""
    with _one_at_a_time((skill, language)):
        saved = store.writing("lesson", skill, language)
        old = [q["q"] for q in saved["questions"]]
        if len(old) != seen:  # somebody else's lesson has just added some
            return
        asked = "\nThese questions are used up. Ask different ones, with other numbers and other things:\n" + "\n".join(old[-20:])
        try:
            steps, new = _clean(ai.ask(ai.READER, _prompt(skill, language) + asked))
            good, _ = _review(steps, new, store.skills()[skill]["level"], language)
        except (ai.AIError, ValueError, KeyError, TypeError):
            log.exception("No new questions for %s", skill)
            return
        saved["questions"] = (saved["questions"] + [q for q in good if q["q"] not in old])[:MOST_QUESTIONS]
        store.change_writing("lesson", skill, language, saved)


def lesson(skill, language):
    """The saved lesson, or a new one from AI."""
    with _one_at_a_time((skill, language)):
        if saved := store.writing("lesson", skill, language):
            return saved
        info, prompt = store.skills()[skill], _prompt(skill, language)
        questions, explain, problem = [], None, "the explanation had mistakes"
        for _ in range(4):
            try:
                steps, asked = _clean(ai.ask(ai.READER, prompt))
                good, right = _review(steps, asked, info["level"], language)
            except (ValueError, KeyError, TypeError) as error:
                problem = error
                continue
            explain = explain or (steps if right else None)
            questions += [q for q in good if q["q"] not in {old["q"] for old in questions}]
            if explain and len(questions) >= 6:
                break
        if not explain or len(questions) < 4:
            raise ai.AIError(f"No usable lesson for {skill}: {problem}")
        result = {"explain": explain, "questions": questions[:10]}
        store.save_writing("lesson", skill, language, result)
        return result


def activity(skill, language, slip=""):
    """A ten-minute group activity, saved the first time a teacher needs it."""
    with _one_at_a_time(("activity", skill, language)):
        if saved := store.writing("activity", skill, language):
            return saved
        info = store.skills()[skill]
        reply = ai.ask(ai.READER, ACTIVITY.format(name=info["en"], level=info["level"], language=LANGUAGES[language], words=WORDS[language],
                                                  slip=(f" One child's mistake: {slip}." if slip else "") + "\n" + _book(skill)))
        try:
            result = {"why": plain_digits(reply["why"]), "do": [plain_digits(step) for step in reply["do"]][:5]}
        except (KeyError, TypeError) as error:
            raise ai.AIError(f"No usable activity for {skill}") from error
        store.save_writing("activity", skill, language, result)
        return result
