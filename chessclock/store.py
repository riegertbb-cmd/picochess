# Copyright (C) 2026 Andreas Rieger and Claude (AI by Anthropic)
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

"""Keep the state of the clock in a file that survives a crash or a power cut.

The file is replaced as a whole: the new state is written beside it, forced
onto the disk and then given the name of the old one. At any moment the name
stands for a complete state, the old one or the new one.

Writing waits for the disk. ``ClockService`` therefore calls ``save`` outside
the event loop.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from typing import Any, Dict, Optional

from chessclock.core import ChessClock

logger = logging.getLogger(__name__)

#: A larger file than this is not a saved clock.
MAX_FILE_BYTES = 1_000_000


class ClockStore:
    """One saved clock in one file. Use one ``ClockStore`` for a file: two of
    them would know nothing of each other's saves."""

    def __init__(self, path: str) -> None:
        self.path = os.path.abspath(path)
        # Two writers at once would share the file beside the saved one.
        self._writing = threading.Lock()
        self._numbering = threading.Lock()
        self._last_number = 0
        self._written = 0

    def number(self) -> int:
        """The number of a state that is about to be saved. Take it at the
        moment the state is read: the state with the highest number is the
        newest, whoever saves it and however long the way to the disk is.

        The numbers come from the store and not from its users, so that a
        second user of the same store does not begin at 1 again and has its
        saves dropped as old ones.
        """
        with self._numbering:  # never held while the disk is written
            self._last_number += 1
            return self._last_number

    def save(self, state: Dict[str, Any], number: Optional[int] = None) -> None:
        """Write what ``ChessClock.to_dict`` gave. Raises ``OSError`` when the
        file cannot be written; the file of before is still there then.

        ``number`` (from ``number()``) puts saves in order when several are
        under way in threads: a state with a lower number than one already
        written is dropped instead of replacing the newer one. Without it the
        state counts as the newest at this moment.
        """
        if number is None:
            number = self.number()
        record = dict(state)
        record["saved_at"] = time.time()  # for people; never used to calculate
        text = json.dumps(record, separators=(",", ":"))
        with self._writing:
            if number <= self._written:
                return
            self._write(text)
            self._written = number

    def _write(self, text: str) -> None:
        folder = os.path.dirname(self.path)
        temporary = self.path + ".new"
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                handle.write(text)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, self.path)
        except BaseException:
            try:
                os.unlink(temporary)
            except OSError:
                pass
            raise
        try:
            # Make the new name last as well. Not every system can do this.
            folder_descriptor = os.open(folder, os.O_RDONLY)
        except OSError:
            return
        try:
            os.fsync(folder_descriptor)
        except OSError:
            pass
        finally:
            os.close(folder_descriptor)

    def load(self) -> Optional[ChessClock]:
        """The saved clock, paused if it was running, or None when there is
        none. A file that cannot be understood is kept as ``<name>.bad`` and
        counts as none: the clock must come up in any case."""
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                text = handle.read(MAX_FILE_BYTES + 1)
        except FileNotFoundError:
            return None
        except (OSError, UnicodeDecodeError) as error:
            logger.warning("saved clock %s cannot be read: %s", self.path, error)
            self._set_aside()
            return None
        try:
            if len(text) > MAX_FILE_BYTES:
                raise ValueError("the file is too large")
            return ChessClock.from_dict(json.loads(text))
        except (ValueError, TypeError, RecursionError) as error:
            logger.warning("saved clock %s is not usable: %s", self.path, error)
            self._set_aside()
            return None

    def _set_aside(self) -> None:
        try:
            os.replace(self.path, self.path + ".bad")
        except OSError:
            pass

    def clear(self) -> None:
        """Forget the saved clock."""
        try:
            os.unlink(self.path)
        except FileNotFoundError:
            pass
