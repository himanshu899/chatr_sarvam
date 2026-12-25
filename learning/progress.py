"""Decide what a child has learnt and what to give them next."""
from .concepts import CONCEPTS, learning_order

RECENT = 5       # only the latest answers count, so a child can recover from a bad start
MIN_ANSWERS = 3  # fewer than this is too little evidence to judge
PASS_RATE = 0.8


def status(history):
    """history: (concept, correct) pairs, oldest first. Returns learnt, weak or unknown for each concept."""
    result = {}
    for concept in CONCEPTS:
        recent = [correct for name, correct in history if name == concept][-RECENT:]
        if len(recent) < MIN_ANSWERS:
            result[concept] = "unknown"
        else:
            result[concept] = "learnt" if sum(recent) / len(recent) >= PASS_RATE else "weak"
    return result


def before_and_after(history):
    """How each concept's earliest answers compare with its latest, as (right, right, out of).

    The two groups never overlap and are the same size, up to RECENT answers each.
    A concept is left out until there are enough answers for both.
    """
    result = {}
    for concept in CONCEPTS:
        answers = [correct for name, correct in history if name == concept]
        size = min(RECENT, len(answers) // 2)
        if size >= MIN_ANSWERS:
            result[concept] = (sum(answers[:size]), sum(answers[-size:]), size)
    return result


def next_concept(history, class_level):
    """Return (concept, reason, weak concept), or None when everything up to this class is learnt.

    The reason is "practise", "check_first" (needed for the weak concept) or "new".

    For a weak concept, step back to the earliest prerequisite not yet shown to be learnt:
    the child may be failing A because B was never understood.
    """
    states = status(history)
    order = [c for c in learning_order() if CONCEPTS[c][1] <= class_level]

    def first_gap(concept):
        for needed in CONCEPTS[concept][2]:
            if states[needed] != "learnt":
                return first_gap(needed)
        return concept

    for concept in order:
        if states[concept] == "weak":
            gap = first_gap(concept)
            if gap == concept:
                return concept, "practise", concept
            return gap, "check_first", concept
    for concept in order:
        if states[concept] == "unknown":
            return concept, "new", None
    return None
