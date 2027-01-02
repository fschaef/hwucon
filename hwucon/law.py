"""SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
______________________________________________________________________________

PURPOSE: THE LAWS OF A SPEC (README section 19, H-95): what a value must
         fulfil besides being of its kind, in a text:

             1 < this <= 23 and this % 2 == 0
             regex(this, 'otto|fritz')
             this.low <= this.high
             this > 1 c                       with its unit ('units.py')

    law, why      = law_of(text)
    answer, why   = law.asked(value, key, function_db)

A law is read by Python's own parser, held against a list of what it may hold,
and answered by the walk below: nothing of it is ever run as Python. Nothing
is raised: what cannot be answered does not hold, and says why.

THREE ANSWERS: True, False, and UNSTATED -- a law that compares what the text
does not state has nothing to object to. 'and', 'or', 'not' carry it as one
expects: 'False and UNSTATED' is False, 'True and UNSTATED' is UNSTATED.

The words are those of hwut's constraints ('README-constraint_namespace.txt'
there), with 'regex', 'unique', 'stated', 'isupper', 'islower' and the members
of a section beside them.
______________________________________________________________________________
"""
import ast
import math
import operator
import re
import warnings
from fnmatch import fnmatchcase

from . import units


class _Unstated:
    """What the text does not state; one of it, UNSTATED."""
    def __repr__(self): return "UNSTATED"


UNSTATED = _Unstated()

CONSTANT_DB = {"true": True, "false": False, "null": None,
               "pi": math.pi, "e": math.e, "tau": math.tau,
               "inf": math.inf, "nan": math.nan}

METHOD_SET = frozenset((
    "startswith", "endswith", "lower", "upper", "strip", "lstrip", "rstrip",
    "count", "find", "replace", "split", "isdigit", "isalpha", "isalnum",
    "isspace", "isupper", "islower"))

EXPONENT_MAX  = 64       # as hwut's: '10 ** 10 ** 10' would never come back
FACTORIAL_MAX = 1000


def _regex(text, pattern):
    """RETURN: bool, True where the whole 'text' fits the regular expression."""
    return re.fullmatch(pattern, text) is not None


def _glob(text, pattern):
    """RETURN: bool, True where the whole 'text' fits the glob: '*' any
    characters, '?' one, '[abc]' one of them, '[!abc]' none of them. Case
    counts on every system, '/' is a character like any other."""
    return fnmatchcase(text, pattern)


def _unique(item_list):
    """RETURN: bool, True where no item of the list stands twice."""
    return all(item not in item_list[:i] for i, item in enumerate(item_list))


def _sum(item_list):
    """RETURN: number, the sum of the list; of an empty one a zero that goes
    with every unit."""
    return sum(item_list) if item_list else units.Nothing()


def _factorial(n):
    """RETURN: int, n!; raises ValueError beyond FACTORIAL_MAX."""
    if n > FACTORIAL_MAX: raise ValueError("factorial takes at most %i" % FACTORIAL_MAX)
    return math.factorial(n)


FUNCTION_DB = dict(
    {name: getattr(math, name) for name in (
        "sin", "cos", "tan", "asin", "acos", "atan", "atan2", "sinh", "cosh",
        "tanh", "exp", "log", "log2", "log10", "sqrt", "pow", "floor", "ceil",
        "trunc", "fabs", "fmod", "copysign", "degrees", "radians", "hypot",
        "gcd", "isfinite", "isinf", "isnan", "isclose")},
    factorial=_factorial, len=len, abs=abs, min=min, max=max, sum=_sum, int=int,
    float=float, str=str, bool=bool, round=round, ord=ord, chr=chr, all=all,
    any=any, sorted=sorted, glob=_glob, regex=_regex, unique=_unique, quantity=units.literal)
UNIT_BLIND_SET = frozenset(("len", "all", "any", "unique"))  # of a list, whatever
                                                             # its items are
STATED = "stated"        # answered here: it alone may be asked of UNSTATED

_BINARY_DB  = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
               ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
               ast.Mod: operator.mod, ast.Pow: operator.pow}
_COMPARE_DB = {ast.Lt: operator.lt, ast.LtE: operator.le, ast.Gt: operator.gt,
               ast.GtE: operator.ge, ast.Eq: operator.eq, ast.NotEq: operator.ne,
               ast.In:    lambda a, b: a in b,
               ast.NotIn: lambda a, b: a not in b}
_NODE_TUPLE = (ast.Expression, ast.BoolOp, ast.And, ast.Or, ast.UnaryOp, ast.Not,
               ast.USub, ast.UAdd, ast.BinOp, ast.Compare, ast.Call, ast.Attribute,
               ast.Subscript, ast.Tuple, ast.List, ast.Name, ast.Constant, ast.Load) \
              + tuple(_BINARY_DB) + tuple(_COMPARE_DB)
_ERROR_TUPLE = (TypeError, ValueError, ArithmeticError, LookupError, AttributeError,
                re.error)

_STRING_RE = re.compile(r"""'[^']*'|"[^"]*\"""")


def outside_strings(text):
    """RETURN: str, 'text' with every character that stands in quotes made
    'x', the quotes too: what is found in it stands outside of a string."""
    return _STRING_RE.sub(lambda match: "x" * len(match.group()), text)


def _tree_of(text):
    """RETURN: ast.Expression, the 'text' parsed; None, it does not parse. A
    string in it is meant as it stands: no backslash escapes anything."""
    text = " ".join(text.split("\n")).strip()
    if _prefixed_f(text): return None
    source = _STRING_RE.sub(lambda match: match.group().replace("\\", "\\\\"), text)
    try:
        with warnings.catch_warnings():            # '1in this' is a fault or none
            warnings.simplefilter("ignore")
            return ast.parse(source, mode="eval")
    except (SyntaxError, ValueError, RecursionError, MemoryError): return None


def _source(node):
    """RETURN: str, 'node' as its author wrote it."""
    return units.as_written(ast.unparse(node))


def _prefixed_f(text):
    """RETURN: bool, True where a letter stands right before a string, as in
    Python's r'...': a law has no such strings."""
    return any(match.start() and (text[match.start() - 1].isalnum()
                                  or text[match.start() - 1] == "_")
               for match in _STRING_RE.finditer(text))


class Law:
    """One law, read. Made by 'law_of'."""
    __slots__ = ("text", "_tree", "call_tuple", "member_tuple")

    def __init__(self, text, tree):
        self.text  = text
        self._tree = tree.body
        #  THE PROGRAM'S FUNCTIONS that it calls, each once.
        self.call_tuple   = tuple(dict.fromkeys(
            name for name in map(_called_name, ast.walk(tree))
            if name not in FUNCTION_DB and name not in (None, STATED)))
        #  THE MEMBERS OF 'this' that it names, as they come: ("low",),
        #  ("supply", "volt").
        self.member_tuple = _member_tuple(tree)

    def asked(self, this, key, function_db):
        """
        RETURN: [0] bool, whether the value 'this', which stands under 'key',
                    fulfils the law; UNSTATED, what it compares is not stated.
                [1] str, why not, in the words of a function of the program;
                    '', none said anything.
                [2] str, why the law cannot be answered; '', it is answered.
        """
        question = _Question(this, key, function_db)
        try: answer = question.truth(self._tree)
        except _ERROR_TUPLE as error: return False, "", str(error)
        return answer, question.reason if answer is False else "", ""

    def units_refused(self, sample):
        """RETURN: str, why the units in the law do not go together, whatever
        is stated: asked of 'sample', a value of the kind it is a law for;
        None, they do."""
        question = _Question(sample, "", _NOTHING_ASKED)
        for node in ast.walk(self._tree):
            if not isinstance(node, (ast.Compare, ast.BinOp, ast.Call)): continue
            try: question.value(node)
            except units.UnitError as error: return "'%s': %s" % (_source(node), error)
            except _ERROR_TUPLE: pass
        return None


class _NothingAsked:
    """In place of the program's functions: none is called, nothing known."""
    def __getitem__(self, name): return lambda *argument_list: UNSTATED


_NOTHING_ASKED = _NothingAsked()


def _called_name(node):
    """RETURN: str, the name of the function that 'node' calls; None, it calls
    none by name."""
    return node.func.id if isinstance(node, ast.Call) \
                           and isinstance(node.func, ast.Name) else None


def _member_tuple(tree):
    """RETURN: tuple of tuple of str, the paths behind 'this' in the 'tree',
    each once and whole: of 'this.supply.volt' not 'supply' too."""
    found = sorted((node.lineno, node.col_offset, _path_of(node))
                   for node in ast.walk(tree)
                   if isinstance(node, ast.Attribute) and node.attr not in METHOD_SET
                      and _path_of(node) is not None)
    path_list = list(dict.fromkeys(path for _, _, path in found))
    return tuple(path for path in path_list
                 if not any(other[:len(path)] == path and other != path
                            for other in path_list))


def _path_of(node):
    """RETURN: tuple of str, the names in 'this.supply.volt' behind 'this';
    None, 'node' is no such path."""
    path = []
    while isinstance(node, ast.Attribute):
        path.insert(0, node.attr)
        node = node.value
    return tuple(path) if isinstance(node, ast.Name) and node.id == "this" else None


def _said(value):
    """RETURN: str, 'value' as a law writes it."""
    return {None: "null", True: "true", False: "false"}[value] \
           if value is None or isinstance(value, bool) else repr(value)


def _compared(op, left, right):
    """RETURN: bool, whether 'left' and 'right' compare as 'op' says. Raises
    TypeError, in the same words on every Python, where they do not at all."""
    if units.quantity_f(left, right): return _quantities_compared(op, left, right)
    try: return _COMPARE_DB[type(op)](left, right)
    except TypeError:
        raise TypeError("%s and %s do not compare" % (_said(left), _said(right))) from None


def _quantities_compared(op, left, right):
    """RETURN: bool, as '_compared', where a quantity is among them."""
    if isinstance(op, (ast.In, ast.NotIn)) and isinstance(right, tuple):
        return any(units.same(left, each) for each in right) is isinstance(op, ast.In)
    if isinstance(left, tuple) or isinstance(right, tuple):
        if not isinstance(op, (ast.Eq, ast.NotEq)):
            raise TypeError("a list does not compare so")
        return units.same(left, right) is isinstance(op, ast.Eq)
    return _COMPARE_DB[type(op)](*units.aligned(left, right))


class _Question:
    """A law asked of one value."""
    def __init__(self, this, key, function_db):
        self.name_db     = dict(CONSTANT_DB, this=this, key=key)
        self.function_db = function_db
        self.reason      = ""

    def value(self, node):
        """RETURN: object, what 'node' comes to; UNSTATED, where what it is
        made of is not stated."""
        return _VALUE_DB[type(node)](self, node)

    def truth(self, node):
        """RETURN: bool, 'node' as an answer; UNSTATED. Raises TypeError, where
        it is none. A text from a function of the program is a 'no', and the
        reason."""
        value = self.value(node)
        if value is UNSTATED or isinstance(value, bool): return value
        if isinstance(value, str) and isinstance(node, ast.Call) \
           and isinstance(node.func, ast.Name) and node.func.id not in FUNCTION_DB:
            self.reason = value
            return False
        raise TypeError("'%s' is neither true nor false" % _source(node))

    def _constant(self, node): return node.value
    def _name(self, node):     return self.name_db[node.id]

    def _list(self, node):
        item_list = tuple(self.value(each) for each in node.elts)
        return UNSTATED if any(each is UNSTATED for each in item_list) else item_list

    def _bool(self, node):
        stop_f, result = isinstance(node.op, ast.Or), not isinstance(node.op, ast.Or)
        for each in node.values:
            answer = self.truth(each)
            if answer is stop_f:   return answer
            if answer is UNSTATED: result = UNSTATED
        return result

    def _unary(self, node):
        if isinstance(node.op, ast.Not):
            answer = self.truth(node.operand)
            return UNSTATED if answer is UNSTATED else not answer
        value = self.value(node.operand)
        if value is UNSTATED or isinstance(node.op, ast.UAdd): return value
        return units.negative(value) if units.quantity_f(value) else -value

    def _binary(self, node):
        left, right = self.value(node.left), self.value(node.right)
        if left is UNSTATED or right is UNSTATED: return UNSTATED
        if units.quantity_f(left, right): return self._calculated(node.op, left, right)
        if isinstance(node.op, ast.Pow) and abs(right) > EXPONENT_MAX:
            raise ValueError("an exponent is at most %i" % EXPONENT_MAX)
        if isinstance(node.op, (ast.Mult, ast.Mod)) \
           and not all(isinstance(each, (int, float)) for each in (left, right)):
            raise TypeError("'%s' calculates with something else than numbers"
                            % _source(node))
        return _BINARY_DB[type(node.op)](left, right)

    @staticmethod
    def _calculated(op, left, right):
        """RETURN: object, as '_binary', where one of both is a quantity."""
        if not isinstance(op, ast.Pow):
            return units.calculated(_BINARY_DB[type(op)], left, right)
        if not units.quantity_f(right) and abs(right) > EXPONENT_MAX:
            raise ValueError("an exponent is at most %i" % EXPONENT_MAX)
        return units.power(left, right)

    def _compare(self, node):
        left, result = self.value(node.left), True
        for op, each in zip(node.ops, node.comparators):
            right = self.value(each)
            if left is UNSTATED or right is UNSTATED: result = UNSTATED
            elif not _compared(op, left, right): return False
            left = right
        return result

    def _member(self, node):
        outer = self.value(node.value)
        if outer is UNSTATED: return UNSTATED
        if not hasattr(outer, "_place_db"):
            raise TypeError("'%s' has no '%s'" % (_source(node.value), node.attr))
        found = getattr(outer, node.attr)
        return UNSTATED if found is None and not outer._stated_f(node.attr) else found

    def _index(self, node):
        outer, index = self.value(node.value), self.value(node.slice)
        if outer is UNSTATED or index is UNSTATED: return UNSTATED
        try: return outer[index]
        except LookupError:
            raise LookupError("'%s' has no [%r]" % (_source(node.value), index)) \
                  from None

    def _call(self, node):
        argument_list = [self.value(each) for each in node.args]
        if isinstance(node.func, ast.Attribute):
            subject = self.value(node.func.value)
            if any(each is UNSTATED for each in [subject] + argument_list): return UNSTATED
            if not isinstance(subject, str):
                raise TypeError("'%s' is no string" % _source(node.func.value))
            return getattr(subject, node.func.attr)(*argument_list)
        name = node.func.id
        if name == STATED: return argument_list[0] is not UNSTATED
        if any(each is UNSTATED for each in argument_list): return UNSTATED
        function = FUNCTION_DB.get(name)
        if function is None:
            return self.function_db[name](*map(units.plain_number, argument_list))
        if units.quantity_f(*argument_list) and name not in UNIT_BLIND_SET:
            function = units.function_of(name)
        return function(*argument_list)


_VALUE_DB = {ast.Constant:  _Question._constant, ast.Name:    _Question._name,
             ast.Tuple:     _Question._list,     ast.List:    _Question._list,
             ast.BoolOp:    _Question._bool,     ast.UnaryOp: _Question._unary,
             ast.BinOp:     _Question._binary,   ast.Compare: _Question._compare,
             ast.Attribute: _Question._member,   ast.Subscript: _Question._index,
             ast.Call:      _Question._call}


# --- what a law may hold ----------------------------------------------------

def _call_refused(node):
    """RETURN: str, why the call 'node' is none of a law; None, it is one."""
    if node.keywords: return "a function takes its arguments without names"
    if isinstance(node.func, ast.Attribute):
        if node.func.attr in METHOD_SET: return None
        return "'.%s()' is nothing a string can be asked => %s" \
               % (node.func.attr, ", ".join(sorted(METHOD_SET)))
    name = _called_name(node)
    if name is None: return "a function is called by its name"
    if name in CONSTANT_DB or name in ("this", "key"): return "'%s' is no function" % name
    if name in (STATED, "quantity") and len(node.args) != 1:
        return "'%s' takes one argument" % name
    return _regex_refused(node.args[1]) if name == "regex" and len(node.args) == 2 else None


def _regex_refused(node):
    """RETURN: str, why the text that 'node' states is no regular expression;
    None, it is one, or known only when the law is asked."""
    if not isinstance(node, ast.Constant) or not isinstance(node.value, str): return None
    try: re.compile(node.value)
    except re.error as error:
        return "'%s' is no regular expression: %s" % (node.value, error)
    return None


def _node_refused(node, called_set):
    """RETURN: str, why 'node' has no place in a law; None, it has one.
    'called_set' the ids of the nodes that are called."""
    if not isinstance(node, _NODE_TUPLE):
        return "a law compares, calculates and calls, and nothing else"
    if isinstance(node, ast.Call): return _call_refused(node)
    if id(node) in called_set: return None
    if isinstance(node, ast.Name) \
       and node.id not in CONSTANT_DB and node.id not in ("this", "key"):
        return "'%s' is no name of a law => 'this', the value; 'key', its name; " \
               "a text stands in quotes" % node.id
    if isinstance(node, ast.Attribute) \
       and (node.attr.startswith("_") or node.attr in METHOD_SET):
        return "'.%s' is no member" % node.attr
    if isinstance(node, ast.Constant) \
       and not isinstance(node.value, (int, float, str)):
        return "'%s' is no value of a law" % _source(node)
    return None


def law_of(text):
    """
    RETURN: [0] Law, the one that 'text' states; None, it is none.
            [1] str, why it is none; None, it is one.
    """
    source, why = units.with_units(text)
    if source is None: return None, "'%s': %s" % (text, why)
    tree = _tree_of(source)
    if tree is None: return None, "'%s' is no law" % text
    called_set = {id(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call)}
    for node in ast.walk(tree):
        why = _node_refused(node, called_set)
        if why is not None: return None, "'%s': %s" % (text, why)
    if isinstance(tree.body, (ast.BinOp, ast.Tuple, ast.List)) \
       or isinstance(tree.body, ast.UnaryOp) and not isinstance(tree.body.op, ast.Not) \
       or isinstance(tree.body, ast.Constant):
        return None, "'%s' is neither true nor false" % text
    return Law(text, tree), None
