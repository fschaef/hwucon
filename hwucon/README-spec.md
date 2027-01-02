# Specs: say what a configuration may hold

Your program reads a configuration. Someone writes `timout: 5`, or `port: 70000`,
or forgets the title. A **spec** says once what the file may hold. From it you get

- every mistake, with its line, its column, and what was expected;
- the values, as Python objects with one field per name.

The spec is written in HWUCON, the configuration language that this package
reads. `pip install hwucon` brings all of it, the command `hwucon.check` too.

You look for one rule only? `README.txt`, section 19, has them all.

## The smallest example

The spec, `rig.spec.hwucon`:

```hwucon file=rig.spec.hwucon
spec {
    title: "string!"
    port:  "integer: 1 <= this <= 65535"
}
```

A configuration, `rig.conf`, with three mistakes:

```hwucon file=rig.conf
port: 70000
prot: 22
```

Held against each other:

```console
$ hwucon.check rig.spec.hwucon rig.conf
rig.conf:1:1: VOCABULARY: states no 'title' => title: a string
rig.conf:1:7: TYPE: 'port' is an integer: 1 <= this <= 65535, not 70000
rig.conf:2:1: VOCABULARY: 'prot' is no key => title, port
```

`VOCABULARY` is a name that may not stand there, or is missing. `TYPE` is a value
that is not what the spec says. Behind `=>` stands what to write.

## One string per name

A spec has the shape of the file it describes. Where the file has a value, the
spec has a string that says everything about it:

```
kind  !  : law  -- text
```

| Part | Says | |
|---|---|---|
| kind | what stands there | `string`, `integer`, `number`, `boolean`, a type of your own |
| `!` | it must be stated | leave it out, and the name may be missing |
| `: law` | what the value fulfils besides | `this` is the value |
| `-- text` | what it is for | it appears in the faults |

Only the kind is needed.

```hwucon file=parts.spec.hwucon
spec {
    title: "string! -- what the rig is"
    count: "integer: 1 < this <= 23 and this % 2 == 0"
    name:  "string: regex(this, 'otto|fritz')"
    mode:  "string: this in ('fast', 'safe')"
}
```

**Inside the string, texts stand in single quotes.** A double quote would end it.

## Sections

A section is written as in the file, with braces, to any depth:

```hwucon file=rig.spec.hwucon
spec {
    title: "string! -- what the rig is"
    power {
        supply { volt: "number", ampere: "number" }
    }
    caps {
        <this>: "section!: this.low <= this.high"
        low:    "number"
        high:   "number"
    }
}
```

`caps` shows the one thing that is new: a section has no string of its own, so
`<this>` says what is to be said about it. Here: it must be stated, and its `low`
is not above its `high`. In the law, `this` is the section, and its names follow
behind a dot.

```console
$ printf 'title: "a", caps { low: 5, high: 2 }\n' > rig.conf
$ hwucon.check rig.spec.hwucon rig.conf
rig.conf:1:13: TYPE: 'caps' does not hold: this.low <= this.high; low is 5, high is 2
```

If one of the two is not stated, there is nothing to compare, and the law holds.

**What stands in `< >` belongs to the spec. Every other name is one of your file.**
So your file may use any name it likes, `kind` and `rule` included.

## Lists

`[string]` is a list of strings. In the law, `this` is the whole list:

```hwucon file=list.spec.hwucon
spec { tools: "[string]: len(this) <= 3 and unique(this)" }
```

```console
$ printf 'tools: [ "gcc", 5 ]\n' > list.conf
$ hwucon.check list.spec.hwucon list.conf
list.conf:1:17: TYPE: 'tools[1]' is a string, not 5
```

One string alone is no list. Where it may stand too, say so: `"[string] | string"`.
Your program then gets what stands there, a tuple or a string.

## Types

What stands in more than one place is described once, under `rule`, and then used
like `string` or `integer`. It may be a value or a section:

```hwucon file=net.spec.hwucon
spec {
    listen:  "Port!"
    forward: "[Port]"
    admin:   "Port: this >= 1024"
    first:   "Server"
    backup:  "[Server]"
}
rule {
    Port:  "integer: 1 <= this <= 65535 -- a TCP port"
    Server { name: "string!", port: "Port" }
}
```

What you say beside a type narrows it. `admin` is a Port, and at least 1024:

```console
$ printf 'listen: 0, admin: 80, backup: [ { name: "a" }, { port: 1 } ]\n' > net.conf
$ hwucon.check net.spec.hwucon net.conf
net.conf:1:9: TYPE: 'listen' is an integer: 1 <= this <= 65535, not 0 -- a TCP port
net.conf:1:19: TYPE: 'admin' is a Port: this >= 1024, not 80 -- a TCP port
net.conf:1:49: VOCABULARY: 'backup[1]' states no 'name' => name: a string
```

A section can take the names of a type and add its own:
`{ <this>: "Server", room: "string" }`. Of several types: `"Server & Login"`.

## Free regions

A section admits the names it states and no other. Where the file shall be free,
say how free:

```hwucon file=free.spec.hwucon
spec {
    env   { path: "string", <any variable>: "string" }
    hosts { <any host> { port: "integer!" } }
    notes: "any"
}
```

- **`<any variable>`: the author chooses the names**, you say what each holds. The
  word behind `any` is yours.
- **`any`: free altogether.** Nobody looks into it.

## Which law do I need?

| To say | Write |
|---|---|
| between two numbers | `"integer: 1 <= this <= 9"` |
| outside of them | `"integer: this < 0 or this > 100"` |
| not empty | `"string: len(this) > 0"` |
| one of these words | `"string: this in ('fast', 'safe')"` |
| a file name of some form | `"string: glob(this, '*.c') or glob(this, '*.h')"` |
| a text of some form | `"string: regex(this, '[a-z][a-z0-9]*')"` |
| begins with a capital | `"string: this[0].isupper()"` |
| two items, none twice | `"[string]: len(this) == 2 and unique(this)"` |
| a number, or a special word | `"integer \| 'any': 0 <= this <= 255"` |
| a time, and not zero | `"quantity(s): this > 0 s"` |
| a number, or nothing at all | `"number \| null"` |
| a text, or a section | `"string \| Server"` |
| the name is gone | `"gone -- write 'user'"` |
| who states `launch` states `alive` | `<this>: "section: stated(this.alive) or not stated(this.launch)"` |
| the form of a chosen name | `<this>: "section: regex(key, '[a-z]+')"` |

`key` is the name that the value stands under.

## In a Python program

Read the spec once, then any number of files:

```hwucon file=rig.conf
title: "night run"
caps  { low: 1, high: 9 }
```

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
>>> rig.title, rig.caps.high
('night run', 9)
```

**Look at `faults` before you use `rig`.** With a fault in the list, `rig` holds
only what was right.

Three things the spec does **not** do:

- **It writes no code.** The classes are made in memory when the spec is read.
- **It fills in no defaults.** What the file does not state is `None`.
- **It raises nothing** for what a file holds.

```python
>>> print(rig.power)
None
```

Lists come as tuples, chosen names as a `dict`, and `any` as plain data:

```python
>>> with open("free.spec.hwucon", "rb") as stream:
...     spec, faults = hwucon.parse_spec(stream, "free.spec.hwucon")
>>> free, faults = spec.parse('env { path: "bin", HOME: "/h" }, notes { a: [ 1, "two" ] }', "my.conf")
>>> free.env.path, free.env.variable
('bin', {'HOME': '/h'})
>>> free.notes
{'a': [1, 'two']}
```

To point at the file in a message of your own, ask where a value stands:

```python
>>> print(hwucon.place_of(rig.caps, "high"))
2:17
```

A name that Python cannot spell becomes a field with `_`, in a law too:
`write-dir` is `write_dir`, `from` is `from_`.

### What a law cannot say

Whether a file exists is a question for your program. Write a function, call it in
the law, hand it in. It answers `True`, or a text that says why not:

```hwucon file=image.spec.hwucon
spec { image: "string: exists(this)" }
```

```python
>>> import os
>>> def exists(path):
...     return os.path.isfile(path) or "'%s': no such file" % path
>>> with open("image.spec.hwucon", "rb") as stream:
...     spec, faults = hwucon.parse_spec(stream, "image.spec.hwucon", {"exists": exists})
>>> _, faults = spec.parse('image: "boot.bin"', "my.conf")
>>> print(faults[0])
my.conf:1:8: TYPE: 'image': 'boot.bin': no such file
```

### Methods of your own

Hand in a class under the place of the section in the spec, and its objects are
derived from it:

```python
>>> class Caps:
...     def middle(self):
...         return (self.low + self.high) / 2
>>> with open("rig.spec.hwucon", "rb") as stream:
...     spec, faults = hwucon.parse_spec(stream, "rig.spec.hwucon", base_db={"spec.caps": Caps})
>>> rig, faults = spec.parse('title: "x", caps { low: 1, high: 9 }', "my.conf")
>>> rig.caps.middle()
5.0
```

## Units

Is a timeout in seconds or in milliseconds? Let the file say it. `quantity(s)`
takes a number with its unit, and your program gets the number in seconds:

```hwucon file=wait.spec.hwucon
spec {
    timeout: "quantity(s): 1 ms <= this <= 1 hour"
    speed:   "quantity(km/s): this < 1 c"
}
```

```python
>>> with open("wait.spec.hwucon", "rb") as stream:
...     spec, faults = hwucon.parse_spec(stream, "wait.spec.hwucon")
>>> wait, faults = spec.parse('timeout: "5 min", speed: "800 m/s"', "my.conf")
>>> wait.timeout, wait.speed
(300.0, 0.8)
```

Any unit of the same kind will do. One of another kind, or none at all, is a fault:

```console
$ printf 'timeout: "5 kg"\nspeed: 7\n' > my.conf
$ hwucon.check wait.spec.hwucon my.conf
my.conf:1:10: TYPE: 'timeout' is a quantity such as "1 s": 1 ms <= this <= 1 hour, not "5 kg"
my.conf:2:8: TYPE: 'speed' is a quantity such as "1 km/s": this < 1 c, not 7
```

In a law, write the unit too: `this > 0 s`, never `this > 0`.

Units need one package more: `pip install "hwucon[units]"`.

## In another language

The checking is written in Python alone. A program in C, Go or bash calls
`hwucon.check <spec> <file>` before it reads the file. It exits with 0 where all is
well, with 1 where a fault stands, with 2 where a file cannot be read.

`hwucon.check` does not know your program's functions. It leaves their laws open,
and says so:

```console
$ printf 'image: "boot.bin"\n' > my.conf
$ hwucon.check image.spec.hwucon my.conf
note: not asked here, functions of the program: 'exists'
```

Without a file it prints the spec, one line per name:

```console
$ hwucon.check net.spec.hwucon
listen                   Port!
forward                  [Port]
admin                    Port: this >= 1024
first                    Server
backup                   [Server]

Port                     integer: 1 <= this <= 65535 -- a TCP port

Server
    name                 string!
    port                 Port
```

## When it does not do what you expect

**Your spec has a mistake.** `parse_spec` then gives no spec, only faults. The most
common one is the name of the value in a law, where `this` belongs:

```hwucon file=wrong.spec.hwucon
spec { count: "integer: count < 5" }
```

```console
$ hwucon.check wrong.spec.hwucon
wrong.spec.hwucon:1:15: TYPE: 'spec.count': 'count < 5': 'count' is no name of a law => 'this', the value; ...
```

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

- Every rule, and the whole language of laws: `README.txt`, section 19.
- What a spec may hold, said by a spec: `spec.hwucon`, a file of ten lines.
- Why it is as it is: `RATIONALE.txt`, T-53.
