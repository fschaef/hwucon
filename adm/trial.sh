#! /bin/sh
# SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
#
# adm/trial.sh <directory of the two wheels>
#
# PURPOSE: THE WHEELS, TRIED WHERE NOTHING ELSE IS. An empty environment,
#          'pip install' of the two files with no index to ask -- so what a
#          package needs and does not name stops it here -- and then what a
#          user does first:
#
#              hwucon        'import hwucon' reads a text; 'hwucon.to.json'
#                            converts a file; no hwut stands in the environment
#              hwucon-libs   'hwucon.libs c <dir>' writes the C port, and a
#                            program of ten lines is compiled with it and reads
#                            the same file
#
# EXIT:    0, all of it held; 1, the first thing that did not is named.
set -e
[ $# -eq 1 ] || { echo "usage: adm/trial.sh <directory of the two wheels>" >&2; exit 1; }
DIST=$(cd "$1" && pwd)
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
failed() { echo "adm/trial.sh: $1" >&2; exit 1; }

[ "$(ls "$DIST"/hwucon-*.whl | wc -l)" = 1 ]      || failed "not exactly one wheel 'hwucon-*' in '$DIST'"
[ "$(ls "$DIST"/hwucon_libs-*.whl | wc -l)" = 1 ] || failed "not exactly one wheel 'hwucon_libs-*' in '$DIST'"

python3 -m venv "$WORK/empty"
"$WORK/empty/bin/pip" install -q --no-index "$DIST"/hwucon-*.whl "$DIST"/hwucon_libs-*.whl \
    || failed "the wheels do not install into an empty environment"
cd "$WORK"                                   # away from the tree: nothing is imported from it
unset PYTHONPATH
! empty/bin/python -c "import hwut" 2> /dev/null || failed "hwut stands in the empty environment"

printf 'name: "rig"\nport: 7\nlast: [1, 2]\n' > rig.conf

empty/bin/python - <<'PY' || failed "'import hwucon' did not read the file"
import hwucon
with open("rig.conf", "rb") as fh: document, faults = hwucon.parse(fh, "rig.conf")
assert not faults, faults
assert [entry.key for entry in document.entry_list] == ["name", "port", "last"]
PY
[ "$(empty/bin/hwucon.to.json rig.conf | tr -d ' \n')" = '{"name":"rig","port":7,"last":[1,2]}' ] \
    || failed "'hwucon.to.json' did not write the file as JSON"

empty/bin/hwucon.libs c "$WORK/port" > libs.txt || failed "'hwucon.libs c' refused"
grep -q '^AND IS BUILT WITH:' libs.txt          || failed "'hwucon.libs c' did not say how to build"
cat > prog.c <<'C'
#include <stdio.h>
#include "hwucon.h"
int main(void)
{
    HwuconFaultList fault;
    HwuconNode*     document;
    HwuconFaultList_init(&fault);
    document = Hwucon_parse_stream(fopen("rig.conf", "rb"), "rig.conf", &fault, NULL);
    printf("%ld %d\n", (long)HwuconNode_get(document, "port")->node->value.i, (int)fault.n);
    return 0;
}
C
cc -std=c99 -I"$WORK/port/c" -o prog prog.c "$WORK/port/c/hwucon.c" -lm \
    || failed "a program of ten lines does not compile with the C port"
[ "$(./prog)" = "7 0" ] || failed "the program built with the C port did not read the file: '$(./prog)'"

echo "TRIED: $(basename "$DIST"/hwucon-*.whl), $(basename "$DIST"/hwucon_libs-*.whl) -- both hold in an empty environment"
