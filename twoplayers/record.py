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

"""The game that is played on the board beside the clock: moves, times, result.

``ClockGame`` holds it, ``GameStore`` keeps it on the disk: the game under way
beside the saved clock, so that both survive a power cut, and the finished one
as PGN.
"""

from __future__ import annotations

import datetime
import json
import logging
import os
import threading
from typing import Any, Dict, List, NamedTuple, Optional, Tuple

import chess
import chess.pgn

from chessclock.settings import NS_PER_SECOND, ClockSettings, Method, Side

logger = logging.getLogger(__name__)

VERSION = 1
RESULTS = ("1-0", "0-1", "1/2-1/2", "*")
#: Longest name of a player.
MAX_NAME = 40
#: No game has more half-moves than this (the longest possible one has 11797).
MAX_PLIES = 12000
MAX_FILE_BYTES = 2_000_000

#: What was left on the clock after a move, and what the move took. Nanoseconds.
Times = Tuple[int, int]
#: A press belongs to a move that the board shows only afterwards, but no later
#: than this. Longer when nobody but this player has pressed since.
SHOWN_WITHIN = NS_PER_SECOND
SHOWN_AT_ONCE = 3 * NS_PER_SECOND // 10


class Press(NamedTuple):
    """A press of the clock that may belong to a move not reported yet."""

    times: Times
    moment: int
    #: The half-move it was taken for meanwhile: one that was forgotten.
    forgotten: Optional[int] = None
    #: The opponent has pressed since.
    answered: bool = False

    def is_for(self, moment: int) -> bool:
        """Whether it is for a move that stands on the board since ``moment``."""
        if self.answered:
            return moment <= self.moment + SHOWN_AT_ONCE
        return self.forgotten is None or moment <= self.moment + SHOWN_WITHIN


def clean_name(value: Any) -> str:
    """A name as it can stand in a PGN file."""
    if not isinstance(value, str):
        raise ValueError("a name is a text")
    return " ".join("".join(char if char.isprintable() else " " for char in value).split())[:MAX_NAME]


def time_control(settings: ClockSettings) -> str:
    """The setting for the header ``TimeControl``: "moves/seconds+bonus", the
    periods joined by a colon. A delay has no form of its own there."""
    if any(period.time[0] != period.time[1] or period.bonus[0] != period.bonus[1] for period in settings.periods):
        return "?"  # one header for two different times
    if any(period.method.is_delay for period in settings.periods):
        return "?"
    parts = []
    for period in settings.periods:
        moves = f"{period.moves}/" if period.moves else ""
        bonus = f"+{period.bonus[0]}" if period.method is Method.FISCHER and period.bonus[0] else ""
        parts.append(f"{moves}{period.time[0]}{bonus}")
    return ":".join(parts)


def _clock(ns: int) -> str:
    seconds = -(-max(0, ns) // NS_PER_SECOND)  # rounded up, as the clock shows it
    return f"{seconds // 3600}:{seconds // 60 % 60:02d}:{seconds % 60:02d}"


class ClockGame:
    """One game between two players, from the starting position."""

    def __init__(self, settings: ClockSettings) -> None:
        self.time_control = time_control(settings)
        self.board = chess.Board()
        self.names = {chess.WHITE: "", chess.BLACK: ""}
        self.date = datetime.date.today()
        self.result = "*"
        #: The clock was pressed by hand although the board showed no move: the
        #: moves end here, the clock goes on without the board.
        self.by_hand = False
        #: Somebody has looked at it in PicoChess, where an engine works.
        self.looked_at = False
        #: The moves in the short form, for the page.
        self.sans: List[str] = []
        #: Of each half-move, as far as they are known.
        self.times: List[Optional[Times]] = []
        #: The last press of a side, as long as it may be for its next move: the
        #: clock was pressed before the board had shown it.
        self._early: Dict[chess.Color, Press] = {}
        #: Half-moves before this one are done: no later press is theirs.
        self._settled = 0

    def __len__(self) -> int:
        return len(self.board.move_stack)

    def copy(self) -> "ClockGame":
        other = ClockGame.__new__(ClockGame)
        other.__dict__.update(self.__dict__)
        other.board = self.board.copy()
        other.sans, other.times, other._early = list(self.sans), list(self.times), dict(self._early)
        return other

    def push(self, move: chess.Move, moment: int) -> None:
        """A move that stands on the board since ``moment``."""
        press = self._early.pop(self.board.turn, None)
        self.sans.append(self.board.san_and_push(move))
        if press is None or not press.is_for(moment):
            self.times.append(None)
            return
        if press.forgotten is not None:
            self.times[press.forgotten] = None
        self.times.append(press.times)
        self._settled = len(self.times)

    def pop(self) -> chess.Move:
        self.times.pop()
        self.sans.pop()
        self._early.clear()
        self._settled = min(self._settled, len(self.times))
        return self.board.pop()

    def pressed(self, side: Side, times: Times, moment: int) -> None:
        """The clock says that ``side`` has completed a move."""
        color = chess.WHITE if side is Side.WHITE else chess.BLACK
        opponent = self._early.get(not color)
        if opponent is not None:
            self._early[not color] = opponent._replace(answered=True)
        self._early.pop(color, None)
        waiting = self._waiting(color)
        if waiting is not None:
            self.times[waiting] = times
        if self.board.turn is color or waiting is None or opponent is not None:
            self._early[color] = Press(times, moment, waiting)
        if self.board.turn is not color:
            # Clock and board have the same side on the move again: whoever
            # forgot to press before has nothing to make up for.
            self._settled = len(self.times)

    def _waiting(self, color: chess.Color) -> Optional[int]:
        """The last move of a side when it was not completed by a press yet,
        perhaps because the player forgot it and the opponent has replied."""
        latest = len(self.times) - (1 if self.board.turn is not color else 2)
        return latest if latest >= self._settled and latest >= 0 and self.times[latest] is None else None

    def waits_for_press(self, side: Side) -> bool:
        return self._waiting(chess.WHITE if side is Side.WHITE else chess.BLACK) is not None

    def turn_corrected(self) -> None:
        """The players have said whose clock runs next."""
        self._settled = len(self.times)
        self._early.clear()

    def retracted(self, side: Side) -> None:
        """The last press of the clock was none."""
        color = chess.WHITE if side is Side.WHITE else chess.BLACK
        press = self._early.pop(color, None)
        taken = press is None or press.forgotten is not None
        if taken and self.times and self.board.turn is not color:
            self.times[-1] = None

    # ------------------------------------------------------------------ PGN

    def pgn(self) -> str:
        game = chess.pgn.Game.from_board(self.board)
        headers = game.headers
        headers["Event"] = "Chess clock"
        headers["Site"] = "?"
        headers["Date"] = self.date.strftime("%Y.%m.%d")
        headers["White"] = self.names[chess.WHITE] or "?"
        headers["Black"] = self.names[chess.BLACK] or "?"
        headers["Result"] = self.result
        headers["TimeControl"] = self.time_control
        for node, times in zip(game.mainline(), self.times):
            if times is not None:
                node.comment = f"[%clk {_clock(times[0])}] [%emt {_clock(times[1] - NS_PER_SECOND // 2)}]"
        return str(game) + "\n\n"

    # ---------------------------------------------------------- saved state

    def to_dict(self) -> Dict[str, Any]:
        return {
            "version": VERSION,
            "time_control": self.time_control,
            "date": self.date.isoformat(),
            "white": self.names[chess.WHITE],
            "black": self.names[chess.BLACK],
            "result": self.result,
            "by_hand": self.by_hand,
            "looked_at": self.looked_at,
            "moves": [move.uci() for move in self.board.move_stack],
            "settled": self._settled,
            "times": [None if times is None else list(times) for times in self.times],
        }

    @classmethod
    def from_dict(cls, data: Any) -> "ClockGame":
        """Raises ``ValueError`` when this is no saved game."""
        try:
            if data["version"] != VERSION or data["result"] not in RESULTS:
                raise ValueError("another version or an unknown result")
            game = cls.__new__(cls)
            game.time_control = clean_name(data["time_control"])
            game.board = chess.Board()
            game.names = {chess.WHITE: clean_name(data["white"]), chess.BLACK: clean_name(data["black"])}
            game.date = datetime.date.fromisoformat(data["date"])
            game.result = data["result"]
            game.by_hand = data["by_hand"] is True
            game.looked_at = data.get("looked_at") is True
            game.sans, game._early = [], {}
            moves, times = data["moves"], data["times"]
            if len(moves) != len(times) or len(moves) > MAX_PLIES:
                raise ValueError("moves and times do not belong together")
            for text in moves:
                game.sans.append(game.board.san_and_push(game.board.parse_uci(text)))
            game.times = [None if entry is None else (int(entry[0]), int(entry[1])) for entry in times]
            game._settled = min(max(0, int(data.get("settled", 0))), len(times))
            return game
        except (KeyError, TypeError, IndexError, AttributeError, OverflowError) as error:
            raise ValueError(f"no saved game: {error!r}") from None


class GameStore:
    """Where the games are kept. All methods write to the disk: call them
    outside of the event loop."""

    STATE = "chessclock-game.json"
    LAST = "last_clock_game.pgn"
    ALL = "clock_games.pgn"

    def __init__(self, folder: str, games: str) -> None:
        self.state = os.path.join(folder, self.STATE)
        self.last = os.path.join(games, self.LAST)
        self.all = os.path.join(games, self.ALL)
        self._lock = threading.Lock()

    def save(self, state: Optional[Dict[str, Any]]) -> None:
        """Keep the game under way, or forget it."""
        with self._lock:
            if state is None:
                try:
                    os.unlink(self.state)
                except FileNotFoundError:
                    pass
            else:
                self._replace(self.state, json.dumps(state, separators=(",", ":")))

    def load(self) -> Optional[ClockGame]:
        try:
            with open(self.state, "r", encoding="utf-8") as handle:
                return ClockGame.from_dict(json.loads(handle.read(MAX_FILE_BYTES)))
        except FileNotFoundError:
            return None
        except (OSError, ValueError, RecursionError) as error:
            logger.warning("the saved game beside the clock is not usable: %s", error)
            return None

    def finished(self, pgn: str) -> None:
        """The last game, to look at in PicoChess."""
        with self._lock:
            os.makedirs(os.path.dirname(self.last), exist_ok=True)
            self._replace(self.last, pgn)

    def collect(self, pgn: str) -> None:
        """Add a game that nobody changes any more to all the others."""
        with self._lock:
            os.makedirs(os.path.dirname(self.all), exist_ok=True)
            with open(self.all, "a", encoding="utf-8") as handle:
                handle.write(pgn)
                handle.flush()
                os.fsync(handle.fileno())

    @staticmethod
    def _replace(path: str, text: str) -> None:
        temporary = path + ".new"
        with open(temporary, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
