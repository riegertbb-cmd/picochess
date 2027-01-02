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

"""What the board view draws, as data for ``boardview.js``.

The caller decides what is shown. A ``target`` is a position that is known to be
the one the pieces should have; without it, as for an app of which only the
lamps are certain, nothing is said about setting pieces up. The announced move
of an opponent is part of the target once it has been announced; a move that
nobody has made or announced never is.
"""

from collections.abc import Iterable, Mapping
from typing import Any

import chess

from boardview.compare import Change, hand_moves, plan
from boardview.texts import TEXTS

#: How the page shows hints, setting ``board-hints``.
WAYS = ("blink", "steady", "off")


def way_of_hints(settings: Mapping[str, Any]) -> str:
    """Return the setting ``board-hints``, or the usual one if there is none or a wrong one."""
    way = str(settings.get("board-hints", "")).strip().lower()
    return way if way in WAYS else WAYS[0]


def sentence(change: Change, language: str) -> str:
    """Say one change in words."""
    words = TEXTS.get(language, TEXTS["en"])
    piece = f"{words[change.piece.symbol().upper()]} ({words['white' if change.piece.color else 'black']})"
    return words[change.kind].format(
        piece=piece,
        source="" if change.source is None else chess.square_name(change.source),
        target="" if change.target is None else chess.square_name(change.target),
    )


def picture(
    current: chess.BaseBoard,
    target: chess.BaseBoard | None = None,
    lamps: Iterable[chess.Square] = (),
    *,
    language: str = "de",
    flipped: bool = False,
    stay: bool = False,
    wait: int | None = None,
    anew: bool = False,
) -> dict[str, Any]:
    """Return what the view shows for the pieces ``current``.

    ``target`` is where they should stand, ``lamps`` are the squares that an app
    has lit; for a board with lamps on the corners pass
    ``appboard.moves.lit_squares()``. ``flipped`` puts Black at the bottom. With
    ``stay`` the view remains on the screen when there is nothing to mark, as for
    an app whose lamps blink. ``wait`` is the time in milliseconds before a hint, if
    it is not the usual one. With ``anew`` a hint that is on the screen goes away and
    waits again, because the hand has just finished something that may be right. The
    result can be sent to the page as it is.
    """
    changes = plan(current, target) if target is not None else ()
    marks: list[dict[str, str]] = []
    arrows: list[list[str]] = []
    for change in changes:
        symbol = change.piece.symbol()
        if change.kind in ("remove", "aside"):
            marks.append(_mark(change.source, change.kind, symbol))
        elif change.kind == "move":
            marks.append(_mark(change.source, "from", symbol))
            marks.append(_mark(change.target, "to", symbol))
        else:
            # A piece that waited beside the board keeps its arrow, and its square is marked as "to".
            marks.append(_mark(change.target, "put" if change.source is None else "to", symbol))
        if change.source is not None and change.target is not None:
            arrows.append([chess.square_name(change.source), chess.square_name(change.target)])
    marks.extend({"square": chess.square_name(square), "kind": "lamp"} for square in sorted(set(lamps)))
    count = hand_moves(changes)
    say = ""
    if changes:
        say = sentence(changes[0], language)
        rest = count - 1
        if rest:
            words = TEXTS.get(language, TEXTS["en"])
            say += ", " + (words["one_more"] if rest == 1 else words["more"].format(count=rest))
    return {
        "board": current.board_fen(),
        "flipped": flipped,
        "stay": stay,
        "wait": wait,
        "anew": anew,
        "marks": marks,
        "arrows": arrows,
        "count": count,
        "say": say,
    }


def _mark(square: chess.Square | None, kind: str, piece: str) -> dict[str, str]:
    assert square is not None
    return {"square": chess.square_name(square), "kind": kind, "piece": piece}
