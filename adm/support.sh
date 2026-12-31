#! /bin/sh
# SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
#
# adm/support.sh <language>... | all
#
# PURPOSE: A page of a port is run by hwut and is linked with hwut's runner.
#          Neither lives in this repository: both come from the INSTALLED
#          hwut ('pip install hwut'). This script lets that hwut write its
#          test writing support of each language named into
#
#              build/support/<port>/<port>
#
#          where the ports' Makefiles look for it. 'build/' is not tracked.
#          A language that stands there already is left as it is; remove
#          'build/support' after another hwut was installed.
#
# EXIT:    0, every language named stands; 1, 'hwut.support' is not on the
#          PATH or refused one.
ROOT=$(cd "$(dirname "$0")/.." && pwd)
[ $# -gt 0 ] || { echo "usage: adm/support.sh <language>... | all" >&2; exit 1; }
[ "$1" = all ] && set -- $(ls "$ROOT/libs")
command -v hwut.support > /dev/null || {
    echo "adm/support.sh: 'hwut.support' is not on the PATH -- pip install hwut" >&2; exit 1; }
for language in "$@"; do
    [ "$language" = python ] && continue          # the runner is imported from the package
    #  THE WORD hwut HAS FOR THE LANGUAGE is the port's name, but for two: up
    #  to 2.0.0a3 hwut says 'verilog' and 'vhdl' to the ports named here for
    #  what they are, the parser's binding for a test bench (ruled
    #  2026-12-31). They are asked where the name is refused.
    case "$language" in
        *_c_testbench) old=${language%_c_testbench} ;;
        *)             old= ;;
    esac
    target="$ROOT/build/support/$language"
    [ -d "$target/$language" ] && continue
    mkdir -p "$ROOT/build/support"
    #  WRITTEN ASIDE, THEN MOVED INTO PLACE: several builds ask at once, and
    #  none shall see a half-written tree.
    aside="$target.$$"
    if hwut.support "$language" "$aside" > /dev/null 2>&1; then :
    elif [ -n "$old" ] && hwut.support "$old" "$aside" > /dev/null 2>&1
    then mv "$aside/$old" "$aside/$language"
    else echo "adm/support.sh: 'hwut.support $language' refused" >&2; exit 1
    fi
    #  ONLY THE SUPPORT IS WANTED: the demonstration beside it holds tests,
    #  and no run of this repository shall find them.
    rm -rf "$aside/TEST" "$aside/HWUT_ROOT"
    #  THE PARSER IS THIS REPOSITORY'S: the copy an installed hwut still
    #  carries must never be the one a page is built with.
    find "$aside" -iname '*hwucon*' -exec rm -rf {} +
    #  Rust's crate 'hwut' names its modules in one file: the one that went
    #  is struck there.
    [ -f "$aside/rust/src/lib.rs" ] && sed -i '/^pub mod hwucon;/d' "$aside/rust/src/lib.rs"
    mv -T "$aside" "$target" 2> /dev/null || rm -rf "$aside"   # another was first
done
