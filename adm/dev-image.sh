#! /bin/sh
# SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
#
# adm/dev-image.sh --as=<name>
#
# PURPOSE: The ports are built and run in hwut's development container. Its
#          image is hwut's; this repository names ONE of them, in
#          'adm/dev-image.txt' -- the image of the recipe of the hwut that
#          'pip install hwut' brings. This script makes that image stand on
#          this machine under '<name>': it is used where it stands already,
#          else fetched from the registry. It never builds one.
#
# EXIT:    0, the image stands under '<name>'; 1, it could not be had.
ROOT=$(cd "$(dirname "$0")/.." && pwd)
IMAGE=$(cat "$ROOT/adm/dev-image.txt")
NAME=
for argument in "$@"; do
    case "$argument" in --as=*) NAME=${argument#--as=} ;; esac
done
[ -n "$NAME" ] || { echo "usage: adm/dev-image.sh --as=<name>" >&2; exit 1; }
podman image exists "$IMAGE" || podman pull -q "$IMAGE" > /dev/null || {
    echo "adm/dev-image.sh: '$IMAGE' stands neither here nor in the registry" >&2; exit 1; }
podman tag "$IMAGE" "$NAME"
