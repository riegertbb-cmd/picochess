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
import functools
import logging
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from typing import Any

import chess

from boardview.follow import Follower, Known, in_hand, is_finished, known_from_app, wrong_for_app
from boardview.picture import WAYS, picture, way_of_hints
from boardview.texts import TEXTS
from dgt.util import EBoard, Mode, PicoCoach
from lichess.screen import lichess_board_problem
from screenplay import board_is_awaited, set_board
from server import EventHandler
from trainer.gate import trainer_on, trainer_picture
from twoplayers.host import two_players_have_pieces

#: Seconds between two looks. A page waits much longer before it shows a hint; only the lamps of an app are urgent.
LOOK_EVERY = 0.15
#: Boards that report moves and not what stands on them.
WITHOUT_PIECES = (EBoard.CITRINE, EBoard.OSA)

logger = logging.getLogger(__name__)


@contextmanager
def no_hints(main: Any) -> Iterator[None]:
    """Say nothing about the pieces meanwhile, because the game of PicoChess is not the one on the board yet."""
    main.shared["board_view_rests"] = main.shared.get("board_view_rests", 0) + 1
    try:
        yield
    finally:
        main.shared["board_view_rests"] -= 1


def without_hints(method: Callable[..., Awaitable[Any]]) -> Callable[..., Awaitable[Any]]:
    """The same for a whole method of the main loop."""

    @functools.wraps(method)
    async def quiet(main: Any, *args: Any, **kwargs: Any) -> Any:
        with no_hints(main):
            return await method(main, *args, **kwargs)

    return quiet


def known_position(state: Any, asked: bool = False, other: bool = False) -> Known:
    """Return where the pieces should stand in the game of PicoChess, with the move that was announced."""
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
    return Known(position, board, move, after, asked, other)


class BoardHelp:
    """Finds out what the board view has to show."""

    def __init__(self, main: Any) -> None:
        self.main = main
        self.shared: dict[str, Any] = main.shared
        self._follower = Follower()
        self._seen: tuple[Any, ...] | None = None  # what the last picture was made from
        self._failed = False
        self._unheard = False
        self._unknown_way = ""

    async def run(self) -> None:
        """Look for changes until PicoChess ends. An error that got out of here would end PicoChess."""
        while True:
            try:
                self.look()
            except Exception:
                if not self._unheard:
                    logger.exception("board view: the pages were not told")
                self._unheard = True
            else:
                self._unheard = False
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
        self._check_setting()
        if trainer_on(self.main):
            # A lesson shows how its task is set up, also with the hints switched off. The game rests meanwhile.
            self._forget()
            return trainer_picture(self.main)
        if way == "off":
            self._forget()
            return None
        if self.main.appboard is not None:
            return self._app_picture(self.main.appboard, way)
        return self._game_picture(way)

    def _check_setting(self) -> None:
        """Tell the log once about a setting that nobody understands."""
        given = str(self.shared.get("board-hints", WAYS[0]))
        unknown = "" if given.strip().lower() in WAYS else given
        if unknown and unknown != self._unknown_way:
            logger.warning("board-hints = %s is none of %s, using %s", unknown, ", ".join(WAYS), WAYS[0])
        self._unknown_way = unknown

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
        anew = known is not None and wait is not None and is_finished(pieces, known_from_app(*known))
        shown = picture(pieces, target, board.lit, language=language, stay=True, wait=wait, anew=anew)
        return self._finish(shown, way)

    # ----------------------------------------------------------------- the game

    def _language(self) -> str:
        return str(self.main.state.dgttranslate.language)

    def _game_picture(self, way: str) -> dict[str, Any] | None:
        """What has to be put right on the board in a game of PicoChess."""
        state = self.main.state
        awaited = board_is_awaited(self.main)  # from the screen back to the board: see screenplay.py
        if self.shared.get("board_view_rests"):
            self._seen = None  # how the pieces stood is still wanted afterwards
            return None
        if set_board(self.main) != EBoard.NOEBOARD and lichess_board_problem(self.main):
            self._seen = None
            return None  # the board is not connected, and the hints would lie over the pieces of the page
        if (
            state.dgtmenu is None
            or (self.main.board_type is EBoard.NOEBOARD and not awaited)
            or set_board(self.main) in WITHOUT_PIECES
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
        asked = bool(awaited or state.set_position_ack_pending or state.position_checkpoint_restore_pending)
        target_fen = state.set_position_ack_target_fen
        language, over = self._language(), bool(state.game_declared)
        coach = bool(state.coach_triggered) and self._coach_is_asked()
        other, announced = self._other_move_counts(), state.done_computer_fen
        offer = self.shared.get("resign_offer")  # kingsign.py: where the own king resigns, and whether it stands there
        if not self._is_new(
            "game", way, language, standing, state.get_fen(), announced, asked, target_fen, over, coach, other, offer
        ):
            return self.shared.get("board_view")
        pieces, known = chess.BaseBoard(standing), known_position(state, asked, other)
        target, wait = self._follower.look(pieces, known, lambda: over or bool(state.check_game_state()))
        if target is None or coach and in_hand(pieces, target):  # a lifted piece asks for the coach
            return None
        anew = wait is not None and is_finished(pieces, known)
        shown = picture(pieces, target, language=language, wait=wait, anew=anew)
        if offer is not None:
            words = TEXTS.get(language, TEXTS["en"])
            shown["say"] += ". " + words["resigning" if offer[1] else "resign"].format(target=offer[0])
        return self._finish(shown, way)

    def _coach_is_asked(self) -> bool:
        """Return whether a lifted piece is a question. The main loop also notes it when there is no coach."""
        coach = self.main.state.dgtmenu.get_picocoach()
        return coach in (PicoCoach.COACH_LIFT, PicoCoach.COACH_HAND) and self.main.picotutor_mode()

    def _other_move_counts(self) -> bool:
        """Return whether PicoChess takes another move instead of the one it has announced, which needs some seconds."""
        mode = self.main.state.interaction_mode
        if mode not in (Mode.NORMAL, Mode.BRAIN):
            return mode == Mode.TRAINING
        if not self.main.state.dgtmenu.get_game_altmove():
            return False
        return not (self.main.online_mode() or self.main.emulation_mode() or self.main.pgn_mode())


def install(main: Any) -> BoardHelp:
    """Start to follow the board of this main loop. Needs the running loop."""
    help_ = BoardHelp(main)
    main.non_main_tasks.add(asyncio.get_running_loop().create_task(help_.run()))
    return help_
