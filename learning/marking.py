"""Mark a sum exactly, without AI, and name the concept it tests."""
import ast
import re
import unicodedata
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


def _plain(text):
    """Write digits and fractions one way, whichever way the photo reader returned them."""
    text = re.sub(r"\\d?frac\s*\{(\d+)\}\s*\{(\d+)\}", r" \1/\2 ", str(text)).translate(_DIGITS)
    text = re.sub(r"[¼-¾⅐-⅞]", lambda m: " " + unicodedata.normalize("NFKC", m[0]) + " ", text)
    return text.replace("\u2044", "/").strip()


def _clean(text):
    text = _plain(text).replace(",", "")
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


_VALUE = r"\d+(?:\s*/\s*\d+)?"
_COMPARE = re.compile(rf"^({_VALUE})\s*(?:□|_+|…|\.{{2,}}|\[\s*\]|\(\s*\)|\?)\s*({_VALUE})$")


def _value(text):
    return _fraction(text) if "/" in text else Fraction(int(text))


def _mark_comparison(question, answer):
    """Mark `5 □ 7`, answered with a sign or the whole line. None if it is not one."""
    match = _COMPARE.match(_plain(question).replace(",", ""))
    signs = re.findall(r"[<>=]", str(answer))
    if not match or len(signs) != 1:
        return None
    rest = _plain(answer).replace(",", "").split(signs[0])
    a, b = _value(match[1]), _value(match[2])
    if any(part.strip() for part in rest):
        try:
            if [_value(part.strip()) for part in rest] != [a, b]:
                return None
        except ValueError:
            return None
    expected = "<" if a < b else ">" if a > b else "="
    concept = "compare_frac" if "/" in match[0] else "compare_whole"
    return Mark(concept, signs[0] == expected, expected)


def _whole_numbers(text):
    # "1,200" is one number; "565, 556" is two.
    return [int(n.replace(",", "")) for n in re.findall(r"\d+(?:,\d+)*", text)]


def _mark_ordering(question, answer):
    """Mark "arrange in ascending order 5, 3, 9". None unless the direction is written."""
    text = _plain(question)
    ascending = re.search(r"ascending|smallest to (?:largest|greatest|biggest)", text, re.I)
    descending = re.search(r"descending|(?:largest|greatest|biggest) to smallest", text, re.I)
    if bool(ascending) == bool(descending) or re.search(r"\d\s*[./]\s*\d", text + " " + _plain(answer)):
        return None
    numbers, given = _whole_numbers(text), _whole_numbers(_plain(answer))
    if len(numbers) < 3 or not given:
        return None
    expected = sorted(numbers, reverse=bool(descending))
    return Mark("compare_whole", given == expected, ", ".join(map(str, expected)))


def _evaluate(node):
    """Work out an expression that holds only whole numbers and + - * / ( )."""
    if isinstance(node, ast.Expression):
        return _evaluate(node.body)
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return Fraction(node.value)
    if isinstance(node, ast.BinOp):
        a, b = _evaluate(node.left), _evaluate(node.right)
        if isinstance(node.op, ast.Add):
            return a + b
        if isinstance(node.op, ast.Sub):
            return a - b
        if isinstance(node.op, ast.Mult):
            return a * b
        if isinstance(node.op, ast.Div):
            return a / b
    raise ValueError("not a plain sum")


def _mixed_fractions(text):
    """The value of a sum such as (1/4 + 2/8) - 2/5 of 1/2, or None."""
    if len(text) > 100 or len(re.findall(r"\d+\s*/\s*\d+", text)) < 2 or re.search(r"\d\s+\d", text):
        return None
    bracketed = re.sub(r"(\d+)\s*/\s*(\d+)", r"(\1/\2)", text)
    if re.search(r"/", re.sub(r"\(\d+/\d+\)", "", bracketed)):
        return None  # dividing by a fraction: "/" is ambiguous here, so leave it to the teacher
    bracketed = re.sub(r"\bof\b", "*", bracketed)
    if not re.fullmatch(r"[\d\s+\-*/()]+", bracketed):
        return None
    try:
        return _evaluate(ast.parse(bracketed.strip(), mode="eval"))
    except (SyntaxError, ValueError):
        return None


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
            value = _mixed_fractions(text)
            return None if value is None else ("frac_mixed", value)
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
    if answer is None:
        return None
    try:
        special = _mark_comparison(question, answer) or _mark_ordering(question, answer)
    except ZeroDivisionError:
        return None
    if special:
        return special
    parsed = _parse(question)
    if parsed is None:
        return None
    concept, expected = parsed
    text = _clean(answer)
    if remainder := re.fullmatch(r"(\d+)\s*[rR]\s*(\d+)", text):
        divisor = int(_WHOLE_SUM.match(_clean(question))[3]) if concept.startswith("div_") else 0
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


def concept_of(question):
    """The concept a question tests, or None if we cannot mark it."""
    if _COMPARE.match(_plain(question).replace(",", "")):
        return "compare_frac" if "/" in question else "compare_whole"
    parsed = _parse(question)
    return parsed[0] if parsed else None
