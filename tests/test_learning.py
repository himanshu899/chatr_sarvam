import pytest

from learning.concepts import CONCEPTS, learning_order
from learning.marking import concept_of, mark
from learning.practice import practice
from learning.progress import before_and_after, next_concept, status


def test_prerequisites_come_first():
    order = learning_order()
    assert sorted(order) == sorted(CONCEPTS)
    for concept, (_, level, needed) in CONCEPTS.items():
        for n in needed:
            assert order.index(n) < order.index(concept)
            assert CONCEPTS[n][1] <= level


@pytest.mark.parametrize("question, answer, concept, correct, expected", [
    ("47 + 38", "75", "add_carry", False, "85"),
    ("47 + 38 =", "85", "add_carry", True, "85"),
    ("42 + 35", "77", "add_basic", True, "77"),
    ("62 - 27", "45", "sub_borrow", False, "35"),
    ("305 − 118", "187", "sub_borrow", True, "187"),
    ("68 - 25", "43", "sub_basic", True, "43"),
    ("6 x 7", "42", "mul_tables", True, "42"),
    ("24 × 13", "312", "mul_multi", True, "312"),
    ("42 ÷ 7", "6", "div_facts", True, "6"),
    ("84 / 4", "21", "div_long", True, "21"),
    ("17 ÷ 5", "3 r 2", "div_facts", True, "3 r 2"),
    ("17 ÷ 5", "2 r 7", "div_facts", False, "3 r 2"),
    ("1/2 + 1/4", "2/6", "frac_diff", False, "3/4"),
    ("1/4 + 1/4", "2/4", "frac_same", True, "1/2"),
    ("४७ + ३८", "८५", "add_carry", True, "85"),
    ("4/12 + 5/12", "7/12", "frac_same", False, "3/4"),
    ("9/15 - 3/15", "12/15", "frac_same", False, "2/5"),
    ("3/7 [ ] 5/7", ">", "compare_frac", False, "<"),
    ("8/5 [ ] 1/1", "<", "compare_frac", False, ">"),
    ("1/2 [ ] 1/4", ">", "compare_frac", True, ">"),
    ("11 □ 11", "=", "compare_whole", True, "="),
    ("9875 … 9785", "9875 > 9785", "compare_whole", True, ">"),
    ("Arrange in ascending order 565, 556, 655, 657", "556 565 655 657", "compare_whole", True, "556, 565, 655, 657"),
    ("Arrange in descending order: 5, 1,200, 30", "5, 30, 1,200", "compare_whole", False, "1200, 30, 5"),
    ("(¼ + 2/8) - 2/5 of 1/2", "3/10", "frac_mixed", True, "3/10"),
    (r"(\frac{3}{8} + \frac{1}{4}) - \frac{1}{2} of \frac{2}{7}", r"\frac{27}{56}", "frac_mixed", True, "27/56"),
    ("(2/9 + 4/9) - 1/3 of 3/4", "6/12", "frac_mixed", False, "5/12"),
])
def test_marking(question, answer, concept, correct, expected):
    result = mark(question, answer)
    assert (result.concept, result.correct, result.expected) == (concept, correct, expected)


@pytest.mark.parametrize("question, answer", [
    ("47 + 38", None), ("47 + 38", ""), ("47 + 38", "8?5"), ("Ram has 5 mangoes", "5"),
    ("5 / 0", "0"), ("1/0 + 1/2", "1"), ("3 + 4", "7/0"), ("3 - 8", "5"), ("3 + 4", "7 r 0"),
    ("1/2 ÷ 1/4", "2"), ("1½ + 1/4", "7/4"), ("5 □ 7", "5 < 8"), ("5 □ 7", "< >"),
    ("565, 556, 655", "556, 565, 655"), ("Arrange in ascending order 1.5, 1.2, 1.9", "1.2, 1.5, 1.9"),
    ("In fraction 5/9, the Numerator is ___", "1"), ("1/2 + 1/0 of 1/4", "1"),
])
def test_unclear_answers_go_to_the_teacher(question, answer):
    assert mark(question, answer) is None


def answers(concept, *results):
    return [(concept, result) for result in results]


def test_too_few_answers_are_not_judged():
    assert status(answers("add_basic", False, False))["add_basic"] == "unknown"


def test_child_recovers_with_recent_correct_answers():
    history = answers("add_basic", *[False] * 5, *[True] * 5)
    assert status(history)["add_basic"] == "learnt"


def test_weak_topic_steps_back_to_its_missing_prerequisite():
    history = answers("sub_borrow", False, False, False) + answers("add_basic", True, True, True)
    history += answers("sub_basic", True, True, True)
    assert next_concept(history, 3) == ("add_carry", "check_first", "sub_borrow")


def test_weak_topic_is_practised_once_prerequisites_are_learnt():
    history = answers("add_basic", True, True, True) + answers("add_carry", False, True, False)
    assert next_concept(history, 3) == ("add_carry", "practise", "add_carry")


def test_new_child_starts_at_the_beginning_and_finishes_their_class():
    assert next_concept([], 3)[0] == "compare_whole"
    done = [(c, True) for c in CONCEPTS if CONCEPTS[c][1] <= 3 for _ in range(3)]
    assert next_concept(done, 3) is None
    assert next_concept(done, 4)[0] == "mul_multi"


@pytest.mark.parametrize("concept", CONCEPTS)
def test_practice_tests_its_own_concept(concept):
    questions = practice(concept, seed=1)
    assert len(set(questions)) == 5
    assert all(concept_of(q) == concept for q in questions)


def test_before_and_after_never_share_an_answer():
    assert before_and_after(answers("add_basic", False, False, True, True, True)) == {}
    assert before_and_after(answers("add_basic", False, False, True, True, True, True)) == {"add_basic": (1, 3, 3)}
    history = answers("add_basic", *[False] * 5, *[True] * 7, False)
    assert before_and_after(history) == {"add_basic": (0, 4, 5)}
