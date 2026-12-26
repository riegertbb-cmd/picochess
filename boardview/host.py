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


"""Brings the board view into the game: compares the pieces with what PicoChess or an app knows.

``BoardHelp`` looks at the state of the main loop a few times a second and tells
the pages when the picture has changed. It changes nothing in PicoChess, asks no
engine and starts no thread, so the game is the same with and without it. What
it may say is decided in ``boardview.follow``; how it looks, and how long a page
waits before it says anything, in ``boardview.js`` and ``board-hints.js``.
"""

import asyncio
import logging
from typing import Any

import chess

from boardview.follow import Follower, Known, in_hand, wrong_for_app
from boardview.picture import picture, way_of_hints
from dgt.util import EBoard, Mode
from server import EventHandler
from twoplayers.host import two_players_have_pieces

#: Seconds between two looks. A page waits much longer before it shows a hint; only the lamps of an app are urgent.
LOOK_EVERY = 0.15
#: Boards that report moves and not what stands on them.
WITHOUT_PIECES = (EBoard.CITRINE, EBoard.OSA)

logger = logging.getLogger(__name__)


class BoardHelp:
    """Finds out what the board view has to show."""

    def __init__(self, main: Any) -> None:
        self.main = main
        self.shared: dict[str, Any] = main.shared
        self._follower = Follower()
        self._seen: tuple[Any, ...] | None = None  # what the last picture was made from
        self._failed = False

    async def run(self) -> None:
        """Look for changes until PicoChess ends."""
        while True:
            self.look()
            await asyncio.sleep(LOOK_EVERY)

    def look(self) -> None:
        """Tell the pages if there is something else to show."""
        try:
            shown = self._picture()
        except Exception:  # the game matters more than the hints
            if not self._failed:
                logger.exception("board view: no hints for this position")
            self._failed, self._seen, shown = True, None, None
        else:
            self._failed = False
        # The first time also nothing is told: a page may still show what was wrong before a restart
        before = self.shared.get("board_view", ...)
        if shown is before:
            return
        if shown != before:
            EventHandler.write_to_clients({"event": "BoardView", "msg": shown})
        self.shared["board_view"] = shown

    def _picture(self) -> dict[str, Any] | None:
        """Return the picture to show, the same object as before if nothing has changed."""
        way = way_of_hints(self.shared)
        if way == "off":
            self._forget()
            return None
        if self.main.appboard is not None:
            return self._app_picture(self.main.appboard, way)
        return self._game_picture(way)

    def _forget(self) -> None:
        """Begin anew with the next picture."""
        self._seen, self._follower = None, Follower()

    def _is_new(self, *seen: Any) -> bool:
        """Return whether something has changed since the last picture."""
        if seen == self._seen:
            return False
        self._seen = seen
        return True

    def _finish(self, shown: dict[str, Any], way: str) -> dict[str, Any]:
        return {**shown, "blink": way == "blink"}

    # ------------------------------------------------------------------ an app

    def _app_picture(self, board: Any, way: str) -> dict[str, Any] | None:
        """The lamps of an app, and what has to be put right if its position is known for certain."""
        if board.state != "connected" or board.asking:
            self._forget()
            return None
        reader, language = board.reader, self._language()
        known = reader.known_game
        pieces = reader.pieces
        game = known and (known[0].fen(), known[1])
        if not self._is_new("app", way, language, pieces.board_fen(), board.lit, game):
            return self.shared.get("board_view")
        target, wait = wrong_for_app(pieces, *known) if known is not None else (None, None)
        shown = picture(pieces, target, board.lit, language=language, stay=True, wait=wait)
        return self._finish(shown, way)

    # ----------------------------------------------------------------- the game

    def _language(self) -> str:
        return str(self.main.state.dgttranslate.language)

    def _game_picture(self, way: str) -> dict[str, Any] | None:
        """What has to be put right on the board in a game of PicoChess."""
        state = self.main.state
        if (
            state.dgtmenu is None
            or self.main.board_type is EBoard.NOEBOARD
            or self.main.board_type in WITHOUT_PIECES
            or state.flag_startup  # the last game may still be restored
            or two_players_have_pieces(self.main)
            or (state.interaction_mode == Mode.PONDER and not state.position_checkpoint_restore_pending)
        ):
            self._forget()
            return None  # in PONDER the pieces may stand as they like
        standing = state.dgtmenu.get_dgt_fen()
        if not standing or standing == chess.BaseBoard.empty().board_fen():
            self._forget()
            return None  # not reported yet, or put away
        asked = bool(state.set_position_ack_pending or state.position_checkpoint_restore_pending)
        target_fen = state.set_position_ack_target_fen
        language, over = self._language(), bool(state.game_declared)
        coach = bool(state.coach_triggered)
        if not self._is_new(
            "game", way, language, standing, state.get_fen(), state.done_computer_fen, asked, target_fen, over, coach
        ):
            return self.shared.get("board_view")
        pieces, known = chess.BaseBoard(standing), self._known(asked)
        target, wait = self._follower.look(pieces, known, lambda: over or bool(state.check_game_state()))
        if target is None or coach and in_hand(pieces, target):  # a lifted piece asks for the coach
            return None
        return self._finish(picture(pieces, target, language=language, wait=wait), way)

    def _known(self, asked: bool) -> Known:
        """Return where the pieces should stand, with the move that was announced."""
        state = self.main.state
        position, board = chess.BaseBoard(state.get_board_fen()), state.get_move_check_board()
        if asked and state.set_position_ack_target_fen:
            target = state.set_position_ack_target_fen.split(" ")[0]
            if target != position.board_fen():
                return Known(chess.BaseBoard(target), asked=True)
        if state.done_computer_fen is None:
            return Known(position, board, asked=asked)
        after, move = chess.BaseBoard(state.done_computer_fen.split(" ")[0]), state.done_move
        if not board.is_legal(move):
            return Known(position, None, None, after, asked)
        return Known(position, board, move, after, asked)


def install(main: Any) -> BoardHelp:
    """Start to follow the board of this main loop. Needs the running loop."""
    help_ = BoardHelp(main)
    main.non_main_tasks.add(asyncio.get_running_loop().create_task(help_.run()))
    return help_
