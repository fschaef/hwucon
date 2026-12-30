# HWUCON

A configuration language, and its parsers in seventeen programming languages.

HWUCON reads like HOCON with the cooking taken out: objects, lists, scalars,
tables, variants, and symbol tables a program hands in. One text reads the
same in every language, fault for fault and column for column.

    document, faults = parse(text_or_stream, "rig.conf")

| Where | What |
|---|---|
| `hwucon/` | the reference parser (Python), the converters, `README.txt` (the language, rule by rule, H-n), `grammar.txt` |
| `libs/<language>/` | the parser in C, C++, SystemVerilog, VHDL, node, Perl, Java, Go, Rust, Erlang, Guile, Haskell, Prolog, Fortran, bash, PowerShell |
| `libs/<language>/TEST` | seven pages per language, held against the reference's GOOD files by link |
| `RATIONALE.txt` | why it is as it is |

## Install

    pip install hwucon

Python 3.11 or later, nothing else. The faces `hwucon.to.json`, `.toml`,
`.xml`, `.csv`, `.hocon` and `hwucon.from.*` convert a file.

The parser in another language:

    pip install hwucon-libs
    hwucon.libs c ~/rig/hwucon     # writes the C port, says how to build with it

Both packages carry one number and come from this repository alone.

## Test

The pages are run by [hwut](https://github.com/fschaef/hwut), from PyPI, and
the ports are built in its development container (podman):

    pip install -r adm/requirements.txt
    sh adm/support.sh all      # hwut's runner for every port, into build/
    hwut.run

The packages themselves, built and tried where nothing else is installed:

    pip install -r adm/requirements-build.txt
    python3 adm/build.py dist/ && sh adm/trial.sh dist/

## Where it comes from

HWUCON grew inside hwut, which reads its own configuration with it. This
repository was cut from `fschaef/hwut` at `26c94baf` (2026-12-30); the
commits before the cut are hwut's that touched HWUCON, with their paths
renamed.

(C) Frank-Rene Schaefer. MIT.
