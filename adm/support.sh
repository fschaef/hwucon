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
#              build/support/<language>/<language>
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
    target="$ROOT/build/support/$language"
    [ -d "$target/$language" ] && continue
    mkdir -p "$ROOT/build/support"
    hwut.support "$language" "$target" > /dev/null || {
        echo "adm/support.sh: 'hwut.support $language' refused" >&2; exit 1; }
    #  ONLY THE SUPPORT IS WANTED: the demonstration beside it holds tests,
    #  and no run of this repository shall find them.
    rm -rf "$target/TEST" "$target/HWUT_ROOT"
    #  THE PARSER IS THIS REPOSITORY'S: the copy an installed hwut still
    #  carries must never be the one a page is built with.
    find "$target" -iname '*hwucon*' -exec rm -rf {} +
done
