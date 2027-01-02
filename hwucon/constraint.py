"""SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
______________________________________________________________________________

PURPOSE: THE CONSTRAINTS OF A SPEC (README section 19, H-101): what a value of
         the right kind must fulfil besides.

    of a number   constraint   "> 0"   ">= 1, <= 65535"
    of a string   glob         "*.c"
                  regex        "[a-z]+[0-9]*"

    A LIST IS 'OR', for all three: [ "*.c", "*.h" ], [ "< 0", "> 100" ].

THE LANGUAGE OF 'constraint', whole:

    constraint = comparison { "," comparison }          all of them hold
    comparison = ( ">=" | "<=" | ">" | "<" ) number     a number as HWUCON
                                                        spells it
______________________________________________________________________________
"""
import re
from fnmatch import fnmatchcase

from .parser import _number

_COMPARISON_RE = re.compile(r"(>=|<=|>|<)[ \t]*([^ \t<>=].*)\Z")
_HOLDS_DB = {">":  lambda a, b: a > b,  "<":  lambda a, b: a < b,
             ">=": lambda a, b: a >= b, "<=": lambda a, b: a <= b}


def constraint_of(text):
    """
    RETURN: [0] tuple of (str, int | float), the comparisons of the constraint
                'text', each its operator and its number: ">= 1, <= 9" ->
                ((">=", 1), ("<=", 9)); None, where it is none.
            [1] str, why it is none; None, where it is one.
    """
    result = []
    for part in text.split(","):
        found  = _COMPARISON_RE.match(part.strip(" \t"))
        number = _number(found.group(2)) if found is not None else None
        if not isinstance(number, (int, float)):
            return None, "'%s' is no comparison => \">= 1\", \"> 0, < 1\"; " \
                         "the operators are >, <, >=, <=" % part.strip(" \t")
        result.append((found.group(1), number))
    if _empty_f(result): return None, "no number fulfils '%s'" % text
    return tuple(result), None


def _empty_f(comparison_list):
    """RETURN: bool, True where no number fulfils all of the comparisons."""
    low_list  = [(n, op == ">") for op, n in comparison_list if op[0] == ">"]
    high_list = [(n, op == "<") for op, n in comparison_list if op[0] == "<"]
    if not low_list or not high_list: return False
    low, low_out_f   = max(low_list)
    high, high_out_f = min(high_list, key=lambda pair: (pair[0], not pair[1]))
    return low > high or low == high and (low_out_f or high_out_f)


def number_fits(constraint_tuple, number):
    """RETURN: bool, True where the 'number' fulfils one of the constraints,
    each as 'constraint_of' gives it."""
    return any(all(_HOLDS_DB[op](number, bound) for op, bound in constraint)
               for constraint in constraint_tuple)


def regex_fault(text):
    """RETURN: str, why 'text' is no regular expression; None, it is one."""
    try: re.compile(text)
    except re.error as error: return "'%s' is no regular expression: %s" % (text, error)
    return None


def text_fits(glob_list, regex_list, text):
    """
    RETURN: bool, True where the whole 'text' fits one of the globs and one
                  of the regular expressions; a list that is None asks
                  nothing.

    A GLOB: '*' any characters, '?' one, '[abc]' one of them, '[!abc]' one
    that is none of them. Case counts on every system, and '/' is a character
    like any other.
    """
    return (glob_list  is None or any(fnmatchcase(text, each) for each in glob_list)) \
       and (regex_list is None or any(re.fullmatch(each, text) for each in regex_list))
