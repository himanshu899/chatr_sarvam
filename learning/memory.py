"""What one child knows, worked out from every answer they have given.

A map says which skills must come before others. AI writes the maps (see app/topics.py);
this file only follows them, so it works for any topic.
"""
from dataclasses import dataclass, field

START = 0.3       # chance that a child already knows a skill we have not seen
LEARN = 0.1       # chance of learning it from one more try
SLIP = 0.1        # chance of a wrong answer from a child who knows it
# Chance of a right answer from a child who doesn't know it: n for a notebook, l for a lesson, which offers choices.
# In a child's marks, a capital letter is a right answer: "nNN" is a mistake and two right answers in a notebook.
# "C" is a skill passed in the first check, which finds where a new child should start.
GUESS = {"n": 0.1, "l": 0.33}
KNOWN = 0.95
PASSED = 0.96     # after a child passes a skill in the first check
WEAK = 0.5
CLOSE = 0.8        # nearly known, so more practice is enough. Set with scripts/measure.py
MIN_ANSWERS = 3   # never call a skill known on less
RECENT = 4        # nor when more than one of this many latest answers is wrong


@dataclass
class Skill:
    chance: float = START
    results: list = field(default_factory=list)  # every answer, oldest first
    slip: str = ""  # the latest misunderstanding, in the reader's words
    passed: bool = False  # in the first check

    @property
    def state(self):
        steady = self.results[-RECENT:].count(False) <= 1
        if self.chance >= KNOWN and steady and (self.passed or len(self.results) >= MIN_ANSWERS):
            return "known"
        return "weak" if self.chance < WEAK else "learning"


def remember(evidence):
    """Bayesian knowledge tracing. evidence is [(skill, marks, latest slip)]; for marks see GUESS."""
    memory = {}
    for skill, marks, slip in evidence:
        p = START
        for letter in marks:
            if letter == "C":
                p = max(p, PASSED)
                continue
            guess = GUESS[letter.lower()]
            if letter.isupper():
                p = p * (1 - SLIP) / (p * (1 - SLIP) + (1 - p) * guess)
            else:
                p = p * SLIP / (p * SLIP + (1 - p) * (1 - guess))
            p += (1 - p) * LEARN
        memory[skill] = Skill(p, [letter.isupper() for letter in marks if letter != "C"], slip, "C" in marks)
    return memory


def before_and_after(results, size=5):
    """(right in the first answers, right in the latest, how many of each), or None until they do not overlap."""
    if len(results) < 2 * 3:
        return None
    size = min(size, len(results) // 2)
    return sum(results[:size]), sum(results[-size:]), size


def order(needs):
    """Skills with every need before the skill, or None if the map goes round in a circle."""
    done, left = [], dict(needs)
    while left:
        ready = [skill for skill, wants in left.items() if all(n in done or n not in needs for n in wants)]
        if not ready:
            return None
        for skill in ready:
            done.append(skill)
            del left[skill]
    return done


def implied(memory, needs):
    """Skills the child must know because they know something that is built on them."""
    known, queue = set(), [skill for skill, seen in memory.items() if seen.state == "known"]
    while queue:
        for need in needs.get(queue.pop(), ()):
            if need not in known and need not in memory:
                known.add(need)
                queue.append(need)
    return known


def gap(memory, needs, target):
    """Walk back from a skill to the first thing in the way. Returns (skill, "teach" or "check")."""
    known = implied(memory, needs) | {skill for skill, seen in memory.items() if seen.state == "known"}
    if target in known:
        return None
    if target not in memory:
        return target, "check"
    if memory[target].chance >= CLOSE:
        return target, "teach"  # more practice comes before looking further back
    missing = [need for need in needs.get(target, ()) if need not in known]
    for need in sorted(missing, key=lambda n: memory[n].chance if n in memory else 1):
        return gap(memory, needs, need)
    return target, "teach"


def next_step(memory, needs, levels, goals, class_level):
    """What to do next: (skill, "teach" or "check", the skill it leads to), or None if everything is known."""
    weak = [s for s, seen in memory.items() if seen.state == "weak" and s in needs]
    learning = [s for s, seen in memory.items() if seen.state == "learning" and s in needs]
    known = implied(memory, needs) | {s for s, seen in memory.items() if seen.state == "known"}
    ahead = [s for s in needs if s not in memory and s not in known and levels[s] <= class_level
             and all(n in known for n in needs[s])]
    # The teacher's topic first, then mistakes, then practice in progress, then something new.
    for targets in (goals, sorted(weak, key=levels.get), sorted(learning, key=levels.get), sorted(ahead, key=levels.get)):
        for target in targets:
            if target in needs and (found := gap(memory, needs, target)):
                return *found, target
    return None


def path(memory, needs, step):
    """The road to show: something known, the next step, where it leads, and what comes after."""
    skill, _, target = step
    known = implied(memory, needs) | {s for s, seen in memory.items() if seen.state == "known"}
    road = [(n, "known") for n in needs[skill] if n in known][-1:] + [(skill, "now")]
    route, at = [], target
    while at != skill:  # from the target back towards the step
        route.append((at, "later"))
        at = next((n for n in needs[at] if _reaches(needs, n, skill)), skill)
    road += reversed(route)
    after = next((s for s, wants in needs.items() if target in wants), None)
    return road + ([(after, "later")] if after else [])


def _reaches(needs, start, goal):
    return start == goal or any(_reaches(needs, n, goal) for n in needs.get(start, ()))
