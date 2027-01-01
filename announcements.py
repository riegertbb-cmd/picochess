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


"""How moves are announced: the choices of the menu Sound > Announcements.

They are kept in picochess.ini and count at once. PicoTalkerDisplay asks here before it speaks. The web pages get
them as "announcements" in the system info: a page that speaks with a voice of its browser follows them as well.
"""

from typing import Any, Callable, Optional

import chess

from movespeech import Style

#: name of a choice -> (its line in picochess.ini, its values, the first one as delivered)
CHOICES: dict[str, tuple[str, tuple[str, ...]]] = {
    "moves": ("announce-moves", ("opponent", "none", "both")),  # check, mate, draw and the like are said in any case
    "pawn": ("announce-pawn", ("true", "false")),  # "pawn, e 4", not only "e 4"
    "captures": ("announce-captures", ("natural", "brief")),  # "queen takes the rook on f 3" or "queen takes rook, f 3"
    "origin": ("announce-origin", ("false", "true")),  # "knight from g 1 to f 3"
    "castling_name": ("castling-name", ("short", "small")),  # short and long, or small and large
    "castling": ("castling-voice", ("rochade", "roschade")),  # how the German word is pronounced
    "tones": ("beep-sound", ("wood", "marimba", "bell", "simple")),  # what tones sound like, see build/make_tones.py
}
#: the line in picochess.ini that "announce-moves" has replaced; it counts as long as the new one is not there
OLD_OWN_MOVES = "announce-own-moves"

#: What has to be known in any case, by the clip that says it. A page shows it when nobody has said it.
NEEDED = {
    "check.ogg": "check",
    "checkmate.ogg": "mate",
    "stalemate.ogg": "stalemate",
    "75moves.ogg": "moves75",
    "material.ogg": "material",
    "repetition.ogg": "repetition",
    "timelost.ogg": "time",
    "draw.ogg": "draw",
    "wrong_move.ogg": "illegal",
    "whitewins.ogg": "white_wins",
    "blackwins.ogg": "black_wins",
}


def moves_from_own(own: Any) -> str:
    """What the old line means today."""
    return "both" if str(own).strip().lower() in ("true", "yes", "on", "1") else "opponent"


def from_settings(args: Any) -> dict[str, Any]:
    """The choices as the settings of the program have them."""
    chosen = {name: getattr(args, line.replace("-", "_")) for name, (line, _) in CHOICES.items()}
    if not chosen["moves"]:
        chosen["moves"] = moves_from_own(getattr(args, OLD_OWN_MOVES.replace("-", "_"), False))
    return chosen


def is_illegal_move(board: chess.Board, placement: str) -> bool:
    """Do the pieces stand as after a move that is not allowed in this position?

    Exactly one piece stands elsewhere, and maybe one of the other side is gone from there. A legal move that is not
    complete yet (castling, a pawn that has to be exchanged, taking in passing) is none.
    """
    before, after = board.piece_map(), chess.BaseBoard(placement).piece_map()
    changed = [square for square in chess.SQUARES if before.get(square) != after.get(square)]
    if len(changed) != 2 or board.is_game_over():
        return False
    for start, end in (changed, changed[::-1]):
        piece = before.get(start)
        taken = before.get(end)
        if piece and start not in after and after.get(end) == piece and (taken is None or taken.color != piece.color):
            return not any((move.from_square, move.to_square) == (start, end) for move in board.legal_moves)
    return False


class Announcements:
    """Shared by the talker, which reads it, and the web server, which changes it."""

    def __init__(self, shared: dict, **chosen: Any):
        self.shared = shared
        self.chosen = {name: values[0] for name, (_, values) in CHOICES.items()}
        for name, value in chosen.items():
            if str(value).lower() in CHOICES[name][1]:
                self.chosen[name] = str(value).lower()
        self.offered: list[str] = []  # what the chosen speaker can say in both ways
        self.on_change: Optional[Callable[[str], None]] = None  # told which choice was changed
        self.tell: Optional[Callable[[dict], None]] = None  # brings news to the pages
        self.on_needed: Optional[Callable[[dict], None]] = None  # told what had to be said, and whether it was heard
        self.publish()

    @property
    def only_needed(self) -> bool:
        """No moves at all, and no chatter about them either."""
        return self.chosen["moves"] == "none"

    def move_is_spoken(self, own: bool) -> bool:
        """Say this move? Check, mate and draw are said in any case.

        ``own``: made on this board, not by an opponent. When two play at one board, every move is such a move. The
        moves of a game that is replayed are nobody's own.
        """
        if own and self.shared["system_info"].get("interaction_mode") != "pgnreplay":
            return self.chosen["moves"] == "both"
        return not self.only_needed

    def needed(self, what: list[str], spoken: bool, silent: bool) -> None:
        """Something had to be said, see NEEDED. ``spoken``: a speaker has it; ``silent``: nobody hears it at the chess computer."""
        if self.on_needed:
            self.on_needed({"what": what, "spoken": spoken, "silent": silent})

    @property
    def style(self) -> Style:
        """How the talker words a move."""
        return Style(
            pawn=self.chosen["pawn"] == "true",
            brief=self.chosen["captures"] == "brief",
            origin=self.chosen["origin"] == "true",
        )

    @property
    def variant(self) -> str:
        """Which clips for castling are wanted, see PicoTalker.with_variant()."""
        words = [self.chosen[name] for name in ("castling_name", "castling")]
        return "_".join(word for word in words if word in ("small", "roschade"))

    @property
    def tones(self) -> str:
        """The same for the tones; those of the first sound have plain names."""
        return "" if self.chosen["tones"] == CHOICES["tones"][1][0] else self.chosen["tones"]

    def set(self, name: str, value: str) -> Optional[tuple[str, str]]:
        """Change one choice; the answer is what belongs into picochess.ini, None for something unknown."""
        value = str(value).strip().lower()
        if name not in CHOICES or value not in CHOICES[name][1]:
            return None
        if self.chosen[name] != value:  # the settings page sends every line each time it is saved
            self.chosen[name] = value
            self.publish()
            if self.on_change:
                self.on_change(name)
        return CHOICES[name][0], value

    def set_offered(self, names: list[str]) -> None:
        """The speakers have changed."""
        if self.offered != names:
            self.offered = names
            self.publish()

    def publish(self) -> None:
        news: dict[str, Any] = {"offered": list(self.offered)}
        for name, value in self.chosen.items():
            news[name] = value == "true" if value in ("true", "false") else value
        self.shared["system_info"]["announcements"] = news
        if self.tell:
            self.tell({"announcements": news})
