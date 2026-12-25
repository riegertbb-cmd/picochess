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

"""What the electronic board showed, and since when.

The drivers wait until a position has settled before they hand it on. How long
differs from board to board. So that this wait costs the player nothing, they
note here each position the moment it arrives. Nothing else is done with it:
the game goes on with the settled positions only (``Message.DGT_FEN``).

``note`` may be called from any thread. A position is the first field of a FEN,
as the board reports it, not yet turned round for a board that is used the
other way.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from typing import Callable, Deque, List, Optional, Tuple

#: Letters for the piece codes of a DGT board; all others are no piece.
DGT_PIECES = ".PRNBKQprnbkq"
#: So many positions are kept. Two moves in a hurry are about ten.
KEPT = 100

Seen = Tuple[str, int]


class Feed:
    """The last positions of the board, each with the moment it appeared."""

    def __init__(self, now_ns: Callable[[], int] = time.monotonic_ns) -> None:
        self._now_ns = now_ns
        self._lock = threading.Lock()
        self._seen: Deque[Seen] = deque(maxlen=KEPT)
        #: Called for every new position, from the thread that has noted it.
        self.heard: Optional[Callable[[], None]] = None
        self._noted = False  # the driver of this board notes what it sees
        self._squares: Optional[List[str]] = None  # of a DGT board, from a8 to h1

    def note(self, fen: str) -> None:
        """The board shows this position now."""
        self._noted = True
        self._add(fen.split(" ")[0])

    def _add(self, placement: str) -> None:
        with self._lock:
            if self._seen and self._seen[-1][0] == placement:
                return
            self._seen.append((placement, self._now_ns()))
        if self.heard is not None:
            self.heard()

    def settled(self, fen: str) -> int:
        """A driver hands on this position. Returns since when it stood. A
        driver that notes nothing shows it since now."""
        if not self._noted or self.since(fen) is None:
            self._add(fen.split(" ")[0])
        moment = self.since(fen)
        return self._now_ns() if moment is None else moment

    def since(self, fen: str) -> Optional[int]:
        """When this position appeared the last time."""
        placement = fen.split(" ")[0]
        with self._lock:
            return next((moment for seen, moment in reversed(self._seen) if seen == placement), None)

    def at(self, moment_ns: int) -> Optional[str]:
        """What the board showed at a moment."""
        with self._lock:
            return next((seen for seen, moment in reversed(self._seen) if moment <= moment_ns), None)

    def after(self, moment_ns: int) -> List[Seen]:
        """Everything seen after a moment, oldest first."""
        with self._lock:
            return [seen for seen in self._seen if seen[1] > moment_ns]

    def last(self) -> Optional[Seen]:
        with self._lock:
            return self._seen[-1] if self._seen else None

    # A DGT board says at once which square has changed, and tells the whole
    # position only when asked, which PicoChess does once all is quiet.

    def dgt_dump(self, fen: str) -> None:
        """A DGT board has told its whole position."""
        squares: List[str] = []
        for char in fen.split(" ")[0].replace("/", ""):
            squares.extend("." * int(char) if char.isdigit() else char)
        self._squares = squares if len(squares) == 64 else None
        self.note(fen)

    def dgt_square(self, square: int, code: int) -> None:
        """One square of a DGT board has changed."""
        if self._squares is None or not 0 <= square < 64:
            return
        self._squares[square] = DGT_PIECES[code] if 0 <= code < len(DGT_PIECES) else "."
        rows = ("".join(self._squares[row:row + 8]) for row in range(0, 64, 8))
        self.note("/".join(_packed(row) for row in rows))


def _packed(row: str) -> str:
    for empty in range(8, 0, -1):
        row = row.replace("." * empty, str(empty))
    return row


#: The one board of PicoChess.
feed = Feed()
