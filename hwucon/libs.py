"""SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
______________________________________________________________________________

PURPOSE: THE HWUCON PARSERS OF SIXTEEN LANGUAGES, AS FILES, and the face
         that writes one out:

             $ hwucon.libs c ~/rig/hwucon
             WRITTEN: /home/you/rig/hwucon -- the HWUCON parser in C
                 c/hwucon.c
                 c/hwucon.h
             A PROGRAM THEN WRITES:
                 #include "hwucon.h"
             AND IS BUILT WITH:
                 cc -I/home/you/rig/hwucon/c prog.c /home/you/rig/hwucon/c/hwucon.c -lm

         The package 'hwucon' carries the ports under 'hwucon/ports/<language>'
         (ruled 2026-12-31: ONE package). 'adm/build.py' copies them there
         from the repository's 'libs/'; in the repository the face reads
         'libs/' itself.

WHICH FILES ARE A PORT is one law, for the build and for the face: its
parser's files, and what a program needs to build with them. It is NOT its
pages ('TEST'), what a build left, nor what serves the pages alone: Erlang's
'hwucon_boot.hrl' looks for hwut's runner, and the lines of Go's 'go.mod'
behind the module's own name hwut's module.

EXIT:    0  written.
         1  refused: no such language, or '<dir>' exists and is not empty.
         2  the command line does not read.
______________________________________________________________________________
"""
import os
import sys

#  THE PORTS THAT STAND ON THE C PORT: their parser calls 'hwucon.c'. Two of
#  them are named for it (ruled 2026-12-31): what they give a test bench in
#  simulation is a binding to the C parser, not a parser in the hardware
#  description language -- nothing of it can be synthesised.
ON_C_TUPLE = ("cpp", "verilog_c_testbench", "vhdl_c_testbench")

#  What a build or a run leaves beside the sources.
_LEFT_DIRECTORIES = ("TEST", "__pycache__", "ebin")
_LEFT_SUFFIXES    = (".beam", ".class", ".dyn_hi", ".dyn_o", ".exe", ".hi", ".mod",
                     ".o", ".pyc", ".rlib", ".so")
#  What serves the pages alone.
_PAGES_ONLY       = ("hwucon_boot.hrl", ".gitignore")
#  In 'go.mod': from this line on, the lines are the pages'.
_GO_MOD_PAGES     = "// THE PARSER NEEDS NOTHING."


def language_list(libs):
    """RETURN: list[str], the languages that have a port under the directory
    'libs', sorted: every directory there that holds a file of a parser. The
    reference's ('python') is none of them -- it holds pages alone."""
    return sorted(name for name in os.listdir(libs)
                  if os.path.isdir(os.path.join(libs, name)) and file_list(libs, name))


def file_list(libs, language):
    """RETURN: list[str], the files of the port of 'language' under the
    directory 'libs', as paths relative to 'libs/<language>', sorted; empty
    where the directory holds nothing but pages."""
    top, found = os.path.join(libs, language), []
    for directory, name_list, files in os.walk(top):
        name_list[:] = sorted(n for n in name_list if n not in _LEFT_DIRECTORIES)
        for name in sorted(files):
            #  '.mod' is what a Fortran build leaves -- and Go's 'go.mod' is a source.
            if (name.endswith(_LEFT_SUFFIXES) and name != "go.mod") or name in _PAGES_ONLY: continue
            found.append(os.path.relpath(os.path.join(directory, name), top))
    #  A PARSER'S FILE has 'hwucon' in its name and is no text about it.
    if not any("hwucon" in os.path.basename(path).lower() and not os.path.basename(path).startswith("README")
               for path in found): return []
    return sorted(found)


def content(libs, language, path):
    """RETURN: bytes, what the file 'path' of the port of 'language' holds as
    a port's file: the file's bytes, but for Go's 'go.mod', which ends
    before the lines that are the pages'."""
    with open(os.path.join(libs, language, path), "rb") as fh: data = fh.read()
    if path == "go.mod" and language == "go":
        text = data.decode("utf-8")
        cut  = text.find(_GO_MOD_PAGES)
        if cut != -1: data = (text[:cut].rstrip("\n") + "\n").encode("utf-8")
    return data


def written(libs, language, target):
    """RETURN: list[str], the files written, relative to 'target', sorted:
    the port of 'language' under 'target/<language>' and, where it stands on
    the C port, that one under 'target/c'."""
    done = []
    for part in (language,) + (("c",) if language in ON_C_TUPLE else ()):
        for path in file_list(libs, part):
            place = os.path.join(target, part, path)
            os.makedirs(os.path.dirname(place), exist_ok=True)
            with open(place, "wb") as fh: fh.write(content(libs, part, path))
            done.append(os.path.join(part, path))
    return sorted(done)


#  PER LANGUAGE: its name as people write it; what a program writes; how it
#  is built or started. '{d}' is the port's directory, '{c}' the C port's.
HINT_DB = {
    "bash":       ("bash",          'source "{d}/hwucon.sh"',            "bash prog.sh"),
    "c":          ("C",             '#include "hwucon.h"',               "cc -I{d} prog.c {d}/hwucon.c -lm"),
    "cpp":        ("C++",           '#include "hwucon.hpp"',             "c++ -std=c++17 -I{d} -I{c} prog.cpp {d}/hwucon.cpp -x c {c}/hwucon.c -lm"),
    "csharp":     ("C#",            "using Hwucon;",                     'in your .csproj:  <Compile Include="{d}/Hwucon.cs" />'),
    "erlang":     ("Erlang",        '-include("hwucon.hrl").',           "make -C {d}  &&  erl -pa {d}/ebin"),
    "fortran":    ("Fortran",       "use hwucon",                        "gfortran -std=f2018 {d}/hwucon_text.f90 {d}/hwucon.f90 prog.f90"),
    "go":         ("Go",            'import "github.com/fschaef/hwucon/libs/go/hwucon"',
                                    "in your go.mod:  replace github.com/fschaef/hwucon/libs/go => {d}"),
    "guile":      ("Guile",         "(use-modules (hwucon))",            "guile -L {d} prog.scm"),
    "haskell":    ("Haskell",       "import Hwucon",                     "ghc -i{d} prog.hs"),
    "java":       ("Java",          "import hwucon.Hwucon;",             "javac --release 21 --enable-preview -sourcepath {d} Prog.java"),
    "node":       ("node.js",       "const hwucon = require('{d}/hwucon.js');", "node prog.js"),
    "perl":       ("Perl",          "use Hwucon;",                       "perl -I{d} prog.pl"),
    "powershell": ("PowerShell",    "using module {d}/hwucon.psm1",      "pwsh prog.ps1"),
    "prolog":     ("Prolog",        ":- use_module('{d}/hwucon.pro').",  "swipl prog.pro"),
    "rust":       ("Rust",          "use hwucon::parse;",                'in your Cargo.toml:  hwucon = {{ path = "{d}" }}'),
    "verilog_c_testbench": ("SystemVerilog test benches (the parser is C, over DPI)", "import hwucon::*;",                 "verilator --binary {d}/hwucon.sv prog.sv {d}/hwucon_dpi.c {c}/hwucon.c -CFLAGS -I{c}"),
    "vhdl_c_testbench":    ("VHDL test benches (the parser is C, over VHPIDIRECT)", "use work.hwucon.all;",              "cc -fPIC -shared -I{d} -I{c} -o libhwut_vhdl.so {d}/hwucon_vhpi.c {c}/hwucon.c -lm  &&  ghdl -a --std=08 {d}/hwucon_vhpi.vhd {d}/hwucon.vhd prog.vhd"),
}


def libs_directory():
    """RETURN: str, the directory that holds the ports: 'ports' beside this
    module in the installed package; 'libs' of the repository where the
    module runs from its source."""
    here      = os.path.dirname(os.path.abspath(__file__))
    installed = os.path.join(here, "ports")
    if os.path.isdir(installed): return installed
    return os.path.join(os.path.dirname(here), "libs")


def main(argv=None, stdout=None, stderr=None):
    """RETURN: int, the exit status the module's head lists. 'argv' is
    [<language>, <dir>]."""
    argv           = sys.argv[1:] if argv is None else argv
    stdout, stderr = stdout or sys.stdout, stderr or sys.stderr
    libs           = libs_directory()
    known          = language_list(libs)
    if len(argv) != 2 or argv[0].startswith("-"):
        stderr.write("usage: hwucon.libs <language> <dir>\n       <language>: %s\n" % ", ".join(known))
        return 2
    language, target = argv[0], os.path.abspath(argv[1])
    if language not in known:
        stderr.write("REFUSED: '%s' names no language HWUCON has a parser in -- one of: %s%s\n"
                     % (language, ", ".join(known),
                        "; Python's is the package 'hwucon' itself" if language == "python" else ""))
        return 1
    if os.path.exists(target) and (not os.path.isdir(target) or os.listdir(target)):
        stderr.write("REFUSED: '%s' exists and is not an empty directory -- nothing is written over\n" % target)
        return 1
    name, line, build = HINT_DB[language]
    d, c = os.path.join(target, language), os.path.join(target, "c")
    stdout.write("WRITTEN: %s -- the HWUCON parser in %s\n" % (target, name))
    for path in written(libs, language, target): stdout.write("    %s\n" % path)
    stdout.write("A PROGRAM THEN WRITES:\n    %s\nAND IS BUILT WITH:\n    %s\n"
                 % (line.format(d=d, c=c), build.format(d=d, c=c)))
    return 0


def face():
    """RETURN: never; the process ends with the status of 'main'."""
    sys.exit(main())


if __name__ == "__main__":
    sys.exit(main())
