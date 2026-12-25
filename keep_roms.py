#!/usr/bin/env python3
# Copyright (C) 2026 riegertbb-cmd and PicoChess contributors
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <http://www.gnu.org/licenses/>.

"""Copy the ROMs that one folder has and another lacks: ``keep_roms.py FROM TO``.

Nothing is replaced. A file appears under its name only when it is complete, so that a
copy that breaks off can never stand in the way of the good one. Links are kept as links.
"""

import os
import shutil
import sys
import tempfile
from pathlib import Path

PART = ".part-"  # an unfinished copy, left behind by a power cut


def keep(source: Path, target: Path) -> None:
    """Give ``target`` what ``source`` has and it does not. Raise OSError on any failure."""
    if source.is_symlink() and not target.is_symlink():
        # a link to a collection elsewhere, also one whose disk is not plugged in
        try:
            if target.is_dir():
                target.rmdir()  # only an empty folder gives way to the link
            if not target.exists():
                os.symlink(os.readlink(source), target)
                return
        except OSError:
            if not target.is_dir():
                raise
    if source.is_dir():
        target.mkdir(exist_ok=True)
        for entry in sorted(source.iterdir()):
            if not entry.name.startswith(PART):
                keep(entry, target / entry.name)
    elif source.is_file() and not os.path.lexists(target):
        handle, name = tempfile.mkstemp(prefix=PART, dir=target.parent)
        os.close(handle)
        part = Path(name)
        try:
            shutil.copy2(source, part)
            with open(part, "rb") as copy:
                os.fsync(copy.fileno())
            os.replace(part, target)
        finally:
            part.unlink(missing_ok=True)


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        keep(Path(sys.argv[1]), Path(sys.argv[2]))
    except OSError as error:
        print(f"Could not copy the ROMs: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
