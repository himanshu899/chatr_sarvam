"""Everything the phone needs to show a class, in one reply, so it can work without internet."""
import json

from learning import memory

from . import pages, store

REVIEW_AFTER_DAYS = 2  # a skill that was learnt comes back after a gap, because spaced practice is remembered longer


def _groups(children):
    """Up to three groups for today, from the children who share a next step."""
    together = {}
    for child in children:
        if child["next"]:
            together.setdefault((child["next"]["skill"], child["next"]["kind"]), []).append(child)
    groups = [{"skill": skill, "kind": "check" if kind == "check" else
               "teach" if any(c["next"]["state"] == "weak" for c in members) else "practise",
               "students": [c["id"] for c in members],
               "leads_to": next((c["next"]["leads_to"] for c in members if c["next"]["leads_to"] != skill), None), "slip": next((c["next"]["slip"] for c in members if c["next"]["slip"]), "")}
              for (skill, kind), members in together.items()]
    urgency = {"teach": 0, "practise": 1, "check": 2}
    return sorted(groups, key=lambda g: (urgency[g["kind"]], -len(g["students"])))[:3]


def _review(known, needs, tried, step):
    """Something the child knew days ago, to remember before today's lesson. The one left alone longest comes first,
    so each skill comes back again and again, and further apart as the child knows more. A skill that a later known one
    is built on is left out, because the later one practises it too."""
    learnt = [skill for skill, seen in known.items() if seen.state == "known" and skill in needs]
    practised = {need for skill in learnt for need in needs[skill]}
    due = [skill for skill in learnt if skill not in practised and skill in tried
           and tried[skill] < store.time_text(REVIEW_AFTER_DAYS) and not (step and step[0] == skill)]
    return min(due, key=tried.get, default=None)


def _child(student, known, needs, levels, goals, tried):
    step = memory.next_step(known, needs, levels, [g["skill"] for g in goals if g["class_level"] == student["class_level"]],
                            student["class_level"])
    current = known.get(step[0]) if step else None
    # The lesson after this one, so the phone can fetch it too.
    then = None
    if step:
        after = {skill: seen for skill, seen in known.items() if skill != step[0]}
        after[step[0]] = memory.Skill(chance=1, results=[True] * memory.MIN_ANSWERS)
        then = memory.next_step(after, needs, levels, [step[2]], student["class_level"])
    gains = [{"skill": skill, "before": found[0], "after": found[1], "size": found[2]}
             for skill, seen in known.items() if (found := memory.before_and_after(seen.results))]
    recent = sorted((skill for skill, seen in known.items() if seen.slip and tried.get(skill, "") > store.time_text(days_ago=7)),
                    key=tried.get, reverse=True)
    return {"id": student["id"], "name": student["name"], "class_level": student["class_level"], "look": student["look"],
            "next": step and {"skill": step[0], "kind": step[1], "leads_to": step[2],
                              "state": current.state if current else "new", "slip": current.slip if current else ""},
            "then": then and then[0], "thinks": [{"skill": skill, "slip": known[skill].slip} for skill in recent[:2]],
            "review": _review(known, needs, tried, step), "path": memory.path(known, needs, step) if step else [],
            "gains": sorted(gains, key=lambda g: (g["before"] - g["after"]) / g["size"])[:3],
            "states": {skill: seen.state for skill, seen in known.items()}}


def _in_use(skills, wanted):
    """The starting skills, and everything behind this class's own topics. Topics other teachers asked for stay out."""
    keep, queue = set(store.starting_skills()), list(wanted)
    while queue:
        skill = queue.pop()
        if skill in skills and skill not in keep:
            keep.add(skill)
            queue += skills[skill]["needs"]
    return {skill: body for skill, body in skills.items() if skill in keep}


def _found(scans, memories, needs):
    """What today's pages showed: how many were right, the first mistake, what may be behind it, and what to learn first."""
    found = []
    for scan in scans:
        if scan["status"] == "reading" or scan["created"] < store.time_text(days_ago=1):
            continue
        answers = json.loads(scan["answers"])
        counted = [a for a in answers if pages.counts(a)]
        wrong = [a for a in counted if not a["correct"]]
        mistake = next((a for a in wrong if a["slip"]), wrong[0] if wrong else None)
        placed = mistake and scan["student_id"] and mistake["skill"] in needs
        first = placed and memory.gap(memories.get(scan["student_id"], {}), needs, mistake["skill"])
        found.append({"scan": scan["id"], "student": scan["student_id"], "right": len(counted) - len(wrong), "all": len(counted),
                      "unclear": sum(map(pages.unclear, answers)), "hard": pages.hard(answers), "failed": scan["status"] == "failed", "first": first[0] if first else None, "knows": bool(placed and not first),
                      "mistake": mistake and {key: mistake[key] for key in ("question", "wrote", "right", "slip")}})
    return found[:40]


def recent_scans(db, teacher_id):
    rows = db.execute("""SELECT id, upload_id AS upload, status, student_id AS student, name FROM scans
                         WHERE teacher_id = ? ORDER BY id DESC LIMIT 60""", (teacher_id,))
    return [dict(row) for row in rows]


def snapshot(teacher):
    with store.connect() as db:
        students = db.execute("SELECT * FROM students WHERE teacher_id = ? ORDER BY name", (teacher["id"],)).fetchall()
        evidence = store.class_evidence(db, teacher["id"])
        tried = store.last_tried(db, teacher["id"])
        goals = db.execute("SELECT skill, class_level FROM goals WHERE teacher_id = ?", (teacher["id"],)).fetchall()
        scans = db.execute("""SELECT id, student_id, status, name, answers, created FROM scans
                              WHERE teacher_id = ? ORDER BY id DESC LIMIT 200""", (teacher["id"],)).fetchall()
        recent = recent_scans(db, teacher["id"])
    # In the order of the textbook, because that is the order to learn them in.
    place = {(c["class"], skill): n for c in store.books()["chapters"] for n, skill in enumerate(c["skills"])}
    goals = sorted(goals, key=lambda g: place.get((g["class_level"], g["skill"]), 0))
    skills = _in_use(store.skills(), [g["skill"] for g in goals] + [e[0] for seen in evidence.values() for e in seen])
    needs = {skill: [n for n in body["needs"] if n in skills] for skill, body in skills.items()}
    levels = {skill: body["level"] for skill, body in skills.items()}
    memories = {s["id"]: memory.remember([e for e in evidence.get(s["id"], []) if e[0] in skills]) for s in students}
    children = [_child(s, memories[s["id"]], needs, levels, goals, tried.get(s["id"], {})) for s in students]
    latest = {}
    for scan in scans:
        if scan["status"] == "read" and scan["student_id"]:
            latest.setdefault(scan["student_id"], scan["id"])
    for child in children:
        child["page"] = latest.get(child["id"])
    return {"teacher": {"name": teacher["name"], "demo": teacher["demo"], "home": teacher["home"], "id": teacher["id"]},
            "students": children, "groups": _groups(children),
            "goals": [dict(g) for g in goals], "chapters": store.books()["chapters"], "skills": skills,
            "scans": recent, "found": _found(scans, memories, needs), "starting": list(store.starting_skills()),
            "asks": [ask for scan in reversed(scans) for ask in pages.questions(scan)][:60],
            "marked": sum(len(json.loads(s["answers"])) for s in scans if s["created"] > store.time_text(days_ago=1))}
