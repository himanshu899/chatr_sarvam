"""Mark a sum exactly, without AI, and name the concept it tests."""
import re
from dataclasses import dataclass
from fractions import Fraction

_DIGITS = {ord(c): str(i) for script in ("०१२३४५६७८९", "০১২৩৪৫৬৭৮৯") for i, c in enumerate(script)}
_NUMBER = r"(\d+(?:\s*/\s*\d+)?)"
_FRACTION_SUM = re.compile(r"^(\d+\s*/\s*\d+)\s*([+-])\s*(\d+\s*/\s*\d+)$")
_WHOLE_SUM = re.compile(r"^(\d+)\s*([+\-*/])\s*(\d+)$")


@dataclass(frozen=True)
class Mark:
    concept: str
    correct: bool
    expected: str


def _clean(text):
    text = str(text).translate(_DIGITS).replace(",", "")
    for symbol, plain in (("×", "*"), ("x", "*"), ("X", "*"), ("÷", "/"), ("−", "-"), ("–", "-")):
        text = text.replace(symbol, plain)
    return text.strip().rstrip("=?").strip()


def _fraction(text):
    top, bottom = text.split("/")
    return Fraction(int(top), int(bottom))


def _carries(a, b):
    while a and b:
        if a % 10 + b % 10 > 9:
            return True
        a, b = a // 10, b // 10
    return False


def _borrows(a, b):
    while b:
        if a % 10 < b % 10:
            return True
        a, b = a // 10, b // 10
    return False


def _parse(question):
    """Return (concept, expected answer) or None if this is not a sum we can mark."""
    text = _clean(question)
    try:
        if match := _FRACTION_SUM.match(text):
            left, right = match[1], match[3]
            same = int(left.split("/")[1]) == int(right.split("/")[1])
            a, b = _fraction(left), _fraction(right)
            return ("frac_same" if same else "frac_diff"), (a + b if match[2] == "+" else a - b)
        if not (match := _WHOLE_SUM.match(text)):
            return None
        a, sign, b = int(match[1]), match[2], int(match[3])
        if sign == "+":
            return ("add_carry" if _carries(a, b) else "add_basic"), Fraction(a + b)
        if sign == "-":
            if b > a:
                return None
            return ("sub_borrow" if _borrows(a, b) else "sub_basic"), Fraction(a - b)
        if sign == "*":
            return ("mul_tables" if max(a, b) <= 10 else "mul_multi"), Fraction(a * b)
        return ("div_facts" if b <= 10 and a <= 10 * b else "div_long"), Fraction(a, b)
    except ZeroDivisionError:
        return None


def mark(question, answer):
    """Mark one sum. None means a teacher must look: unreadable, blank or not a plain sum."""
    parsed = _parse(question)
    if parsed is None or answer is None:
        return None
    concept, expected = parsed
    text = _clean(answer)
    if remainder := re.fullmatch(r"(\d+)\s*[rR]\s*(\d+)", text):
        divisor = int(_WHOLE_SUM.match(_clean(question))[3]) if concept.startswith("div") else 0
        if not divisor:
            return None
        given = int(remainder[1]) + Fraction(int(remainder[2]), divisor)
        correct = given == expected and int(remainder[2]) < divisor
    elif re.fullmatch(_NUMBER, text):
        try:
            correct = Fraction(text.replace(" ", "")) == expected
        except ZeroDivisionError:
            return None
    else:
        return None
    if concept.startswith("div") and expected.denominator != 1:
        a, b = (int(n) for n in _WHOLE_SUM.match(_clean(question)).group(1, 3))
        shown = f"{a // b} r {a % b}"
    else:
        shown = str(expected)
    return Mark(concept, correct, shown)
