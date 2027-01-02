"""SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
______________________________________________________________________________

PURPOSE: WHAT A TEXT MAY HOLD IS SAID IN A TEXT (README section 19): a SPEC,
         itself HWUCON. It is the one source: the checks walk it, and the
         classes of what was read are made from it. Nothing is written to
         the disk.

    the spec, a text                     the text that is read
          |                                        |
      parse_spec                                 parse
          |                                        |
        Spec  ---------------------------------> walk
          |                                        |
      one class per section                  the faults, each at line:column,
                                             and the values as records

    spec, fault_list = parse_spec(text, "rig.spec.hwucon")
    rig,  fault_list = spec.parse(text, "rig.conf")
    rig.caps.timeout_sec                 the value; None where nothing is stated
    place_of(rig.caps, "timeout_sec")    where it stands; None as well

NOTHING IS RAISED for what a text holds, a spec's or another's: a fault is a
value. ABSENCE IS 'None' and stays it: a spec knows no default -- who uses
the value holds that.

WHAT NO SPEC CAN SAY -- that a file stands, that an expression compiles -- is
a 'check: "<name>"': a function that the caller hands in with 'check_db'. It
answers the value to keep and why it is refused:

    def file_stands(value, place):
        if os.path.isfile(value): return value, None
        return None, "'%s': no such file" % value

THE SPEC OF A SPEC is 'spec.hwucon', beside this file. A spec is checked
against it by the walk that checks everything else.
______________________________________________________________________________
"""
import keyword
import os
import re
from dataclasses import dataclass, field, make_dataclass
from enum        import Enum, auto

from .       import plain
from .constraint import constraint_of, number_fits, regex_fault, text_fits
from .parser import (Entry, ListNode, ObjectNode, ParseFault, Position,
                     ScalarNode, key_place, key_text, parse, path_written)

SPEC_OF_A_SPEC = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                              "spec.hwucon")


class E_SpecFault(Enum):
    VOCABULARY = auto()    # a name that may not stand there, or is missing
    TYPE       = auto()    # a value that is not what the spec says


@dataclass(frozen=True, slots=True)
class SpecFault(ParseFault):
    """One fault of a text against its spec: a ParseFault of the kinds
    'E_SpecFault', with the path of what it is about -- ("hosts", "alpha",
    "port") -- and the place of its key."""
    path:         tuple    = ()
    key_position: Position = None


@dataclass(frozen=True, slots=True)
class Place:
    """Where a check is asked: the value stands at 'position', its key at
    'key_position'. 'node' is the value's node in the tree of 'parse'."""
    file:         str
    path:         tuple            # of str: ("hosts", "alpha", "port")
    said:         str              # how faults name it: "'hosts.alpha.port'"
    position:     Position
    key_position: Position
    node:         object

    def fault(self, message, position=None, kind=E_SpecFault.TYPE):
        """RETURN: SpecFault, 'message' at this place, or at 'position': what
        a check answers where it has more than one thing to say."""
        return SpecFault(kind, self.file, position or self.position, message,
                         self.path, self.key_position)


def place_of(record, key=None, name=None):
    """
    RETURN: Position, where 'key' (as the text spells it) of the 'record' is
                      stated; without a key, where the record itself is;
                      with a 'name', where that one of the names under 'key'
                      is.
            None,     it is not stated.
    """
    return record._place_db.get(key if name is None else (key, name))


# --- what a spec holds, read ------------------------------------------------

@dataclass(slots=True)
class _Value:
    """A name of the data that holds a value: what its words say."""
    word_db:   dict                # word -> plain value
    of_f:      bool                # 'kind: [ ... ]': a list of what 'kind' says
    kind_word: str                 # "integer", or the rule that it is: "port"
    entry:     Entry               # where it stands in the spec
    #  WHAT 'kind_word' COMES TO, once every rule is known:
    base:      object = None       # _Value, the rule; None, a kind of its own
    kind:      str    = None       # "string", "integer", ... at the bottom
    list_f:    bool   = False      # a list, by its own '[ ]' or its rule's
    constraint_tuple: tuple = None # 'constraint', as 'constraint_of' gives it,
                                   # one per item; None: none is stated


@dataclass(slots=True)
class _Section:
    """A name of the data that holds names."""
    place_text: str                # where it stands in the spec: 'rule.caps'
    word_db:    dict
    member_db:  dict               # name -> _Value | _Section, its own
    free:       tuple | None       # ('<host>', _Value | _Section), its own
    rule_tuple: tuple = ()         # of _Section, those it uses
    all_db:     dict  = None       # name -> member, with those of its rules
    all_free:   tuple = None
    record:     type  = None       # the class of what is read here; None: a
                                   # section of free names alone is a dict


#  THE WORDS THAT A SECTION TAKES FROM ITS RULE where it does not say them
#  itself; the others belong to the place and stand there.
_RULE_WORD_TUPLE  = ("short_for", "list_of_names", "said", "unknown", "check",
                     "text", "doc")
_PLACE_WORD_TUPLE = ("required", "missing", "needs", "gone", "name_glob",
                     "name_regex")
#  WHICH WORDS SAY SOMETHING OF A VALUE, and which of a section, alone.
_VALUE_WORD_TUPLE = ("kind", "or", "one_of", "constraint", "glob",
                     "regex", "not_empty", "length", "once")
_SECTION_WORD_TUPLE = ("use", "short_for", "list_of_names", "said", "unknown")
_LIST_WORD_TUPLE    = ("length", "once")
_NUMBER_KIND_TUPLE  = ("integer", "float", "number")
_ONE_PLACE          = "one place => state it where the name stands"
_ABSENT = object()                 # no value: a fault stands for it

_FREE_RE = re.compile(r"<[^<>]+>\Z")


def _word(section, word):
    """RETURN: object, what 'section' says with 'word', or the first of its
    rules that does, where it is a word a rule gives; None, where none."""
    if word in section.word_db: return section.word_db[word]
    if word not in _RULE_WORD_TUPLE: return None
    return next((found for found in (_word(rule, word)
                                     for rule in section.rule_tuple)
                 if found is not None), None)


def _rule_section(section):
    """RETURN: _Section, the rule that 'section' is, where it uses one and
    states no name of its own; else 'section'."""
    while len(section.rule_tuple) == 1 and not section.member_db \
          and section.free is None:
        section = section.rule_tuple[0]
    return section


# --- a value, in words ------------------------------------------------------

_KIND_TEXT_DB = {"string":  ("a string", "strings"),
                 "integer": ("an integer", "integers"),
                 "float":   ("a number", "numbers"),
                 "number":  ("a number", "numbers"),
                 "boolean": ("true or false", "of true or false"),
                 "any":     ("a value", "values")}


def _shown(value):
    """RETURN: str, a plain value as a text states it: '"ssh"', '12', 'null';
    what holds more than a scalar by its kind alone."""
    if isinstance(value, dict):          return "a section"
    if isinstance(value, (list, tuple)): return "a list" if value else "[ ]"
    if value is None:                    return "null"
    if isinstance(value, bool):          return "true" if value else "false"
    if isinstance(value, str):
        text = key_text(value)
        return text if text.startswith('"') else '"%s"' % text
    return str(value)


def _constraint_text(word_db, prefix=""):
    """RETURN: list[str], the constraints that the words state, each as it is
    written: '>= 1, <= 9', 'glob "*.c" or "*.h"'; 'prefix' that of the words
    that constrain a name, 'name_'."""
    result = []
    if "constraint" in word_db and not prefix: result.append(" or ".join(word_db["constraint"]))
    for word in ("glob", "regex"):
        if prefix + word in word_db:
            result.append("%s %s" % (word, " or ".join(
                                 _shown(each) for each in word_db[prefix + word])))
    return result


def _whole_list(value):
    """RETURN: list of _Value, 'value' and the rules that it is, as a whole:
    those behind a '[ ]' say something of an item and are not among them."""
    result = [value]
    while value.base is not None and not value.of_f:
        value = value.base
        result.append(value)
    return result


def _whole_or(value):
    """RETURN: list, the plain values admitted beside the kind, those of its
    rules too -- up to one that names with 'one_of' all there are."""
    result = []
    for each in _whole_list(value):
        result += each.word_db.get("or", ())
        if "one_of" in each.word_db: break
    return result


def _check_list(value):
    """RETURN: list of str, the checks that 'value' is asked as a whole: those
    of its rules first."""
    return [each.word_db["check"] for each in reversed(_whole_list(value))
            if "check" in each.word_db]


def _text_of(value, item_f):
    """RETURN: str, the spec's own text for a wrong 'value' -- where 'item_f',
    for a wrong item, which the rule behind a '[ ]' may state --; None, where
    there is none."""
    while value is not None:
        if "text" in value.word_db: return value.word_db["text"]
        if value.of_f and not item_f: return None
        value = value.base
    return None


def _kind_text(value, named_f):
    """RETURN: str, the kind of 'value' with its '[ ]', 'one_of' and 'length',
    as '_what' takes it: 'an integer', 'a list of 2 strings'."""
    one_of, number = value.word_db.get("one_of"), value.word_db.get("length")
    one, many      = _KIND_TEXT_DB[value.kind]
    if value.base is not None:
        one, many = "as '%s'" % value.kind_word if named_f else _what(value.base), None
    if one_of is not None:
        one, many = "one of: %s" % ", ".join(_shown(v) for v in one_of), None
    comma = "" if many else ","
    if value.of_f or value.list_f and one_of is not None:
        if number is None: return "%s%s or a list of them" % (one, comma)
        return "a list of %s %s" % (number, many) if many else \
               "a list of %s, each %s" % (number, one)
    return one if number is None else "%s, %s of them" % (one, number)


def _what(value, named_f=False):
    """RETURN: str, what the _Value 'value' admits, whole: 'an integer, >= 1,
    <= 65535', 'a list of 2 strings', 'one of: "ssh", "serial"'; where
    'named_f', the rule that it is by its name: "as 'port'"."""
    word_db   = value.word_db
    part_list = [_kind_text(value, named_f)] + _constraint_text(word_db)
    if word_db.get("not_empty"): part_list.append("not empty")
    if word_db.get("once"):      part_list.append("each once")
    text = ", ".join(part_list)
    if "or" in word_db:
        text += ", or %s" % " or ".join(_shown(v) for v in word_db["or"])
    return text


def _of_kind(kind, value):
    """RETURN: object, the plain 'value' where it is of the 'kind' -- as a
    float where that is asked and an integer stands --; _ABSENT, else."""
    if kind == "any":     return value
    if kind == "string":  return value if isinstance(value, str) else _ABSENT
    if kind == "boolean": return value if isinstance(value, bool) else _ABSENT
    if isinstance(value, bool): return _ABSENT
    if kind == "integer": return value if isinstance(value, int) else _ABSENT
    if not isinstance(value, (int, float)): return _ABSENT
    return float(value) if kind == "float" else value


def _among(value, admitted_tuple):
    """RETURN: bool, True where the plain 'value' is one of them: same kind,
    same value."""
    return any(plain.same(value, each) for each in admitted_tuple)


def _item(value, item):
    """RETURN: object, the plain 'item' as the _Value 'value' takes it: one
    value, or one item of its list; _ABSENT, where it does not."""
    base = value.base
    if base is None: item = _of_kind(value.kind, item)
    elif value.of_f and _among(item, _whole_or(base)): return item
    else: item = _item(base, item)
    return item if item is not _ABSENT and _own_fits(value, item) else _ABSENT


def _own_fits(value, item):
    """RETURN: bool, True where the 'item', of the kind of 'value', is what
    the words beside that kind ask for."""
    word_db = value.word_db
    if "one_of" in word_db and not _among(item, word_db["one_of"]): return False
    if value.constraint_tuple is not None \
       and not number_fits(value.constraint_tuple, item): return False
    if not isinstance(item, str): return True
    return text_fits(word_db.get("glob"), word_db.get("regex"), item) \
       and not (word_db.get("not_empty") and not item.strip())


def _number_fits(value, number):
    """RETURN: bool, True where a list of so many items is what 'value' and
    its rules ask for."""
    return all(each.word_db.get("length", number) == number
               and not (each.word_db.get("not_empty") and not number)
               for each in _whole_list(value))


# --- the walk ---------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class _At:
    """Where the walk stands: the path, the free names met on the way, and
    how faults name the section ('said') with the path below it."""
    path:   tuple = ()
    free_db: tuple = ()            # of ('<host>', "alpha")
    said:   str   = ""
    below:  tuple = ()

    def filled(self, text, **more):
        """RETURN: str, 'text' with '<host>' and '<key>' put in."""
        for name, word in self.free_db + tuple(("<%s>" % k, v)
                                               for k, v in more.items()):
            text = text.replace(name, str(word))
        return text

    def inner(self, key, free=None):
        """RETURN: _At, one name further in; 'free' the '<name>' it is."""
        more = () if free is None else ((free, key),)
        return _At(self.path + (key,), self.free_db + more, self.said,
                   self.below + (key,))

    def named(self, said):
        """RETURN: _At, the same, where the section has a name of its own."""
        return _At(self.path, self.free_db, self.filled(said), ())

    def text(self):
        """RETURN: str, how a fault names this place: "'caps.timeout_sec'",
        "host 'alpha': 'port'"; '' at the outermost level."""
        below = "'%s'" % ".".join(key_text(k) for k in self.below) \
                if self.below else ""
        return ": ".join(part for part in (self.said, below) if part)

    def prefix(self):
        """RETURN: str, "host 'alpha': ", before a text of the spec."""
        return "%s: " % self.said if self.said else ""


class _Walk:
    """One text held against a spec: the faults in 'fault_list'."""
    def __init__(self, file, check_db, passed_set=()):
        self.file       = file
        self.check_db   = check_db
        #  WORDS LET PASS without a look, where they hold no object: the
        #  caller's own, in a spec.
        self.passed_set = frozenset(passed_set)
        self.fault_list = []

    def _fault(self, kind, position, message, at, entry):
        """RETURN: _ABSENT. The fault is noted."""
        self.fault_list.append(SpecFault(
            kind, self.file, position, message, at.path,
            None if entry is None else entry.key_position))
        return _ABSENT

    def named(self, member, entry, at):
        """RETURN: object, what the 'entry' holds, read as 'member' says it;
        _ABSENT, where it does not hold that: a fault."""
        gone = member.word_db.get("gone")
        if gone is not None:
            return self._fault(E_SpecFault.VOCABULARY, entry.key_position,
                               at.prefix() + at.filled(gone, key=entry.key),
                               at, entry)
        before = len(self.fault_list)
        if isinstance(member, _Value): result = self._value(member, entry, at)
        else:                          result = self._section(member, entry, at)
        if result is _ABSENT: return _ABSENT
        #  WHAT HAS A FAULT IN IT IS ASKED NO FURTHER: a check of a section
        #  would take for absent what was only refused.
        if len(self.fault_list) != before: return result
        return self._checked(member, entry, at, result)

    def _checked(self, member, entry, at, value):
        """RETURN: object, 'value' as the program's own checks leave it;
        'value', where the spec names none; _ABSENT, where it is refused."""
        if isinstance(member, _Value): name_list = _check_list(member)
        else: name_list = [name for name in [_word(member, "check")] if name is not None]
        return self._asked(name_list, entry, at, entry.node, value)

    def _asked(self, name_list, entry, at, node, value):
        """RETURN: object, as '_checked', for the 'value' that stands at
        'node' -- what 'entry' holds, or an item of it."""
        place = Place(self.file, at.path, at.text(), node.position,
                      entry.key_position, node)
        for name in name_list:
            value, why = self.check_db[name](value, place)
            if not why: continue
            for each in [why] if isinstance(why, (str, SpecFault)) else why:
                self.fault_list.append(place.fault(each) if isinstance(each, str)
                                       else each)
            return _ABSENT
        return value

    def _wrong(self, text, entry, at, node, usual, around=None):
        """RETURN: _ABSENT. The fault of a wrong value: 'text', the spec's
        own, where it is not None, else 'usual'. 'around', of a section: the
        _At it stands in, whose name goes before the text; its own it says
        itself."""
        if text is not None:
            usual = (around or at).prefix() + at.filled(
                        text, key=entry.key, value=_shown(plain._plain(node)))
        return self._fault(E_SpecFault.TYPE, node.position, usual, at, entry)

    def _value(self, value, entry, at):
        """RETURN: object, the value of 'entry'; _ABSENT, a fault."""
        node   = entry.node
        stated = plain._plain(node)
        if _among(stated, _whole_or(value)):
            return tuple(stated) if isinstance(stated, list) else stated
        if value.list_f: return self._items(value, entry, at)
        found = _item(value, stated)
        if found is not _ABSENT: return found
        return self._refused(value, entry, at, node)

    def _items(self, value, entry, at):
        """RETURN: tuple, the list that 'entry' holds -- one value alone is a
        list of one --; _ABSENT, a fault: one item, or the list, is not what
        the _Value 'value' admits."""
        node       = entry.node
        whole_list = _whole_list(value)
        item_rule  = whole_list[-1].base             # what each item is, a rule
        check_list = [] if item_rule is None else _check_list(item_rule)
        once_f     = any(each.word_db.get("once") for each in whole_list)
        item_list  = []
        for each in node.item_list if isinstance(node, ListNode) else [node]:
            found = _item(value, plain._plain(each))
            if found is _ABSENT: return self._refused(value, entry, at, each)
            if once_f and _among(found, item_list):
                return self._refused(value, entry, at, each,
                                     "; %s stands twice" % _shown(found))
            item_list.append(self._asked(check_list, entry, at, each, found))
        if any(each is _ABSENT for each in item_list): return _ABSENT
        if _number_fits(value, len(item_list)): return tuple(item_list)
        return self._refused(value, entry, at, node, ", not of %i" % len(item_list)
                             if item_list else None, False)

    def _refused(self, value, entry, at, node, more=None, item_f=True):
        """RETURN: _ABSENT. 'node' is not what the _Value 'value' admits;
        'item_f' False: it is the list as a whole that does not fit."""
        if more is None: more = ", not %s" % _shown(plain._plain(node))
        return self._wrong(_text_of(value, item_f), entry, at, node,
                           "%s is %s%s" % (at.text(), _what(value), more))

    def _section(self, section, entry, at):
        """RETURN: object, the section 'entry' read: a record of its class,
        or a dict where it holds free names alone; _ABSENT, a fault."""
        around, said = at, _word(section, "said")
        if said is not None: at = at.named(said)
        node, short = entry.node, _word(section, "short_for")
        if isinstance(node, ListNode) and _word(section, "list_of_names"):
            node = self._listed(section, entry, at, around)
        elif short is not None and not isinstance(node, ObjectNode):
            node = ObjectNode(node.position,
                              [Entry(short, entry.key_position, node)])
        if not isinstance(node, ObjectNode):
            return self._wrong(_word(section, "text"), entry, at, node,
                               "%s is a section: %s { ... }"
                               % (at.text(), key_text(entry.key)), around)
        return self.body(section, node, at, entry)

    def _listed(self, section, entry, at, around):
        """RETURN: ObjectNode, one empty section per name of the list that
        'entry' holds; a fault for what is no name or stands twice."""
        result = ObjectNode(entry.node.position)
        for item in entry.node.item_list:
            name = item.value if isinstance(item, ScalarNode) else None
            if not isinstance(name, str) or not name:
                self._wrong(_word(section, "text"), entry, at, item, "%s is a list of names, "
                            "not %s" % (at.text(), _shown(plain._plain(item))), around)
            elif result.get(name) is not None:
                self._wrong(_word(section, "text"), entry, at, item,
                            "%s: %s stands twice" % (at.text(), _shown(name)), around)
            else:
                result.entry_list.append(
                    Entry(name, item.position, ObjectNode(item.position)))
        return result

    def body(self, section, node, at, entry=None):
        """RETURN: object, as '_section', for the object 'node' that stands
        there; 'entry' what holds it, None: it is the document."""
        value_db, free_db = {}, {}
        place_db = {None: node.position if entry is None else key_place(entry)}
        for inner in node.entry_list:
            member, free = self._member_of(section, inner)
            deeper       = at.inner(inner.key, free)
            if member is None:
                self._unknown(section, inner, at, deeper, entry)
            elif free is None:
                place_db[inner.key] = key_place(inner)
                found = self.named(member, inner, deeper)
                if found is not _ABSENT: value_db[inner.key] = found
            elif self._name_fits(member, inner, deeper):
                place_db[free, inner.key] = key_place(inner)
                found = self.named(member, inner, deeper)
                if found is not _ABSENT: free_db[inner.key] = found
        self._owed(section, node, at, entry)
        return self._made(section, value_db, free_db, place_db)

    @staticmethod
    def _made(section, value_db, free_db, place_db):
        """RETURN: object, the values in the class of the 'section'; where it
        has none -- free names alone -- 'free_db' itself."""
        record = _rule_section(section).record
        if record is None: return free_db
        field_db = {_field_name(key): value for key, value in value_db.items()}
        if section.all_free is not None:
            free = section.all_free[0]
            field_db[_field_name(free)] = free_db
            place_db = {(_bare(key[0]), key[1]) if isinstance(key, tuple)
                        else key: value for key, value in place_db.items()}
        return record(_place_db=place_db, **field_db)

    def _member_of(self, section, entry):
        """
        RETURN: [0] _Value | _Section, what 'entry' is; None, the section
                    admits no such name.
                [1] str, the free name it is, '<host>'; None, a stated one.

        A STATED NAME GOES BEFORE THE FREE ONE -- but where it is a value,
        the free one a section, and an object stands there, it is the free
        one: that is what parts a spec's words from the names it describes.
        And the other way round: a value under an unknown name is then no
        section gone wrong, but one more value that nobody knows.
        """
        member, free = section.all_db.get(entry.key), section.all_free
        if member is not None:
            if free is not None and isinstance(member, _Value) \
               and isinstance(free[1], _Section) \
               and isinstance(entry.node, ObjectNode):
                return free[1], free[0]
            return member, None
        if free is None: return None, None
        if isinstance(free[1], _Section) and _value_f(free[1], entry.node) \
           and any(isinstance(each, _Value) for each in section.all_db.values()):
            return None, None
        return free[1], free[0]

    def _name_fits(self, member, entry, at):
        """RETURN: bool, True where the free name of 'entry' has the form that
        the spec asks for; False, a fault."""
        word_db = member.word_db
        if text_fits(word_db.get("name_glob"), word_db.get("name_regex"),
                     entry.key): return True
        self._fault(E_SpecFault.VOCABULARY, entry.key_position,
                    "%s: a name here fits %s"
                    % (at.text(), ", ".join(_constraint_text(word_db, "name_"))),
                    at, entry)
        return False

    def _unknown(self, section, entry, at, deeper, outer):
        """RETURN: None. The fault of a name that the 'section' does not
        admit -- or none, where it is one let pass."""
        if entry.key in self.passed_set \
           and not isinstance(entry.node, ObjectNode): return
        name_list = [key_text(name) for name, member in section.all_db.items()
                     if "gone" not in member.word_db]
        if section.all_free is not None: name_list.append(section.all_free[0])
        keys   = ", ".join(name_list) or "nothing"
        text   = _word(section, "unknown")
        usual  = "%s is no key => %s" % (deeper.text(), keys) if text is None \
                 else at.prefix() + at.filled(text, key=entry.key, keys=keys)
        whole  = None if outer is None else path_written(outer)
        if whole is not None and entry.key_position == outer.key_position:
            usual += "; '%s' is read as a path => one key stands in quotes: " \
                     "\"%s\"" % (whole, whole)
        self._fault(E_SpecFault.VOCABULARY, entry.key_position, usual,
                    deeper, entry)

    def _owed(self, section, node, at, entry):
        """RETURN: None. A fault per name that must stand in 'node' and does
        not: it is required, or a name that stands there needs it."""
        position = node.position if entry is None else entry.key_position
        for key, member in section.all_db.items():
            if node.get(key) is not None:
                self._needs(section, member, key, node, at)
            elif member.word_db.get("required"):
                self._fault(E_SpecFault.VOCABULARY, position, self._missing(
                    key, member, at, "states no '%s'" % key), at, entry)

    def _needs(self, section, member, key, node, at):
        """RETURN: None. A fault per name that 'key' needs beside it and that
        'node' does not state."""
        for other in member.word_db.get("needs", ()):
            if node.get(other) is not None: continue
            stated = node.get(key)
            self._fault(E_SpecFault.VOCABULARY, stated.key_position, self._missing(
                other, section.all_db[other], at,
                "states '%s' and no '%s'" % (key, other)), at, stated)

    @staticmethod
    def _missing(key, member, at, usual):
        """RETURN: str, the fault of the name 'key' that is not stated: the
        spec's own text, where it states one, else 'usual' and what to
        write."""
        text = member.word_db.get("missing")
        if text is not None: return at.prefix() + at.filled(text, key=key)
        return "%s%s => %s" % (at.text() and at.text() + " ", usual,
                               _said_of(key, member))


def _value_f(section, node):
    """RETURN: bool, True where 'node' is a value, and the 'section' reads no
    such value as its short form."""
    if isinstance(node, ObjectNode): return False
    if isinstance(node, ListNode) and _word(section, "list_of_names"): return False
    return _word(section, "short_for") is None


def _said_of(key, member):
    """RETURN: str, what to write for the missing 'key': "port: an integer, 1
    to 65535", 'caps { ... }'."""
    if isinstance(member, _Value): return "%s: %s" % (key_text(key), _what(member))
    return "%s { ... }" % key_text(key)


# --- the classes ------------------------------------------------------------

def _bare(name):
    """RETURN: str, the name in '<host>': 'host'."""
    return name[1:-1] if _FREE_RE.match(name) else name


def _field_name(key):
    """RETURN: str, the field of a record that holds 'key': what no Python
    name may hold is '_', a word of Python gets one behind it --
    'language-setup' -> language_setup, 'from' -> from_, '<host>' -> host."""
    name = re.sub(r"\W", "_", _bare(key))
    if not name or name[0].isdigit() or name.startswith("_"): name = "x" + name
    return name + "_" if keyword.iskeyword(name) else name


def _class_name(place_text):
    """RETURN: str, the class of the section at 'place_text': 'rule.
    test-parameters' -> TestParameters, 'spec.hosts.<host>' -> Host."""
    last = _field_name(place_text.rpartition(".")[2])
    return "".join(word[:1].upper() + word[1:] for word in last.split("_")) \
           or "Document"


def _type_of(member):
    """RETURN: object, the annotation of the field that holds 'member'."""
    if isinstance(member, _Section):
        return (_rule_section(member).record or dict) | None
    kind = {"string": str, "integer": int, "float": float, "boolean": bool,
            "number": int | float, "any": object}[member.kind]
    return tuple[kind, ...] | None if member.list_f else kind | None


def _entered(section, base_db):
    """RETURN: None. 'section' knows the class of what is read in it, its
    bases those that 'base_db' names for its place."""
    if not section.all_db and section.all_free is not None: return
    field_list = [(_field_name(key), _type_of(member), None)
                  for key, member in section.all_db.items()
                  if "gone" not in member.word_db]
    if section.all_free is not None:
        field_list.append((_field_name(section.all_free[0]), dict | None, None))
    field_list.append(("_place_db", dict,
                       field(default=None, repr=False, compare=False)))
    base = base_db.get(section.place_text, ())
    section.record = make_dataclass(
        "Document" if section.place_text == "spec"
        else _class_name(section.place_text), field_list,
        bases=base if isinstance(base, tuple) else (base,),
        frozen=True, slots=True, module=__name__)


# --- a spec, read -----------------------------------------------------------

class _Reader:
    """Makes a Spec out of the tree of one: what the spec of a spec cannot
    say is a fault of this reader -- a rule that is not there, an expression
    that does not compile."""
    def __init__(self, file, check_db, own_tuple=()):
        self.file, self.check_db = file, check_db
        self.own_tuple    = own_tuple
        self.fault_list   = []
        self.rule_db      = {}     # name -> _Section | _Value
        self.section_list = []     # of (_Section, its Entry), inner ones first
        self.value_list   = []     # of _Value
        self.check_list   = []     # of str, in the order of the spec
        self.own_db       = {}     # the program's words: word -> {place: value}

    def fault(self, entry, message, kind=E_SpecFault.TYPE):
        """RETURN: None. The fault stands at the key of 'entry', one of its
        value's kind at the value."""
        position = entry.node.position if entry.key == "kind" \
                   and not isinstance(entry.node, ObjectNode) else entry.key_position
        self.fault_list.append(SpecFault(kind, self.file, position,
                                         message, (), entry.key_position))

    def spec(self, document, base_db):
        """RETURN: Spec, what 'document' describes; None, where a fault
        stands in 'fault_list'."""
        rule = document.get("rule")
        for entry in rule.node.entry_list if rule is not None else ():
            self.rule_db[entry.key] = self._member(entry, "rule")
        root = self._member(document.get("spec"), "")
        for section, entry in self.section_list: self._used(section, entry)
        for value in self.value_list: self._resolved(value)
        for value in self.value_list: self._value_checked(value)
        if self.fault_list: return None
        for section, entry in self.section_list: self._joined(section, entry)
        for section, entry in self.section_list: self._names_checked(section, entry)
        if self.fault_list: return None
        return Spec(root, dict(self.rule_db), self.check_db,
                    tuple(dict.fromkeys(self.check_list)),
                    self._class_db(base_db), self.own_db)

    def _class_db(self, base_db):
        """RETURN: dict, place of a section -> the class of its records, as
        'parse_spec' takes the 'base_db'.
        RAISES: KeyError, it names a place where no section is."""
        section_db = {section.place_text: section
                      for section, _ in self.section_list}
        for name in base_db:
            if name not in section_db:
                raise KeyError("'base_db' names '%s', no section of '%s'"
                               % (name, self.file))
        for section in section_db.values():
            if _rule_section(section) is section and "gone" not in section.word_db:
                _entered(section, base_db)
        return {place: section.record for place, section in section_db.items()
                if section.record is not None}

    def _member(self, entry, outer):
        """RETURN: _Value | _Section, what the 'entry' of a spec describes."""
        place_text = "%s.%s" % (outer, entry.key) if outer else entry.key
        word_db    = self._words(entry.node)
        name_list  = [inner for inner in entry.node.entry_list
                      if isinstance(inner.node, ObjectNode)]
        if "check" in word_db: self._check_named(entry, word_db["check"])
        for word in self.own_tuple:
            if word in word_db:
                self.own_db.setdefault(word, {})[place_text] = word_db[word]
        if not _FREE_RE.match(entry.key):
            self._misplaced(entry, ("name_glob", "name_regex"),
                            "a name that the author chooses, '<name>'")
        if "kind" in word_db and outer:
            return self._value(entry, word_db, name_list, outer)
        return self._section(entry, word_db, name_list, place_text, outer)

    @staticmethod
    def _words(node):
        """RETURN: dict, word -> what it says, plain, of the entry of a spec
        that holds 'node'; a list where the word takes several."""
        word_db = {inner.key: plain._plain(inner.node) for inner in node.entry_list
                   if not isinstance(inner.node, ObjectNode)}
        for word in ("or", "one_of", "needs", "use", "constraint", "glob", "regex",
                     "name_glob", "name_regex"):
            if word in word_db and not isinstance(word_db[word], list):
                word_db[word] = [word_db[word]]
        return word_db

    def _check_named(self, entry, name):
        """RETURN: None. A fault, where the caller hands in no check 'name'."""
        self.check_list.append(name)
        if name not in self.check_db:
            self.fault(entry.node.get("check"),
                       "'%s': no such check was handed in => %s"
                       % (name, ", ".join(sorted(self.check_db)) or "none was"),
                       E_SpecFault.VOCABULARY)

    def _value(self, entry, word_db, name_list, outer):
        """RETURN: _Value, the one the words of 'entry' describe; what its kind
        comes to is seen once every rule is read ('_resolved')."""
        kind  = word_db["kind"]
        of_f  = isinstance(kind, list)
        value = _Value(word_db, of_f, kind[0] if of_f else kind, entry)
        for inner in name_list:
            self.fault(inner, "'%s' stands in a value, '%s' states 'kind' => a "
                       "section has names, a value has 'kind'"
                       % (inner.key, entry.key), E_SpecFault.VOCABULARY)
        self._misplaced(entry, _SECTION_WORD_TUPLE, "a section, not of a value")
        if outer == "rule":
            self._misplaced(entry, _PLACE_WORD_TUPLE, _ONE_PLACE)
            if entry.key in _KIND_TEXT_DB:
                self.fault(entry, "'%s' is a kind of its own => another name for "
                           "the rule" % entry.key, E_SpecFault.VOCABULARY)
        self.value_list.append(value)
        return value

    def _resolved(self, value, open_tuple=()):
        """RETURN: None. 'value' knows its rule and the kind at the bottom; a
        fault, where its kind is none, or comes back to itself."""
        if value.kind is not None: return
        word = value.kind_word
        rule = None if word in _KIND_TEXT_DB else self.rule_db.get(word)
        if isinstance(rule, _Value) and not any(value is each for each in open_tuple):
            self._resolved(rule, open_tuple + (value,))
            if value.kind is not None: return          # it came back to itself
            if value.of_f and rule.list_f:
                self.fault(value.entry.node.get("kind"), "'%s' is a list already: "
                           "a list of lists is no kind" % word)
            value.base, value.kind = rule, rule.kind
            value.list_f = value.of_f or rule.list_f
            return
        value.kind, value.list_f = "any", value.of_f
        if word in _KIND_TEXT_DB: value.kind = word
        else: self.fault(value.entry.node.get("kind"), self._no_kind(value, rule))

    def _no_kind(self, value, rule):
        """RETURN: str, why the word of 'value' is no kind: a section, a rule
        that came back to itself, or nothing known; 'rule' what has the name."""
        word = value.kind_word
        if isinstance(rule, _Value):   return "'%s' is of its own kind" % value.entry.key
        if isinstance(rule, _Section): return "'%s' is a section => use: [ \"%s\" ]" \
                                              % (word, word)
        return "\"%s\" is no kind => %s" % (word, ", ".join(
                    list(_KIND_TEXT_DB) + [name for name, each in self.rule_db.items()
                                           if isinstance(each, _Value)]))

    def _value_checked(self, value):
        """RETURN: None. A fault per word of 'value' that says nothing of its
        kind, or nothing that makes sense."""
        entry = value.entry
        if not value.list_f:
            self._misplaced(entry, _LIST_WORD_TUPLE, "a list, 'kind: [ ... ]'")
        if value.kind not in _NUMBER_KIND_TUPLE:
            self._misplaced(entry, ("constraint",), "a number")
        if value.kind != "string":
            self._misplaced(entry, ("glob", "regex"), "a string")
            if not value.list_f:
                self._misplaced(entry, ("not_empty",), "a string or a list")
        self._compiled(entry, "regex", value.word_db)
        self._constrained(entry, value)
        for each in value.word_db.get("one_of", ()):
            found = _of_kind(value.kind, each) if value.base is None \
                    else _item(value.base, each)
            if found is _ABSENT:
                self.fault(entry.node.get("one_of"), "'one_of' admits %s, and "
                           "'kind' does not" % _shown(each))

    def _misplaced(self, entry, word_tuple, what):
        """RETURN: None. A fault per word of the tuple that 'entry' states:
        it says something of 'what'."""
        for word in word_tuple:
            stated = entry.node.get(word)
            if stated is not None and not isinstance(stated.node, ObjectNode):
                self.fault(stated, "'%s' says something of %s" % (word, what),
                           E_SpecFault.VOCABULARY)

    def _compiled(self, entry, word, word_db):
        """RETURN: None. A fault per regular expression of 'word' that is
        none."""
        for text in word_db.get(word, ()):
            why = regex_fault(text)
            if why is not None: self.fault(entry.node.get(word), why)

    def _constrained(self, entry, value):
        """RETURN: None. The _Value 'value' has its constraints, read; a fault
        per text that is none."""
        if "constraint" not in value.word_db: return
        found = []
        for text in value.word_db["constraint"]:
            constraint, why = constraint_of(text)
            if why is None: found.append(constraint)
            else:           self.fault(entry.node.get("constraint"), why)
        value.constraint_tuple = tuple(found)

    def _section(self, entry, word_db, name_list, place_text, outer):
        """RETURN: _Section, the one 'entry' describes."""
        section = _Section(place_text, word_db, {}, None)
        self._misplaced(entry, _VALUE_WORD_TUPLE, "a value, and no 'kind' stands "
                        "beside it")
        self._compiled(entry, "name_regex", word_db)
        if outer in ("", "rule"):
            self._misplaced(entry, _PLACE_WORD_TUPLE, _ONE_PLACE)
        for inner in name_list:
            member = self._member(inner, place_text)
            if not _FREE_RE.match(inner.key): section.member_db[inner.key] = member
            elif section.free is None:        section.free = (inner.key, member)
            else: self.fault(inner, "'%s' and '%s': a section has one free name"
                             % (section.free[0], inner.key), E_SpecFault.VOCABULARY)
        self.section_list.append((section, entry))
        return section

    def _used(self, section, entry):
        """RETURN: None. 'section' knows the rules it uses; a fault per rule
        that is not there."""
        found = []
        for name in section.word_db.get("use", ()):
            rule = self.rule_db.get(name)
            if isinstance(rule, _Section): found.append(rule)
            elif isinstance(rule, _Value):
                self.fault(entry.node.get("use"), "'%s' is a value => kind: \"%s\""
                           % (name, name))
            else: self.fault(entry.node.get("use"), "'%s' is no rule => %s"
                             % (name, ", ".join(self.rule_db) or "rule { %s { } }"
                                                                 % name),
                             E_SpecFault.VOCABULARY)
        section.rule_tuple = tuple(found)

    def _joined(self, section, entry, open_tuple=()):
        """RETURN: None. 'section' knows every name that may stand in it, its
        own and those of its rules; a fault, where a name stands twice or a
        rule uses itself."""
        if section.all_db is not None: return
        if any(section is each for each in open_tuple):
            self.fault(entry, "'%s' uses itself" % section.place_text)
            section.all_db = {}
            return
        name_db, free = dict(section.member_db), section.free
        for rule in section.rule_tuple:
            self._joined(rule, entry, open_tuple + (section,))
            for name, member in rule.all_db.items():
                if name in name_db:
                    self.fault(entry, "'%s' stands twice: 'use' brings it again"
                               % name, E_SpecFault.VOCABULARY)
                name_db[name] = member
            if rule.all_free is None: continue
            if free is not None:
                self.fault(entry, "'%s' and '%s': a section has one free name"
                           % (free[0], rule.all_free[0]), E_SpecFault.VOCABULARY)
            free = rule.all_free
        section.all_db, section.all_free = name_db, free

    def _names_checked(self, section, entry):
        """RETURN: None. A fault per word that names what does not stand in
        the 'section'."""
        short = section.word_db.get("short_for")
        if short is not None and short not in section.all_db:
            self.fault(entry.node.get("short_for"), "'%s' is no name of this "
                       "section" % short, E_SpecFault.VOCABULARY)
        if section.word_db.get("list_of_names") \
           and (section.all_free is None or section.all_db
                or not isinstance(section.all_free[1], _Section)):
            self.fault(entry.node.get("list_of_names"), "a list names sections: "
                       "one '<name>' stands in it and nothing else")
        for name, member in section.member_db.items():
            for other in member.word_db.get("needs", ()):
                if other not in section.all_db:
                    self.fault(entry.node.get(name).node.get("needs"),
                               "'%s' is no name beside '%s'" % (other, name),
                               E_SpecFault.VOCABULARY)
        self._fields_checked(section, entry)

    def _fields_checked(self, section, entry):
        """RETURN: None. A fault per two names of the 'section' that one field
        would hold."""
        field_db = {}
        name_list = [name for name, member in section.all_db.items()
                     if "gone" not in member.word_db]
        if section.all_free is not None: name_list.append(section.all_free[0])
        for name in name_list:
            other = field_db.setdefault(_field_name(name), name)
            if other != name:
                self.fault(entry, "'%s' and '%s' would be one field, '%s'"
                           % (other, name, _field_name(name)))


class Spec:
    """What a text may hold: made by 'parse_spec', and by nothing else."""
    def __init__(self, root, rule_db, check_db, check_tuple, class_db, own_db):
        self._root       = root
        self._rule_db    = rule_db
        self._check_db   = check_db
        self.check_tuple = check_tuple     # of str, the checks it names
        #  THE CLASSES, each under the place of its section in the spec:
        #  'spec', 'spec.hosts.<host>', 'rule.caps'.
        self.class_db    = class_db
        self._own_db     = own_db

    def own(self, word):
        """RETURN: dict, place in the spec ('rule.caps.timeout_sec') -> what
        is said there with 'word', one of the program's own ('words'): where a
        value goes, which unit it has. Empty, where nothing is."""
        return dict(self._own_db.get(word, {}))

    def parse(self, source, file, **reading):
        """
        RETURN: [0] the record of the document: what reads without a fault;
                    None, where the text itself has one: it is not held
                    against the spec, for what is absent may be what the
                    fault took away.
                [1] list of ParseFault, every fault; empty on a clean text.

        'source', 'file' and 'reading' as 'hwucon.parse' takes them.
        """
        document, fault_list = parse(source, file, **reading)
        if fault_list: return None, fault_list
        record, fault_list = self.check(document, file)
        room = reading.get("fault_max")
        return record, fault_list if room is None else fault_list[:max(1, room)]

    def check(self, document, file):
        """
        RETURN: [0] the record of 'document', an ObjectNode that 'hwucon.
                    parse' gave: what reads without a fault.
                [1] list of SpecFault, in the order of the text.
        """
        return self._walked(document, _Walk(file, self._check_db))

    def _walked(self, document, walk):
        """RETURN: as 'check', by the _Walk 'walk'."""
        said   = _word(self._root, "said")
        record = walk.body(self._root, document,
                           _At() if said is None else _At(said=said))
        return record, sorted(walk.fault_list,
                              key=lambda fault: (fault.position.line,
                                                 fault.position.column))

    def printed(self):
        """RETURN: str, the spec as a person reads it: a line per name, what
        it holds, what it is for; a rule once, under its name."""
        line_list = _printed(self._root, 0)
        for name, rule in self._rule_db.items():
            line_list += ["", _printed_line("%s:" % name, rule, 0)]
            if isinstance(rule, _Section): line_list += _printed(rule, 1)
        return "".join("%s\n" % line for line in line_list)


def _printed(section, depth):
    """RETURN: list of str, the lines of the names in 'section'."""
    line_list = []
    member_list = list(section.member_db.items()) \
                  + ([] if section.free is None else [section.free])
    use = section.word_db.get("use")
    if use is not None:
        line_list.append("%s... the names of: %s" % ("    " * depth, ", ".join(use)))
    for name, member in member_list:
        line_list.append(_printed_line(name if _FREE_RE.match(name) else
                                       key_text(name), member, depth))
        if isinstance(member, _Section) and _rule_section(member) is member:
            line_list += _printed(member, depth + 1)
    return line_list


def _printed_line(shown, member, depth):
    """RETURN: str, one name, as 'shown', and what it holds: 'port     an
    integer, >= 1, <= 65535, REQUIRED -- ...'"""
    word_db   = member.word_db
    part_list = []
    if "gone" in word_db:            part_list.append("GONE: %s" % word_db["gone"])
    elif isinstance(member, _Value): part_list.append(_what(member, True))
    elif _rule_section(member) is not member:
        part_list.append("as '%s'" % word_db["use"][0])
    elif "short_for" in word_db:
        part_list.append("alone: its '%s'" % word_db["short_for"])
    elif word_db.get("list_of_names"): part_list.append("or a list of the names")
    if word_db.get("required"): part_list.append("REQUIRED")
    if "needs" in word_db: part_list.append("needs %s" % ", ".join(word_db["needs"]))
    part_list += ["the name: %s" % each for each in _constraint_text(word_db, "name_")]
    if "check" in word_db: part_list.append("check '%s'" % word_db["check"])
    text = ", ".join(part_list)
    if "doc" in word_db: text += " -- %s" % word_db["doc"]
    return ("%s%-*s %s" % ("    " * depth, max(1, 24 - 4 * depth), shown, text)).rstrip()


class _Unasked:
    """Every check, and each leaves what it is asked: for one who reads a
    spec without the program that it belongs to."""
    def __contains__(self, name): return True
    def __getitem__(self, name):  return lambda value, place: (value, None)
    def __iter__(self):           return iter(())


UNASKED = _Unasked()
_OF_A_SPEC = None                  # the Spec of 'spec.hwucon', read once


def _of_a_spec():
    """RETURN: Spec, the one that every spec is checked against."""
    global _OF_A_SPEC
    if _OF_A_SPEC is None:
        with open(SPEC_OF_A_SPEC, "rb") as stream:
            document, fault_list = parse(stream, "spec.hwucon")
        reader     = _Reader("spec.hwucon", {})
        _OF_A_SPEC = reader.spec(document, {})
        assert _OF_A_SPEC is not None, (fault_list + reader.fault_list)[0]
    return _OF_A_SPEC


def parse_spec(source, file, check_db=None, base_db=None):
    """
    RETURN: [0] Spec, what 'source' -- a text, bytes or a stream, as
                'hwucon.parse' takes it -- says a text may hold;
                None, where a fault stands in it: such a spec checks nothing.
            [1] list of ParseFault, every fault of the spec.

    'check_db' name -> function, the checks that the spec names, each
               'f(value, place) -> (the value to keep, None)' or '-> (None,
               why)': 'why' a text, or a list of 'place.fault(...)'. Of a
               section it is asked where nothing in it has a fault. One that
               the spec names and nobody hands in is a fault of the spec.
               UNASKED, in its place: no check is asked.
    'base_db'  place of a section in the spec ('rule.caps') -> the class, or
               tuple of classes, that its record is derived from: the
               methods are the program's own.
    """
    document, fault_list = parse(source, file)
    if fault_list: return None, fault_list
    words = document.get("words")
    words = () if words is None else plain._plain(words.node)
    words = (words,) if isinstance(words, str) else \
            tuple(each for each in words if isinstance(each, str)) \
            if isinstance(words, list) else ()
    _, fault_list = _of_a_spec()._walked(document, _Walk(file, {}, words))
    if fault_list: return None, fault_list
    reader = _Reader(file, {} if check_db is None else check_db, words)
    spec   = reader.spec(document, base_db or {})
    return spec, sorted(reader.fault_list, key=lambda fault: (
                            fault.position.line, fault.position.column))
