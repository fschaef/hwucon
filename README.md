# HWUCON

A configuration language, and its parsers in eighteen programming languages.

HWUCON reads like HOCON with the cooking taken out: objects, lists, scalars,
tables, variants, and symbol tables a program hands in. One text reads the
same in every language, fault for fault and column for column.

    document, faults = parse(text_or_stream, "rig.conf")

| Where | What |
|---|---|
| `hwucon/` | the reference parser (Python), the converters, `README.txt` (the language, rule by rule, H-n), `grammar.txt` |
| `libs/<language>/` | the parser in C, C++, node, Perl, Java, C#, Go, Rust, Erlang, Guile, Haskell, Prolog, Fortran, bash, PowerShell |
| `libs/verilog_c_testbench/`, `libs/vhdl_c_testbench/` | the C parser bound to SystemVerilog (DPI) and to VHDL (VHPIDIRECT): for a test bench in simulation, measured with Verilator and with GHDL. No parser in hardware: nothing of it can be synthesised |
| `libs/<language>/TEST` | seven pages per language, held against the reference's GOOD files by link |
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
what it is for.

    spec {
        title: "string! -- what the rig is"
        port:  "integer: 1 <= this <= 65535"
        caps   { <this>: "section: this.low <= this.high", low: "number", high: "number" }
    }

From a program, the values come in classes made from the spec, every fault at
its line and column:

    spec, faults = hwucon.parse_spec(open("rig.spec.hwucon"), "rig.spec.hwucon")
    rig,  faults = spec.parse(open("rig.conf"), "rig.conf")
    rig.caps.low                  # None where the text does not state it

From the command line, for a program in any language:

    hwucon.check rig.spec.hwucon rig.conf

    rig.conf:2:7: TYPE: 'port' is an integer: 1 <= this <= 65535, not 70000

How it works, by example: [`hwucon/README-spec.md`](https://github.com/fschaef/hwucon/blob/main/hwucon/README-spec.md). Every
rule of a spec: `hwucon/README.txt`, section 19.

The parser in another language comes with the same package, as source files:

    hwucon.libs c ~/rig/hwucon     # writes the C port, says how to build with it

For a small device the C parser is built with what a project needs: without
variants, tables, strings or floats, with integers of 64, 32, 16 or 8 bits. A
usual one takes 13 KB of flash on a Cortex-M4, the C library included
(`hwucon/README.txt`, section 20):

    cc -DHWUCON_WITHOUT_ALL -DHWUCON_WITH_STRINGS -DHWUCON_INT_BITS=32 ...

The Rust parser does the same by the features of its crate, without `std`:

    hwucon = { ..., default-features = false, features = ["strings", "int32"] }

One package, one number, from this repository alone.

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

The pages are run by [hwut](https://github.com/fschaef/hwut), from PyPI, and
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
