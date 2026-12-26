#!/usr/bin/env python3
"""Measure how well the app finds where a child should start, with simulated children. Needs Node, and no Sarvam key.

  python3 scripts/measure.py

Each simulated child truly knows some skills, always with everything those skills need. They answer right 9 times in 10
on a skill they know, and guess on the others. This tests the logic and not real teaching.
"""
import json
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))
from learning import memory  # noqa: E402

CHILDREN = 1000
SKILLS = json.loads((ROOT / "app/seed.json").read_text(encoding="utf-8"))["skills"]
NEEDS = {skill: body["needs"] for skill, body in SKILLS.items()}
LEVELS = {skill: body["level"] for skill, body in SKILLS.items()}
RIGHT, GUESS_CHOICE, GUESS_WRITTEN = 0.9, 1 / 3, 0.1

# Runs the same code as the phone: [{level, knows}] in, [[skill, passed, answers]] out.
FIRST_CHECK = """
import { readFileSync } from "node:fs";
const { file, skills, children, right, guess } = JSON.parse(readFileSync(0));
const { firstCheck, EACH } = await import(file);
console.log(JSON.stringify(children.map(({ level, knows }) => {
  const plan = firstCheck(skills, Object.keys(skills), level), done = [];
  for (let skill = plan.next(); skill; skill = plan.next()) {
    const answers = [];
    while (answers.length < EACH && !answers.includes(false)) answers.push(Math.random() < (knows.includes(skill) ? right : guess));
    const passed = !answers.includes(false);
    plan.answer(skill, passed);
    done.push([skill, passed, answers]);
  }
  return done;
})));"""


def behind(skill):
    found, queue = set(), [skill]
    while queue:
        for need in NEEDS[queue.pop()]:
            if need not in found:
                found.add(need)
                queue.append(need)
    return found


def child(level):
    """What one child truly knows."""
    ours = [skill for skill in NEEDS if LEVELS[skill] <= level]
    knows = set()
    for skill in random.sample(ours, random.randint(0, 3)):
        knows |= {skill} | behind(skill)
    return {"level": level, "knows": sorted(knows)}


def verdict(skill, knows):
    if skill in knows:
        return "already known"
    return "right place" if all(need in knows for need in NEEDS[skill]) else "too hard"


def show(title, verdicts):
    print(title)
    for name in ("right place", "already known", "too hard"):
        print(f"  {name}: {100 * verdicts.count(name) / len(verdicts):.0f}%")


random.seed(7)
children = [child(random.choice((3, 4, 5))) for _ in range(CHILDREN)]

checks = json.loads(subprocess.run(["node", "--input-type=module", "-e", FIRST_CHECK], check=True, capture_output=True, text=True, input=json.dumps(
    {"file": (ROOT / "app/static/check.js").as_uri(), "skills": SKILLS, "children": children, "right": RIGHT, "guess": GUESS_CHOICE})).stdout)
after, asked = [], []
for one, check in zip(children, checks):
    marks = [(skill, "C" if passed else "".join("L" if a else "l" for a in answers), "") for skill, passed, answers in check]
    asked.append(sum(len(answers) for *_, answers in check))
    if step := memory.next_step(memory.remember(marks), NEEDS, LEVELS, [], one["level"]):
        after.append(verdict(step[0], one["knows"]))
show(f"First lesson for a new child, after a check of {sum(asked) / len(asked):.1f} questions", after)
show("The same without the check", [verdict(memory.next_step({}, NEEDS, LEVELS, [], one["level"])[0], one["knows"]) for one in children])

# A page of six sums that the child gets mostly wrong, then lessons, until the app says "teach this".
found, plain = [], []
for one in children:
    unknown = [skill for skill in NEEDS if LEVELS[skill] <= one["level"] and skill not in one["knows"]]
    if not unknown:
        continue
    page, marks = random.choice(unknown), {}

    def answer(skill, letter, guess, times):
        chance = RIGHT if skill in one["knows"] else guess
        marks[skill] = marks.get(skill, "") + "".join(letter.upper() if random.random() < chance else letter for _ in range(times))

    answer(page, "n", GUESS_WRITTEN, 6)
    for _ in range(12):
        step = memory.gap(memory.remember([(skill, seen, "") for skill, seen in marks.items()]), NEEDS, page)
        if step is None or step[1] == "teach":
            break
        answer(step[0], "l", GUESS_CHOICE, 5)
    if step:
        found.append(verdict(step[0], one["knows"]))
        plain.append(verdict(page, one["knows"]))
show("The skill to teach, after a page of mistakes", found)
show("Teaching the topic of the page instead", plain)
