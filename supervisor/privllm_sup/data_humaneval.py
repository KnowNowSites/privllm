"""HumanEval subset — first 5 problems from OpenAI's HumanEval dataset.

Source: https://github.com/openai/human-eval
License: MIT

These are the canonical "easy" problems (0-4) used as a starter benchmark.
Models must produce a full function body that passes all test assertions.

Each problem:
  - task_id: HumanEval identifier (for cross-referencing)
  - prompt: the function signature + docstring the model must complete
  - test: a `check(candidate)` harness with assertions
  - entry_point: the function name to extract from model output
  - canonical_solution: reference implementation (for debugging only, not shown to model)
"""

HUMANEVAL_PROBLEMS = [
    {
        "task_id": "HumanEval/0",
        "entry_point": "has_close_elements",
        "prompt": (
            'from typing import List\n\n\n'
            'def has_close_elements(numbers: List[float], threshold: float) -> bool:\n'
            '    """ Check if in given list of numbers, are any two numbers closer to each other than\n'
            '    given threshold.\n'
            '    >>> has_close_elements([1.0, 2.0, 3.0], 0.5)\n'
            '    False\n'
            '    >>> has_close_elements([1.0, 2.8, 3.0, 4.0, 5.0, 2.0], 0.3)\n'
            '    True\n'
            '    """\n'
        ),
        "test": (
            "\ndef check(candidate):\n"
            "    assert candidate([1.0, 2.0, 3.9, 4.0, 5.0, 2.2], 0.3) == True\n"
            "    assert candidate([1.0, 2.0, 3.9, 4.0, 5.0, 2.2], 0.05) == False\n"
            "    assert candidate([1.0, 2.0, 5.9, 4.0, 5.0], 0.95) == True\n"
            "    assert candidate([1.0, 2.0, 5.9, 4.0, 5.0], 0.8) == False\n"
            "    assert candidate([1.0, 2.0, 3.0, 4.0, 5.0, 2.0], 0.1) == True\n"
        ),
        "canonical_solution": (
            "    for idx, elem in enumerate(numbers):\n"
            "        for idx2 in range(idx + 1, len(numbers)):\n"
            "            if abs(elem - numbers[idx2]) < threshold:\n"
            "                return True\n"
            "    return False\n"
        ),
    },
    {
        "task_id": "HumanEval/1",
        "entry_point": "separate_paren_groups",
        "prompt": (
            'from typing import List\n\n\n'
            'def separate_paren_groups(paren_string: str) -> List[str]:\n'
            '    """ Input to this function is a string containing multiple groups of nested parentheses.\n'
            '    Separate those groups into separate strings and return the list of those.\n'
            '    Ignore any spaces in the input string.\n'
            '    >>> separate_paren_groups(\'( ) (( )) (( )( ))\')\n'
            "    ['()', '(())', '(()())']\n"
            '    """\n'
        ),
        "test": (
            "\ndef check(candidate):\n"
            "    assert candidate('(()()) ((())) () ((())()())') == [\n"
            "        '(()())', '((()))', '()', '((())()())'\n"
            "    ]\n"
            "    assert candidate('() (()) ((())) (((())))') == [\n"
            "        '()', '(())', '((()))', '(((())))'\n"
            "    ]\n"
            "    assert candidate('(()(())((())))') == ['(()(())((())))']\n"
        ),
        "canonical_solution": (
            "    paren_string = paren_string.replace(' ', '')\n"
            "    groups = []\n"
            "    current = ''\n"
            "    depth = 0\n"
            "    for c in paren_string:\n"
            "        current += c\n"
            "        if c == '(':\n"
            "            depth += 1\n"
            "        elif c == ')':\n"
            "            depth -= 1\n"
            "            if depth == 0:\n"
            "                groups.append(current)\n"
            "                current = ''\n"
            "    return groups\n"
        ),
    },
    {
        "task_id": "HumanEval/2",
        "entry_point": "truncate_number",
        "prompt": (
            'def truncate_number(number: float) -> float:\n'
            '    """ Given a positive floating point number, it can be decomposed into\n'
            '    and integer part (largest integer smaller than given number) and decimals\n'
            '    (leftover part always smaller than 1).\n'
            '    Return the decimal part of the number.\n'
            '    >>> truncate_number(3.5)\n'
            '    0.5\n'
            '    """\n'
        ),
        "test": (
            "\ndef check(candidate):\n"
            "    assert candidate(3.5) == 0.5\n"
            "    assert candidate(1.25) == 0.25\n"
            "    assert candidate(123.456) >= 0.455 and candidate(123.456) < 0.457\n"
        ),
        "canonical_solution": "    return number % 1.0\n",
    },
    {
        "task_id": "HumanEval/3",
        "entry_point": "below_zero",
        "prompt": (
            'from typing import List\n\n\n'
            'def below_zero(operations: List[int]) -> bool:\n'
            '    """ You are given a list of deposit and withdrawal operations on a bank account\n'
            '    that starts with zero balance. Your task is to detect if at any point the\n'
            '    balance of the account falls below zero.\n'
            '    >>> below_zero([1, 2, 3])\n'
            '    False\n'
            '    >>> below_zero([1, 2, -4, 5])\n'
            '    True\n'
            '    """\n'
        ),
        "test": (
            "\ndef check(candidate):\n"
            "    assert candidate([1, 2, 3]) == False\n"
            "    assert candidate([1, 2, -4, 5]) == True\n"
            "    assert candidate([1, -1]) == False\n"
            "    assert candidate([0, -1]) == True\n"
            "    assert candidate([]) == False\n"
        ),
        "canonical_solution": (
            "    balance = 0\n"
            "    for op in operations:\n"
            "        balance += op\n"
            "        if balance < 0:\n"
            "            return True\n"
            "    return False\n"
        ),
    },
    {
        "task_id": "HumanEval/4",
        "entry_point": "mean",
        "prompt": (
            'from typing import List\n\n\n'
            'def mean(a: List[float]) -> float:\n'
            '    """ Return the mean of the elements of the array a.\n'
            '    >>> mean([3, 2, 1])\n'
            '    2.0\n'
            '    """\n'
        ),
        "test": (
            "\ndef check(candidate):\n"
            "    import math\n"
            "    assert abs(candidate([3, 2, 1]) - 2.0) < 1e-9\n"
            "    assert abs(candidate([1, 2, 3]) - 2.0) < 1e-9\n"
            "    assert abs(candidate([-1, 1]) - 0.0) < 1e-9\n"
            "    assert abs(candidate([5]) - 5.0) < 1e-9\n"
        ),
        "canonical_solution": "    return sum(a) / len(a)\n",
    },
]