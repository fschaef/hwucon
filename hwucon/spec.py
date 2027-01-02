"""SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
______________________________________________________________________________

PURPOSE: WHAT A TEXT MAY HOLD IS SAID IN A TEXT (README section 19): a SPEC,
         itself HWUCON, shaped as the text it describes.

             spec {
                 title:  "string! -- what the rig is"
                 listen: "Port: this >= 1024"
                 hosts   { <any host> { port: "Port", caps: "Caps" } }
             }
             rule {
                 Port: "integer: 1 <= this <= 65535"
                 Caps  { timeout_sec: "number: this > 0" }
             }

    ONE STRING SAYS IT ALL OF A NAME:  kind [!] [: law] [-- text]
    WHAT STANDS IN '< >' IS THE SPEC'S, every other name is the text's.

It is the one source: the checks walk it, and the classes of what was read
are made from it. Nothing is written to the disk.

    spec, fault_list = parse_spec(text, "rig.spec.hwucon")
    rig,  fault_list = spec.parse(text, "rig.conf")
    rig.hosts["alpha"].port              the value; None where it is not stated
    place_of(rig.hosts["alpha"], "port") where it stands; None as well

NOTHING IS RAISED for what a text holds, a spec's or another's: a fault is a
value. ABSENCE IS 'None' and stays it: a spec knows no default.

THE PARTS: 'law.py', the language of laws; here first what a spec holds, then
the walk of a text beside it, the classes, and the reader of a spec, which
holds every spec against 'spec.hwucon' by that same walk.
______________________________________________________________________________
"""
import functools
import keyword
import operator
import os
import re
from dataclasses import dataclass, field, make_dataclass, replace
from enum        import Enum, auto

from .       import plain, units
from .law    import UNSTATED, law_of, outside_strings
from .parser import (Entry, ListNode, ObjectNode, ParseFault, Position,
                     ScalarNode, _number, key_place, key_text, parse,
                     path_written)

SPEC_OF_A_SPEC = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                              "spec.hwucon")


class E_SpecFault(Enum):
    VOCABULARY = auto()    # a name that may not stand there, or is missing
    TYPE       = auto()    # a value that is not what the spec says


@dataclass(frozen=True, slots=True)
class SpecFault(ParseFault):
    """One fault of a text against its spec: a ParseFault of the kinds
    'E_SpecFault', and what a program needs to say it in its own words."""
    what:         str      = ""    # "unknown", "missing", "gone": a name;
                                   # "kind", "law": a value
    path:         tuple    = ()    # ("hosts", "alpha", "port"), ("fleet", 0)
    place:        str      = ""    # that, in the spec: 'spec.hosts.<any host>.port'
    key_position: Position = None  # where the key stands


def place_of(record, key=None, name=None):
    """
    RETURN: Position, where 'key' (as the text spells it) of the 'record' is
                      stated; without a key, where the record itself is;
                      with a 'name', where that one of the names under 'key'
                      is.
            None,     it is not stated.
    """
    return record._place_db.get(key if name is None else (key, name))


# --- a description: kind [!] [: law] [-- text] ------------------------------

KIND_TUPLE   = ("string", "integer", "float", "number", "boolean", "any", "quantity")
SECTION_KIND = "section"           # a section written in place, of '<this>'
GONE_KIND    = "gone"              # a name that is refused; the text, why
_RESERVED    = KIND_TUPLE + (SECTION_KIND, GONE_KIND)
_KIND_TEXT    = ", ".join("quantity(<unit>)" if each == "quantity" else each
                          for each in KIND_TUPLE)
_ABSENT      = object()            # no value: a fault stands for it

_QUANTITY_RE  = re.compile(r"quantity\s*(?:\(([^()]*)\))?\Z")
_RULE_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*\Z")
_TEXT_RE      = re.compile(r"(?:^|\s)--(?:\s|$)")
_THIS         = "<this>"
_ANY_RE       = re.compile(r"<any ([^<>]+)>\Z")
_MARKED_RE    = re.compile(r"<.*>\Z")
_LITERAL_DB   = {"null": None, "true": True, "false": False}


@dataclass(slots=True)
class _Alternative:
    """One of what a kind admits: 'integer', '[Port]', "'any'"."""
    word:    str    = ""           # a kind, or the name of a rule
    list_f:  bool   = False        # '[ ]'
    literal: object = _ABSENT      # the value itself, where it is one
    rule:    object = None         # _Value | _Section, where 'word' is a rule
    unit:    str    = ""           # of a 'quantity(km/s)': 'km/s'
    written: str    = ""           # ... and as it is written, 'quantity(speed)'


@dataclass(slots=True)
class _Value:
    """A name that is described by a string."""
    place:            str          # where it stands in the spec: 'rule.Port'
    alternative_list: list
    required_f:       bool
    law:              object       # Law; None, there is none
    text:             str          # what stands behind '--'
    entry:            object = None


@dataclass(slots=True)
class _Section:
    """A name that holds names, '{ }'."""
    place:      str
    member_db:  dict               # name -> _Value | _Section, its own
    free:       tuple | None       # ('<any host>', _Value | _Section), its own
    this:       object             # _Value, what '<this>' says; None, nothing
    entry:      object = None
    rule_list:  list   = field(default_factory=list)  # of _Section, those
                                   # whose names stand here too
    all_db:     dict   = None      # name -> member, with those of its rules
    all_free:   tuple  = None
    record:     type   = None      # the class of what is read here; None: free
                                   # names alone are a dict

    @property
    def required_f(self): return self.this is not None and self.this.required_f
    @property
    def text(self):       return self.this.text if self.this is not None else ""


def _gone_f(member):
    """RETURN: bool, True where 'member' is a name that is refused."""
    return isinstance(member, _Value) \
           and member.alternative_list[0].word == GONE_KIND


def _alternative_of(text):
    """RETURN: [0] _Alternative, the one that 'text' states; None, none.
               [1] str, why it is none."""
    text = text.strip()
    if text[:1] in ("'", '"') and len(text) > 1 and text[-1] == text[0]:
        return _Alternative(literal=text[1:-1]), None
    if text in _LITERAL_DB: return _Alternative(literal=_LITERAL_DB[text]), None
    number = _number(text)
    if isinstance(number, (int, float)): return _Alternative(literal=number), None
    list_f = text.startswith("[") and text.endswith("]")
    word   = text[1:-1].strip() if list_f else text
    match  = _QUANTITY_RE.match(word)
    if match is not None: return _quantity_of(match.group(1), list_f)
    if _RULE_NAME_RE.match(word): return _Alternative(word, list_f, written=word), None
    return None, "'%s' is no kind => %s, a rule, a value as 'any' or null; " \
                 "'[string]' is a list, 'integer | null' one or the other" \
                 % (text, _KIND_TEXT)


def _quantity_of(name, list_f):
    """RETURN: as '_alternative_of', for 'quantity(<name>)'; 'name' None: no
    unit is named."""
    if name is None: return None, "a quantity names its unit => quantity(km/s)"
    unit, why = units.unit_of(name)
    if unit is None: return None, why
    return _Alternative("quantity", list_f, unit=unit,
                        written="quantity(%s)" % name.strip()), None


def _split_of(text):
    """RETURN: [0] str, the kind; [1] str, the law; None, no ':' stands
    there; [2] str, the text; None, no '--' does. What stands in quotes parts
    nothing."""
    found = _TEXT_RE.search(outside_strings(text))
    said  = None if found is None else " ".join(text[found.end():].split())
    if found is not None: text = text[:found.start()]
    i = outside_strings(text).find(":")
    return (text, None, said) if i < 0 else (text[:i], text[i + 1:].strip(), said)


def _description(text, place="", entry=None, separator="|"):
    """
    RETURN: [0] _Value, what the 'text' says: kind [!] [: law] [-- text];
                None, it does not read.
            [1] str, why not; None, it does.
    'separator' parts what the kind admits; '&', in '<this>', what it joins.
    """
    kind, law_text, said = _split_of(text)
    kind       = kind.strip()
    required_f = kind.endswith("!")
    if required_f: kind = kind[:-1].rstrip()
    result, outside = [], outside_strings(kind)
    cut_list = [-1] + [i for i, c in enumerate(outside) if c == separator] + [len(kind)]
    for begin, end in zip(cut_list, cut_list[1:]):
        alternative, why = _alternative_of(kind[begin + 1:end])
        if why is not None: return None, why
        result.append(alternative)
    why = _misplaced(result, required_f, law_text, said)
    if why is not None: return None, why
    law = None
    if law_text is not None:
        law, why = law_of(law_text)
        if law is None: return None, why
    return _Value(place, result, required_f, law, said or "", entry), None


def _misplaced(alternative_list, required_f, law_text, said):
    """RETURN: str, why the parts of a description do not go together; None,
    they do."""
    word_list = [each.word for each in alternative_list]
    if GONE_KIND in word_list:
        if len(word_list) == 1 and not alternative_list[0].list_f \
           and not required_f and law_text is None and said: return None
        return "a name that is gone says what to write => \"gone -- <text>\""
    if SECTION_KIND in word_list and (len(word_list) > 1 or alternative_list[0].list_f):
        return "'section' stands alone: names in '{ }' are its own"
    if said == "": return "behind '--' stands a text"
    return None


def _written(value, separator=" | "):
    """RETURN: str, the _Value 'value' as a spec writes it, one blank where
    any number may stand."""
    text = separator.join(_shown(each.literal, "'") if each.literal is not _ABSENT
                          else "[%s]" % each.written if each.list_f else each.written
                          for each in value.alternative_list)
    if value.required_f:      text += "!"
    if value.law is not None: text += ": %s" % value.law.text
    if value.text:            text += " -- %s" % value.text
    return text


# --- a value, in words ------------------------------------------------------

_KIND_TEXT_DB = {"string":  "a string",  "integer": "an integer",
                 "float":   "a number",  "number":  "a number",
                 "boolean": "true or false", "any": "a value",
                 SECTION_KIND: "a section"}
_LIST_TEXT_DB = {"string":  "strings",  "integer": "integers",
                 "float":   "numbers",  "number":  "numbers",
                 "boolean": "true or false", "any": "values"}


def _shown(value, quote='"'):
    """RETURN: str, a plain value as a text states it: '"ssh"', '12', 'null';
    what holds more than a scalar by its kind alone."""
    if isinstance(value, units.Quantity): return _shown(value.stated, quote)
    if isinstance(value, dict):          return "a section"
    if isinstance(value, (list, tuple)):
        return "a list of %i" % len(value) if value else "[ ]"
    if value is None:                    return "null"
    if isinstance(value, bool):          return "true" if value else "false"
    if isinstance(value, str):
        if quote == "'": return "'%s'" % value
        text = key_text(value)
        return text if text.startswith('"') else '"%s"' % text
    return str(value)


def _kind_text(value):
    """RETURN: str, the kind of the _Value 'value' in words: 'an integer or
    "any"', 'a list of Port or a Port'."""
    part_list = []
    for each in value.alternative_list:
        if each.literal is not _ABSENT:
            part_list.append(_shown(each.literal))
            continue
        if each.unit:
            part_list.append('%s such as "1 %s"' % ("a list of quantities" if each.list_f
                                                   else "a quantity", each.unit))
            continue
        if each.list_f:
            part_list.append("a list of %s" % _LIST_TEXT_DB.get(each.word, each.word))
            continue
        part_list.append(_KIND_TEXT_DB.get(each.word) or "%s %s" % (
                         "an" if each.word[0] in "AEIOUaeiou" else "a", each.word))
    return " or ".join(part_list)


def _what(value):
    """RETURN: str, what the _Value 'value' admits: 'an integer: 1 <= this <=
    65535'; of a rule alone, what that admits too: 'a Port, an integer: ...'."""
    text = _kind_text(value)
    if value.law is not None: return "%s: %s" % (text, value.law.text)
    only = value.alternative_list[0]
    if len(value.alternative_list) > 1 or only.list_f \
       or not isinstance(only.rule, _Value): return text
    return "%s, %s" % (text, _what(only.rule))


def _said(value):
    """RETURN: str, ' -- <text>' of 'value', or of the rule that it is alone;
    '', where neither has one."""
    while not value.text and len(value.alternative_list) == 1 \
          and not value.alternative_list[0].list_f \
          and isinstance(value.alternative_list[0].rule, _Value):
        value = value.alternative_list[0].rule
    return " -- %s" % value.text if value.text else ""


def _of_kind(alternative, value):
    """RETURN: object, the plain 'value' where it is of the kind that the
    'alternative' states -- as a float where that is asked and an integer
    stands, a quantity in the unit that is asked --; _ABSENT, else."""
    kind = alternative.word
    if kind == "quantity": return _quantity_in(alternative.unit, value)
    if kind == "any":     return value
    if kind == "string":  return value if isinstance(value, str) else _ABSENT
    if kind == "boolean": return value if isinstance(value, bool) else _ABSENT
    if isinstance(value, bool): return _ABSENT
    if kind == "integer": return value if isinstance(value, int) else _ABSENT
    if not isinstance(value, (int, float)): return _ABSENT
    return float(value) if kind == "float" else value


def _quantity_in(unit, value):
    """RETURN: units.Quantity, the one that 'value' states, in 'unit';
    _ABSENT, it states none."""
    found = units.quantity(value, unit) if isinstance(value, str) else None
    return _ABSENT if found is None else found


# --- the walk ---------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class _At:
    """Where the walk stands in the text, and in the spec."""
    path:  tuple  = ()             # of str and int: ("fleet", 0, "speed")
    place: str    = "spec"         # 'spec.hosts.<any host>.port'
    entry: object = None           # the Entry that stands there; None: the
                                   # document, or an item of a list

    def inner(self, entry, place):
        """RETURN: _At, one name further in."""
        return _At(self.path + (entry.key,), place, entry)

    def item(self, i):
        """RETURN: _At, the item 'i' of the list that stands here, from 0."""
        return _At(self.path + (i,), self.place, None)

    def text(self):
        """RETURN: str, how a fault names it: "'caps.timeout_sec'", "'fleet[0].
        speed'"; '' for the document."""
        text = "".join("[%i]" % key if isinstance(key, int) else ".%s" % key_text(key)
                       for key in self.path)
        return text and "'%s'" % text[1:]

    def key(self):
        """RETURN: str, the name it stands under, that of its list for an
        item; '', the document."""
        return next((key for key in reversed(self.path) if isinstance(key, str)), "")


class _Walk:
    """One text held against a spec: the faults in 'fault_list'."""
    def __init__(self, file, function_db, passed_set=()):
        self.file        = file
        self.function_db = function_db
        self.passed_set  = frozenset(passed_set)   # names let pass, unseen
        self.fault_list  = []

    def _fault(self, what, position, message, at):
        """RETURN: _ABSENT. The fault is noted."""
        kind = E_SpecFault.TYPE if what in ("kind", "law") else E_SpecFault.VOCABULARY
        self.fault_list.append(SpecFault(
            kind, self.file, position, message, what, at.path, at.place,
            None if at.entry is None else at.entry.key_position))
        return _ABSENT

    def named(self, member, entry, at):
        """RETURN: object, what the 'entry' holds, read as 'member' says it;
        _ABSENT, where it does not hold that: a fault."""
        if _gone_f(member):
            return self._fault("gone", entry.key_position,
                               "%s is gone -- %s" % (at.text(), member.text), at)
        if isinstance(member, _Value): return self._value(member, entry.node, at)
        if isinstance(entry.node, ObjectNode):
            return self.section(member, entry.node, at)
        return self._fault("kind", entry.node.position,
                           "%s is a section: %s { ... }"
                           % (at.text(), key_text(entry.key)), at)

    # --- a value

    def _value(self, value, node, at):
        """RETURN: object, what 'node' holds, as the _Value 'value' takes it;
        _ABSENT, a fault."""
        stated = plain._plain(node)
        for each in value.alternative_list:
            if each.literal is not _ABSENT and plain.same(stated, each.literal):
                return stated
        before = len(self.fault_list)
        result = self._alternative(value, node, at)
        if result is _ABSENT or len(self.fault_list) != before: return result
        return self._lawful(value, result, node, at)

    def _alternative(self, value, node, at):
        """RETURN: object, as '_value', by the first of the alternatives that
        reads without a fault; where none does, the faults of the one that is
        of that shape are said, or that it is none of them."""
        alternative_list = [each for each in value.alternative_list
                            if each.literal is _ABSENT]
        outer, first = self.fault_list, None
        for each in alternative_list:
            if len(value.alternative_list) > 1 and not _shape_fits(each, node): continue
            self.fault_list = []
            result = self._one(each, node, at)
            found, self.fault_list = self.fault_list, outer
            if result is not _ABSENT and not found: return result
            if first is None and found: first = (result, found)
        if first is None: return self._refused(value, node, at)
        self.fault_list += first[1]
        return first[0]

    def _one(self, alternative, node, at):
        """RETURN: object, what 'node' holds, as the one 'alternative' takes
        it: a list item by item; _ABSENT, a fault, which may be noted or
        not. One value alone is no list: who admits it says so."""
        if not alternative.list_f: return self._single(alternative, node, at)
        if not isinstance(node, ListNode): return _ABSENT
        one       = _Value(at.place, [replace(alternative, list_f=False)], False, None, "")
        item_list = [self._value(one, each, at.item(i))
                     for i, each in enumerate(node.item_list)]
        return _ABSENT if any(each is _ABSENT for each in item_list) else tuple(item_list)

    def _single(self, alternative, node, at):
        """RETURN: object, as '_one', without the '[ ]'."""
        rule = alternative.rule
        if isinstance(rule, _Value): return self._value(rule, node, at)
        if isinstance(rule, _Section):
            if isinstance(node, ObjectNode): return self.section(rule, node, at)
            return _ABSENT
        return _of_kind(alternative, plain._plain(node))

    def _refused(self, value, node, at):
        """RETURN: _ABSENT. 'node' is not what the _Value 'value' admits."""
        return self._fault("kind", node.position, "%s is %s, not %s%s"
                           % (at.text(), _what(value), _shown(plain._plain(node)),
                              _said(value)), at)

    def _lawful(self, value, result, node, at):
        """RETURN: object, 'result', where the law of 'value' holds for it or
        there is none; _ABSENT, a fault."""
        if value.law is None: return result
        answer, said, more = value.law.asked(result, at.key(), self.function_db)
        if answer is not False: return result
        section_f = hasattr(result, "_place_db")
        if said:
            position = node.position if at.entry is None or not section_f \
                       else at.entry.key_position
            return self._fault("law", position, "%s: %s" % (at.text() or "the text", said), at)
        if section_f: return self._broken(value, result, node, at, more)
        return self._fault("law", node.position, "%s is %s, not %s%s%s"
                           % (at.text(), _what(value), _shown(plain._plain(node)),
                              more and "; " + more, _said(value)), at)

    def _broken(self, value, record, node, at, more):
        """RETURN: _ABSENT. The law of a section does not hold: what it names
        is said with the values that stand there."""
        part_list = []
        for path in value.law.member_tuple:
            found = record
            for name in path:
                found = UNSTATED if found is UNSTATED or found is None \
                        or not found._stated_f(name) else getattr(found, name)
            part_list.append("%s is %s" % (".".join(path), "not stated"
                                           if found is UNSTATED else _shown(found)))
        return self._fault("law", node.position if at.entry is None
                                  else at.entry.key_position,
                           "%s does not hold: %s%s%s%s"
                           % (at.text() or "the text", value.law.text,
                              part_list and "; " + ", ".join(part_list) or "",
                              more and "; " + more, _said(value)), at)

    # --- a section

    def section(self, section, node, at):
        """RETURN: object, the names in the object 'node', as 'section' takes
        them: a record of its class, or a dict where it has free names alone."""
        before, free_db, value_db = len(self.fault_list), {}, {}
        place_db = {None: node.position if at.entry is None else key_place(at.entry)}
        for inner in node.entry_list:
            if inner.key in self.passed_set: continue
            member, found_db, key = section.all_db.get(inner.key), value_db, inner.key
            if member is None and section.all_free is not None:
                name, member  = section.all_free
                found_db, key = free_db, (_free_name(name), inner.key)
            if member is None:
                self._unknown(section, inner, at, at.entry)
                continue
            place_db[key] = key_place(inner)
            found = self.named(member, inner, at.inner(inner, member.place))
            if found is not _ABSENT: found_db[inner.key] = found
        self._owed(section, node, at, at.entry)
        result = self._made(section, value_db, free_db, place_db)
        if len(self.fault_list) != before: return result
        for each in _law_list(section): self._lawful(each, result, node, at)
        return result

    @staticmethod
    def _made(section, value_db, free_db, place_db):
        """RETURN: object, the values in the class of the 'section'; where it
        has none -- free names alone -- 'free_db' itself."""
        record = _rule_section(section).record
        if record is None: return free_db
        field_db = {field_name(key): value for key, value in value_db.items()}
        if section.all_free is not None:
            field_db[field_name(section.all_free[0])] = free_db
        return record(_place_db=place_db, **field_db)

    def _unknown(self, section, entry, at, outer):
        """RETURN: None. The fault of a name that the 'section' does not
        admit; 'outer' the entry that holds the section."""
        name_list = [key_text(name) for name, member in section.all_db.items()
                     if not _gone_f(member)]
        text  = "%s is no key => %s" % (at.inner(entry, at.place).text(),
                                        ", ".join(name_list) or "nothing")
        whole = None if outer is None else path_written(outer)
        if whole is not None and entry.key_position == outer.key_position:
            text += "; '%s' is read as a path => one key stands in quotes: " \
                    "\"%s\"" % (whole, whole)
        self._fault("unknown", entry.key_position, text, at.inner(entry, at.place))

    def _owed(self, section, node, at, entry):
        """RETURN: None. A fault per name that is required in 'node' and not
        stated."""
        position = node.position if entry is None else entry.key_position
        for key, member in section.all_db.items():
            if not member.required_f or node.get(key) is not None: continue
            what = "%s { ... }" % key_text(key) if isinstance(member, _Section) \
                   else "%s: %s%s" % (key_text(key), _what(member), _said(member))
            self._fault("missing", position, "%sstates no '%s' => %s"
                        % (at.text() and at.text() + " ", key, what),
                        replace(at, path=at.path + (key,), place=member.place))


def _shape_fits(alternative, node):
    """RETURN: bool, True where 'node' is of the shape that 'alternative' is
    of: a section, a list, a scalar of that kind."""
    rule = alternative.rule
    if alternative.list_f: return isinstance(node, ListNode)
    if isinstance(rule, _Section): return isinstance(node, ObjectNode)
    if isinstance(rule, _Value):
        return any(_shape_fits(each, node) if each.literal is _ABSENT
                   else plain.same(each.literal, plain._plain(node))
                   for each in rule.alternative_list)
    return _of_kind(alternative, plain._plain(node)) is not _ABSENT


def _law_list(section):
    """RETURN: list of _Value, those whose laws the 'section' fulfils: of its
    rules first, its own last."""
    result = [each for rule in section.rule_list for each in _law_list(rule)]
    return result + ([section.this] if section.this is not None
                     and section.this.law is not None else [])


def _rule_section(section):
    """RETURN: _Section, the rule that 'section' is, where it takes the names
    of one and states none of its own; else 'section'."""
    while len(section.rule_list) == 1 and not section.member_db \
          and section.free is None:
        section = section.rule_list[0]
    return section


# --- the classes ------------------------------------------------------------

def _free_name(name):
    """RETURN: str, the name in '<any host>': 'host'."""
    return _ANY_RE.match(name).group(1)


def field_name(key):
    """RETURN: str, the field of a record that holds 'key': what no Python
    name may hold is '_', a word of Python gets one behind it --
    'language-setup' -> language_setup, 'from' -> from_, '<any host>' -> host."""
    name = re.sub(r"\W", "_", _free_name(key) if _ANY_RE.match(key) else key)
    if not name or name[0].isdigit() or name.startswith("_"): name = "x" + name
    return name + "_" if keyword.iskeyword(name) else name


def _class_name(place):
    """RETURN: str, the class of the section at 'place': 'rule.
    test-parameters' -> TestParameters, 'spec.hosts.<any host>' -> Host."""
    if place == "spec": return "Document"
    last = field_name(place.rpartition(".")[2])
    return "".join(word[:1].upper() + word[1:] for word in last.split("_"))


_TYPE_DB = {"string": str, "integer": int, "float": float, "boolean": bool,
            "number": int | float, "any": object, "quantity": units.Quantity,
            GONE_KIND: object}


def _type_of(member):
    """RETURN: object, the annotation of a field that holds 'member'."""
    if isinstance(member, _Section): return _rule_section(member).record or dict
    result = []
    for each in member.alternative_list:
        if each.literal is not _ABSENT: kind = type(each.literal)
        else: kind = _type_of(each.rule) if each.rule is not None else _TYPE_DB[each.word]
        result.append(tuple[kind, ...] if each.list_f else kind)
    return functools.reduce(operator.or_, result)


class _Record:
    """What every class made from a spec can do."""
    __slots__ = ()
    _key_db   = {}                 # field -> the key it holds

    def _stated_f(self, name):
        """RETURN: bool, True where the text states what the field 'name'
        holds; free names always are."""
        key = self._key_db.get(name)
        return key is None or key in self._place_db


def _entered(section, base_db):
    """RETURN: None. 'section' knows the class of what is read in it, its
    bases those that 'base_db' names for its place."""
    if not section.all_db and section.all_free is not None: return
    field_list = [(field_name(key), _type_of(member) | None, None)
                  for key, member in section.all_db.items() if not _gone_f(member)]
    if section.all_free is not None:
        field_list.append((field_name(section.all_free[0]), dict | None, None))
    field_list.append(("_place_db", dict,
                       field(default=None, repr=False, compare=False)))
    base = base_db.get(section.place, ())
    section.record = make_dataclass(
        _class_name(section.place), field_list,
        bases=(base if isinstance(base, tuple) else (base,)) + (_Record,),
        namespace={"_key_db": {field_name(key): key for key in section.all_db}},
        frozen=True, slots=True, module=__name__)


# --- a spec, read -----------------------------------------------------------

class _Reader:
    """Makes a Spec out of the tree of one that holds to the spec of a spec.
    What that cannot say is a fault of this reader: a rule that is not there,
    one that is made of itself, a law over a name that no one states."""
    def __init__(self, file, function_db, word_tuple=()):
        self.file, self.function_db = file, function_db
        self.word_set      = {"<%s>" % word for word in word_tuple}
        self.fault_list    = []
        self.rule_db       = {}    # name -> _Value | _Section
        self.value_list    = []    # of _Value
        self.section_list  = []    # of _Section, inner ones first
        self.own_db        = {}    # the program's words: word -> {place: value}

    def fault(self, entry, message, kind=E_SpecFault.VOCABULARY):
        """RETURN: None. The fault stands at the value of 'entry' where that is
        a string, at its key else."""
        position = entry.node.position if isinstance(entry.node, ScalarNode) \
                   else entry.key_position
        self.fault_list.append(SpecFault(kind, self.file, position, message,
                                         key_position=entry.key_position))

    def spec(self, document, base_db):
        """RETURN: Spec, what 'document' describes; None, where a fault
        stands in 'fault_list'."""
        rule = document.get("rule")
        for entry in rule.node.entry_list if rule is not None else ():
            self._rule_entered(entry)
        root = self._section(document.get("spec"), "spec")
        value, section = self.value_list, self.section_list
        #  EACH STEP STANDS ON THE ONE BEFORE: rules found, then none made of
        #  itself and every name known, then the laws over those names.
        for step_tuple in (
                ((self._resolved,   value), (self._joining,         section)),
                ((self._circular,   value), (self._joined,          section)),
                ((self._law_of_one, value), (self._section_checked, section))):
            for step, member_list in step_tuple:
                for each in member_list: step(each)
            if self.fault_list: return None
        return Spec(root, dict(self.rule_db), self.function_db, self._class_db(base_db),
                    self.own_db, tuple(dict.fromkeys(
                        name for each in self._lawful_list() for name in each.law.call_tuple)))

    def _lawful_list(self):
        """RETURN: list of _Value, those that state a law, '<this>' too."""
        return [each for each in self.value_list
                                 + [section.this for section in self.section_list]
                if each is not None and each.law is not None]

    def _class_db(self, base_db):
        """RETURN: dict, place of a section -> the class of its records, as
        'parse_spec' takes the 'base_db'.
        RAISES: KeyError, it names a place where no section is."""
        section_db = {section.place: section for section in self.section_list}
        for name in base_db:
            if name not in section_db:
                raise KeyError("'base_db' names '%s', no section of '%s'"
                               % (name, self.file))
        for section in section_db.values():
            if _rule_section(section) is section: _entered(section, base_db)
        return {place: section.record for place, section in section_db.items()
                if section.record is not None}

    # --- the entries

    def _rule_entered(self, entry):
        """RETURN: None. The rule of 'entry' is known by its name."""
        place = "rule.%s" % entry.key
        if entry.key in _RESERVED:
            self.fault(entry, "'%s' is a kind of its own => another name for the rule"
                       % entry.key)
        elif not _RULE_NAME_RE.match(entry.key):
            self.fault(entry, "'%s': a rule is named with letters, digits, '_' and '-'"
                       % entry.key)
        rule = self.rule_db[entry.key] = self._member(entry, place)
        if rule.required_f or _gone_f(rule):
            self.fault(entry, "'%s': '!' and 'gone' belong to one place => say it "
                       "where the rule is used" % entry.key)

    def _member(self, entry, place):
        """RETURN: _Value | _Section, what 'entry' describes: a string, or a
        section '{ }'. One that holds '<this>' and words of the program alone
        is what '<this>' says."""
        if not isinstance(entry.node, ObjectNode):
            return self._value(entry, entry.node.value, place)
        name_list = [inner for inner in entry.node.entry_list
                     if not _MARKED_RE.match(inner.key) or _ANY_RE.match(inner.key)]
        this = entry.node.get(_THIS)
        if name_list or this is None or _written_section_f(this.node.value):
            return self._section(entry, place)
        self._words(entry, place)
        return self._value(this, this.node.value, place)

    def _value(self, entry, text, place):
        """RETURN: _Value, what 'text' says, at 'place'."""
        value, why = _description(text, place, entry)
        if value is None:
            #  The spec of a spec took it for a '<this>', which alone joins.
            self.fault(entry, "'&' joins names, in '<this>' => a rule { <this>: \"%s\" }"
                              % text if "&" in outside_strings(text) else why)
            value = _Value(place, [_Alternative("any")], False, None, "", entry)
        self.value_list.append(value)
        return value

    def _words(self, entry, place):
        """RETURN: None. The words in '< >' that 'entry' states: those of the
        program are gathered; one that nobody knows is a fault."""
        for inner in entry.node.entry_list:
            if inner.key in self.word_set:
                self.own_db.setdefault(inner.key[1:-1], {})[place] = plain._plain(inner.node)
            elif _MARKED_RE.match(inner.key) and inner.key != _THIS \
                 and not _ANY_RE.match(inner.key):
                self.fault(inner, "'%s' is no word of a spec => %s" % (inner.key,
                           ", ".join([_THIS, "<any name>"] + sorted(self.word_set))))

    def _section(self, entry, place):
        """RETURN: _Section, the one that 'entry' describes."""
        section = _Section(place, {}, None, None, entry)
        self._words(entry, place)
        for inner in entry.node.entry_list:
            if inner.key in self.word_set: continue
            if inner.key == _THIS: section.this = self._this(inner, place)
            elif _ANY_RE.match(inner.key) and section.free is not None:
                self.fault(inner, "'%s' and '%s': a section has one free name"
                           % (section.free[0], inner.key))
            elif _ANY_RE.match(inner.key):
                section.free = (inner.key, self._member(inner, "%s.%s" % (place, inner.key)))
            elif not _MARKED_RE.match(inner.key):
                section.member_db[inner.key] = self._member(
                    inner, "%s.%s" % (place, inner.key))
        self.section_list.append(section)
        return section

    def _this(self, entry, place):
        """RETURN: _Value, what '<this>' says of a section: 'section', or the
        rules whose names stand in it too, 'Caps & Login'; None, a fault."""
        if isinstance(entry.node, ObjectNode):
            return self.fault(entry, "'<this>' is described by a string")
        value, why = _description(entry.node.value, place, entry, "&")
        if why is None and all(each.literal is _ABSENT and not each.list_f
                               and each.word not in KIND_TUPLE + (GONE_KIND,)
                               for each in value.alternative_list): return value
        return self.fault(entry, why or "a section with names of its own is a "
                          "'section', or takes those of rules => \"section\", "
                          "\"Caps & Login\"")

    # --- the rules

    def _resolved(self, value):
        """RETURN: None. Each alternative of 'value' knows its rule; a fault
        per name that is no kind."""
        for each in value.alternative_list:
            if each.literal is not _ABSENT or each.word in KIND_TUPLE + (GONE_KIND,): continue
            each.rule = self.rule_db.get(each.word)
            if each.word == SECTION_KIND:
                self.fault(value.entry, "'section' stands in '<this>', beside the "
                           "names of the section")
            elif each.rule is None: self._no_rule(value.entry, each.word)

    def _no_rule(self, entry, word):
        """RETURN: None. The fault of a name that is neither kind nor rule."""
        self.fault(entry, "'%s' is no kind => %s" % (word, ", ".join(
                       (_KIND_TEXT,) + tuple(self.rule_db))), E_SpecFault.TYPE)

    def _joining(self, section):
        """RETURN: None. 'section' knows the rules whose names it takes; a
        fault per one that is no section."""
        if section.this is None: return
        for each in section.this.alternative_list:
            rule = self.rule_db.get(each.word)
            if each.word == SECTION_KIND: continue
            if isinstance(rule, _Section): section.rule_list.append(rule)
            elif rule is None: self._no_rule(section.this.entry, each.word)
            else: self.fault(section.this.entry, "'%s' is a value, it has no names "
                             "to take" % each.word)

    def _circular(self, value, entry=None, open_tuple=()):
        """RETURN: None. A fault, where the _Value 'value' is made of itself;
        through a section it may be: a tree."""
        if any(value is each for each in open_tuple):
            if value is open_tuple[0]:
                self.fault(entry, "'%s' is made of itself" % value.place)
            return
        entry = entry or value.entry
        for each in value.alternative_list:
            if isinstance(each.rule, _Value):
                self._circular(each.rule, entry, open_tuple + (value,))

    def _joined(self, section, open_tuple=()):
        """RETURN: None. 'section' knows every name that may stand in it, its
        own and those of its rules; a fault, where a name stands twice or the
        section takes its own names."""
        if section.all_db is not None: return
        if any(section is each for each in open_tuple):
            self.fault(section.this.entry, "'%s' takes its own names" % section.place)
            section.all_db = {}
            return
        name_db, free = dict(section.member_db), section.free
        for rule in section.rule_list:
            self._joined(rule, open_tuple + (section,))
            for name, member in rule.all_db.items():
                if name in name_db:
                    self.fault(section.this.entry, "'%s' stands twice: '%s' brings it "
                               "again" % (name, rule.place))
                name_db[name] = member
            if rule.all_free is None: continue
            if free is not None:
                self.fault(section.this.entry, "'%s' and '%s': a section has one free "
                           "name" % (free[0], rule.all_free[0]))
            free = rule.all_free
        section.all_db, section.all_free = name_db, free

    # --- what must go together

    def _section_checked(self, section):
        """RETURN: None. A fault per two names of the 'section' that one field
        would hold; the law of its '<this>' is one over its names."""
        field_db  = {}
        name_list = [name for name, member in section.all_db.items() if not _gone_f(member)]
        if section.all_free is not None: name_list.append(section.all_free[0])
        for name in name_list:
            other = field_db.setdefault(field_name(name), name)
            if other != name:
                self.fault(section.entry, "'%s' and '%s' would be one field, '%s'"
                           % (other, name, field_name(name)))
        if section.this is not None:
            self._law_checked(section.this, section.this.entry, section, _Sample(section))

    def _law_of_one(self, value):
        """RETURN: None. As '_law_checked', for a name described by a string."""
        self._law_checked(value, value.entry, _only_section(value), _sample_of(value))

    def _law_checked(self, value, entry, section, sample):
        """RETURN: None. A fault per function that the law of 'value' calls and
        nobody knows, and per member that the 'section' it is asked of does
        not have; 'section' None: it is asked of no section. One, where its
        units do not go together with those of the 'sample', a value of the
        kind it is asked of."""
        if value.law is None: return
        for name in value.law.call_tuple:
            if name not in self.function_db:
                self.fault(entry, "'%s': no such function => hand it in with "
                           "'function_db'" % name)
        for path in value.law.member_tuple if section is not None else ():
            self._member_checked(entry, path, section)
        why = value.law.units_refused(sample)
        if why is not None: self.fault(entry, why)

    def _member_checked(self, entry, path, section):
        """RETURN: None. A fault, where 'path', the names of 'this.a.b', leads
        to nothing in the 'section'."""
        for i, name in enumerate(path):
            if section is None: return
            member_db = {field_name(key): member for key, member in section.all_db.items()}
            if section.all_free is not None and name == field_name(section.all_free[0]):
                return
            if name not in member_db:
                self.fault(entry, "'this.%s': no such name => %s"
                           % (".".join(path[:i + 1]), ", ".join(member_db) or "there is none"))
                return
            section = _only_section(member_db[name])


def _written_section_f(text):
    """RETURN: bool, True where a '<this>' of the 'text' speaks of a section
    written in place, 'section: ...' or 'A & B'."""
    kind = _split_of(text)[0].strip().rstrip("!").strip() if isinstance(text, str) else ""
    return kind == SECTION_KIND or "&" in outside_strings(kind)


def _only_section(member):
    """RETURN: _Section, the one that 'member' is whatever is stated; None,
    it may be something else."""
    while isinstance(member, _Value):
        only = member.alternative_list[0]
        if len(member.alternative_list) > 1 or only.list_f: return None
        member = only.rule
    return member


class _Sample:
    """Stands for a record of the 'section', before there is one: each name
    with a sample of what it holds."""
    _place_db = {}

    def __init__(self, section):
        self._member_db = {field_name(key): member for key, member in section.all_db.items()}

    def _stated_f(self, name): return True

    def __getattr__(self, name):
        """RETURN: object, as '_sample_of', for the member 'name'."""
        return _sample_of(self._member_db.get(name))


def _sample_of(member):
    """RETURN: object, a value as 'member' takes it, with the unit it has: 1,
    '1 km/s', a list of one; UNSTATED, where it is no number, quantity or
    string, or one of several kinds."""
    if isinstance(member, _Section): return _Sample(member)
    kind_list = [] if member is None else [each for each in member.alternative_list
                                           if each.literal is _ABSENT]
    if len(kind_list) != 1: return UNSTATED
    only = kind_list[0]
    if only.rule is not None:                       result = _sample_of(only.rule)
    elif only.unit:                                 result = units.quantity("1 " + only.unit, only.unit)
    elif only.word in ("integer", "float", "number"): result = 1
    elif only.word == "string":                     result = "text"
    else:                                           return UNSTATED
    return (result,) if only.list_f and result is not UNSTATED else result


class Spec:
    """What a text may hold: made by 'parse_spec', and by nothing else."""
    def __init__(self, root, rule_db, function_db, class_db, own_db, function_tuple):
        self._root          = root
        self._rule_db       = rule_db
        self._function_db   = function_db
        self._own_db        = own_db
        #  THE PROGRAM'S FUNCTIONS that its laws call, each once.
        self.function_tuple = function_tuple
        #  THE CLASSES, each under the place of its section in the spec:
        #  'spec', 'spec.hosts.<any host>', 'rule.Caps'.
        self.class_db       = class_db

    def own(self, word):
        """RETURN: dict, place in the spec ('rule.Caps.timeout_sec') -> what
        is said there with '<word>', one of the program's own ('words').
        Empty, where nothing is."""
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
        return self._walked(document, _Walk(file, self._function_db))

    def _walked(self, document, walk):
        """RETURN: as 'check', by the _Walk 'walk'."""
        try: record = walk.section(self._root, document, _At())
        except RecursionError:
            return None, [SpecFault(E_SpecFault.TYPE, walk.file, document.position,
                                    "is nested too deep to be checked", "kind")]
        return record, sorted(walk.fault_list, key=lambda fault: (
                                  fault.position.line, fault.position.column))

    def printed(self):
        """RETURN: str, the spec in one form, whatever its layout: a line per
        name, what it is, what it is for."""
        line_list = _printed(self._root, 0)
        for name, rule in self._rule_db.items():
            line_list += [""] + _printed_member(name, rule, 0)
        return "".join("%s\n" % line for line in line_list)


def _printed(section, depth):
    """RETURN: list of str, the lines of what stands in 'section'."""
    line_list = []
    if section.this is not None:
        line_list.append(_printed_line(_THIS, _written(section.this, " & "), depth))
    for name, member in list(section.member_db.items()) \
                        + ([] if section.free is None else [section.free]):
        line_list += _printed_member(name if _ANY_RE.match(name) else key_text(name),
                                     member, depth)
    return line_list


def _printed_member(shown, member, depth):
    """RETURN: list of str, the lines of one name, as 'shown'."""
    if isinstance(member, _Value): return [_printed_line(shown, _written(member), depth)]
    return ["%s%s" % ("    " * depth, shown)] + _printed(member, depth + 1)


def _printed_line(shown, text, depth):
    """RETURN: str, 'port        integer: 1 <= this -- a TCP port'."""
    return "%s%-*s %s" % ("    " * depth, max(1, 24 - 4 * depth), shown, text)


class _Unasked:
    """Every function, and none is asked: for one who reads a spec without
    the program that it belongs to. A law that hangs on it is left open."""
    def __contains__(self, name): return True
    def __getitem__(self, name):  return lambda *argument_list: UNSTATED


UNASKED = _Unasked()


def _description_refused(text):
    """RETURN: True, 'text' is a description; str, why it is none. The
    function that 'spec.hwucon' calls."""
    if outside_strings(text).count("&"): _, why = _description(text, separator="&")
    else:                                _, why = _description(text)
    return True if why is None else why


@functools.lru_cache(maxsize=None)
def _of_a_spec():
    """RETURN: Spec, the one that every spec is held against."""
    function_db = {"description": _description_refused}
    with open(SPEC_OF_A_SPEC, "rb") as stream: document, _ = parse(stream, "spec.hwucon")
    return _Reader("spec.hwucon", function_db).spec(document, {})


def parse_spec(source, file, function_db=None, base_db=None):
    """
    RETURN: [0] Spec, what 'source' -- a text, bytes or a stream, as
                'hwucon.parse' takes it -- says a text may hold;
                None, where a fault stands in it: such a spec checks nothing.
            [1] list of ParseFault, every fault of the spec.

    'function_db' name -> function, those of the program that the laws call.
                  Each answers as a law uses it; where it stands as a yes or
                  no, a text is a 'no', and the reason. One that is called and
                  not handed in is a fault of the spec. UNASKED, in its place:
                  none is asked.
    'base_db'     place of a section in the spec ('rule.Caps') -> the class,
                  or tuple of classes, that its record is derived from: the
                  methods are the program's own.
    """
    document, fault_list = parse(source, file)
    if fault_list: return None, fault_list
    words = document.get("words")
    words = [] if words is None else plain._plain(words.node)
    words = tuple(each for each in words if isinstance(each, str)) \
            if isinstance(words, list) else ()
    _, fault_list = _of_a_spec()._walked(document, _Walk(
                        file, _of_a_spec()._function_db, ["<%s>" % each for each in words]))
    if fault_list: return None, fault_list
    reader = _Reader(file, {} if function_db is None else function_db, words)
    spec   = reader.spec(document, base_db or {})
    return spec, sorted(reader.fault_list, key=lambda fault: (
                            fault.position.line, fault.position.column))
