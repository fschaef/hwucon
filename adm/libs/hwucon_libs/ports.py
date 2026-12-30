"""SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
______________________________________________________________________________

PURPOSE: WHICH FILES ARE A PORT. One law for the two that need it: the
         build, which copies the ports of the repository's 'libs/' into the
         package, and the face, which writes a port out -- from the package
         where it is installed, from 'libs/' where it runs in the repository.

A PORT IS its parser's files, and what a program needs to build with them.
It is NOT its pages ('TEST'), what a build left, nor what serves the pages
alone: Erlang's 'hwucon_boot.hrl' looks for hwut's runner, and the lines of
Go's 'go.mod' behind the module's own name hwut's module.
______________________________________________________________________________
"""
import os

#  THE PORTS THAT STAND ON THE C PORT: their parser calls 'hwucon.c'.
ON_C_TUPLE = ("cpp", "verilog", "vhdl")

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
