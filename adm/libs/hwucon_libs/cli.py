"""SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
______________________________________________________________________________

PURPOSE: THE FACE 'hwucon.libs <language> <dir>': the HWUCON parser of one
         language, written into a directory, and the lines that say how a
         program takes it from there.

             $ hwucon.libs c ~/rig/hwucon
             WRITTEN: /home/you/rig/hwucon -- the HWUCON parser in C
                 c/hwucon.c
                 c/hwucon.h
             A PROGRAM THEN WRITES:
                 #include "hwucon.h"
             AND IS BUILT WITH:
                 cc -I/home/you/rig/hwucon/c prog.c /home/you/rig/hwucon/c/hwucon.c -lm

EXIT:    0  written.
         1  refused: no such language, or '<dir>' exists and is not empty.
         2  the command line does not read.
______________________________________________________________________________
"""
import os
import sys

from . import ports

#  PER LANGUAGE: its name as people write it; what a program writes; how it
#  is built or started. '{d}' is the port's directory, '{c}' the C port's.
HINT_DB = {
    "bash":       ("bash",          'source "{d}/hwucon.sh"',            "bash prog.sh"),
    "c":          ("C",             '#include "hwucon.h"',               "cc -I{d} prog.c {d}/hwucon.c -lm"),
    "cpp":        ("C++",           '#include "hwucon.hpp"',             "c++ -std=c++17 -I{d} -I{c} prog.cpp {d}/hwucon.cpp -x c {c}/hwucon.c -lm"),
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
    "verilog":    ("SystemVerilog", "import hwucon::*;",                 "verilator --binary {d}/hwucon.sv prog.sv {d}/hwucon_dpi.c {c}/hwucon.c -CFLAGS -I{c}"),
    "vhdl":       ("VHDL",          "use work.hwucon.all;",              "cc -fPIC -shared -I{d} -I{c} -o libhwut_vhdl.so {d}/hwucon_vhpi.c {c}/hwucon.c -lm  &&  ghdl -a --std=08 {d}/hwucon_vhpi.vhd {d}/hwucon.vhd prog.vhd"),
}


def libs_directory():
    """RETURN: str, the directory that holds the ports: 'ports' beside this
    module in an installed package; 'libs' of the repository where the module
    runs from its source."""
    here      = os.path.dirname(os.path.abspath(__file__))
    installed = os.path.join(here, "ports")
    if os.path.isdir(installed): return installed
    return os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(here))), "libs")


def main(argv=None, stdout=None, stderr=None):
    """RETURN: int, the exit status the module's head lists. 'argv' is
    [<language>, <dir>]."""
    argv           = sys.argv[1:] if argv is None else argv
    stdout, stderr = stdout or sys.stdout, stderr or sys.stderr
    libs           = libs_directory()
    known          = ports.language_list(libs)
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
    for path in ports.written(libs, language, target): stdout.write("    %s\n" % path)
    stdout.write("A PROGRAM THEN WRITES:\n    %s\nAND IS BUILT WITH:\n    %s\n"
                 % (line.format(d=d, c=c), build.format(d=d, c=c)))
    return 0


def face():
    """RETURN: never; the process ends with the status of 'main'."""
    sys.exit(main())


if __name__ == "__main__":
    sys.exit(main())
