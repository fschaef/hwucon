#! /usr/bin/env python3
"""SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
______________________________________________________________________________

PURPOSE: THE PACKAGE OF THIS REPOSITORY, BUILT.

             python3 adm/build.py <directory>

         writes into '<directory>' the wheel of 'hwucon' -- ONE package
         (ruled 2026-12-31):

             hwucon/          the reference parser, the converters, the face
                              'hwucon.libs'; without its pages
             hwucon/ports/    the seventeen ports as files, copied from
                              'libs/' as 'hwucon/libs.py' says what a port is

         Its number is 'adm/version.txt'. Needs the packages 'build' and
         'setuptools' ('adm/requirements-build.txt'). It is built from a
         copy: nothing is left in the tree.

EXIT:    0, the wheel stands in '<directory>'; 1, the build failed or the
         wheel does not hold what it must.
______________________________________________________________________________
"""
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from hwucon import libs as ports                                # noqa: E402


def built(target):
    """
    RETURN: [0] str, the path of the wheel built into the directory 'target'.
            [1] list[str], the files of the ports it must hold, as paths
                relative to 'hwucon/ports'.
    Ends the process with 1 where the build fails; what it said is on the
    standard error.
    """
    libs = os.path.join(ROOT, "libs")
    with tempfile.TemporaryDirectory() as stage:
        for name in ("pyproject.toml", "README.md", "LICENSE"):
            shutil.copy(os.path.join(ROOT, name), stage)
        os.makedirs(os.path.join(stage, "adm"))
        shutil.copy(os.path.join(ROOT, "adm", "version.txt"), os.path.join(stage, "adm"))
        package = os.path.join(stage, "hwucon")
        shutil.copytree(os.path.join(ROOT, "hwucon"), package,
                        ignore=shutil.ignore_patterns("TEST", "__pycache__", "bin"))
        port_files = []
        for language in ports.language_list(libs):
            for path in ports.file_list(libs, language):
                place = os.path.join(package, "ports", language, path)
                os.makedirs(os.path.dirname(place), exist_ok=True)
                with open(place, "wb") as fh: fh.write(ports.content(libs, language, path))
                port_files.append("%s/%s" % (language, path.replace(os.sep, "/")))
        before = set(os.listdir(target))
        done   = subprocess.run([sys.executable, "-m", "build", "--wheel", "--outdir", target, stage],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if done.returncode != 0:
            sys.stderr.write(done.stdout)
            sys.exit(1)
        new = sorted(set(os.listdir(target)) - before)
        if len(new) != 1: sys.exit("adm/build.py: the build left %d new files, not one" % len(new))
        return os.path.join(target, new[0]), sorted(port_files)


def main(argv):
    """RETURN: int, the exit status the module's head lists."""
    if len(argv) != 1:
        sys.stderr.write("usage: python3 adm/build.py <directory>\n")
        return 1
    target = os.path.abspath(argv[0])
    os.makedirs(target, exist_ok=True)
    wheel, port_files = built(target)
    with zipfile.ZipFile(wheel) as archive: name_set = set(archive.namelist())
    if "hwucon/parser.py" not in name_set or "hwucon/libs.py" not in name_set \
       or "hwucon/spec.hwucon" not in name_set \
       or any("/TEST/" in name for name in name_set):
        sys.stderr.write("adm/build.py: '%s' lacks the parser, the face or the spec of a spec, or holds pages\n" % wheel)
        return 1
    missing = [path for path in port_files if "hwucon/ports/" + path not in name_set]
    if missing or not port_files:
        sys.stderr.write("adm/build.py: '%s' lacks %d files of the ports: %s\n"
                         % (wheel, len(missing), ", ".join(missing[:5])))
        return 1
    print("BUILT: %s" % os.path.basename(wheel))
    print("       %d files of %d ports" % (len(port_files), len({p.split("/")[0] for p in port_files})))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
