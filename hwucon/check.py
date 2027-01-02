"""SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
______________________________________________________________________________

PURPOSE: THE COMMAND LINE 'hwucon.check': texts held against a spec (README
         section 19), for whoever reads HWUCON in another language, by hand,
         or in a script.

    hwucon.check [--variant=<NAMESPACE>.<NAME>]... <spec> [<file>...]

Without a file it prints the spec as a person reads it: a line per name.

    exit 0   every file holds to the spec; the spec is printed
    exit 1   every fault stands on the standard output, 'file:line:column:
             KIND: message': the spec's own, or those of the files
    exit 2   the command line is not understood, or a file cannot be read

A 'check: "<name>"' OF THE SPEC IS NOT ASKED HERE: it is a function of the
program that the spec belongs to. Each is named on the standard error.
______________________________________________________________________________
"""
import argparse
import sys

from .spec import UNASKED, parse_spec


def _read(path):
    """RETURN: bytes, what the file 'path' holds.
    RAISES: OSError, it cannot be read."""
    with open(path, "rb") as stream: return stream.read()


def _written(fault_list, stdout):
    """RETURN: None. Each fault on a line of 'stdout'."""
    for fault in fault_list: stdout.write("%s\n" % fault)


def option_of(argument_list):
    """RETURN: argparse.Namespace, the command line read.
    RAISES: SystemExit(2), it is not understood."""
    parser = argparse.ArgumentParser(
        prog="hwucon.check",
        description="Holds HWUCON texts against a spec; without a text, "
                    "prints the spec. Exit 1 where a fault stands.")
    parser.add_argument("spec", metavar="<spec>", help="the text that says what the others may hold")
    parser.add_argument("file_list", metavar="<file>", nargs="*", help="the texts to check")
    parser.add_argument("--variant", action="append", default=[], metavar="<NAMESPACE>.<NAME>",
                        help="a variant the texts are read for, one per namespace, given once per variant")
    return parser.parse_args(argument_list)


def main(argv=None, stdout=None, stderr=None):
    """RETURN: int, the exit status the module's head lists."""
    option = option_of(sys.argv[1:] if argv is None else argv)
    stdout, stderr = stdout or sys.stdout, stderr or sys.stderr
    try:
        text_db = {path: _read(path) for path in [option.spec] + option.file_list}
    except OSError as error:
        stderr.write("error: %s: the file cannot be read\n" % error.filename)
        return 2
    spec, fault_list = parse_spec(text_db[option.spec], option.spec, UNASKED)
    if spec is None:
        _written(fault_list, stdout)
        return 1
    if not option.file_list:
        stdout.write(spec.printed())
        return 0
    fault_list = [fault for path in option.file_list
                  for fault in spec.parse(text_db[path], path,
                                          variant_set=set(option.variant))[1]]
    _written(fault_list, stdout)
    if spec.check_tuple:
        stderr.write("note: not asked here, the program's own checks: %s\n"
                     % ", ".join("'%s'" % name for name in spec.check_tuple))
    return 1 if fault_list else 0


def face():
    """RETURN: never; the face 'hwucon.check' of an installed package ends
    the process with the status of 'main'."""
    sys.exit(main())


if __name__ == "__main__":
    face()
