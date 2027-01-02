# Specs: say what a configuration may hold

Your program reads a configuration. Someone writes `timout: 5`, or `port: 70000`,
or forgets the title. A **spec** says once what the file may hold. From it you get

- every mistake, with its line, its column, and what was expected;
- the values, as Python objects with one field per name.

Code is left only for what a spec cannot say, such as whether a file exists. The
spec is itself written in HWUCON, the configuration language that this package
reads. `pip install hwucon` brings all of it, the command `hwucon.check` too.

If you know this already and look for one word of a spec: `README.txt`,
section 19.

## The smallest example

The spec, `rig.spec.hwucon`:

```hwucon file=rig.spec.hwucon
spec {
    title { kind: "string", required: true }
    caps {
        timeout_sec { kind: "number",  constraint: "> 0" }
        memory_mb   { kind: "integer", constraint: "> 0" }
    }
}
```

A configuration, `rig.conf`, with three mistakes:

```hwucon file=rig.conf
caps {
    timeout_sec: 0
    memory: 512
}
```

Held against each other:

```console
$ hwucon.check rig.spec.hwucon rig.conf
rig.conf:1:1: VOCABULARY: states no 'title' => title: a string
rig.conf:2:18: TYPE: 'caps.timeout_sec' is a number, > 0, not 0
rig.conf:3:5: VOCABULARY: 'caps.memory' is no key => timeout_sec, memory_mb
```

`VOCABULARY` is a name that may not stand there, or is missing. `TYPE` is a value
that is not what the spec says. Behind `=>` stands what to write.

## How it works

```
   rig.conf                      rig.spec.hwucon
      |                                 |
    parse                          parse_spec
      |                                 |
      v                                 v
   the tree  ------------------->   the spec
                    walk
                      |
          +-----------+-----------+
          v                       v
      the faults              the values
   file:line:column       rig.caps.timeout_sec
```

The configuration is read into a tree. A walk goes through the tree and the spec
side by side, name by name. What does not fit becomes a fault; what fits becomes
a value.

Three things it does **not** do:

- **It writes no code.** The classes of the values are made in memory, when the
  spec is read. Add a name to the spec, and the field is there.
- **It fills in no defaults.** What the file does not state is `None`. Your
  program decides what that means.
- **It raises nothing** for what a file holds. Faults are a list, and you look
  at it.

## Reading a spec

**A spec has the shape of the file it describes.** `caps { timeout_sec ... }` in
the spec is `caps { timeout_sec ... }` in the file.

**One rule tells names from words: a name of your file holds braces `{ }`; a word
of the spec never does.** In

```
timeout_sec { kind: "number", constraint: "> 0" }
```

`timeout_sec` is a name of your file, `kind` and `constraint` are words of the
spec. This is why your file may have a name `kind` too: it would be written
`kind { kind: "string" }`.

**A name with `kind` is a value. A name without it is a section** and holds more
names.

## Growing it

Your rig gets hosts. Their names are up to whoever writes the file, and each host
has caps like the rig itself:

```hwucon file=rig.spec.hwucon
spec {
    title { kind: "string", required: true, doc: "what the rig is" }
    caps  { use: [ "caps" ] }
    hosts {
        "<host>" {
            port     { kind: "integer", constraint: ">= 1, <= 65535" }
            provides { kind: [ "string" ], once: true }
            caps     { use: [ "caps" ] }
        }
    }
}
rule {
    caps {
        timeout_sec { kind: "number",  constraint: "> 0", doc: "wall clock" }
        memory_mb   { kind: "integer", constraint: "> 0" }
    }
}
```

Two things are new:

- **`"<host>"` is a name the author chooses.** Any number of them may stand there.
  The word between `< >` is yours.
- **A `rule` is a type: a part that stands in more than one place.** `use` puts
  its names there. What stands in one place needs no rule: write it where it is.

A file that fits:

```hwucon file=rig.conf
title: "night run"
caps { timeout_sec: 900 }
hosts {
    alpha { port: 22, provides: [ "gcc", "make" ] }
    beta  { provides: "ghc", caps { memory_mb: 4096 } }
}
```

`kind: [ "string" ]` is a list of strings. One string alone counts as a list of
one, as `provides: "ghc"` shows.

Without a file to check, the same command prints the spec, one line per name:

```console
$ hwucon.check rig.spec.hwucon
title                    a string, REQUIRED -- what the rig is
caps                     as 'caps'
hosts
    <host>
        port             an integer, >= 1, <= 65535
        provides         a string or a list of them, each once
        caps             as 'caps'

caps:
    timeout_sec          a number, > 0 -- wall clock
    memory_mb            an integer, > 0
```

## Types

A rule holds either a section or one value. What it is decides how you name it:

```hwucon file=net.spec.hwucon
spec {
    server {
        listen  { kind: "port", required: true }
        forward { kind: [ "port" ] }
        admin   { kind: "port", constraint: ">= 1024" }
        limits  { use: [ "caps" ] }
    }
}
rule {
    port { kind: "integer", constraint: ">= 1, <= 65535", doc: "a TCP port" }
    caps { timeout_sec { kind: "number" }, memory_mb { kind: "integer" } }
}
```

- **A value type goes into `kind`**, like `"integer"`. In `[ ]` it is a list of
  them.
- **A section type goes into `use`.** A section may use several, and add names of
  its own.
- **What you add beside a value type narrows it.** `admin` is a port, and at least
  1024:

```console
$ printf 'server { listen: 70000, forward: [ 80, 443 ], admin: 80 }\n' > net.conf
$ hwucon.check net.spec.hwucon net.conf
net.conf:1:18: TYPE: 'server.listen' is an integer, >= 1, <= 65535, not 70000
net.conf:1:54: TYPE: 'server.admin' is an integer, >= 1, <= 65535, >= 1024, not 80
```

A type may build on another type, and a section type may hold itself: a folder in
a folder.

## Free regions

A section admits the names it states and no other. Where the file shall be free,
say how free:

```hwucon file=free.spec.hwucon
spec {
    env   { path { kind: "string" }, "<variable>" { kind: "string" } }
    notes { kind: "any" }
}
```

- **`env`: free names, each a string.** `"<variable>"` stands beside the fixed name
  `path`. In Python, `env.path` is the one, `env.variable` a `dict` of the others.
- **`notes`: free altogether.** Nobody looks into it. You get plain Python data.

```python
>>> import hwucon
>>> with open("free.spec.hwucon", "rb") as stream:
...     spec, faults = hwucon.parse_spec(stream, "free.spec.hwucon")
>>> free, faults = spec.parse('env { path: "bin", HOME: "/h" }, notes { a: [ 1, "two" ] }', "my.conf")
>>> free.env.variable
{'HOME': '/h'}
>>> free.notes
{'a': [1, 'two']}
```

## Which word do I need?

| To say | Write |
|---|---|
| a text; a number; yes or no | `title { kind: "string" }`, `ratio { kind: "number" }`, `verbose { kind: "boolean" }` |
| a whole number between bounds | `port { kind: "integer", constraint: ">= 1, <= 65535" }` |
| outside of bounds: either one holds | `offset { kind: "integer", constraint: [ "< 0", "> 100" ] }` |
| a file name of some form | `source { kind: "string", glob: [ "*.c", "*.h" ] }` |
| a text of some form | `id { kind: "string", regex: "[a-z][a-z0-9]*" }` |
| a whole section inside another | `power { supply { volt { kind: "number" } } }` |
| anything at all | `notes { kind: "any" }` |
| one of these words | `mode { kind: "string", one_of: [ "fast", "safe" ] }` |
| a number, or a special word beside it | `exit { kind: "integer", constraint: ">= 0, <= 255", or: [ "any" ] }` |
| a list; of two; none twice | `tags { kind: [ "string" ] }`, `pair { kind: [ "string" ], length: 2 }`, `keys { kind: [ "string" ], once: true }` |
| it must be stated | `name { kind: "string", required: true }` |
| who states this states that | `launch { kind: "string", needs: [ "alive" ] }, alive { kind: "string" }` |
| `deploy: "x"` is short for `deploy { flash: "x" }` | `deploy { short_for: "flash", flash { kind: "string" } }` |
| `choices: [ "a", "b" ]` names empty sections | `choices { list_of_names: true, "<choice>" { depth { kind: "integer" } } }` |
| the form of a chosen name | `hosts { "<host>" { name_regex: "[a-z]+", port { kind: "integer" } } }` |
| this name is gone, write that | `login { gone: "'login' is 'user' now" }` |
| a fault in your own words | `speed { kind: "integer", text: "'<key>' is in baud, not <value>" }` |

**In one text, the comma is "and". In a list, one entry is enough.** This holds for
`constraint`, `glob` and `regex` alike. A glob or a regex must fit the whole text,
not a part of it.

## In a Python program

Read the spec once, then any number of files:

```python
>>> import hwucon
>>> with open("rig.spec.hwucon", "rb") as stream:
...     spec, faults = hwucon.parse_spec(stream, "rig.spec.hwucon")
>>> faults
[]
>>> with open("rig.conf", "rb") as stream:
...     rig, faults = spec.parse(stream, "rig.conf")
>>> faults
[]
```

**Look at `faults` before you use `rig`.** With a fault in the list, `rig` holds
only what was right.

Sections are objects, chosen names are a `dict`, lists are tuples:

```python
>>> rig.title
'night run'
>>> rig.hosts["beta"].provides
('ghc',)
>>> rig.hosts["beta"].caps.memory_mb
4096
```

What is not stated is `None`, a whole section as well as a value:

```python
>>> print(rig.hosts["alpha"].caps)
None
>>> print(rig.caps.memory_mb)
None
```

To point at the file in a message of your own, ask where a value stands. The
answer is line and column, or `None` where it is not stated:

```python
>>> print(hwucon.place_of(rig.hosts["alpha"], "port"))
4:13
```

A name that Python cannot spell becomes a field with `_`: `write-dir` is
`write_dir`, `from` is `from_`.

### What a spec cannot say

Whether a file exists, or a name is known to your program, is a question for
code. Name a check in the spec:

```hwucon file=image.spec.hwucon
spec { image { kind: "string", check: "exists" } }
```

and hand in the function. It answers two things: the value to keep, and why it
is refused. One of them is `None`:

```python
>>> import os
>>> def exists(value, place):
...     if os.path.isfile(value): return value, None
...     return None, "'%s': no such file" % value
>>> with open("image.spec.hwucon", "rb") as stream:
...     spec, faults = hwucon.parse_spec(stream, "image.spec.hwucon", {"exists": exists})
>>> _, faults = spec.parse('image: "boot.bin"', "my.conf")
>>> print(faults[0])
my.conf:1:8: TYPE: 'boot.bin': no such file
```

The value to keep may be another one than what stood there: a path made absolute,
a text turned into an object of yours.

A check can stand in a section too. It is then asked with the whole section, and
only if nothing in it is wrong.

### Methods of your own

Hand in a class under the place of the section in the spec, and its objects are
derived from it:

```python
>>> class Caps:
...     def over(self, seconds):
...         return self.timeout_sec is not None and seconds > self.timeout_sec
>>> with open("rig.spec.hwucon", "rb") as stream:
...     spec, faults = hwucon.parse_spec(stream, "rig.spec.hwucon", base_db={"rule.caps": Caps})
>>> rig, faults = spec.parse('title: "x", caps { timeout_sec: 5 }', "my.conf")
>>> rig.caps.over(9)
True
```

## In another language

The checking is written in Python alone. A program in C, Go or bash has two ways:

- call `hwucon.check <spec> <file>` before it reads the file. It exits with 0
  where all is well, with 1 where a fault stands, with 2 where a file cannot be
  read;
- read the spec itself. It is HWUCON, and the parser of each language reads it.

`hwucon.check` does not know your program's checks. It names them and goes on:

```console
$ printf 'image: "boot.bin"\n' > my.conf
$ hwucon.check image.spec.hwucon my.conf
note: not asked here, the program's own checks: 'exists'
```

## When it does not do what you expect

**Your spec has a mistake.** `parse_spec` then gives no spec, only faults. The most
common one is a name without braces:

```hwucon file=wrong.spec.hwucon
spec { title: "string" }
```

```console
$ hwucon.check wrong.spec.hwucon
wrong.spec.hwucon:1:8: VOCABULARY: 'title' is no word of a spec => kind, or, ...; a name of the data holds an object: title { ... }
```

Right is `title { kind: "string" }`.

**The file is no HWUCON.** You get the faults of the language only, and `None` in
place of the values. Names are not checked then: one that seems missing may
only have been lost in the broken line. Mend it, and run again.

```console
$ printf 'title: probe\n' > my.conf
$ hwucon.check rig.spec.hwucon my.conf
my.conf:1:8: SYNTAX: a string is written in double quotes: "probe"
```

**A file name as a name.** `test.py { ... }` is the name `py` inside `test`,
because a dot parts names in HWUCON. In quotes it is one name: `"test.py" { ... }`.

## Where more stands

- Every word and every rule: `README.txt`, section 19.
- What a spec may hold, said by a spec: `spec.hwucon`, a file to read.
- Why it is as it is: `RATIONALE.txt`, T-53.
