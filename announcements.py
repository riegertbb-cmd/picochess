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


def _changes(board: chess.Board, placement: str) -> dict[chess.Square, Optional[chess.Piece]]:
    """The squares that differ from the position, with what stands there now."""
    before, after = board.piece_map(), chess.BaseBoard(placement).piece_map()
    return {square: after.get(square) for square in chess.SQUARES if before.get(square) != after.get(square)}


def _leads_to(changes: dict[chess.Square, Optional[chess.Piece]], position: chess.Board) -> bool:
    """Is every piece that was put down where it stands in that position? Others may still be missing."""
    return all(piece is None or piece == position.piece_at(square) for square, piece in changes.items())


def is_illegal_move(board: chess.Board, placement: str) -> bool:
    """Do the pieces stand as after a move that is not allowed in this position?

    Exactly one piece stands elsewhere, and maybe one of the other side is gone from there. A legal move that is not
    complete yet (castling, a pawn that has to be exchanged, taking in passing) is none, and neither is one of the last
    two moves that is being taken back.
    """
    changes = _changes(board, placement)
    if len(changes) != 2 or board.is_game_over():
        return False
    for start, end in (tuple(changes), tuple(changes)[::-1]):
        piece, taken = board.piece_at(start), board.piece_at(end)
        if piece and changes[start] is None and changes[end] == piece and (taken is None or taken.color != piece.color):
            break
    else:
        return False
    for move in list(board.legal_moves):
        if (move.from_square, move.to_square) == (start, end):
            return False
        if board.is_castling(move):  # in Chess960 such a move names the square of the rook
            castled = board.copy(stack=False)
            castled.push(move)
            if _leads_to(changes, castled):
                return False
    earlier = board.copy(stack=2)
    while earlier.move_stack:
        earlier.pop()
        if _leads_to(changes, earlier):
            return False
    return True


class IllegalMoves:
    """Tells of an illegal move once, however often the board is looked at while the pieces stand wrong."""

    def __init__(self) -> None:
        self.game = ""  # the position of the game that the rest is about
        self.told = ""  # the placement that was told of last
        self.setting_up = False  # more than a move was wrong: what is left over in the end is no move

    def fits(self) -> None:
        """The pieces stand as in the game again."""
        self.__init__()  # type: ignore[misc]

    def is_new(self, board: chess.Board, placement: str) -> bool:
        """The pieces have rested in this placement, which does not fit. Is it an illegal move to tell of?"""
        if self.game != board.fen():
            self.fits()
            self.game = board.fen()
        self.setting_up = self.setting_up or len(_changes(board, placement)) > 2
        if placement == self.told or self.setting_up or not is_illegal_move(board, placement):
            return False
        self.told = placement
        return True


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
