#! /usr/bin/env python3
# SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
#
# @hwut {
#     title:   "A spec: what a text may hold, said in a text, and a text held against it"
#     choices: ["guide", "readme", "itself", "kinds", "laws", "sections",
#               "types", "units", "records", "functions", "faulty", "mutated"]
#     requirements: ["test_writing_support.python.hwucon_spec"]
# }
#
"""SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
______________________________________________________________________________

PURPOSE: README SECTION 19 (H-92 to H-102): 'parse_spec', 'Spec.parse', the
         records, the faults.

CHOICES: guide     'README-spec.md', every example of it: the files written
                   as they stand there, the commands and the Python run, what
                   comes out held against what the page shows; every row of
                   its table of laws read as a spec.
         readme    the example of section 19, taken out of the README: its
                   spec, its text, and the faults that it claims.
         itself    the spec of a spec held against itself, and printed.
         kinds     each kind, lists, one or the other, values by name: what
                   it admits and what it refuses.
         laws      the language of laws: what holds, what does not, what
                   cannot be answered, what is not stated, and what is no law.
         sections  '<this>', free names, names that the spec itself uses, a
                   file name that was read as a path, what is gone.
         types     values and sections under a name; one narrowed by another;
                   names taken from two; a section that holds itself.
         units     quantities: what a text may state and what the program gets,
                   laws with units, temperatures, bits; laws whose units do
                   not go together; 'pint' is missing.
         records   the classes, 'None' for what is not stated, places, bases,
                   the program's own words, what a fault carries; a text that
                   does not parse; nesting without end.
         functions the program's: a 'no' with its reason, one within a law,
                   one that nobody hands in, one that is not asked.
         faulty    specs that say nothing sensible: each told so.
         mutated   specs and texts broken at random: nothing raises, every
                   fault has a place.
______________________________________________________________________________
"""
import doctest
import os
import random
import re
import subprocess
import sys
import tempfile
from dataclasses import fields
from unittest    import mock

_cur = os.path.abspath(os.path.dirname(__file__))
while not os.path.isdir(os.path.join(_cur, "HWUT_ROOT")):
    _cur = os.path.dirname(_cur)
sys.path.insert(0, _cur)

from hwut.support.test_writing.python.hwut_runner import HwutRunner  # noqa: E402
import hwucon                                              # noqa: E402
from hwucon      import units                               # noqa: E402
from hwucon.law  import law_of                             # noqa: E402
from hwucon.spec import SPEC_OF_A_SPEC, _description_refused                     # noqa: E402

README = os.path.join(_cur, "hwucon", "README.txt")


def shown(text, indent="    "):
    """RETURN: None. 'text', each line behind 'indent'."""
    for line in text.strip("\n").split("\n"): print((indent + line).rstrip())


def faults(fault_list):
    """RETURN: None. Each fault on a line; 'no fault', where there is none."""
    for fault in fault_list: print("    %s" % fault)
    if not fault_list: print("    no fault")


def spec_of(text, **more):
    """RETURN: Spec of 'text'; None, its faults printed."""
    spec, fault_list = hwucon.parse_spec(text, "spec", **more)
    if fault_list: faults(fault_list)
    return spec


def held(spec_text, *text_tuple, show_f=True, **more):
    """RETURN: None. The spec, then each text with its faults and, where it
    has none, what it reads to."""
    print("--- spec")
    shown(spec_text)
    spec = spec_of(spec_text, **more)
    if spec is None: return
    for text in text_tuple:
        print("--- text")
        shown(text)
        record, fault_list = spec.parse(text, "text")
        for fault in fault_list: print("  => %s" % fault)
        if show_f and not fault_list: print("  => %r" % (record,))


def block_list():
    """RETURN: list of str, the indented blocks of README section 19, each
    without its indentation."""
    with open(README, encoding="utf-8") as stream: text = stream.read()
    text   = text[text.index("\n19 A SPEC"):]
    result = [[]]
    for line in text.split("\n"):
        if line.startswith("    "): result[-1].append(line[4:])
        elif not line.strip() and result[-1]: result[-1].append("")
        elif result[-1]: result.append([])
    return ["\n".join(block).strip("\n") for block in result if block]


def test_readme():
    """RETURN: None. The README's example, and whether it reads as claimed."""
    spec_text, text, claimed = block_list()[:3]
    spec     = spec_of(spec_text)
    shown(text)
    _, fault_list = spec.parse(text, "rig.conf")
    print("--- its faults")
    faults(fault_list)
    print("--- as the README claims them: %s"
          % ("\n".join(map(str, fault_list)) == claimed))


def guide_block_list(text):
    """RETURN: list of (str, str), the fenced blocks of the page 'text': what
    stands behind the fence, and the block."""
    return re.findall(r"^```([^\n]*)\n(.*?)^```$", text, re.M | re.S)


def console_wrong(block, directory):
    """RETURN: list of str, per command of the console 'block' whose output in
    'directory' is not what the block shows, where '...' stands for anything
    on one line: the command and what came."""
    wrong = []
    env   = dict(os.environ, LC_ALL="C.UTF-8",
                 PATH=os.path.join(_cur, "hwucon", "bin") + os.pathsep + os.environ["PATH"])
    for part in re.split(r"^\$ ", block, flags=re.M)[1:]:
        command, _, shown_text = part.partition("\n")
        done = subprocess.run(["bash", "-c", command], cwd=directory, env=env, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        pattern = ".*".join(re.escape(each) for each in shown_text.split("..."))
        if not re.fullmatch(pattern, done.stdout): wrong.append("$ %s\n%s" % (command, done.stdout))
    return wrong


def python_wrong(block, name_db):
    """RETURN: list of str, where the Python 'block' gives something else than
    it shows. It knows the names of 'name_db', and its own are entered there."""
    wrong = []
    test  = doctest.DocTestParser().get_doctest(block, name_db, "guide", None, 0)
    doctest.DocTestRunner(verbose=False).run(test, out=wrong.append, clear_globs=False)
    name_db.update(test.globs)
    return wrong


def test_guide():
    """RETURN: None. 'README-spec.md', followed from its first line to its
    last in an empty directory."""
    with open(os.path.join(_cur, "hwucon", "README-spec.md"), encoding="utf-8") as stream:
        text = stream.read()
    here, name_db = os.getcwd(), {}
    with tempfile.TemporaryDirectory() as directory:
        os.chdir(directory)
        for kind, block in guide_block_list(text):
            first = block.split("\n")[0]
            if " file=" in kind:
                with open(kind.partition(" file=")[2], "w", encoding="utf-8") as stream:
                    stream.write(block)
                print("    file     %s" % kind.partition(" file=")[2])
                continue
            if   kind == "console": wrong = console_wrong(block, directory)
            elif kind == "python":  wrong = python_wrong(block, name_db)
            else: continue
            print("    %-8s %-58s %s" % (kind, first[:58], "holds" if not wrong else "WRONG"))
            for each in wrong: shown(each, "        ")
        os.chdir(here)
    print("--- the table of laws")
    for line in text[text.index("## Which law"):].split("\n"):
        if not re.match(r"\| .*\| `", line): continue
        entry = re.split(r"(?<!\\)\|", line)[2].strip().strip("`").replace("\\|", "|")
        if not entry.startswith("<this>"): entry = "a: " + entry
        row = "spec { s { %s, launch: 'x', alive: 'x' } }\nrule { Server { } }" % entry
        _, fault_list = hwucon.parse_spec(row.replace("'x'", '"string"'), "row")
        print("    %-5s %s" % ("spec" if not fault_list else "WRONG", entry))
        for fault in fault_list: print("          %s" % fault)


def test_itself():
    """RETURN: None. 'spec.hwucon' against itself."""
    with open(SPEC_OF_A_SPEC, "rb") as stream: data = stream.read()
    function_db = {"description": _description_refused}
    spec, fault_list = hwucon.parse_spec(data, "spec.hwucon", function_db)
    faults(fault_list)
    _, fault_list = spec.parse(data, "spec.hwucon")
    print("--- read as a text by the spec it states")
    faults(fault_list)
    print("--- printed")
    shown(spec.printed())


KIND_LIST = [
    ("string",            ('"a"', '""', '5', 'null', '[ "a" ]', '{ }')),
    ("integer",           ('5', '0x10', '5.0', 'true', '"5"')),
    ("float",             ('5', '5.5', 'false')),
    ("number",            ('5', '5.5', 'true')),
    ("boolean",           ('true', '1')),
    ("any",               ('null', '[ 1, "a" ]', '{ a: 1 }')),
    ("[string]",          ('[ "a", "b" ]', '"a"', '[ ]', '[ "a", 5 ]', 'null')),
    ("[string] | string", ('[ "a", "b" ]', '"a"', '5', '[ 5 ]')),
    ("[any]",             ('[ 1, [ 2 ], { a: 3 } ]', '{ a: 1 }')),
    ("integer | 'any'",   ('7', '"any"', '"all"')),
    ("integer | 'any': 0 <= this <= 255", ('7', '"any"', '300')),
    ("number | null",     ('3', 'null', '"x"')),
    ("string | [integer]", ('"a"', '[ 1, 2 ]', '5', '[ 1, "a" ]', '[ "a" ]')),
    ("string | integer: this != 5", ('"a"', '4', '5')),
    ("0 | 1 | 'a|b'",     ('0', '1', '"a|b"', '2', 'false')),
    ("string: this != 'a: b -- c'  --  not that one", ('"a"', '"a: b -- c"')),
]


def test_kinds():
    """RETURN: None. Per kind: what each text reads to."""
    for words, value_tuple in KIND_LIST:
        print("--- x: \"%s\"" % words)
        spec = spec_of('spec { x: "%s" }' % words)
        if spec is None: continue
        for value in value_tuple:
            record, fault_list = spec.parse("x: " + value, "text")
            print("    %-22s %s" % (value, fault_list[0].message if fault_list
                                           else "=> %r" % (record.x,)))


LAW_LIST = [
    ("1 < this <= 23 and this % 2 == 0",   (8, 9, 1)),
    ("this < 0 or this > 100",             (-1, 50, 101)),
    ("not this == 5",                      (4, 5)),
    ("(this + 1) * 2 - -3 >= 2 ** 3",      (1, 2)),
    ("this // 2 == 3 and this / 2 == 3.5", (7, 6)),
    ("this in (1, 2, 3)",                  (2, 4)),
    ("this not in ['a', 'b']",             ("c", "a")),
    ("regex(this, 'otto|fritz')",          ("otto", "otto2")),
    (r"regex(this, '\d+\.\d')",            ("12.5", "12x5")),
    ("glob(this, '*.[ch]')",               ("src/a.c", "a.C")),
    ("len(this) > 0 and this[0].isupper()", ("Otto", "otto", "")),
    ("this[0].isupper()",                  ("",)),
    ("this.startswith('a') and this.count('b') == 2", ("abb", "ab")),
    ("unique(this) and len(this) == 2",    ((1, 2), (1, 1))),
    ("max(this) - min(this) < 5",          ((1, 4), (1, 9))),
    ("hypot(3, this) == 5 and isclose(1 + sin(pi), 1)", (4,)),
    ("this == null or this",               (None, True, False)),
    ("key == 'name' and this == 'this'",   ("this",)),
    ("this < 5",                           ("a",)),
    ("this",                               (5, "a")),
    ("1 / this > 0",                       (0,)),
    ("this ** 65 > 1 or 10 ** 10 ** 10 > 1", (1,)),
    ("this * 1000000000 == 'a'",           ("a",)),
]

NO_LAW_TUPLE = (
    "1 <", "", "x < 5", "this + 1", "5", "'a'", "-this", "this = 5",
    "__import__('os')", "this.__class__ == 1", "this.upper == 1", "this.format() == 'a'",
    "[x for x in this] == 1", "(lambda: 1)() == 1", "f'{this}' == 'a'", "b'a' == this",
    "this if this else 1", "len == 1", "len(this, key=1) == 1", "stated() or true",
    "regex(this, '(')", "this; this", "this is 5", "(this)(1) == 1", "this[1:2] == 'a'",
    "... == 1", "1j == this", "(" * 500 + "this" + ")" * 500)


def test_laws():
    """RETURN: None. Each law, and what it says to each value."""
    for text, value_tuple in LAW_LIST:
        law, why = law_of(text)
        print("--- %s" % text)
        for value in value_tuple:
            answer, said, more = law.asked(value, "name", {})
            print("    %-10r %s%s" % (value, "holds" if answer else "does not hold",
                                      more and ": %s" % more))
    print("--- what is not stated is nothing to object to")
    held("""spec {
    a { <this>: "section: this.low <= this.high and this.low > 0", low: "number", high: "number | null" }
    b { <this>: "section: not this.x == 1", x: "integer" }
    c { <this>: "section: stated(this.alive) or not stated(this.launch)", launch: "string", alive: "string" }
    d { <this>: "section: this.in.write_dir != 'x'", in { write-dir: "string" } }
}""".replace("this.in.", "this.in_."), 'a { high: 1 }', 'a { low: 0 }', 'a { low: 2, high: 1 }', 'a { low: 2, high: null }',
         'b { }', 'b { x: 1 }', 'c { launch: "x" }', 'c { launch: "x", alive: "y" }', 'c { }',
         'd { }', 'd { in { write-dir: "x" } }')
    print("--- no laws")
    for text in NO_LAW_TUPLE:
        law, why = law_of(text)
        if law is not None: why = "'%s' calls the program: %s" % (text, law.call_tuple)
        print("    %s" % (why if len(text) < 100 else why and "'((( ... )))' is no law"))


def test_sections():
    """RETURN: None. What a section admits, and what '<this>' says of it."""
    held("""spec {
    caps   { <this>: "section!: this.low <= this.high -- the limits", low: "number", high: "number!" }
    power  { supply { volt: "number" } }
    env    { path: "[string]", <any variable>: "string" }
    hosts  { <any host> { <this>: "section: regex(key, '[a-z]+')", port: "integer!" } }
    sign:  "gone -- delete the entry"
    empty  { }
}""", 'caps { low: 1, high: 2 }, power { supply { volt: 5 } }, env { path: [ "a" ], HOME: "/h" }, hosts { a { port: 1 } }, empty { }',
      '', 'caps { }', 'caps { low: 3, high: 2 }', 'caps: 5', 'caps { high: 1 }, power { supply { amp: 1 }, suply { } }',
      'caps { high: 1 }, env { HOME: 5, path: 6 }', 'caps { high: 1 }, hosts { Alpha { port: 1 }, b { prt: 1 }, c: 5 }',
      'caps { high: 1 }, sign: true, empty { a: 1 }')
    print("--- names that the spec uses itself")
    held("""spec { kind: "string", this: "string", rule: "integer", any: "string", use { spec: "string", words: "string" } }""",
         'kind: "a", this: "b", rule: 1, any: "c", use { spec: "d", words: "e" }')
    print("--- a name that was read as a path")
    held('spec { apps { <any file> { title: "string" } } }',
         'apps { test-a.py { title: "x" } }', 'apps { "test-a.py" { title: "x" } }')


def test_types():
    """RETURN: None. What is described once and stands in many places."""
    held("""spec {
    listen:  "Port!"
    forward: "[Port]: len(this) <= 2"
    admin:   "Port: this >= 1024"
    low:     "Low | null"
    wait:    "[Delay]"
    first:   "Server"
    backup:  "[Server] | Server"
    relay:   "Ports | Port"
    either:  "string | Server"
    full     { <this>: "Server & Login: this.name != this.user", room: "string" }
    tree:    "Folder"
}
rule {
    Port:   "integer: 1 <= this <= 65535 -- a TCP port"
    Ports:  "[Port]: len(this) <= 2"
    Low:    "Port: this < 1024"
    Delay:  "number | null: this > 0"
    Server  { <this>: "section: this.name != 'x'", name: "string!", port: "Port" }
    Login   { user: "string" }
    Folder  { files: "[string]", folders: "[Folder]" }
}""", 'listen: 22, forward: [ 80, 443 ], admin: 8080, low: null, wait: [ 1, null ], first { name: "a", port: 1 }, backup { name: "b" }, either: "c"',
      'listen: 0', 'listen: "x"', 'listen: 1, forward: [ 80, 70000, 0 ]', 'listen: 1, forward: [ 1, 2, 3 ]',
      'listen: 1, forward: 80', 'listen: 1, relay: 80', 'listen: 1, relay: [ 80 ]', 'listen: 1, relay: [ 1, 2, 3 ]', 'listen: 1, relay: 0',
      'listen: 1, admin: 80', 'listen: 1, admin: 70000', 'listen: 1, low: 2000, wait: [ 1, -1, "x" ]',
      'listen: 1, first { }', 'listen: 1, first { name: "x" }', 'listen: 1, backup: [ { name: "a" }, { port: 0 }, 5, { nme: "b" } ]',
      'listen: 1, either { name: 5 }', 'listen: 1, either: 5', 'listen: 1, either: [ 1 ]',
      'listen: 1, full { name: "a", user: "b", room: "c" }', 'listen: 1, full { name: "a", user: "a" }', 'listen: 1, full { name: "x", user: "b" }',
      'listen: 1, tree { files: [ "a" ], folders: [ { files: [ "b", "c" ] }, { folders { file: "d" } } ] }')


UNIT_LIST = [
    ("quantity(km/s): this > 1e-3 c",  ('"3e8 m/s"', '"400km/s"', '"3 m/s"', '400', '"400"', '"3 kg"', '"fast"')),
    ("quantity(time)",                 ('"5 min"', '"1.5e3 ms"', '"-2 s"', '"5 m"', '"2*3 s"', '"1 s s"')),
    ("quantity(s): this <= 300 us and this in (300 us, 1 us)",
                                       ('"300 us"', '"0.3 ms"', '"0.0003 s"', '"0.31 ms"', '"1e-6 s"')),
    ("quantity(degC): 0 degC < this < 300 K", ('"5 degC"', '"280 K"', '"0 degC"', '"273.15 K"', '"40 degC"', '"5 delta_degC"')),
    ("quantity(delta_degC)",           ('"5 delta_degC"', '"5 degC"')),
    ("quantity(MB/s): this >= 100 Mb/s", ('"12.5 MB/s"', '"12.4 MB/s"', '"1 Gb/s"', '"10 GHz"')),
    ("quantity(percent): this <= 1",   ('"5 %"', '"100 percent"', '"2e6 ppm"', '5')),
    ("quantity(EUR)",                  ('"5 EUR"', '"5 USD"')),
    ("quantity(s) | null | 'never': this > 0 s", ('"1 s"', 'null', '"never"', '"0 s"', '"ever"')),
    ("quantity(s) | number",           ('"1 min"', '5', '"5"')),
    ("[quantity(ms)]: sum(this) < 1 s", ('[ "0.1 s", "1 us" ]', '[ ]', '[ "0.5 s", "600 ms" ]', '[ 5 ]', '"1 s"')),
    ("[quantity(m)]: this[0] == max(this) and unique(this) and this != (1 m, 2 m)", ('[ "2 m", "150 cm" ]', '[ "1 m", "2 m" ]', '[ "1 m", "100 cm" ]')),
    ("quantity(s): this % 1 s == 0 s and 2 * this >= 4 s and this ** 2 < 100 s**2 and this / 1 s != 3",
                                       ('"2 s"', '"2500 ms"', '"1 s"', '"3000 ms"', '"10 s"')),
    ("quantity(m): abs(this) < 2 m*len('ab') and -this < 1 m and round(this, 1) == this and sqrt(this * this) == this",
                                       ('"3.5 m"', '"4 m"', '"-0.5 m"', '"0.25 m"')),
]
UNIT_FAULT_LIST = [
    "quantity", "quantity()", "quantity(foo)", "quantity(1 s)", "[quantity]", "Quantity(s)",
    "quantity(s): this > 0", "quantity(s): this < 5 kg", "quantity(s): this < 5 foo", "quantity(s): this + 1 < 5 s",
    "quantity(s): this > 0 s and this < 5 kg", "integer: this < 5 km", "[quantity(s)]: this[0] < 1 m",
    "quantity(s): sin(this) < 1", "quantity(s): 2 ** this > 1", "quantity(degC): this * 2 < 50 degC",
    "quantity(EUR): this < 5 USD", "string: len(this) < 5 m", "quantity(s): quantity('five') > this",
]


def test_units():
    """RETURN: None. Quantities: the text's, the law's, the program's."""
    for kind, text_list in UNIT_LIST:
        print("--- x: \"%s\"" % kind)
        spec = spec_of('spec { x: "%s" }' % kind)
        for text in text_list:
            record, fault_list = spec.parse("x: " + text, "text")
            print("    %-22s %s" % (text, "=> %r" % (record.x,) if not fault_list
                                    else str(fault_list[0]).partition(": TYPE: ")[2]))
    print("--- members")
    held("""spec {
    <this>: "section: this.speed * this.time < 5 km and half(this.time) < 3000"
    speed:  "quantity(speed)", time: "Time"
}
rule { Time: "quantity(time): this > 0 s -- of the ride" }""",
         'speed: "10 m/s", time: "1 min"', 'speed: "36 km/h", time: "1 hour"', 'speed: "1 mm/s", time: "2 hour"',
         'speed: "1 m/s"', 'time: "0 ms"', function_db={"half": lambda second_n: second_n / 2})
    print("--- what the program gets")
    spec   = spec_of('spec { t: "quantity(ms)" }')
    t      = spec.parse('t: "2 s"', "text")[0].t
    print("    %r, a float: %s; %r, %r; %s" % (t, isinstance(t, float), t.unit, t.stated, t + 1))
    print("    %s" % spec.printed())
    print("--- specs with a fault")
    for kind in UNIT_FAULT_LIST:
        _, fault_list = hwucon.parse_spec('spec { x: "%s" }' % kind, "spec")
        print("    %-46s %s" % (kind, "; ".join(str(each).partition(": ")[2] for each in fault_list) or "NO FAULT"))
    print("--- numbers and words that look like units and are none")
    for law in ("this != 0x1F", "this < 1e5", "5 in (this, 1)", "1 if this else 2", "1 < this and 2 < this", "this != 2or this > 3"):
        print("    %-26s %s" % (law, hwucon.parse_spec('spec { x: "integer: %s" }' % law, "spec")[1] or "a law, without 'pint'"))
    print("--- 'pint' is missing")
    units._registry.cache_clear()
    with mock.patch.dict(sys.modules, pint=None):
        for text in ('spec { x: "quantity(s)" }', 'spec { x: "integer: this < 5 m" }', 'spec { x: "integer: this < 5" }'):
            print("    %s" % text)
            faults(hwucon.parse_spec(text, "spec")[1])
    units._registry.cache_clear()


class Limits:
    """What a program adds to the records of a section."""
    def over(self, second_n):
        """RETURN: bool, True where 'second_n' is beyond the limit stated."""
        return self.timeout is not None and second_n > self.timeout


def test_records():
    """RETURN: None. What a program gets."""
    text = """words: [ "unit" ]
spec {
    caps:      "Caps"
    write-dir: "[string]"
    from       { <this>: "integer: this > 0", <unit>: "ms" }
    env        { <unit>: 5, path: "string", <any variable>: "string" }
}
rule { Caps { timeout { <this>: "number | null", <unit>: "s" }, memory: "integer" } }"""
    shown(text)
    spec = spec_of(text, base_db={"rule.Caps": Limits})
    rig, fault_list = spec.parse('caps { timeout: 5 }\nwrite-dir: [ "a" ]\nenv { HOME: "/h", path: "p" }', "rig")
    faults(fault_list)
    print("    %r" % (rig,))
    print("    a field per name:  %r, %r" % (rig.write_dir, rig.from_))
    print("    a method of ours:  over(9) %s, over(1) %s" % (rig.caps.over(9), rig.caps.over(1)))
    for said, place in (("caps.timeout", hwucon.place_of(rig.caps, "timeout")),
                        ("caps.memory",  hwucon.place_of(rig.caps, "memory")),
                        ("caps",         hwucon.place_of(rig.caps)),
                        ("env.HOME",     hwucon.place_of(rig.env, "variable", "HOME"))):
        print("    place of %-13s %s" % (said, place))
    nothing, _ = spec.parse('caps { timeout: null }', "rig")
    print("    'null' where admitted: %r, stated at %s; not stated: %s"
          % (nothing.caps.timeout, hwucon.place_of(nothing.caps, "timeout"), rig.from_))
    try:
        rig.caps.timeout = 6
        print("    a record was written to")
    except AttributeError: print("    a record is not written to")
    print("    equal where the values are, wherever they stand: %s"
          % (spec.parse('\n\ncaps { timeout: 5 }', "b")[0].caps == rig.caps))
    print("    own words: %r, %r" % (spec.own("unit"), spec.own("other")))
    print("--- classes")
    for place, each in spec.class_db.items():
        print("    %-10s %-9s %s" % (place, each.__name__, ", ".join(
            "%s: %s" % (f.name, str(f.type).replace("hwucon.spec.", "")) for f in fields(each)
            if not f.name.startswith("_"))))
    print("--- what a fault carries")
    for fault in spec.parse('caps { time: 1, memory: "x" }, env { HOME: 1 }, from: 0', "rig")[1]:
        print("    %-8s %-18s %-26s key %s, value %s" % (fault.what, ".".join(map(str, fault.path)),
                                                        fault.place, fault.key_position, fault.position))
    print("--- a text with a fault of its own is not held against the spec")
    record, fault_list = spec.parse('caps { timeout: }\nfoo: 1', "rig")
    print("    %r" % (record,))
    faults(fault_list)
    print("--- the room for faults")
    faults(spec.parse('a: 1\nb: 2\nc: 3', "rig", fault_max=2)[1])
    print("--- nested without end")
    spec = spec_of('spec { a: "any", t: "T" }\nrule { T { t: "T" } }')
    for text in ("a: " + "[" * 20000 + "]" * 20000, "t { " * 20000 + "}" * 20000):
        faults(spec.parse(text, "rig")[1])
    faults(hwucon.parse_spec("spec { " + "t { " * 20000 + "}" * 20000 + "}", "spec")[1])


def test_functions():
    """RETURN: None. The functions of a program."""
    def known(value):
        """RETURN: True, 'value' is one of ours; str, it is not."""
        return value in ("make", "cmake") or "'%s' is none of make, cmake" % value
    def half(value):
        """RETURN: float, half of it."""
        return value / 2
    text = """spec {
    with: "string: known(this)"
    both: "[Tool]"
    n:    "integer: half(this) > 1 and known('make')"
    or:   "string: this == '' or not known(this)"
}
rule { Tool: "string: len(this) < 9 and known(this) -- a tool of ours" }"""
    held(text, 'with: "make", both: [ "make", "cmake" ], n: 4, or: "ant"', 'with: "ant"',
         'both: [ "make", "ant", "makemakemake" ]', 'n: 2', 'or: "make"',
         function_db={"known": known, "half": half})
    print("--- one that nobody hands in")
    spec_of(text, function_db={"known": known})
    print("--- none is asked: what hangs on it is left open, the rest is not")
    spec = spec_of(text, function_db=hwucon.UNASKED)
    print("    %s" % (spec.function_tuple,))
    faults(spec.parse('with: "ant", both: [ "ant", "makemakemake" ]', "text")[1])


FAULTY = (
    '',
    'spec: 5',
    'specs { }',
    'spec { a: 5 }',
    'spec { a: [ "string" ] }',
    'spec { a: "strng" }',
    'spec { a: "string, integer" }',
    'spec { a: "" }',
    'spec { a: "[string" }',
    'spec { a: "[[string]]" }',
    'spec { a: "string |" }',
    'spec { a: "string!!" }',
    'spec { a: "string --" }',
    'spec { a: "string:" }',
    'spec { a: "integer: 1 <" }',
    'spec { a: "integer: a < 5" }',
    'spec { a: "string: exists(this)" }',
    'spec { a: "gone" }',
    'spec { a: "gone! -- x" }',
    'spec { a: "gone | string -- x" }',
    'spec { a: "section" }',
    'spec { a: "A & B" }\nrule { A { }, B { } }',
    'spec { <knid>: "string" }',
    'spec { <this>: "section", <unit>: "s" }',
    'spec { a { <this>: "section: this.hig > 1", low: "number" } }',
    'spec { a { <this>: "section: this.b.c > 1", b { d: "number" } } }',
    'spec { a: "A: this.y > 1" }\nrule { A { x: "string" } }',
    'spec { a { <this>: "string", low: "number" } }',
    'spec { a { <this>: "[A]", low: "number" } }\nrule { A { } }',
    'spec { a { <this>: "Nope", low: "number" } }',
    'spec { a { <this>: "section | string", low: "number" } }',
    'spec { a { <this>: 5, b: "string" } }',
    'spec { a { <this> { }, b: "string" } }',
    'spec { a { <this>: "A", y: "string" } }\nrule { A: "string" }',
    'spec { a { <this>: "A & B" } }\nrule { A { x: "string" }, B { x: "string" } }',
    'spec { <any a>: "string", <any b>: "string" }',
    'spec { a-b: "string", a_b: "string" }',
    'spec { a: "A" }\nrule { A: "B", B: "A" }',
    'spec { a: "A" }\nrule { A: "[A]" }',
    'spec { a: "A" }\nrule { A { <this>: "A", x: "string" } }',
    'spec { a: "A" }\nrule { A: "string!" }',
    'spec { a: "A" }\nrule { A: "gone -- x" }',
    'spec { a: "integer" }\nrule { integer: "string", "a b": "string" }',
    'spec { a: "A | b" }\nrule { A { x: "string" } }',
    'spec { a: }',
)


def test_faulty():
    """RETURN: None. Specs that cannot be meant."""
    for text in FAULTY:
        print("--- text")
        shown(text)
        spec, fault_list = hwucon.parse_spec(text, "spec")
        for fault in fault_list: print("  => %s" % fault)
        if spec: print("  => a spec")


RICH_SPEC = """words: [ "unit" ]
spec { <this>: "section: stated(this.a)", a: "Port!", b: "[Port]: len(this) == 2", c: "Names | 'x' | null"
       d: "Low: this > 5 -- low", e { <this>: "Both & More", h: "string" }, t: "gone -- x", q: "quantity(ms): 2 * this < 5 s"
       n { <any n>: "integer: key != 'a' and regex(key, '[a-z]+') or this in (1, 2)" }, u { <this>: "any", <unit>: "s" } }
rule { Port: "integer: 1 <= this", Low: "Port: this < 9", Names: "[string]: unique(this)"
       Both { f: "Low", g: "[Both]" }, More { i: "any" } }"""
RICH_TEXT = """a: 5, b: [ 1, 2 ], c: [ "a", "b" ], d: 7, e { h: "x", f: 8, g: [ { f: 6 }, { g { } } ], i: [ 1, { j: 2 } ] }
n { b: 3, c: 2 }, q: "20 us", u: { k: 5.5 }"""


def mutated(text, stream):
    """RETURN: str, 'text' with one to three places broken."""
    for _ in range(stream.randint(1, 3)):
        i, k  = stream.randrange(len(text)), stream.randint(1, 12)
        piece = text[stream.randrange(len(text)):][:k]
        text  = stream.choice((text[:i] + text[i + k:], text[:i] + piece + text[i:],
                               text[:i] + piece + text[i + k:])) or "x"
    return text


def test_mutated():
    """RETURN: None. Broken at random from a fixed seed: nothing is raised,
    and every fault has a place."""
    stream = random.Random(67)
    spec   = spec_of(RICH_SPEC)
    faults(spec.parse(RICH_TEXT, "text")[1])
    with open(SPEC_OF_A_SPEC, encoding="utf-8") as handle: of_spec = handle.read()
    clean_n = placeless_n = 0
    for k in range(4000):
        broken, fault_list = hwucon.parse_spec(mutated(of_spec if k % 4 == 0 else RICH_SPEC, stream),
                                               "spec", hwucon.UNASKED)
        placeless_n += any(fault.position is None for fault in fault_list)
        if broken is None: continue
        clean_n += 1
        broken.parse(RICH_TEXT, "text")
        broken.printed()
    for _ in range(4000):
        _, fault_list = spec.parse(mutated(RICH_TEXT, stream), "text")
        placeless_n += any(fault.position is None for fault in fault_list)
    print("    4000 broken specs, 4000 broken texts: read, none raised")
    print("    some of the specs still are one: %s" % (0 < clean_n < 4000))
    print("    faults without a place: %i" % placeless_n)


HwutRunner(sys.argv,
           "A spec: what a text may hold, said in a text;", {
    "guide":     test_guide,
    "readme":    test_readme,
    "itself":    test_itself,
    "kinds":     test_kinds,
    "laws":      test_laws,
    "sections":  test_sections,
    "types":     test_types,
    "units":     test_units,
    "records":   test_records,
    "functions": test_functions,
    "faulty":    test_faulty,
    "mutated":   test_mutated,
}).run()
