#! /usr/bin/env python3
"""SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
______________________________________________________________________________

PURPOSE: THE TWO PACKAGES OF THIS REPOSITORY, BUILT.

             python3 adm/build.py <directory>

         writes into '<directory>' the wheels of

             hwucon        the reference parser and the converters ('hwucon/'
                           without its pages); the project of 'pyproject.toml'
             hwucon-libs   the sixteen ports as files, and the face
                           'hwucon.libs' ('adm/libs/hwucon_libs'); the ports
                           are copied from 'libs/' as 'ports.py' says what a
                           port is

         BOTH CARRY ONE NUMBER: 'adm/version.txt' (ruled 2026-12-30).
         Needs the packages 'build' and 'setuptools'
         ('adm/requirements-build.txt'). Nothing is left in the tree.

EXIT:    0, both wheels stand in '<directory>'; 1, a build failed or a wheel
         does not hold what it must.
______________________________________________________________________________
"""
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "adm", "libs"))
from hwucon_libs import ports                                   # noqa: E402

LIBS_PYPROJECT = '''# Written by 'adm/build.py' of fschaef/hwucon.
[build-system]
requires      = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name            = "hwucon-libs"
version         = "%s"
description     = "HWUCON, a configuration language: its parser in C, C++, SystemVerilog, VHDL, node, Perl, Java, Go, Rust, Erlang, Guile, Haskell, Prolog, Fortran, bash and PowerShell, as files"
readme          = "README.md"
license         = { text = "MIT" }
authors         = [{ name = "Frank-Rene Schaefer" }]
requires-python = ">=3.8"
dependencies    = []

[project.urls]
Repository = "https://github.com/fschaef/hwucon"

[project.scripts]
"hwucon.libs" = "hwucon_libs.cli:face"

[tool.setuptools]
packages             = ["hwucon_libs"]
include-package-data = true

[tool.setuptools.package-data]
hwucon_libs = ["ports/**/*"]
'''

LIBS_README = '''# hwucon-libs

The HWUCON parser in sixteen programming languages, as source files, and one
face that writes one out:

    hwucon.libs <language> <dir>

It prints what a program then writes and how it is built. The reference
parser, in Python, is the package `hwucon`. Both come from
<https://github.com/fschaef/hwucon>.

(C) Frank-Rene Schaefer. MIT.
'''


def version():
    """RETURN: str, the one number of both packages, as 'adm/version.txt' has it."""
    with open(os.path.join(ROOT, "adm", "version.txt")) as fh: return fh.read().strip()


def wheel_of(project, target):
    """RETURN: str, the path of the wheel built from the project directory
    'project' into the directory 'target'. Ends the process with 1 where the
    build fails; what it said is on the standard error."""
    before = set(os.listdir(target))
    done   = subprocess.run([sys.executable, "-m", "build", "--wheel", "--outdir", target, project],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if done.returncode != 0:
        sys.stderr.write(done.stdout)
        sys.exit(1)
    new = sorted(set(os.listdir(target)) - before)
    if len(new) != 1: sys.exit("adm/build.py: the build of '%s' left %d new files, not one" % (project, len(new)))
    return os.path.join(target, new[0])


def reference_built(target):
    """RETURN: str, the wheel of 'hwucon'. It is built from a COPY of what the
    package is made of, so that the build leaves nothing in the tree."""
    with tempfile.TemporaryDirectory() as stage:
        for name in ("pyproject.toml", "README.md", "LICENSE"):
            shutil.copy(os.path.join(ROOT, name), stage)
        os.makedirs(os.path.join(stage, "adm"))
        shutil.copy(os.path.join(ROOT, "adm", "version.txt"), os.path.join(stage, "adm"))
        shutil.copytree(os.path.join(ROOT, "hwucon"), os.path.join(stage, "hwucon"),
                        ignore=shutil.ignore_patterns("TEST", "__pycache__", "bin"))
        return wheel_of(stage, target)


def libs_built(target):
    """
    RETURN: [0] str, the wheel of 'hwucon-libs'.
            [1] list[str], the files of the ports it must hold, as paths
                relative to the package's 'ports'.
    """
    libs = os.path.join(ROOT, "libs")
    with tempfile.TemporaryDirectory() as stage:
        package = os.path.join(stage, "hwucon_libs")
        shutil.copytree(os.path.join(ROOT, "adm", "libs", "hwucon_libs"), package,
                        ignore=shutil.ignore_patterns("__pycache__"))
        port_files = []
        for language in ports.language_list(libs):
            for path in ports.file_list(libs, language):
                place = os.path.join(package, "ports", language, path)
                os.makedirs(os.path.dirname(place), exist_ok=True)
                with open(place, "wb") as fh: fh.write(ports.content(libs, language, path))
                port_files.append("%s/%s" % (language, path.replace(os.sep, "/")))
        shutil.copy(os.path.join(ROOT, "LICENSE"), stage)
        with open(os.path.join(stage, "pyproject.toml"), "w") as fh: fh.write(LIBS_PYPROJECT % version())
        with open(os.path.join(stage, "README.md"), "w") as fh: fh.write(LIBS_README)
        return wheel_of(stage, target), sorted(port_files)


def main(argv):
    """RETURN: int, the exit status the module's head lists."""
    if len(argv) != 1:
        sys.stderr.write("usage: python3 adm/build.py <directory>\n")
        return 1
    target = os.path.abspath(argv[0])
    os.makedirs(target, exist_ok=True)
    reference = reference_built(target)
    with zipfile.ZipFile(reference) as wheel: name_list = wheel.namelist()
    if "hwucon/parser.py" not in name_list or any("/TEST/" in name for name in name_list):
        sys.stderr.write("adm/build.py: '%s' lacks the parser, or holds pages\n" % reference)
        return 1
    libs, port_files = libs_built(target)
    with zipfile.ZipFile(libs) as wheel: name_set = set(wheel.namelist())
    missing = [path for path in port_files if "hwucon_libs/ports/" + path not in name_set]
    if missing:
        sys.stderr.write("adm/build.py: '%s' lacks %d files of the ports: %s\n"
                         % (libs, len(missing), ", ".join(missing[:5])))
        return 1
    for path in (reference, libs): print("BUILT: %s" % os.path.basename(path))
    print("       %d files of %d ports" % (len(port_files), len({p.split("/")[0] for p in port_files})))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
