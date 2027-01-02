# HWUCON

A configuration language, and its parsers in eighteen programming languages.

A text that a person writes and a program reads:

    title:   "pump rig"              # a string carries quotes
    port:    8080
    log_dir: "/var/log/rig"
    caps { low: 1, high: 9 }         # a section
    pins [ name, number ] {          # a table: the names stand once
        pump:  [ "P1", 17 ]
        valve: [ "V1", 4 ]
    }

Beside that there are lists, variants ("on Windows, this instead"), and
references to a name above. Nothing else: no file is included, no environment
variable looked up. Whoever knows HOCON or JSON reads it at once. The whole
language on one page: [`hwucon/README.txt`](https://github.com/fschaef/hwucon/blob/main/hwucon/README.txt), section 0.

    import hwucon
    document, faults = hwucon.parse(open("rig.conf"), "rig.conf")

A mistake in the text is no exception but an entry in `faults`, with its line and
column. The same text reads the same in every language, its faults included.

| Where | What |
|---|---|
| `hwucon/` | the reference parser (Python), the converters, `README.txt` (the language, rule by rule, H-n), `grammar.txt` |
| `libs/<language>/` | the parser in C, C++, node, Perl, Java, C#, Go, Rust, Erlang, Guile, Haskell, Prolog, Fortran, bash, PowerShell |
| `libs/verilog_c_testbench/`, `libs/vhdl_c_testbench/` | the C parser bound to SystemVerilog (DPI) and to VHDL (VHPIDIRECT): for a test bench in simulation, measured with Verilator and with GHDL. No parser in hardware: nothing of it can be synthesised |
| `libs/<language>/TEST` | the tests of each language, held against the recorded output of the reference |
| `editors/` | syntax colours for Vim, Emacs, VS Code, Pygments |
| `RATIONALE.txt` | why it is as it is |

## Install

    pip install hwucon

On Debian and Ubuntu also as a package of the system, from the
[release](https://github.com/fschaef/hwucon/releases):

    sudo apt-get install ./python3-hwucon_*.deb

Python 3.11 or later, nothing else; for a spec with units
`pip install "hwucon[units]"`, which brings `pint`. The faces `hwucon.to.json`, `.toml`,
`.xml`, `.csv`, `.hocon` and `hwucon.from.*` convert a file.

## Say what a text may hold

A **spec** states it once, in HWUCON, shaped as the text it describes. One string
says everything about a name: its kind, `!` where it must be stated, a law, and
what it is for. A file `rig.spec.hwucon`:

    spec {
        title: "string! -- what the rig is"
        port:  "integer: 1 <= this <= 65535"
        caps   { <this>: "section: this.low <= this.high", low: "number", high: "number" }
    }

A file `rig.conf`, with a mistake in its second line:

    title: "pump rig"
    port: 70000
    caps { low: 1 }

From the command line, for a program in any language:

    hwucon.check rig.spec.hwucon rig.conf

    rig.conf:2:7: TYPE: 'port' is an integer: 1 <= this <= 65535, not 70000

In Python, the values come in classes made from the spec:

    spec, faults = hwucon.parse_spec(open("rig.spec.hwucon"), "rig.spec.hwucon")
    rig,  faults = spec.parse(open("rig.conf"), "rig.conf")
    rig.caps.low                  # 1
    rig.caps.high                 # None: the file does not state it
    rig.port                      # None: what is faulty is not handed out

How it works, by example: [`hwucon/README-spec.md`](https://github.com/fschaef/hwucon/blob/main/hwucon/README-spec.md). Every
rule of a spec: `hwucon/README.txt`, section 19.

## In another language

The parsers of the other languages come with the same package, as source files:

    hwucon.libs c ~/rig/hwucon     # writes the C port, says how to build with it

## On a small device

The C parser is built with what a project needs: without
variants, tables, strings or floats, with integers of 64, 32, 16 or 8 bits. A
usual one takes 13 KB of flash on a Cortex-M4, the C library included
(`hwucon/README.txt`, section 20):

    cc -DHWUCON_WITHOUT_ALL -DHWUCON_WITH_STRINGS -DHWUCON_INT_BITS=32 ...

The Rust parser does the same by the features of its crate, without `std`. It is
written by `hwucon.libs rust <dir>`, and named in your `Cargo.toml`:

    hwucon = { path = "<dir>/rust", default-features = false, features = ["strings", "int32"] }

Neither needs a heap: the memory can be set aside when the program is built,
with `-DHWUCON_STATIC_BYTES=4096` in C and with `hwucon::Memory<4096>` as the
allocator in Rust. A text that is too big for it is then a fault like any other.

## Colours in an editor

`editors/` holds the syntax of HWUCON for three editors (and for Pygments).
They colour `*.hwucon`, `hwut.conf`, `hwut-*.conf` and the `*.conf` files of a
directory `HWUT_ROOT`; `editors/sample.hwucon` shows every form once. From a
clone of this repository:

**Vim**

    cp -r editors/vim/syntax editors/vim/ftdetect ~/.vim/

Neovim: the same into `~/.config/nvim/`. Any other file: `:set filetype=hwucon`.

**Emacs**

    mkdir -p ~/.emacs.d/lisp && cp editors/emacs/hwucon-mode.el ~/.emacs.d/lisp/

and in your init file:

    (add-to-list 'load-path "~/.emacs.d/lisp")
    (require 'hwucon-mode)

Any other file: `M-x hwucon-mode`.

**VS Code**

    cp -r editors/vscode ~/.vscode/extensions/hwut.hwucon-0.1.0

and restart VS Code (VSCodium: `~/.vscode-oss/extensions`). Any other file:
"Change Language Mode" → HWUCON. The grammar file
`editors/vscode/syntaxes/hwucon.tmLanguage.json` is a TextMate grammar; Sublime
Text and the JetBrains IDEs read it too.

What is coloured, what is marked as wrong, and Pygments and Sphinx:
`editors/README.txt`.

## Test

The tests are run by [hwut](https://github.com/fschaef/hwut), from PyPI, and
the ports are built in its development container (podman):

    pip install -r adm/requirements.txt
    sh adm/support.sh all      # hwut's runner for every port, into build/
    hwut.run

The package itself, built and tried where nothing else is installed:

    pip install -r adm/requirements-build.txt
    python3 adm/build.py dist/ && sh adm/trial.sh dist/

The Debian package, made from that wheel, and tried in a fresh Debian and a
fresh Ubuntu (podman or docker):

    python3 adm/deb.py dist/hwucon-*.whl deb/ && sh adm/trial-deb.sh deb/

## Where it comes from

HWUCON grew inside hwut, which reads its own configuration with it. This
repository was cut from `fschaef/hwut` at `26c94baf` (2026-12-30); the
commits before the cut are hwut's that touched HWUCON, with their paths
renamed.

(C) Frank-Rene Schaefer. MIT.
