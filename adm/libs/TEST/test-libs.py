#! /usr/bin/env python3
# SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
#
# @hwut {
#     title:   "hwucon.libs: a port written out, and what is refused"
#     choices {
#         written { requirements: ["packages.libs_face"] }
#         says    { requirements: ["packages.libs_face"] }
#         refused { requirements: ["packages.libs_face"] }
#     }
# }
#
"""SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
______________________________________________________________________________

PURPOSE: The face 'hwucon.libs <language> <dir>' of the package
         'hwucon-libs', run from the repository (the ports taken from
         'libs/'). The installed package is tried by 'adm/trial.sh'.

CHOICES: written   for every language: the files the face writes. THIS IS
                   THE LIST OF WHAT A PORT IS -- a file that comes or goes
                   moves the GOOD and is seen. No page, nothing a build
                   left (the ports' pages may have been built in this very
                   tree), and for the ports that stand on C the C port too.
         says      what it prints for C and for Go: the directory, the
                   files, what a program writes, how it is built; and that
                   Go's 'go.mod' ends before the lines that serve the pages.
         refused   no language, an unknown one, Python, a directory that is
                   not empty: said, exit status, nothing written.

A GOOD FILE HOLDS NO MACHINE FACT: the directory written into is shown as
'<dir>'.
______________________________________________________________________________
"""
import io
import os
import shutil
import sys
import tempfile

_cur = os.path.abspath(os.path.dirname(__file__))
while not os.path.isdir(os.path.join(_cur, "HWUT_ROOT")):
    _cur = os.path.dirname(_cur)
sys.path.insert(0, os.path.join(_cur, "adm", "libs"))

from hwut.support.test_writing.python.hwut_runner import HwutRunner  # noqa: E402
from hwucon_libs import cli, ports                                    # noqa: E402


def face(argument_list, target):
    """RETURN: (int, str): the exit status of 'hwucon.libs' called with
    'argument_list', and what it wrote -- standard output, then standard
    error --, the directory 'target' shown as '<dir>'."""
    out, err = io.StringIO(), io.StringIO()
    status   = cli.main(argument_list, out, err)
    return status, (out.getvalue() + err.getvalue()).replace(target, "<dir>")


def files_under(directory):
    """RETURN: list[str], every file under 'directory', relative to it, sorted."""
    return sorted(os.path.relpath(os.path.join(d, n), directory)
                  for d, _, name_list in os.walk(directory) for n in name_list)


def test_written():
    """RETURN: None. For every language, the files 'hwucon.libs' wrote."""
    libs = cli.libs_directory()
    for language in ports.language_list(libs):
        with tempfile.TemporaryDirectory() as top:
            target = os.path.join(top, "port")
            status, _ = face([language, target], target)
            print("%s: exit %d" % (language, status))
            for path in files_under(target): print("    %s" % path)


def test_says():
    """RETURN: None. What the face prints for C and for Go, and Go's 'go.mod'."""
    for language in ("c", "go"):
        with tempfile.TemporaryDirectory() as top:
            target = os.path.join(top, "port")
            status, said = face([language, target], target)
            print("## hwucon.libs %s <dir>: exit %d" % (language, status))
            print(said, end="")
            if language == "go":
                print("## go/go.mod")
                with open(os.path.join(target, "go", "go.mod")) as fh: print(fh.read(), end="")


def test_refused():
    """RETURN: None. What the face refuses, and that nothing is written then."""
    with tempfile.TemporaryDirectory() as top:
        target = os.path.join(top, "port")
        for label, argument_list in (("no argument", []), ("one argument", ["c"]),
                                     ("an option", ["--help", target]),
                                     ("an unknown language", ["cobol", target]),
                                     ("python", ["python", target])):
            status, said = face(argument_list, target)
            print("## %s: exit %d" % (label, status))
            print(said, end="")
            print("   written: %s" % ("nothing" if not os.path.exists(target) else files_under(target)))
        os.makedirs(target)
        with open(os.path.join(target, "mine.txt"), "w") as fh: fh.write("mine\n")
        status, said = face(["c", target], target)
        print("## a directory that is not empty: exit %d" % status)
        print(said, end="")
        print("   it holds: %s" % files_under(target))
        shutil.rmtree(target)
        with open(target, "w") as fh: fh.write("a file\n")
        status, said = face(["c", target], target)
        print("## a file of that name: exit %d" % status)
        print(said, end="")


if __name__ == "__main__":
    HwutRunner(sys.argv, "hwucon.libs: a port written out, and what is refused;", {
        "written": test_written,
        "says":    test_says,
        "refused": test_refused,
    }).run()
