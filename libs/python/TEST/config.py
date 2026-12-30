"""SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
______________________________________________________________________________

PURPOSE: Bootstrap module for the tests in this directory.

It walks upward from its own place to the repository's root -- the directory
that holds 'HWUT_ROOT' -- and puts that directory first on 'sys.path', so
that 'import hwucon' takes THIS repository's reference, not one that happens
to be installed. The runner comes from the installed hwut.

After 'from config import HwutRunner' (the first import of a test file):

    import hwucon
    from hwucon import parse

NOTE: This file imports nothing but the standard library before the walk.
______________________________________________________________________________
"""
import os
import sys

_here = os.path.abspath(os.path.dirname(__file__))
_cur  = _here
while not os.path.isdir(os.path.join(_cur, "HWUT_ROOT")):
    _parent = os.path.dirname(_cur)
    if _parent == _cur:
        raise RuntimeError("config.py: no directory holding 'HWUT_ROOT' above '%s'" % _here)
    _cur = _parent
sys.path.insert(0, _cur)

#  THE WALK'S FINDING, EXPORTED: the repository's root.
ROOT_DIRECTORY = _cur

from hwut.support.test_writing.python.hwut_runner import HwutRunner # noqa E401
