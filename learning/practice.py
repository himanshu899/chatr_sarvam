"""Make practice questions for one concept, with no AI, so every answer can be marked."""
import random

from .marking import concept_of

_MAKERS = {
    "compare_whole": lambda r: f"{r.randint(100, 9999)} □ {r.randint(100, 9999)}",
    "add_basic": lambda r: f"{r.randint(11, 88)} + {r.randint(11, 88)}",
    "add_carry": lambda r: f"{r.randint(11, 499)} + {r.randint(11, 499)}",
    "sub_basic": lambda r: f"{r.randint(50, 99)} - {r.randint(11, 49)}",
    "sub_borrow": lambda r: f"{r.randint(100, 999)} - {r.randint(11, 99)}",
    "mul_tables": lambda r: f"{r.randint(2, 10)} × {r.randint(2, 10)}",
    "div_facts": lambda r: (lambda b, n: f"{b * n} ÷ {b}")(r.randint(2, 10), r.randint(2, 10)),
    "mul_multi": lambda r: f"{r.randint(12, 99)} × {r.randint(3, 25)}",
    "div_long": lambda r: (lambda b, n: f"{b * n} ÷ {b}")(r.randint(3, 12), r.randint(12, 60)),
    "frac_same": lambda r: (lambda d: f"{r.randint(1, d // 2)}/{d} + {r.randint(1, d // 2)}/{d}")(r.randint(4, 12)),
    "compare_frac": lambda r: f"{r.randint(1, 8)}/{r.randint(2, 9)} □ {r.randint(1, 8)}/{r.randint(2, 9)}",
    "frac_diff": lambda r: f"1/{r.randint(2, 6)} + 1/{r.randint(2, 6)}",
    "frac_mixed": lambda r: f"({r.randint(1, 3)}/4 + 1/8) - 1/{r.randint(2, 5)} of 1/2",
}


def practice(concept, count=5, seed=None):
    """Different questions that all test the concept."""
    rng, questions = random.Random(seed), []
    while len(questions) < count:
        question = _MAKERS[concept](rng)
        if concept_of(question) == concept and question not in questions:
            questions.append(question)
    return questions
