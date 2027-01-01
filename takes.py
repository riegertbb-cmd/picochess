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

"""Several recordings of the same announcement, so that a voice does not sound like a tape.

Beside ``check.ogg`` a speaker may have ``check.2.ogg``, ``check.3.ogg`` and so on: the same words, said once more. This
works for every clip, also for parts of a sentence (``on-f-3.2.ogg``) and for variants (``castlekingside_small.2.ogg``).
``pick()`` takes one of them at random, but never the one that was heard last. The clip without a number has to be there:
it decides what the speaker can say at all. Speakers without further recordings are not affected.
"""

import os
import random
import re

NUMBERED = re.compile(r"(.+)\.\d+\.ogg")


def is_further_take(name: str) -> bool:
    """Is this another recording of a clip, no clip of its own?"""
    return NUMBERED.fullmatch(name) is not None


class Takes:
    def __init__(self) -> None:
        self._folders: dict[str, tuple[int, dict[str, list[str]]]] = {}  # as it was when it was last read
        self._last: dict[str, str] = {}

    def _further(self, folder: str, name: str) -> list[str]:
        """The other recordings of a clip. The folder is read again only when something in it has changed."""
        try:
            changed = os.stat(folder).st_mtime_ns
            if folder not in self._folders or self._folders[folder][0] != changed:
                found: dict[str, list[str]] = {}
                for one in sorted(os.listdir(folder)):
                    match = NUMBERED.fullmatch(one)
                    if match:
                        found.setdefault(match.group(1) + ".ogg", []).append(one)
                self._folders[folder] = (changed, found)
        except OSError:
            return []
        return self._folders[folder][1].get(name, [])

    def pick(self, file: str) -> str:
        """Return the file, or another recording of the same words in the same folder."""
        folder, _, name = file.rpartition("/")
        further = self._further(folder, name)
        if not further:
            return file
        last = self._last.get(file)
        self._last[file] = random.choice([one for one in (name, *further) if one != last])
        return f"{folder}/{self._last[file]}"
