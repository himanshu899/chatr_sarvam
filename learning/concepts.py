"""Class 3 to 5 arithmetic concepts and what must be learnt before each.

A draft for a teacher to correct: the order is a starting point, not a syllabus.
"""

# id: (name, class level, concepts to learn first)
CONCEPTS = {
    "compare_whole": ("Comparing and ordering whole numbers", 3, []),
    "add_basic": ("Addition without carrying", 3, []),
    "sub_basic": ("Subtraction without borrowing", 3, ["add_basic"]),
    "add_carry": ("Addition with carrying", 3, ["add_basic"]),
    "sub_borrow": ("Subtraction with borrowing", 3, ["sub_basic", "add_carry"]),
    "mul_tables": ("Multiplication tables", 3, ["add_basic"]),
    "div_facts": ("Division using tables", 3, ["mul_tables", "sub_basic"]),
    "mul_multi": ("Multiplying larger numbers", 4, ["mul_tables", "add_carry"]),
    "div_long": ("Long division", 4, ["div_facts", "sub_borrow"]),
    "frac_same": ("Fractions with the same denominator", 4, ["add_basic", "sub_basic"]),
    "compare_frac": ("Comparing fractions", 4, ["compare_whole", "frac_same"]),
    "frac_diff": ("Fractions with different denominators", 5, ["frac_same", "mul_tables", "div_facts"]),
    "frac_mixed": ("Fraction sums with brackets and 'of'", 5, ["frac_diff"]),
}


def learning_order():
    """Every concept, with prerequisites always before what needs them."""
    order, visiting = [], set()

    def visit(concept):
        if concept in order:
            return
        if concept in visiting:
            raise ValueError(f"{concept} depends on itself")
        visiting.add(concept)
        for needed in CONCEPTS[concept][2]:
            visit(needed)
        order.append(concept)

    for concept in CONCEPTS:
        visit(concept)
    return order
