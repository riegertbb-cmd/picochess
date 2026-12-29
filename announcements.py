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

from typing import Callable, Optional

CASTLING = ("rochade", "roschade")


class Announcements:
    """Shared by the talker, which reads it, and the web server, which changes it."""

    def __init__(self, shared: dict, castling: str = CASTLING[0], own_moves: bool = False):
        self.shared = shared
        self.castling = castling if castling in CASTLING else CASTLING[0]
        self.own_moves = bool(own_moves)
        self.has_castling_choice = False  # does a chosen speaker have clips for both words?
        self.on_change: Optional[Callable[[str], None]] = None  # told which choice was changed
        self.tell: Optional[Callable[[dict], None]] = None  # brings news to the pages
        self.publish()

    def own_move_is_spoken(self) -> bool:
        """Say the move that the player has just made? Check, mate and draw are said in any case.

        The moves of a game that is replayed are nobody's own.
        """
        return self.own_moves or self.shared["system_info"].get("interaction_mode") == "pgnreplay"

    def set(self, name: str, value: str) -> Optional[tuple[str, str]]:
        """Change one choice; the answer is what belongs into picochess.ini, None for something unknown."""
        value = str(value).strip().lower()
        before = (self.own_moves, self.castling)
        if name == "own_moves" and value in ("true", "false"):
            self.own_moves = value == "true"
            line = ("announce-own-moves", value)
        elif name == "castling" and value in CASTLING:
            self.castling = value
            line = ("castling-voice", value)
        else:
            return None
        if before == (self.own_moves, self.castling):
            return line  # the settings page sends every line each time it is saved: nothing to tell or to let hear
        self.publish()
        if self.on_change:
            self.on_change(name)
        return line

    def set_castling_choice(self, there: bool) -> None:
        """The speakers have changed."""
        if self.has_castling_choice != there:
            self.has_castling_choice = there
            self.publish()

    def publish(self) -> None:
        news = {
            "own_moves": self.own_moves,
            "castling": self.castling,
            "castling_choice": self.has_castling_choice,
        }
        self.shared["system_info"]["announcements"] = news
        if self.tell:
            self.tell({"announcements": news})
