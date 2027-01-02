#! /usr/bin/env python3
# SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
#
# @hwut {
#     title:   "A spec: what a text may hold, said in a text, and a text held against it"
#     choices: ["guide", "readme", "itself", "values", "sections", "names", "rules", "types",
#               "records", "checks", "faulty", "mutated"]
#     requirements: ["test_writing_support.python.hwucon_spec"]
# }
#
"""SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
______________________________________________________________________________

PURPOSE: README SECTION 19 (H-92 to H-100): 'parse_spec', 'Spec.parse', the
         records, the faults.

CHOICES: guide     'README-spec.md', every example of it: the files written
                   as they stand there, the commands and the Python run, what
                   comes out held against what the page shows; every row of
                   its table read as a spec.
         readme    the example of the section, taken out of the README: its
                   spec, its text, and the faults that it claims.
         itself    the spec of a spec held against itself, and printed.
         values    each word of a value: what it admits, what it refuses.
         sections  free names, short forms, lists of names, what is required,
                   needed and gone, the spec's own texts of faults.
         names     words and names of one spelling; a stated name beside a
                   free one; a file name that was read as a path.
         rules     one rule in three places is one class; a rule that holds
                   itself; two rules in one section.
         types     a rule that is a value: 'kind: "port"', a list of them, one
                   narrowed by another, one that is a list; its text, its
                   check, what it admits beside; 'any', a region nobody looks
                   into.
         records   the classes, 'None' for what is not stated, places, bases,
                   the program's own words; a text that does not parse.
         checks    the program's functions: a value made, one refused, several
                   faults, a section; asked only where nothing below is wrong.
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

_cur = os.path.abspath(os.path.dirname(__file__))
while not os.path.isdir(os.path.join(_cur, "HWUT_ROOT")):
    _cur = os.path.dirname(_cur)
sys.path.insert(0, _cur)

from hwut.support.test_writing.python.hwut_runner import HwutRunner  # noqa: E402
import hwucon                                              # noqa: E402
from hwucon.spec import SPEC_OF_A_SPEC                     # noqa: E402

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
    block    = block_list()
    spec_text, text = block[1].split("\n\n", 1)
    claimed  = block[2]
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
    print("--- the table")
    for line in text.split("\n"):
        if not line.startswith("| ") or line.startswith("| To say"): continue
        cell = re.split(r"(?<!\\)\|", line)[2]
        for entry in re.findall(r"`([^`]*)`", cell):
            _, fault_list = hwucon.parse_spec("spec { %s }" % entry, "row")
            print("    %-5s %s" % ("spec" if not fault_list else "WRONG", entry))
            for fault in fault_list: print("          %s" % fault)


def test_itself():
    """RETURN: None. 'spec.hwucon' against itself."""
    with open(SPEC_OF_A_SPEC, "rb") as stream: data = stream.read()
    spec, fault_list = hwucon.parse_spec(data, "spec.hwucon")
    faults(fault_list)
    _, fault_list = spec.parse(data, "spec.hwucon")
    print("--- read as a text by the spec it states")
    faults(fault_list)
    print("--- printed")
    shown(spec.printed())


def value_db():
    """RETURN: list of (str, tuple of str): the words of one value, and the
    values it is tried with."""
    return [
        ('kind: "string"',                     ('"a"', '""', '5', 'null', '[ "a" ]', '{ }')),
        ('kind: "string", not_empty: true',    ('"a"', '" "')),
        ('kind: "string", regex: "[a-z]+"',    ('"abc"', '"abc1"')),
        ('kind: "string", regex: [ "[a-z]+", "[0-9]+" ]', ('"abc"', '"12"', '"a1"')),
        ('kind: "string", glob: "*.c"',        ('"a.c"', '"src/a.c"', '"a.C"', '"a.cc"')),
        ('kind: "string", glob: [ "*.c", "test-?.[ch]" ]', ('"x.c"', '"test-1.h"', '"test-12.h"')),
        ('kind: "string", glob: "t*", regex: ".*[0-9]"', ('"t1"', '"t"', '"1"')),
        ('kind: [ "string" ], glob: "*.c"',    ('[ "a.c", "b.h" ]',)),
        ('kind: "string", one_of: [ "a", "b" ]', ('"b"', '"c"')),
        ('kind: "integer"',                    ('5', '5.0', 'true', '"5"')),
        ('kind: "integer", constraint: ">= 1, <= 9"',   ('1', '9', '0', '10')),
        ('kind: "integer", constraint: ">= 1"', ('1', '0')),
        ('kind: "integer", constraint: "<= 9"', ('-5', '10')),
        ('kind: "integer", constraint: ">= 0, <= 255", or: [ "any" ]', ('7', '"any"', '"all"')),
        ('kind: "float"',                      ('5', '5.5', 'false')),
        ('kind: "integer", constraint: [ "< 0", ">= 0x10" ]', ('-1', '0', '16')),
        ('kind: "number", constraint: "> 0, < 1"', ('0.5', '0', '1')),
        ('kind: "number", constraint: "> 0", or: [ null ]', ('null', '3', '-3')),
        ('kind: "boolean"',                    ('true', '1')),
        ('kind: "any"',                        ('null', '[ 1, "a" ]', '{ a: 1 }')),
        ('kind: [ "string" ]',                 ('[ "a", "b" ]', '"a"', '[ ]', '[ "a", 5 ]', 'null')),
        ('kind: [ "string" ], not_empty: true', ('[ ]', '[ "a", "" ]')),
        ('kind: [ "string" ], once: true',     ('[ "a", "b", "a" ]',)),
        ('kind: [ "string" ], length: 2, or: [ false, [ ] ]',
                                               ('[ "<<", ">>" ]', '[ "<<" ]', 'false', '[ ]', 'true')),
        ('kind: [ "integer" ], constraint: ">= 1, <= 9"', ('[ 1, 10 ]',)),
        ('kind: [ "string" ], one_of: [ "a", "b" ]', ('[ "b", "c" ]',)),
        ('kind: "integer", text: "\'<key>\' is a port, no <value>"', ('5', '"x"')),
    ]


def test_values():
    """RETURN: None. Per value of a spec: what each text reads to."""
    for words, value_tuple in value_db():
        print("--- x { %s }" % words)
        spec = spec_of("spec { x { %s } }" % words)
        for value in value_tuple:
            record, fault_list = spec.parse("x: " + value, "text")
            print("    %-18s %s" % (value, fault_list[0].message if fault_list
                                           else "=> %r" % (record.x,)))


def test_sections():
    """RETURN: None. What a section may be written as, and what it must hold."""
    held("""spec {
    deploy { short_for: "flash"
             flash { kind: "string" }, retries { kind: "integer" } }
    choices { list_of_names: true
              "<choice>" { name_regex: "[a-z]+", depth { kind: "integer" } } }
    limit-of { "<name>" { kind: "number" } }
}""", 'deploy: "x"', 'deploy { flash: "x", retries: 2 }', 'deploy: 5',
      'choices: [ "a", "b" ]', 'choices { a { depth: 1 }, B { } }',
      'choices: [ "a", "a", 3 ]', 'choices: "a"', 'limit-of { a: 1, b: 2.5, c: "x" }')
    held("""spec {
    launch { kind: "string", needs: [ "alive" ] }
    alive  { kind: "string", missing: "how does one see that it stands?" }
    name   { kind: "string", required: true }
    sign   { gone: "'sign' is struck => delete the entry" }
    caps   { required: true, network { kind: "boolean" } }
}""", 'name: "a", caps { }', 'launch: "x", sign: true', 'name: "a", caps: 5')
    held("""spec {
    unknown: "only 'host', not '<key>'"
    host {
        text: "'host' is a section"
        "<host>" {
            said:    "host '<host>'"
            unknown: "'<key>' is unknown; there are <keys>"
            port  { kind: "integer", text: "'<key>' is a port, not <value>" }
            user  { kind: "string", required: true, missing: "who logs in?" }
            caps  { memory { kind: "integer" } }
        }
    }
}""", 'hosts { }', 'host: 1', 'host { a: 5, b { port: "x", usr: "me", caps { memory: "x" } } }')


def test_names():
    """RETURN: None. Words and names, stated and free."""
    held("""spec {
    kind { kind: "string" }, or { kind: "integer" }
    use  { use { kind: "string" } }
}""", 'kind: "a", or: 5, use { use: "b" }', 'kind { }')
    held("""spec { entry { doc: "the word, beside a name of its spelling", use: [ "names" ] } }
rule { names { doc { kind: "string" } } }""", 'entry { doc: "x" }')
    held("""spec {
    path { kind: [ "string" ] }
    "<variable>" { kind: "string" }
}""", 'path: [ "a", "b" ], HOME: "/h"', 'HOME: 5')
    held("""spec { apps { "<file>" { title { kind: "string" } } } }""",
         'apps { test-a.py { title: "x" } }', 'apps { "test-a.py" { title: "x" } }')


def test_rules():
    """RETURN: None. What stands in more than one place."""
    text = """spec { caps { use: [ "caps" ] }, build { target { kind: "string" }, caps { use: [ "caps" ] } }
       both { use: [ "caps", "more" ], own { kind: "integer" } } }
rule { caps { said: "caps", timeout { kind: "number" } }, more { extra { kind: "string" } } }"""
    held(text, 'caps { timeout: 1 }, build { caps { timeout: 2 } }, both { timeout: 3, extra: "x", own: 4 }',
         'caps { time: 1 }')
    spec = spec_of(text)
    print("--- classes")
    for place, each in spec.class_db.items():
        print("    %-16s %-10s %s" % (place, each.__name__,
                                      ", ".join(f.name for f in fields(each)
                                                if not f.name.startswith("_"))))
    held("""spec { toolbox { use: [ "toolbox" ] } }
rule { toolbox { "<tool>" { call { kind: "string" }, toolbox { use: [ "toolbox" ] } } } }""",
         'toolbox { make { call: "make" }, dev { toolbox { gcc { call: "gcc" }, in { toolbox { x { cal: "x" } } } } } }',
         'toolbox { dev { toolbox { gcc { call: "gcc" } } } }')


def test_types():
    """RETURN: None. A value that is described once and stands in many places."""
    held("""spec {
    listen  { kind: "port", required: true }
    forward { kind: [ "port" ], once: true }
    pair    { kind: [ "port" ], length: 2 }
    user    { kind: "user-port" }
    wait    { kind: [ "delay" ] }
    first   { kind: "delay", one_of: [ 1, 2 ] }
    path    { kind: "path-list", length: 2 }
}
rule {
    user-port { kind: "port", constraint: ">= 1024" }
    port      { kind: "integer", constraint: ">= 1, <= 65535", doc: "a TCP port" }
    delay     { kind: "number", constraint: "> 0", or: [ null ] }
    path-list { kind: [ "string" ], not_empty: true, once: true, glob: "/*" }
}""", 'listen: 22, forward: [ 80, 443 ], pair: [ 1, 2 ], user: 8080, wait: [ 1, null ], first: 2, path: [ "/a", "/b" ]',
      'listen: 0', 'listen: 1, forward: [ 80, 70000, 80 ]', 'listen: 1, forward: [ 80, 80 ]',
      'listen: 1, pair: 5', 'listen: 1, user: 80', 'listen: 1, user: 70000', 'listen: 1, wait: [ 1, -1 ]',
      'listen: 1, first: 3', 'listen: 1, first: null',
      'listen: 1, path: "/a"', 'listen: 1, path: [ "/a", "b" ]', 'listen: 1, path: [ "/a", "/a" ]', '')
    print("--- printed")
    shown(spec_of("""spec { a { kind: "port", required: true }, b { kind: [ "port" ] }, c { kind: "low", or: [ 0 ] } }
rule { port { kind: "integer", constraint: ">= 1", doc: "a TCP port" }, low { kind: "port", constraint: "< 1024" }
       caps { a { kind: "port" } } }""").printed())
    def known(value, place):
        """RETURN: (int, None), ten times the value; (None, str), it is 13."""
        if value == 13: return None, "%s: not 13" % place.said
        return 10 * value, None
    def small(value, place):
        """RETURN: (int, None); (None, str), what the rule's own check made of
        the value is over 100."""
        return (value, None) if value <= 100 else (None, "%s: %s is over 100" % (place.said, value))
    held("""spec { one { kind: "port", check: "small" }, many { kind: [ "port" ] } }
rule { port { kind: "integer", check: "known", text: "'<key>' takes port numbers, not <value>" } }""",
         'one: 5, many: [ 1, 2 ]', 'one: 50', 'one: "x"', 'many: [ 1, 13, 13, 2 ]', 'many: [ 1, "x" ]',
         check_db={"known": known, "small": small})
    held('spec { notes { kind: "any" }, title { kind: "string" } }',
         'notes { what: [ 1, "two" ], deep { er: true } }', 'notes: [ { a: 1 }, 2 ], title: 5')


class Limits:
    """What a program adds to the records of a section."""
    def over(self, second_n):
        """RETURN: bool, True where 'second_n' is beyond the limit stated."""
        return self.timeout is not None and second_n > self.timeout


def test_records():
    """RETURN: None. What a program gets."""
    text = """words: [ "unit" ]
spec {
    caps      { use: [ "caps" ] }
    write-dir { kind: [ "string" ] }
    from      { kind: "integer", unit: "ms" }
    env       { path { kind: "string" }, "<variable>" { kind: "string" } }
}
rule { caps { timeout { kind: "number", or: [ null ], unit: "s" }, memory { kind: "integer" } } }"""
    shown(text)
    spec = spec_of(text, base_db={"rule.caps": Limits})
    rig, fault_list = spec.parse('caps { timeout: 5 }\nwrite-dir: "a"\nenv { HOME: "/h", path: "p" }', "rig")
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
    print("--- a text with a fault of its own is not held against the spec")
    record, fault_list = spec.parse('caps { timeout: }\nfoo: 1', "rig")
    print("    %r" % (record,))
    faults(fault_list)
    print("--- the room for faults")
    faults(spec.parse('a: 1\nb: 2\nc: 3', "rig", fault_max=2)[1])


def test_checks():
    """RETURN: None. The functions of a program."""
    def doubled(value, place):
        """RETURN: (int, None), the value made into another."""
        return 2 * value, None
    def known(value, place):
        """RETURN: (str, None); (None, str), the value is not one of ours."""
        if value in ("make", "cmake"): return value, None
        return None, "%s: %s is none of make, cmake" % (place.said, value)
    def each(value, place):
        """RETURN: (tuple, None); (None, list), a fault per item in capitals."""
        bad = [place.fault("'%s' shouts" % node.value, node.position, hwucon.E_SpecFault.VOCABULARY)
               for node in place.node.item_list if node.value.isupper()]
        return value, bad
    def ordered(record, place):
        """RETURN: (record, None); (None, str), the bounds are the wrong way."""
        if record.low <= record.high: return record, None
        return None, "%s: low is above high" % place.said
    held("""spec {
    n     { kind: "integer", check: "doubled" }
    with  { kind: "string",  check: "known" }
    names { kind: [ "string" ], check: "each" }
    span  { check: "ordered", low { kind: "integer" }, high { kind: "integer" } }
}""", 'n: 4, with: "make", names: [ "a" ], span { low: 1, high: 2 }',
      'with: "ant"', 'names: [ "a", "B", "C" ]', 'span { low: 3, high: 2 }',
      'span { low: "x", high: 2 }',
      check_db={"doubled": doubled, "known": known, "each": each, "ordered": ordered})
    print("--- a check that nobody hands in")
    spec_of('spec { a { kind: "string", check: "nobody" } }', check_db={"known": known})


FAULTY = (
    '',
    'spec: 5',
    'spec { a { kind: "strng" } }',
    'spec { a { kind: [ "string", "integer" ] } }',
    'spec { a { kind: "string", requird: true } }',
    'spec { a { kind: "string", required: "yes" } }',
    'spec { a: "string" }',
    'spec { a { kind: "string", b { kind: "string" } } }',
    'spec { a { kind: "string", constraint: "> 1" } }',
    'spec { a { kind: "integer", glob: "x", regex: "x" } }',
    'spec { a { kind: "integer", once: true } }',
    'spec { a { constraint: "> 1" } }',
    'spec { a { kind: "integer", constraint: "> 5, < 3" } }',
    'spec { a { kind: "integer", constraint: "> 5, <= 5" } }',
    'spec { a { kind: "integer", constraint: [ "> 5", "5" ] } }',
    'spec { a { kind: "integer", constraint: "= 5" } }',
    'spec { a { kind: "integer", constraint: "=> 5" } }',
    'spec { a { kind: "integer", constraint: "> 5," } }',
    'spec { a { kind: "integer", constraint: "> x" } }',
    'spec { a { kind: "integer", constraint: "" } }',
    'spec { a { kind: "integer", constraint: 5 } }',
    'spec { a { kind: "integer", one_of: [ "x" ] } }',
    'spec { a { kind: "string", regex: [ "a", "(" ] } }',
    'spec { a { kind: "string", name_glob: "a*" } }',
    'spec { a { use: [ "nope" ] } }',
    'spec { a { use: [ "port" ] } }\nrule { port { kind: "integer" } }',
    'spec { a { kind: "caps" } }\nrule { caps { x { kind: "string" } } }',
    'spec { a { kind: "prt" } }\nrule { port { kind: "integer" }, caps { } }',
    'spec { a { kind: "b" } }\nrule { b { kind: "c" }, c { kind: "b" }, d { kind: "d" } }',
    'spec { a { kind: [ "names" ] } }\nrule { names { kind: [ "string" ] } }',
    'spec { a { kind: "port", glob: "x", one_of: [ 5, "x", 0 ] } }\nrule { port { kind: "integer", constraint: "> 0" } }',
    'rule { string { kind: "integer" }, port { kind: "integer", required: true } }\nspec { }',
    'spec { a { use: [ "r" ] } }\nrule { r { use: [ "r" ] } }',
    'spec { use: [ "r", "s" ] }\nrule { r { x { kind: "string" } }, s { x { kind: "string" } } }',
    'spec { use: [ "r" ] }\nrule { r { required: true } }',
    'spec { "<a>" { kind: "string" }, "<b>" { kind: "string" } }',
    'spec { a { short_for: "x", y { kind: "string" } } }',
    'spec { a { list_of_names: true, y { kind: "string" } } }',
    'spec { a { kind: "string", needs: [ "b" ] } }',
    'spec { a-b { kind: "string" }, a_b { kind: "string" } }',
    'rule { r { } }\nspecs { }',
    'spec { a { kind: } }',
)


def test_faulty():
    """RETURN: None. Specs that cannot be meant."""
    for text in FAULTY:
        print("--- text")
        shown(text)
        spec, fault_list = hwucon.parse_spec(text, "spec")
        for fault in fault_list: print("  => %s" % fault)
        print("  => %s" % ("a spec" if spec else "no spec"))


TYPED_SPEC = """spec { a { kind: "port" }, b { kind: [ "port" ], length: 2 }, c { kind: "names", one_of: [ "x" ] }
       d { kind: "low", constraint: "> 5", or: [ null ] }, e { use: [ "both" ] } }
rule { port { kind: "integer", constraint: ">= 1" }, low { kind: "port", constraint: "< 9" }
       names { kind: [ "string" ], once: true }, both { f { kind: "low" }, g { use: [ "both" ] } } }"""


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
    with open(SPEC_OF_A_SPEC, encoding="utf-8") as stream: of_spec = stream.read()
    spec_text, text = block_list()[1].split("\n\n", 1)
    stream = random.Random(67)
    spec   = spec_of(spec_text)
    clean_n = placeless_n = 0
    source = (spec_text, of_spec, TYPED_SPEC)
    for k in range(3000):
        _, fault_list = hwucon.parse_spec(mutated(source[k % 3], stream), "spec")
        clean_n     += not fault_list
        placeless_n += any(fault.position is None for fault in fault_list)
    for _ in range(3000):
        _, fault_list = spec.parse(mutated(text, stream), "text")
        placeless_n += any(fault.position is None for fault in fault_list)
    print("    3000 broken specs, 3000 broken texts: read, none raised")
    print("    some of the specs still are one: %s" % (0 < clean_n < 3000))
    print("    faults without a place: %i" % placeless_n)


HwutRunner(sys.argv,
           "A spec: what a text may hold, said in a text;", {
    "guide":    test_guide,
    "readme":   test_readme,
    "itself":   test_itself,
    "values":   test_values,
    "sections": test_sections,
    "names":    test_names,
    "rules":    test_rules,
    "types":    test_types,
    "records":  test_records,
    "checks":   test_checks,
    "faulty":   test_faulty,
    "mutated":  test_mutated,
}).run()
