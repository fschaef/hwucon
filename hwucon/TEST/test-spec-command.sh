#! /bin/bash
# SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
#
# @hwut {
#     title:        "hwucon.check: texts held against a spec, from the command line"
#     choices:      ["check", "refused"]
#     requirements: ["test_writing_support.python.hwucon_spec"]
# }
#
# ---------------------------------------------------------------------------
# README section 19.
#
# check      a spec printed; a text that holds to it; two that do not, one of
#            them no HWUCON; a variant that makes the difference; a check of
#            the program, named as not asked
# refused    a spec with a fault; a file that is not there; no spec at all
# ---------------------------------------------------------------------------
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
cd "$WORK" || exit 1

run() {         # <args...>: the call, what it says, its exit status
    echo "\$ hwucon.check $*"
    "$HERE/../bin/hwucon.check" "$@" > out.txt 2> err.txt
    local status=$?
    sed 's/^\(.\)/    \1/' out.txt
    sed 's/^/    stderr: /' err.txt
    echo "    [exit $status]"
}

cat > rig.spec.hwucon <<'TEXT'
spec {
    title { kind: "string", required: true, doc: "what the rig is" }
    port  { kind: "integer", constraint: ">= 1, <= 65535" }
    image { kind: "string", check: "file_stands" }
}
TEXT
printf 'title: "probe"\nport: 22\n'  > good.conf
printf 'port: 70000\nports: [ ]\n'   > bad.conf
printf 'title: probe\n'              > broken.conf
printf 'variants [ @OS [ BSD ] ]\ntitle: "probe"\nport: 22\n@OS.BSD { port: 0 }\n' > variant.conf
printf 'spec { title { kind: "text" } }\n' > faulty.spec.hwucon

case "$1" in
check)
    run rig.spec.hwucon
    run rig.spec.hwucon good.conf
    run rig.spec.hwucon good.conf bad.conf broken.conf
    run rig.spec.hwucon variant.conf
    run --variant=OS.BSD rig.spec.hwucon variant.conf
    ;;
refused)
    run faulty.spec.hwucon good.conf
    run rig.spec.hwucon nowhere.conf
    #  The words are those of Python's 'argparse', and change with it.
    run | grep -v stderr
    ;;
esac
echo "<hwut-end>"
