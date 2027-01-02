#! /usr/bin/env python3
"""SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
______________________________________________________________________________

PURPOSE: THE DEBIAN PACKAGE, MADE FROM THE WHEEL.

             python3 adm/deb.py <hwucon-*.whl> <directory>

         writes 'python3-hwucon_<version>_all.deb' into '<directory>'. It
         holds the files of that wheel and no others, so what 'apt' installs
         is what 'pip' installs:

             /usr/lib/python3/dist-packages/hwucon
             /usr/lib/python3/dist-packages/hwucon-<version>.dist-info
             /usr/bin/hwucon.*                         the wheel's commands
             /usr/share/doc/python3-hwucon/copyright

         The same wheel gives the same package: every date in it is the
         wheel's. Needs 'dpkg-deb'. Tried by 'adm/trial-deb.sh'.

EXIT:    0, the package stands in '<directory>'; 1, the command line is not
         understood, or the wheel is none of hwucon's; 'dpkg-deb's, it failed.
______________________________________________________________________________
"""
import calendar
import configparser
import os
import re
import subprocess
import sys
import tempfile
import zipfile

NAME       = "python3-hwucon"
PYTHON     = "usr/lib/python3/dist-packages"
MAINTAINER = "Frank-Rene Schaefer <fschaef@gmail.com>"
CONTROL    = """Package: %(name)s
Version: %(version)s
Architecture: all
Maintainer: %(maintainer)s
Installed-Size: %(size)i
Depends: python3 (>= 3.11)
Suggests: python3-pint
Section: python
Priority: optional
Homepage: https://github.com/fschaef/hwucon
Description: HWUCON, a configuration language
 The reference parser, converters to and from JSON, TOML, XML, CSV and
 HOCON, and the parser in more languages as source files.
"""
COMMAND    = """#! /usr/bin/python3
# SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
import sys
from %(module)s import %(function)s
sys.exit(%(function)s())
"""
#  THE BYTE CODE is written at the installation and is not dpkg's: 'prerm'
#  takes it away, or the directories would stay.
POSTINST   = """#! /bin/sh
set -e
if [ "$1" = configure ] && command -v py3compile > /dev/null; then
    py3compile -p %s
fi
""" % NAME
PRERM      = """#! /bin/sh
set -e
if command -v py3clean > /dev/null; then py3clean -p %s; fi
find /%s/hwucon -name __pycache__ -type d -prune -exec rm -rf {} +
""" % (NAME, PYTHON)


def debian_version(version):
    """RETURN: str, Python's 'version' as Debian orders it: '0.1.0a3' ->
    '0.1.0~a3'. Without the '~' a pre-release would stand AFTER the final
    one, and nobody would be upgraded to it."""
    return re.sub(r"\.?(a|b|rc|dev)(?=\d)", r"~\1", version)


def _written(path, content, mode=0o644):
    """RETURN: None. 'content', bytes or a text, stands in the file 'path'."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as stream:
        stream.write(content if isinstance(content, bytes) else content.encode())
    os.chmod(path, mode)


def unpacked(archive, root, metadata):
    """RETURN: int, the bytes laid out under 'root' as Debian has them.

    'RECORD' stays out: it names pip's places, and by it 'pip uninstall'
    would take away what is dpkg's. 'INSTALLER' says whose it is."""
    size = 0
    for name in archive.namelist():
        if name.endswith("/") or name == metadata + "/RECORD": continue
        content = archive.read(name)
        size   += len(content)
        _written(os.path.join(root, PYTHON, name), content)
    _written(os.path.join(root, PYTHON, metadata, "INSTALLER"), "debian\n")
    _written(os.path.join(root, "usr/share/doc", NAME, "copyright"),
             archive.read(metadata + "/licenses/LICENSE"))
    command_db = configparser.ConfigParser(delimiters="=")
    command_db.optionxform = str
    command_db.read_string(archive.read(metadata + "/entry_points.txt").decode())
    for command, place in command_db["console_scripts"].items():
        module, function = place.split(":")
        _written(os.path.join(root, "usr/bin", command),
                 COMMAND % {"module": module, "function": function}, 0o755)
    return size


def deb(wheel, directory):
    """RETURN: str, the path of the package made from 'wheel' in 'directory'.
    RAISES: subprocess.CalledProcessError, 'dpkg-deb' failed."""
    version = os.path.basename(wheel).split("-")[1]
    with tempfile.TemporaryDirectory() as root, zipfile.ZipFile(wheel) as archive:
        os.chmod(root, 0o755)
        size = unpacked(archive, root, "hwucon-%s.dist-info" % version)
        _written(os.path.join(root, "DEBIAN/control"), CONTROL % {
            "name": NAME, "version": debian_version(version),
            "maintainer": MAINTAINER, "size": (size + 1023) // 1024})
        _written(os.path.join(root, "DEBIAN/postinst"), POSTINST, 0o755)
        _written(os.path.join(root, "DEBIAN/prerm"),    PRERM,    0o755)
        for place, _, _ in os.walk(root): os.chmod(place, 0o755)
        date = calendar.timegm(max(each.date_time for each in archive.infolist()))
        path = os.path.join(directory, "%s_%s_all.deb" % (NAME, debian_version(version)))
        subprocess.run(["dpkg-deb", "--root-owner-group", "-Zxz", "--build", root, path],
                       check=True, stdout=subprocess.DEVNULL,
                       env=dict(os.environ, SOURCE_DATE_EPOCH=str(date)))
    return path


def main(argv):
    """RETURN: int, the exit status the module's head lists."""
    if len(argv) != 2:
        sys.stderr.write("usage: python3 adm/deb.py <hwucon-*.whl> <directory>\n")
        return 1
    if not re.fullmatch(r"hwucon-[^-]+-py3-none-any\.whl", os.path.basename(argv[0])):
        sys.stderr.write("adm/deb.py: '%s' is no wheel of hwucon\n" % argv[0])
        return 1
    os.makedirs(argv[1], exist_ok=True)
    print("BUILT: %s" % os.path.basename(deb(*argv)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
