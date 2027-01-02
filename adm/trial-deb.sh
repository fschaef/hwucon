#! /bin/sh
# SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
#
# adm/trial-deb.sh <directory of the package> [<image>...]
#
# PURPOSE: THE DEBIAN PACKAGE, TRIED IN FRESH SYSTEMS: in a container of each
#          image -- debian:13 and ubuntu:24.04, if none is named -- and in
#          this order
#
#              'apt-get install ./python3-hwucon_*.deb'
#              'import hwucon' reads a text; its version is the package's;
#              'hwucon.to.json' converts a file; 'hwucon.libs c' writes a port
#              'apt-get remove', after which no file of hwucon is left
#
# NEEDS:   podman or docker, and the network: a fresh system has no python3.
# EXIT:    0, all of it held; 1, the first thing that did not is named.
set -e
[ $# -ge 1 ] || { echo "usage: adm/trial-deb.sh <directory of the package> [<image>...]" >&2; exit 1; }
DIST=$(cd "$1" && pwd); shift
[ $# -gt 0 ] || set -- docker.io/library/debian:13 docker.io/library/ubuntu:24.04
failed() { echo "adm/trial-deb.sh: $1" >&2; exit 1; }

[ "$(ls "$DIST"/python3-hwucon_*_all.deb | wc -l)" = 1 ] \
    || failed "'$DIST' does not hold the one package 'python3-hwucon_*_all.deb'"
DEB=$(basename "$DIST"/python3-hwucon_*_all.deb)
ENGINE=$(command -v podman || command -v docker) || failed "neither podman nor docker stands here"

for image in "$@"; do
    "$ENGINE" run --rm -i -v "$DIST":/dist:ro "$image" sh -s <<'SH' || failed "$DEB does not hold in $image"
set -e
failed() { echo "  NOT HELD: $1"; exit 1; }
export DEBIAN_FRONTEND=noninteractive
mkdir /trial && cp /dist/python3-hwucon_*_all.deb /trial && cd /trial
( apt-get update && apt-get install -y ./python3-hwucon_*.deb ) > log 2>&1 || { cat log; failed "apt-get install"; }

version=$(dpkg-query -W -f '${Version}' python3-hwucon)
dpkg --compare-versions "$version" lt-nl "${version%%~*}" || [ "$version" = "${version%%~*}" ] \
    || failed "'$version' is not before the final version"
stated=$(cd / && python3 -c 'import hwucon; from importlib.metadata import version; print(version("hwucon"))')
[ "$stated" = "$(echo "$version" | tr -d '~')" ] || failed "the version is '$stated', the package's '$version'"

printf 'name: "rig"\nport: 7\n' > rig.conf
[ "$(hwucon.to.json rig.conf | tr -d ' \n')" = '{"name":"rig","port":7}' ] || failed "'hwucon.to.json'"
hwucon.libs c port > /dev/null && [ -s port/c/hwucon.c ] || failed "'hwucon.libs c'"
[ -s /usr/lib/python3/dist-packages/hwucon/grammar.txt ] || failed "'grammar.txt' is not there"
echo "  $(. /etc/os-release; echo "$PRETTY_NAME"), $(python3 --version): installed, $version, hwucon says $stated"

apt-get remove -y python3-hwucon > log 2>&1 || { cat log; failed "apt-get remove"; }
rm -r /trial/port /trial/python3-hwucon_*_all.deb
left=$(find / -xdev -path /proc -prune -o -path /dist -prune -o -iname '*hwucon*' -print)
[ -z "$left" ] || failed "left behind: $left"
! python3 -c 'import hwucon' 2> /dev/null || failed "'import hwucon' after the removal"
echo "  removed, no file of hwucon left"
SH
done
echo "TRIED: $DEB -- holds in $*"
