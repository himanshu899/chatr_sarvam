import pytest

from learning.marking import mark
from learning.memory import before_and_after, gap, next_step, order, path, remember

# A small map: count -> add -> carry, and add -> take -> borrow.
NEEDS = {"count": [], "add": ["count"], "carry": ["add"], "take": ["add"], "borrow": ["take", "carry"]}
LEVELS = {"count": 1, "add": 2, "carry": 2, "take": 2, "borrow": 3}


@pytest.mark.parametrize("question, answer, correct, expected", [
    ("47 + 38", "75", False, "85"),
    ("47 + 38 =", "85", True, "85"),
    ("42 + 35", "77", True, "77"),
    ("62 - 27", "45", False, "35"),
    ("305 − 118", "187", True, "187"),
    ("68 - 25", "43", True, "43"),
    ("6 x 7", "42", True, "42"),
    ("24 × 13", "312", True, "312"),
    ("42 ÷ 7", "6", True, "6"),
    ("84 / 4", "21", True, "21"),
    ("17 ÷ 5", "3 r 2", True, "3 r 2"),
    ("17 ÷ 5", "2 r 7", False, "3 r 2"),
    ("1/2 + 1/4", "2/6", False, "3/4"),
    ("1/4 + 1/4", "2/4", True, "1/2"),
    ("४७ + ३८", "८५", True, "85"),
    ("4/12 + 5/12", "7/12", False, "3/4"),
    ("9/15 - 3/15", "12/15", False, "2/5"),
    ("3/7 [ ] 5/7", ">", False, "<"),
    ("8/5 [ ] 1/1", "<", False, ">"),
    ("1/2 [ ] 1/4", ">", True, ">"),
    ("11 □ 11", "=", True, "="),
    ("9875 … 9785", "9875 > 9785", True, ">"),
    ("Arrange in ascending order 565, 556, 655, 657", "556 565 655 657", True, "556, 565, 655, 657"),
    ("Arrange in descending order: 5, 1,200, 30", "5, 30, 1,200", False, "1200, 30, 5"),
    ("(¼ + 2/8) - 2/5 of 1/2", "3/10", True, "3/10"),
    (r"(\frac{3}{8} + \frac{1}{4}) - \frac{1}{2} of \frac{2}{7}", r"\frac{27}{56}", True, "27/56"),
    ("(2/9 + 4/9) - 1/3 of 3/4", "6/12", False, "5/12"),
])
def test_marking(question, answer, correct, expected):
    result = mark(question, answer)
    assert (result.correct, result.expected) == (correct, expected)


@pytest.mark.parametrize("question, answer", [
    ("47 + 38", None), ("47 + 38", ""), ("47 + 38", "8?5"), ("Ram has 5 mangoes", "5"),
    ("5 / 0", "0"), ("1/0 + 1/2", "1"), ("3 + 4", "7/0"), ("3 - 8", "5"), ("3 + 4", "7 r 0"),
    ("1/2 ÷ 1/4", "2"), ("1½ + 1/4", "7/4"), ("5 □ 7", "5 < 8"), ("5 □ 7", "< >"),
    ("565, 556, 655", "556, 565, 655"), ("Arrange in ascending order 1.5, 1.2, 1.9", "1.2, 1.5, 1.9"),
    ("In fraction 5/9, the Numerator is ___", "1"), ("1/2 + 1/0 of 1/4", "1"),
])
def test_unclear_answers_go_to_the_teacher(question, answer):
    assert mark(question, answer) is None


def seen(**answers):
    """seen(add="110") is two right answers and a wrong one, from notebooks."""
    return remember([(skill, right == "1", "notebook", "") for skill, results in answers.items() for right in results])


def test_a_skill_is_known_only_after_several_right_answers():
    assert seen(add="11")["add"].state != "known"
    assert seen(add="111")["add"].state == "known"
    assert seen(add="000")["add"].state == "weak"


def test_a_child_recovers_and_one_slip_is_forgiven():
    assert seen(add="0000111")["add"].state == "known"
    assert seen(add="111110")["add"].state != "weak"


def test_a_lucky_tap_counts_for_less_than_a_written_answer():
    written, tapped = (remember([("add", True, source, "")])["add"].chance for source in ("notebook", "lesson"))
    assert tapped < written


def test_the_latest_misunderstanding_is_remembered():
    memory = remember([("add", False, "notebook", "old"), ("add", False, "notebook", "new"), ("add", True, "notebook", "")])
    assert memory["add"].slip == "new"


def test_a_map_that_goes_round_is_refused():
    assert order(NEEDS)[0] == "count"
    assert order({"a": ["b"], "b": ["a"]}) is None


def test_a_mistake_leads_back_to_what_is_missing():
    assert gap(seen(borrow="000", take="111", carry="000"), NEEDS, "borrow") == ("carry", "teach")
    assert gap(seen(borrow="000", take="111"), NEEDS, "borrow") == ("carry", "check")
    assert gap(seen(borrow="000", take="111", carry="111"), NEEDS, "borrow") == ("borrow", "teach")


def test_knowing_a_skill_shows_the_ones_below_it():
    assert gap(seen(add="000", take="111"), NEEDS, "take") is None
    assert next_step(seen(take="111", carry="111"), NEEDS, LEVELS, [], 3) == ("borrow", "check", "borrow")


def test_the_teachers_topic_comes_first():
    memory = seen(carry="000", count="111", add="111")
    assert next_step(memory, NEEDS, LEVELS, [], 3)[0] == "carry"
    assert next_step(memory, NEEDS, LEVELS, ["take"], 3) == ("take", "check", "take")


def test_a_new_child_starts_at_the_bottom_and_can_finish():
    assert next_step({}, NEEDS, LEVELS, [], 3)[0] == "count"
    assert next_step(seen(borrow="111"), NEEDS, LEVELS, [], 3) is None


def test_the_road_shown_goes_from_known_to_the_goal():
    memory = seen(borrow="000", take="111", carry="000")
    road = path(memory, NEEDS, next_step(memory, NEEDS, LEVELS, [], 3))
    assert road == [("add", "known"), ("carry", "now"), ("borrow", "later")]


def test_before_and_after_never_share_an_answer():
    assert before_and_after([0, 0, 1, 1, 1]) is None
    assert before_and_after([0, 0, 1, 1, 1, 1]) == (1, 3, 3)
    assert before_and_after([0] * 5 + [1] * 7 + [0]) == (0, 4, 5)
