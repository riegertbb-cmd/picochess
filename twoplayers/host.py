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

"""PicoChess steps aside while two players use the board, and takes over again.

``TwoPlayersHost`` gives the ``Table`` what it needs of PicoChess. While a game
is under way no engine searches, analyses or gives a hint, positions of the
board do not reach PicoChess, and whatever would change its game is refused.
The hooks in the original files call the functions at the end of this file.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Optional

import chess

from dgt.api import Dgt, Event, Message
from dgt.util import EBoard, Mode
from screenplay import leave_screen, set_board
from twoplayers.feed import Feed, feed
from twoplayers.table import Host, Stage, Table
from uci.engine import FairPlayLock
from utilities import DispatchDgt, DisplayMsg, Observable

logger = logging.getLogger(__name__)

# These have nothing to do with a game, or only set something for the next one.
PASSED_ON = (
    Event.LICHESS,  # answers itself why it does not work now
    Event.APPBOARD,  # so does this
    Event.KEYBOARD_BUTTON,
    Event.KEYBOARD_FEN,
    Event.PROMOTION,
    Event.EXIT_MENU,
    Event.SET_OPENING_BOOK,
    Event.SET_TIME_CONTROL,
    Event.SET_VOICE,
    Event.SHOW_ENGINENAME,
    Event.SAVE_GAME,
    Event.CONTLAST,
    Event.ALTMOVES,
    Event.PICOWATCHER,
    Event.PICOCOACH,
    Event.PICOEXPLORER,
    Event.PICOCOMMENT,
    Event.RSPEED,
    Event.SET_RETRO_WINDOW,
    Event.EMAIL_LOG,
    Event.UPDATE_PICO,
    Event.UPDATE_ENGINES,
    Event.BOARD_CONNECTION_LOST,
    Event.BOARD_CONNECTION_RESTORED,
    Event.SHUTDOWN,
    Event.REBOOT,
    Event.RESTART,
    Event.EXIT,
)
# These come by themselves, or only prepare something that is refused right after. Nobody waits for an answer.
DROPPED = (
    Event.FEN,
    Event.LEVEL,
    Event.SET_PGN_REPLAY_TUTOR_REGENERATION,
    Event.BEST_MOVE,
    Event.NEW_PV,
    Event.NEW_SCORE,
    Event.NEW_DEPTH,
    Event.START_SEARCH,
    Event.STOP_SEARCH,
    Event.OUT_OF_TIME,
    Event.CLOCK_TIME,
)
# In these modes somebody else has the board.
OTHER_MODES = (Mode.REMOTE, Mode.ENGINE_MATCH)
# On the clock on the table, eight letters at most: the board is taken.
REFUSED = {"de": "zu zweit", "en": "for two"}


class TwoPlayersHost(Host):
    """PicoChess, as the game of two players sees it."""

    def __init__(self, main: Any, board_feed: Feed = feed) -> None:
        self.main = main
        self.feed = board_feed
        self.table: Optional[Table] = None
        self._suspended = False
        self._turn = asyncio.Lock()
        self._tasks: "set[asyncio.Task[Any]]" = set()

    def _do(self, job: Any) -> None:
        task = asyncio.get_running_loop().create_task(job)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def holds(self) -> bool:
        """Two players have the board: PicoChess rests."""
        return self.table is not None and self.table.stage is Stage.PLAYING

    @property
    def _reports_moves(self) -> bool:
        """This board tells moves, not positions."""
        return set_board(self.main) == EBoard.CITRINE

    # ------------------------------------------------- what the table asks for

    def why_not(self) -> str:
        if set_board(self.main) == EBoard.NOEBOARD:
            return "no_board"
        if FairPlayLock.active() and not self.holds():
            return "online"  # Lichess, or a chess app that uses the board
        if self.main.state.interaction_mode in OTHER_MODES:
            return "online"
        control = self.main.shared.get("control")
        if control is not None and control.runs():
            return "taken"  # somebody has a game against the engine, see gamecontrol.py
        return ""

    def placement(self) -> Optional[str]:
        last = self.feed.last()
        if last is None and self._reports_moves:
            self.feed.settled(self.main.state.game.board_fen())
            last = self.feed.last()
        return None if last is None else last[0]

    def assume(self, placement: str) -> None:
        # A new game that somebody asked for on the web page looks just like
        # pieces set up on such a board, and after a restart it reports nothing.
        if self._reports_moves:
            self.feed.settled(placement)

    def hold(self) -> None:
        FairPlayLock.set_active(True)
        leave_screen(self.main)
        self._do(self._follow())

    def release(self) -> None:
        # At once: something else may take the lock for itself in a moment.
        FairPlayLock.set_active(False)
        self._do(self._follow())

    def show(self, name: str) -> None:
        self._do(Observable.fire(Event.READ_GAME(pgn_filename=name, show_headers=False)))

    def promote(self, move: chess.Move) -> None:
        self._do(Observable.fire(Event.PROMOTION(move=move, fen=self.main.state.game.fen())))

    async def _follow(self) -> None:
        """Bring PicoChess to where the table wants it."""
        async with self._turn:
            try:
                if self.holds() and not self._suspended:
                    self._suspended = True
                    await self._suspend()
                elif not self.holds() and self._suspended:
                    self._suspended = False
                    await self._resume()
            except Exception:  # the lock on the engines holds in any case
                logger.exception("PicoChess could not be told about the game of two players")

    async def _suspend(self) -> None:
        """Let the game of PicoChess rest: no engine, no clock, no timer."""
        main, state = self.main, self.main.state
        main._invalidate_engine_search_results()
        await main.stop_search_and_clock()
        state.stop_fen_timer()
        if getattr(state, "set_position_ack_mame_start", False):
            # A retro computer was chosen and waits for its starting position. Its timer is gone, nothing would ask again.
            main._clear_set_position_ack()
        state.clock_paused_by_board_loss = False
        main.cancel_brain_hint_timer(resume_paused_clock=False)
        if state.picotutor is not None:
            await state.picotutor.set_analysis_enabled(False)
        state.best_sent_depth.reset()
        await main._start_or_stop_analysis_as_needed()
        await DisplayMsg.show(Message.WEB_ANALYSIS(analysis={"source": "engine", "clear": True}))
        await DisplayMsg.show(Message.WEB_ANALYSIS(analysis={"source": "tutor", "clear": True}))
        await DispatchDgt.fire(Dgt.LIGHT_CLEAR(devs={"ser", "web"}))

    async def _resume(self) -> None:
        main = self.main
        if main.state.picotutor is not None:
            await main.state.picotutor.set_analysis_enabled(main.tutor_analysis_enabled_for_current_mode())
        await main._start_or_stop_analysis_as_needed()

    # ------------------------------------------------ what PicoChess would get

    def takes_message(self, message: Any, display: Any) -> bool:
        """The board shows a position. True: it is not for PicoChess."""
        table = self.table
        if table is None:
            return False
        if isinstance(message, Message.PROMOTION_DIALOG):
            table.promotion_asked(chess.Move.from_uci(str(message.move)))
            return False
        if not isinstance(message, Message.DGT_FEN) or display.dgtmenu.inside_updt_menu():
            return False
        if not message.raw:
            return self.holds()  # it comes from PicoChess itself
        placement = table.takes_position(message.fen.split(" ")[0])
        if placement is None:
            return False
        display.dgtmenu.set_dgt_fen(placement)
        display.have_seen_a_fen = True
        return True

    async def takes_event(self, event: Any) -> bool:
        """An event for the main loop. True: it must not see it."""
        table = self.table
        if table is None or table.stage is Stage.OFF:
            return False
        if isinstance(event, PASSED_ON) and (self.holds() or not isinstance(event, (Event.LICHESS, Event.APPBOARD))):
            return False
        if self._reports_moves and self.holds():
            if isinstance(event, Event.KEYBOARD_MOVE):
                return table.takes_move(event.move)
            if isinstance(event, Event.TAKE_BACK):
                return table.takes_back()
            if isinstance(event, Event.NEW_GAME):
                return table.takes_position(chess.STARTING_BOARD_FEN) is not None
        if not self.holds():
            if isinstance(event, DROPPED):
                return False
            table.taken_over()  # the player goes on with PicoChess
            return False
        if isinstance(event, DROPPED):
            return True
        logger.info("refusing %s while two players use the board", type(event).__name__)
        await self.main._lichess_forget_choice(event)
        language = "de" if self.main.state.dgttranslate.language == "de" else "en"
        await DisplayMsg.show(Message.SHOW_TEXT(text_string=REFUSED[language]))
        await DisplayMsg.show(Message.EXIT_MENU())
        return True


_host: Optional[TwoPlayersHost] = None


def install(main: Any, chess_clock: Any) -> None:
    """Bring the chess clock of the display and the board together. Needs the running loop."""
    global _host
    if chess_clock is None:
        return
    _host = TwoPlayersHost(main)
    _host.table = chess_clock.table
    chess_clock.table.host = _host
    loop, table = asyncio.get_running_loop(), chess_clock.table

    def heard() -> None:
        try:  # called from the threads of the drivers
            loop.call_soon_threadsafe(table.glimpse)
        except RuntimeError:  # the loop has ended: PicoChess is on its way out
            pass

    feed.heard = heard
    table.arrive()
    position = two_players_position()
    expect = getattr(getattr(main, "dgtboard", None), "expect_position", None)
    if position is not None and expect is not None:
        expect(position)  # PicoChess may have told such a board its own position already


def two_players_position() -> Optional[chess.Board]:
    """Return the position of the game of two players that the pieces show, or None.

    For a board that only knows occupied squares (Sentio): it has to be told which pieces stand there.
    """
    table = None if _host is None else _host.table
    if table is None or table.stage is Stage.OFF or table.game is None or table.game.by_hand:
        return None
    return table.game.board.copy()


def two_players_hold(main: Any) -> bool:
    """Whether two players have the board of this main loop, so that no engine may work."""
    return _host is not None and _host.main is main and _host.holds()


def two_players_have_pieces(main: Any) -> bool:
    """Whether the pieces show a game of two players, running or just over, and not the one of PicoChess."""
    if _host is None or _host.main is not main or _host.table is None:
        return False
    return _host.table.stage is not Stage.OFF


def two_players_let_go(main: Any) -> Optional[str]:
    """Something else takes the pieces of a game that is over, as an event for PicoChess does.

    Returns what the board shows, as the board reported it, when the pieces were those of the two
    players, else None. Without this every position would still be kept from PicoChess, and from
    whoever comes after the two players in the display.
    """
    if not two_players_have_pieces(main) or two_players_hold(main):
        return None
    assert _host is not None and _host.table is not None
    _host.table.taken_over()
    last = _host.feed.last()
    return None if last is None else last[0]


async def two_players_take_event(main: Any, event: Any) -> bool:
    """The gate of the main loop. True: the event is not for PicoChess."""
    return _host is not None and _host.main is main and await _host.takes_event(event)


def two_players_take_message(message: Any, display: Any) -> bool:
    """The gate of the display. True: this position is not for PicoChess."""
    return _host is not None and _host.takes_message(message, display)
