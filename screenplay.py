# Copyright (C) 2026 riegertbb-cmd and PicoChess contributors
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

"""Playing against the engine on the screen although an electronic board is set, see docs/look.md.

Exactly one of the two counts at any time, as on Lichess (``lichess/screen.py``). The screen only
counts after the player has asked for it, and only while the board is not connected. Then
``MainLoop.board_type`` says ``NOEBOARD``, so everything goes the way it does for an installation
without a board, and ``MainLoop._screen_board_kind`` keeps the board that is set. The setting in
picochess.ini is not touched, and after a restart the board counts again.

``ScreenPlay`` looks twice a second whether the board is there and what the pages have to ask
(``status()``, drawn by ``static/js/screen-play.js``). It changes nothing by itself, with one
exception: when no page is open, nobody can be asked, and the board counts as soon as somebody
moves a piece on it.

While Lichess, a chess app, the trainer or two players have the board, it only waits.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import chess

from board_position import compute_legal_fens
from dgt.api import Dgt, Event, Message
from dgt.util import EBoard, Mode, flip_board_fen
from lichess.screen import (
    ANEW_WITHIN,
    BACK,
    BOARD_BACK_FOR,
    BOARD_FITS_FOR,
    BOARD_GONE_FOR,
    KEEPS_ITS_OWN_GAME,
    LOOK_EVERY,
    LOST,
    MOVING,
    WAITING,
    differing_squares,
    lichess_board_problem,
    lichess_on_screen,
)
from pgn import ModeInfo
from trainer.gate import trainer_on
from utilities import DispatchDgt, DisplayMsg, Observable

logger = logging.getLogger(__name__)

AGAINST_ENGINE = (Mode.NORMAL, Mode.BRAIN, Mode.TRAINING)

#: An announced move that waits so long is waiting for hands that are not there.
MOVE_WAITS = 1.5
#: So long no page may be open before the board counts without a question.
NO_PAGE_FOR = 10.0

#: Why something cannot be done: keys of web/screen_texts.py, with "screen." before them.
BOARD_IS_THERE, NOT_NOW, CANNOT_JOIN, NOT_THERE = "board_is_there", "not_now", "cannot_join", "not_there"

ACTIONS = ("on", "stay", "board", "ask", "wait", "anew")


def on_engine_screen(main: Any) -> bool:
    """Return whether the player has gone to the screen for the game against the engine."""
    return getattr(main, "_screen_board_kind", None) is not None


def set_board(main: Any) -> EBoard:
    """Return the board that is set, also while the screen is played on."""
    return getattr(main, "_screen_board_kind", None) or getattr(main, "board_type", EBoard.NOEBOARD)


def board_counts(shared: dict[str, Any] | None) -> bool:
    """Return whether the moves come from an electronic board. If not, the pages take them."""
    info = (shared or {}).get("system_info") or {}
    on_screen = (info.get("lichess") or {}).get("screen") or (info.get("screen_play") or {}).get("on")
    return ModeInfo.get_eboard_type() != EBoard.NOEBOARD and not on_screen


def player_is_below(value: Any) -> bool:
    """Read the setting player-below. Anything but a clear no means yes."""
    return str(value).strip().lower() not in ("false", "no", "off", "0")


class ScreenPlay:
    """Who makes the moves in a game against the engine: hands on the board, or a page."""

    def __init__(self, main: Any) -> None:
        self.main = main
        self._turn = asyncio.Lock()  # commands of the pages and the looks, one after the other
        self._question = ""  # LOST, WAITING, BACK or MOVING, see lichess/screen.py
        self._seen = False  # the board has answered since PicoChess was started
        self._since: float | None = None  # since when the board is there or gone, whatever needs a question
        self._stay = False  # the player stays at the screen although the board is there
        self._anew_until: float | None = None
        self._anew_failed = False
        self._squares: list[list[str]] | None = None  # that differ from the game
        self._fits: tuple[str, float] | None = None
        self._clock_waits = False  # stopped while the pieces are set up
        self._pending: tuple[str, float] | None = None  # the announced move, and since when it waits
        self._page_seen = time.monotonic()
        self._touched = False  # a piece was moved on the board since a page was open the last time
        self._failed = False

    # ------------------------------------------------------------------- how things stand

    @property
    def on(self) -> bool:
        return on_engine_screen(self.main)

    def _others_play(self) -> bool:
        """Return whether the board belongs to something else than the game against the engine."""
        from twoplayers.host import two_players_hold  # local import: it imports the server, as we are

        main = self.main
        return bool(
            lichess_on_screen(main)
            or getattr(main, "lichess", None) is not None
            or getattr(main, "appboard", None) is not None
            or trainer_on(main)
            or two_players_hold(main)
        )

    def why_not(self) -> str:
        """Return why nobody can play on the screen now, or ""."""
        main = self.main
        if set_board(main) == EBoard.NOEBOARD:
            return NOT_NOW  # the screen is played on anyway
        if not lichess_board_problem(main):
            return BOARD_IS_THERE
        if (
            self._others_play()
            or main.state.interaction_mode not in AGAINST_ENGINE
            or main.online_mode()
            or main.pgn_mode()
        ):
            return NOT_NOW
        return ""

    def status(self) -> dict[str, Any]:
        """Return what the pages need to know."""
        return {
            "on": self.on,
            "there": not lichess_board_problem(self.main),
            "missing": not self.on and not self.why_not(),  # a move on the page would get no answer
            "question": self._question,
            "squares": self._squares,
            "anew": hasattr(getattr(self.main, "dgtboard", None), "connect_anew"),
            "anew_failed": self._anew_failed,
        }

    def tell(self) -> None:
        """Let the pages know, if something has changed."""
        from server import EventHandler  # local import: server imports this module

        info = self.main.shared.setdefault("system_info", {})
        news: dict[str, Any] = {}
        status = self.status()
        if info.get("screen_play") != status:
            info["screen_play"] = news["screen_play"] = status
        counts = board_counts(self.main.shared)
        if info.get("has_board", counts) != counts:
            news["has_board"] = counts
        info["has_board"] = counts
        if news:
            EventHandler.write_to_clients({"event": "SystemInfo", "msg": news})

    def _game_runs(self) -> bool:
        """Return whether there is a position that the board has to show before it can count again."""
        state = self.main.state
        if state.game_declared or ModeInfo.get_game_ending() != "*" or state.game.is_game_over():
            return False
        return bool(state.game.move_stack or state.game_started or state.game.root().fen() != chess.STARTING_FEN)

    def _own_turn(self) -> bool:
        main, state = self.main, self.main.state
        return state.interaction_mode in AGAINST_ENGINE and not state.is_not_user_turn() and not main.online_mode()

    # ------------------------------------------------------------------------ commands

    async def command(self, action: str) -> str:
        """Do what a page has asked for. Returns "" or why not."""
        async with self._turn:
            self._anew_failed = False
            try:
                return await self._run_command(action)
            finally:
                self.tell()

    async def _run_command(self, action: str) -> str:
        there = not lichess_board_problem(self.main)
        if action == "on":
            return "" if self.on else await self._to_screen()
        if action == "stay":
            if self.on:
                self._question, self._stay, self._squares = "", True, None
                await self._clock_goes_on()
        elif action == "board":
            if not self.on:
                return ""
            if not there:
                return NOT_THERE
            if self._others_play():
                return NOT_NOW
            if not self._game_runs():
                await self._to_board()
            elif self.main._screen_board_kind in KEEPS_ITS_OWN_GAME:
                return CANNOT_JOIN
            else:
                self._question, self._fits = MOVING, None
                await self._look_at_pieces(time.monotonic())
        elif action in ("ask", "wait", "anew"):
            if there or self.on:
                return ""
            if self._others_play():  # who has the board asks for it, and "anew" would close its port
                return NOT_NOW
            self._question = WAITING if self._game_runs() or action == "anew" else ""
            if action == "ask":
                self._question = LOST
            anew = getattr(self.main.dgtboard, "connect_anew", None)
            if action == "anew" and anew is not None:
                self._anew_until = time.monotonic() + ANEW_WITHIN
                await asyncio.to_thread(anew)  # waits for the port
        return ""

    # ---------------------------------------------------------------------- the two ways

    def _count_on(self, kind: EBoard) -> None:
        """Take the moves from this board, or from the pages with NOEBOARD."""
        main = self.main
        main.board_type = kind
        talker = getattr(main, "pico_talker", None)
        if talker is not None:
            talker.eboard_type = kind
        self._question, self._stay, self._since = "", False, None
        self._squares = self._fits = None
        self._clock_waits = False

    async def _serve_positions(self, wanted: bool) -> None:
        """A Citrine makes moves in our game. While the screen counts it only shows what stands on it."""
        serve = getattr(getattr(self.main, "dgtboard", None), "serve_app", None)
        if serve is not None:
            await serve(wanted)

    async def _to_screen(self) -> str:
        """Go on without the board. What waited for hands on it is done now."""
        main, state = self.main, self.main.state
        reason = self.why_not()
        if reason:
            return reason
        clock_stands = state.clock_paused_by_board_loss or (state.position_mode and state.delay_fen_error == 1)
        restoring, undoing = state.position_checkpoint_restore_pending, state.automatic_takeback
        main._screen_board_kind = main.board_type
        self._count_on(EBoard.NOEBOARD)
        state.stop_fen_timer()
        state.error_fen = None
        state.takeback_active = state.automatic_takeback = state.position_mode = False
        state.clock_paused_by_board_loss = False
        main._clear_set_position_ack()
        main.reset_setpieces_window_switch()
        self.tell()  # from here on the board moves nothing
        logger.info("the game against the engine is played on the screen")
        await self._serve_positions(True)
        await DispatchDgt.fire(Dgt.LIGHT_CLEAR(devs={"ser", "web"}))
        await DisplayMsg.show(Message.EXIT_MENU())  # the clock may still say that there is no board
        if restoring:
            await main._finish_position_checkpoint_restore()
        if undoing and state.game.move_stack:
            await Observable.fire(Event.TAKE_BACK(take_back="PGN_TAKEBACK"))  # a retro engine had refused the move
        elif not await self._make_announced_move(time.monotonic()) and clock_stands and self._clock_should_run():
            await state.start_clock()
        await self._give_black()
        return ""

    async def _give_black(self) -> None:
        """The player wanted Black, and that had to wait until the pieces stand."""
        from gamekeys import give_black  # local import: it imports the server

        await give_black(self.main, self.main.state.game_generation)

    async def _to_board(self, look: bool = True) -> None:
        """The board counts again. ``look`` at its pieces once, as if they were reported now."""
        main, state = self.main, self.main.state
        kind = main._screen_board_kind
        if kind is None:
            return
        clock_waits = self._clock_waits
        main._screen_board_kind = None
        self._count_on(kind)
        self._seen = not lichess_board_problem(main)
        state.stop_fen_timer()
        own_turn = state.interaction_mode not in AGAINST_ENGINE or not state.is_not_user_turn()
        state.legal_fens = compute_legal_fens(state.game, state.get_variant_board()) if own_turn else []
        state.last_legal_fens = []
        self.tell()
        logger.info("the game against the engine is played on the board")
        await self._serve_positions(False)
        pieces = state.dgtmenu.get_dgt_fen()
        if not look or pieces in ("", state.get_board_fen()):
            if look and pieces and self._game_runs():
                await DisplayMsg.show(Message.PICOTUTOR_MSG(eval_str="POSOK"))
            if clock_waits and self._clock_should_run():
                await state.start_clock()
        elif pieces == chess.STARTING_BOARD_FEN:
            await Observable.fire(Event.NEW_GAME(pos960=518))
        elif self._game_runs() or not state.game.move_stack:
            await Observable.fire(Event.FEN(fen=pieces))

    def leave(self) -> None:
        """Something else begins that uses the board, or has a question of its own for a board that is gone."""
        kind = getattr(self.main, "_screen_board_kind", None)
        if kind is None:
            return
        self.main._screen_board_kind = None
        self._count_on(kind)
        self.tell()
        logger.info("the screen is left for something else")

    # -------------------------------------------------------------------------- watching

    async def run(self) -> None:
        """Look until PicoChess ends. An error that got out of here would end PicoChess."""
        while True:
            await asyncio.sleep(LOOK_EVERY)
            try:
                async with self._turn:
                    await self.look(time.monotonic())
            except Exception:  # the game matters more
                if not self._failed:
                    logger.exception("looking after board and screen failed")
                self._failed = True

    async def look(self, now: float) -> None:
        """One round."""
        main = self.main
        if self._others_play() or set_board(main) == EBoard.NOEBOARD:  # somebody else asks, or there is nothing to choose
            self._question, self._since, self._squares = "", None, None
        else:
            await self._make_announced_move(now)
            there = not lichess_board_problem(main)
            if self.on:
                await self._look_from_screen(there, now)
            else:
                self._look_from_board(there, now)
        self.tell()

    def _look_from_board(self, there: bool, now: float) -> None:
        if there:
            self._seen, self._since, self._question = True, None, ""
            self._anew_until, self._anew_failed = None, False
            return
        if self._anew_until is not None and now > self._anew_until:
            self._anew_until, self._anew_failed, self._question = None, True, LOST
        if self._since is None:
            self._since = now
        failed = self._anew_until is not None or self._anew_failed
        if self.why_not() or self._question and not self._game_runs() and not failed:
            self._question = ""  # no engine waits for a move any more
        elif self._seen and not self._question and self._game_runs() and now - self._since >= BOARD_GONE_FOR:
            self._question, self._seen = LOST, False  # asked once; a move on a page asks again
            logger.info("the electronic board is gone in a game against the engine")

    async def _look_from_screen(self, there: bool, now: float) -> None:
        if not there:
            self._since, self._stay = None, False  # asked again when it comes back
            if self._question:
                self._question, self._squares, self._fits = "", None, None
                await self._clock_goes_on()
            return
        if await self._nobody_to_ask(now):
            return
        if self._question == MOVING:
            if not self._game_runs() or await self._look_at_pieces(now):
                await self._to_board()
            return
        if self._stay or (self._game_runs() and self.main._screen_board_kind in KEEPS_ITS_OWN_GAME):
            self._question = ""
            return
        if self._since is None:
            self._since = now
        if now - self._since >= BOARD_BACK_FOR:
            self._question = BACK

    async def _nobody_to_ask(self, now: float) -> bool:
        """No page is open, and somebody moves the pieces: the board counts."""
        from server import EventHandler

        if EventHandler.clients:
            self._page_seen, self._touched = now, False
            return False
        if not self._touched or now - self._page_seen < NO_PAGE_FOR or self.main.state.done_computer_fen:
            return False
        self._touched = False
        await self._to_board()
        return True

    async def _make_announced_move(self, now: float) -> bool:
        """Make a move of the engine that was announced for a board which does not count any more."""
        state = self.main.state
        fen = state.done_computer_fen
        if not fen:
            self._pending = None
            return False
        if self._pending is None or self._pending[0] != fen:
            self._pending = (fen, now)
        if not self.on or now - self._pending[1] < MOVE_WAITS:
            return bool(self.on)
        self._pending = None
        await self.main.process_fen(fen, state, False)
        return True

    def _clock_should_run(self) -> bool:
        state = self.main.state
        return (
            self._own_turn()
            and self._game_runs()
            and not state.done_computer_fen
            and not state.time_control.internal_running()
        )

    async def _clock_goes_on(self) -> None:
        waits, self._clock_waits = self._clock_waits, False
        if waits and self._clock_should_run():
            await self.main.state.start_clock()

    async def _look_at_pieces(self, now: float) -> bool:
        """Compare the pieces with the game. True when they have stood as in the game for a moment."""
        state = self.main.state
        if self._own_turn() and state.time_control.internal_running():
            self._clock_waits = True  # setting up costs no time
            await state.stop_clock()
        wanted, pieces = state.get_board_fen(), state.dgtmenu.get_dgt_fen() or chess.BaseBoard.empty().board_fen()
        if (
            pieces != wanted
            and flip_board_fen(pieces) == wanted
            and self.main._screen_board_kind == EBoard.DGT
            and not state.dgtmenu.get_flip_board()
        ):
            state.dgtmenu.set_position_reverse_flipboard(True, state.play_mode)
            state.dgtmenu.set_dgt_fen(wanted)
            pieces = wanted
        if self._fits is None or self._fits[0] != wanted + pieces:
            self._fits = (wanted + pieces, now)
            expect = getattr(self.main.dgtboard, "expect_position", None)
            if expect is not None:
                expect(state.game.copy())  # a Sentio knows only which squares are occupied
        self._squares = differing_squares(pieces, wanted)
        if self._squares or state.done_computer_fen or state.set_position_ack_pending:
            return False
        return now - self._fits[1] >= BOARD_FITS_FOR

    # --------------------------------------------------------------------- the other gates

    def takes_message(self, message: Any, display: Any) -> bool:
        """The gate of the clock display. True: a position of the board that does not count, and nothing moves."""
        if not self.on or not isinstance(message, Message.DGT_FEN):
            return False
        if not message.raw and self.main._screen_board_kind not in KEEPS_ITS_OWN_GAME:
            return False  # made on a page
        if not display.dgtmenu.inside_updt_menu():
            pieces = str(message.fen).split(" ")[0]
            display.dgtmenu.set_dgt_fen(flip_board_fen(pieces) if display.dgtmenu.get_flip_board() else pieces)
            display.have_seen_a_fen = True
            self._touched = True
        return True

    def takes_event(self, event: Any) -> bool:
        """The gate of the main loop. True: an OSA board, which sends commands and no positions, does not count."""
        if self._moves_for_the_engine(event):
            logger.info("the engine is to move, so the move %s of a page does not count", event.move)
            return True
        if not self.on or self.main._screen_board_kind != EBoard.OSA:
            return False
        if isinstance(event, (Event.KEYBOARD_MOVE, Event.KEYBOARD_FEN)):
            return True
        return isinstance(event, Event.NEW_GAME) and getattr(event, "player", None) is None

    def _moves_for_the_engine(self, event: Any) -> bool:
        """
        Without a board a page could move a piece of the engine while that one thinks. The main loop took such a move
        and told nobody: the page showed another position than the game, and nobody could go on.
        """
        main = self.main
        return (
            isinstance(event, Event.REMOTE_MOVE)
            and event.move.from_square != event.move.to_square
            and main.board_type == EBoard.NOEBOARD
            and main.state.interaction_mode in AGAINST_ENGINE
            and not main.online_mode()
            and (main.state.is_not_user_turn() or bool(main.shared["system_info"].get("black_comes")))  # gamekeys.py
        )


_host: ScreenPlay | None = None


def install(main: Any) -> ScreenPlay:
    """Start to look after board and screen. Needs the running loop."""
    global _host
    _host = main.shared["screen_play"] = ScreenPlay(main)
    _host.tell()
    main.non_main_tasks.add(asyncio.get_running_loop().create_task(_host.run()))
    return _host


def _of(main: Any) -> ScreenPlay | None:
    return _host if _host is not None and _host.main is main else None


def screen_is_on() -> bool:
    """For those who do not know the main loop."""
    return _host is not None and _host.on


def board_is_awaited(main: Any) -> bool:
    """Return whether the player sets the pieces up to go on at the board."""
    host = _of(main)
    return host is not None and host.on and host._question == MOVING


def leave_screen(main: Any, only_for_board: bool = False) -> None:
    """Something else begins. ``only_for_board``: it can do without one, so the screen stays when there is none."""
    host = _of(main)
    if host is not None and not (only_for_board and lichess_board_problem(main)):
        host.leave()


def screen_take_message(message: Any, display: Any) -> bool:
    return _host is not None and _host.takes_message(message, display)


def screen_take_event(main: Any, event: Any) -> bool:
    host = _of(main)
    return host is not None and host.takes_event(event)
