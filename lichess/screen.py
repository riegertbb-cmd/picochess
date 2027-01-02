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

"""Where the moves of a Lichess game come from: the electronic board or the screen.

``LichessScreenMixin`` belongs to ``LichessHostMixin``. Exactly one of the two counts at any
time. The screen is only used when the player has asked for it:

- when Lichess is switched on without a board,
- when the board is gone in the middle of it and the player wants to go on without.

On the screen ``MainLoop.board_type`` says ``NOEBOARD``, so everything goes the way it does
for an installation without a board, and ``_lichess_board_kind`` keeps the board that is set.
What that board reports is noted (``take_position()`` in ``texts.py``) and moves nothing.

``_lichess_watch()`` looks twice a second whether the board is there, asks the player what to
do (``lichess_board_status()``, the page draws it), and changes nothing by itself: time goes on
at Lichess, and only the player may resign, leave the board or go back to it.
"""

import asyncio
import json
import logging
import os
import time
from pathlib import Path
from typing import Any

import chess

from accounts.store import make_folder, write_file
from board_position import compute_legal_fens
from dgt.api import Dgt, Event, Message
from dgt.util import EBoard
from utilities import DispatchDgt, DisplayMsg, Observable

logger = logging.getLogger(__name__)

NO_BOARD_SET = "no electronic board is set, so you play on the screen"
NO_BOARD_THERE = "connect the electronic board first"
LEFT_ALONE = "Lichess was switched off, because nobody played for 30 minutes"

LOOK_EVERY = 0.5
BOARD_GONE_FOR = 3.0  # a loose contact comes back by itself in this time
BOARD_START_WITHIN = 20.0  # a board that has not answered since Lichess was switched on
BOARD_BACK_FOR = 1.5  # before the player is asked about a board that has come
BOARD_FITS_FOR = 1.0  # so long the pieces have to stand as in the game before the board counts
OFFLINE_AFTER = 2.0  # a stream that Lichess ends and that stands again at once is no outage
ANEW_WITHIN = 12.0  # in which a connection that was made anew has to stand
IDLE_OFF_AFTER = 30 * 60.0  # Lichess keeps every engine locked, so it does not stay on for nothing
RESUME_WITHIN = 8.0  # after a restart, with the connection: Lichess tells of a running game at once
RESUME_AGE = 6 * 3600.0  # since the game began; a longer one is the exception
RUNNING_FILE = "running"  # beside the accounts, but no name of an account
SURE_WITHIN = 15.0  # in which the clock has to be asked again to switch the computer off

#: These boards keep the game themselves and cannot be told a position, so nobody can go on there.
KEEPS_ITS_OWN_GAME = (EBoard.CITRINE, EBoard.OSA)

#: What the player is asked. "" for nothing.
LOST, WAITING, BACK, MOVING = "lost", "waiting", "back", "moving"


def lichess_on_screen(main: Any) -> bool:
    """Return whether the moves of the player come from the screen because the player wanted that."""
    return getattr(main, "_lichess_board_kind", None) is not None


def lichess_board_problem(main: Any) -> str:
    """Return why the electronic board cannot be played on now, or "" when it can.

    Only values of the driver are read. Its question ``is_connected()`` is not harmless, see
    ``_treiber_weiss()`` in ``trainer/host.py``. A driver takes its value back when the board or its
    port is gone. A board that is switched off behind an adapter that stays connected is noticed only by
    the driver of the DGT board, which asks it again and again.
    """
    kind = getattr(main, "_lichess_board_kind", None) or getattr(main, "_screen_board_kind", None)  # see screenplay.py
    if (kind or getattr(main, "board_type", EBoard.NOEBOARD)) == EBoard.NOEBOARD:
        return NO_BOARD_SET
    driver = getattr(main, "dgtboard", None)
    # The Citrine and the OSA boards keep it under another name. Their ports open without an answer;
    # what counts there is that the board has said something.
    there = getattr(driver, "connected", getattr(driver, "_connected", False)) and getattr(driver, "_heard", True)
    return "" if there else NO_BOARD_THERE


def lichess_move_problem(main: Any) -> str:
    """Return why the player cannot make a move now, or ""."""
    return "" if lichess_on_screen(main) else lichess_board_problem(main)


def differing_squares(pieces: str, wanted: str) -> list[list[str]]:
    """Return the squares on which the board differs from the game: [square, "away" or "put"].

    A square with a wrong piece on it says "away" first; the right one is asked for after that.
    """
    now, then = chess.BaseBoard(pieces), chess.BaseBoard(wanted)
    return [
        [chess.square_name(square), "away" if now.piece_at(square) else "put"]
        for square in chess.SQUARES
        if now.piece_at(square) != then.piece_at(square)
    ]


# ------------------------------------------------- a restart in the middle of a game


def note_running(folder: Path, player: str, screen: bool) -> None:
    """Remember that a game runs. No token, no names, no moves: Lichess knows the rest."""
    make_folder(folder)
    write_file(folder / RUNNING_FILE, json.dumps({"player": player, "screen": screen, "at": time.time()}).encode())


def forget_running(folder: Path) -> None:
    try:
        os.unlink(folder / RUNNING_FILE)
    except OSError:
        pass


def was_running(folder: Path) -> tuple[str, bool]:
    """Return whose game was running when PicoChess ended, and whether on the screen. ("", False) for none."""
    try:
        data = json.loads((folder / RUNNING_FILE).read_bytes()[:1000])
        if abs(time.time() - float(data["at"])) > RESUME_AGE:
            return "", False
        return str(data["player"]), data["screen"] is True
    except (OSError, ValueError, KeyError, TypeError):
        return "", False


def start_event(main: Any, wanted: bool) -> Any:
    """Return the event that switches Lichess on when PicoChess starts, or None.

    ``wanted`` is the setting in picochess.ini. Without it Lichess comes back only for a game that
    was running: its clock goes on, and the player would have to sign in and look for the way first.
    """
    links = main.shared["lichess_links"]
    player, screen = was_running(links.folder)
    if player and links.get(player) is None:
        player, screen = "", False  # the account was removed
    if not wanted and not player:
        return None
    # Somebody who has set no board at all plays on the screen
    screen = screen or main.board_type == EBoard.NOEBOARD
    return Event.LICHESS(action="on", at_start=True, player=player, screen=screen, resume=bool(player) and not wanted)


class LichessScreenMixin:
    """The board, the screen, and what goes on without anybody doing something. See the module text."""

    _lichess_board_kind: EBoard | None = None  # the board that is set, while the screen is played on
    _lichess_question = ""  # LOST, WAITING, BACK or MOVING
    _lichess_board_seen = False  # the board has answered since Lichess was switched on
    _lichess_board_since: float | None = None  # since when it is there or gone, whatever differs from what is known
    _lichess_stay = False  # the player stays at the screen although the board is there
    _lichess_anew_until: float | None = None
    _lichess_anew_failed = False
    _lichess_fits: tuple[str, float] | None = None
    _lichess_squares: list[list[str]] | None = None
    _lichess_idle_since: float | None = None
    _lichess_resume_until: float | None = None
    _lichess_offline = False
    _lichess_lost_since: float | None = None
    _lichess_running_noted: tuple[str, bool] | None = None
    _lichess_sure_until = 0.0
    _lichess_watching: asyncio.Task | None = None
    _lichess_off_task: asyncio.Future | None = None

    # MainLoop and LichessHostMixin provide these
    lichess: Any
    shared: dict
    state: Any
    board_type: EBoard
    dgtboard: Any

    # -------------------------------------------------------------- what the page shows

    def lichess_board_status(self) -> dict[str, Any]:
        """Return what the pages need to know about board and screen."""
        kind = self._lichess_board_kind or getattr(self, "board_type", EBoard.NOEBOARD)
        ready: bool | None = None  # nobody knows
        menu = getattr(self.state, "dgtmenu", None)
        if not lichess_on_screen(self) and kind not in KEEPS_ITS_OWN_GAME and menu is not None and menu.get_dgt_fen():
            ready = menu.get_dgt_fen() == chess.STARTING_BOARD_FEN
        return {
            "screen": lichess_on_screen(self),
            "there": not lichess_board_problem(self),
            "question": self._lichess_question,
            "squares": self._lichess_squares,
            "anew": hasattr(getattr(self, "dgtboard", None), "connect_anew"),
            "anew_failed": self._lichess_anew_failed,
            "offline": self._lichess_offline,
            "pieces_ready": ready,
        }

    # ----------------------------------------------------------------- the two ways

    def _lichess_count_on(self, kind: EBoard) -> None:
        """Take the moves from this board, or from the screen with NOEBOARD."""
        self.board_type = kind
        talker = getattr(self, "pico_talker", None)
        if talker is not None:
            talker.eboard_type = kind
        self._lichess_squares = self._lichess_fits = None

    async def _lichess_to_screen(self) -> None:
        """Go on without the board."""
        if lichess_on_screen(self):
            return
        state = self.state
        waiting = bool(state.done_computer_fen or state.set_position_ack_pending or state.takeback_active)
        self._lichess_board_kind = getattr(self, "board_type", EBoard.NOEBOARD)
        self._lichess_count_on(EBoard.NOEBOARD)
        self._lichess_question, self._lichess_stay, self._lichess_board_since = "", False, None
        state.stop_fen_timer()
        state.error_fen = None
        state.takeback_active = state.automatic_takeback = state.position_mode = False
        self.lichess_status_changed()  # type: ignore[attr-defined]  # from here on the board moves nothing
        await DispatchDgt.fire(Dgt.LIGHT_CLEAR(devs={"ser", "web"}))
        if waiting and self.lichess is not None and self.lichess.game_in_progress:
            # A move or a position waited to be made on the board. Nobody will do that now.
            self.lichess.take_over_anew()
        logger.info("lichess is played on the screen")

    async def _lichess_to_board(self) -> None:
        """The board counts again. During a game only when the pieces stand as in the game."""
        kind, self._lichess_board_kind = self._lichess_board_kind, None
        if kind is None:
            return
        state = self.state
        self._lichess_count_on(kind)
        self._lichess_question, self._lichess_stay, self._lichess_board_since = "", False, None
        self._lichess_board_seen = not lichess_board_problem(self)
        state.stop_fen_timer()
        session = self.lichess
        game = session.game if session is not None else None
        if game is not None and not game.finished:
            own_turn = state.game.turn == game.color
            state.legal_fens = compute_legal_fens(state.game, state.get_variant_board()) if own_turn else []
            state.last_legal_fens = []
            await DisplayMsg.show(Message.PICOTUTOR_MSG(eval_str="POSOK"))
        self.lichess_status_changed()  # type: ignore[attr-defined]
        logger.info("lichess is played on the board")
        await self._lichess_begin_new_game()  # type: ignore[attr-defined]

    def _lichess_leave_screen(self) -> None:
        """Lichess is switched off: the board that is set counts again, there or not."""
        kind, self._lichess_board_kind = self._lichess_board_kind, None
        if kind is not None:
            self._lichess_count_on(kind)

    # ------------------------------------------------------------------- commands

    async def lichess_board_action(self, action: str) -> str:
        """Do what the player has answered. Returns "" or why not."""
        self._lichess_anew_failed = False
        problem, on_screen = lichess_board_problem(self), lichess_on_screen(self)
        if action == "play_screen":
            if problem:  # with a board that has come back meanwhile nothing has to be changed
                await self._lichess_to_screen()
        elif action == "stay_screen":
            if on_screen:
                self._lichess_question, self._lichess_stay, self._lichess_squares = "", True, None
        elif action == "play_board":
            if not on_screen:
                return ""
            if problem:
                return problem
            if not self._lichess_game_runs():
                await self._lichess_to_board()
            elif self._lichess_board_kind in KEEPS_ITS_OWN_GAME:
                return "this board cannot join a running game"
            else:
                self._lichess_question = MOVING
                self._lichess_look_at_pieces(time.monotonic())
        elif not problem or on_screen:
            return ""
        elif action == "board_ask":
            self._lichess_question = LOST
        else:  # "board_wait", "board_anew"
            self._lichess_question = WAITING
            anew = getattr(self.dgtboard, "connect_anew", None)
            if action == "board_anew" and anew is not None:
                self._lichess_anew_until = time.monotonic() + ANEW_WITHIN
                await asyncio.to_thread(anew)  # waits for the port
        return ""

    def lichess_refuses_end(self, event: Any) -> bool:
        """Return whether PicoChess must not end now: clock or board have asked for it, and a game is running.

        The game goes on at Lichess, and so does the player's time. The pages ask before they send
        this. Clock and board (two queens) cannot, so there it counts when it is wanted once more.
        """
        if not isinstance(event, (Event.SHUTDOWN, Event.REBOOT, Event.RESTART, Event.EXIT)):
            return False
        if not self._lichess_game_runs() or getattr(event, "dev", "") == "web":
            return False
        now = time.monotonic()
        if now < self._lichess_sure_until:
            return False
        self._lichess_sure_until = now + SURE_WITHIN
        self.state.dgtmenu.set_engine_restart(False)  # DgtDisplay takes no button any more once it has said goodbye
        return True

    def _lichess_screen_may_move(self) -> bool:
        """Return whether a move that was made on a page is one of the player, in the running game.

        The pages let nobody move at another moment, but one may be behind.
        """
        if not lichess_on_screen(self) or not self._lichess_game_runs():
            return False
        state = self.state
        return state.game.turn == self.lichess.game.color and not state.done_computer_fen and not state.game_declared

    def _lichess_game_runs(self) -> bool:
        return self.lichess is not None and self.lichess.game_in_progress

    # --------------------------------------------------------------------- watching

    def _lichess_start_watching(self, resume: bool) -> None:
        now = time.monotonic()
        self._lichess_question, self._lichess_stay, self._lichess_offline = "", False, False
        self._lichess_lost_since = None
        self._lichess_board_seen, self._lichess_board_since = not lichess_board_problem(self), None
        self._lichess_anew_until, self._lichess_anew_failed = None, False
        self._lichess_idle_since, self._lichess_sure_until = now, 0.0
        self._lichess_resume_until = now + RESUME_WITHIN if resume else None
        self._lichess_running_noted = None
        self._lichess_watching = asyncio.create_task(self._lichess_watch(), name="lichess-watch")

    async def _lichess_stop_watching(self, forget: bool) -> None:
        """``forget`` that a game was running, except when PicoChess ends in the middle of it."""
        task, self._lichess_watching = self._lichess_watching, None
        if task is not None and task is not asyncio.current_task():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        self._lichess_question, self._lichess_squares = "", None
        if forget:
            await self._lichess_note_running(None)

    async def _lichess_watch(self) -> None:
        while self.lichess is not None and self.lichess.enabled:
            await asyncio.sleep(LOOK_EVERY)
            try:
                await self._lichess_look()
            except asyncio.CancelledError:
                raise
            except Exception:  # the game matters more
                logger.exception("lichess: looking after the board failed")

    async def _lichess_look(self) -> None:
        """One round: the board, the connection, a restart, and a session nobody uses."""
        session = self.lichess
        if session is None or not session.enabled:
            return
        now = time.monotonic()
        before = self.lichess_board_status()
        await self._lichess_look_for_board(now)
        if not session.unreachable:
            self._lichess_lost_since = None
        elif self._lichess_lost_since is None:
            self._lichess_lost_since = now
        self._lichess_offline = self._lichess_lost_since is not None and now - self._lichess_lost_since >= OFFLINE_AFTER
        if self.lichess is session and self.lichess_board_status() != before:
            self.lichess_status_changed()  # type: ignore[attr-defined]
        running = session.game_in_progress
        await self._lichess_note_running(
            (self.shared["lichess_links"].playing, lichess_on_screen(self)) if running else None
        )
        if running or session.seeking or session.challenge:
            self._lichess_idle_since = None
            if running:
                self._lichess_resume_until = None
            return
        if self._lichess_idle_since is None:
            self._lichess_idle_since = now
        if self._lichess_resume_until is not None and not session.connected:
            self._lichess_resume_until = now + RESUME_WITHIN  # nothing is known without a connection
        if self._lichess_resume_until is not None and now > self._lichess_resume_until:
            logger.info("the lichess game that was running before the start is over")
            self._lichess_resume_until = None
            self._lichess_off_later("", resume=True)
        elif now - self._lichess_idle_since > IDLE_OFF_AFTER:
            self._lichess_idle_since = now
            self._lichess_off_later(LEFT_ALONE)

    def _lichess_off_later(self, reason: str, resume: bool = False) -> None:
        """Switch off as if somebody had asked for it, in a task of its own: this one ends with it."""
        event = Event.LICHESS(action="off", why=reason, resume=resume)
        self._lichess_off_task = asyncio.ensure_future(Observable.fire(event))

    async def _lichess_note_running(self, what: tuple[str, bool] | None) -> None:
        """Keep on disk whether a game runs, for a restart in the middle of it."""
        if what == self._lichess_running_noted:
            return
        self._lichess_running_noted = what
        links = self.shared.get("lichess_links")
        if links is None:
            return
        try:
            if what is None:
                await asyncio.to_thread(forget_running, links.folder)
            else:
                await asyncio.to_thread(note_running, links.folder, *what)
        except OSError as exc:
            logger.warning("lichess: the running game cannot be noted: %s", exc.strerror)

    async def _lichess_look_for_board(self, now: float) -> None:
        there = not lichess_board_problem(self)
        if lichess_on_screen(self):
            await self._lichess_look_from_screen(there, now)
        elif there:
            self._lichess_board_seen, self._lichess_board_since = True, None
            self._lichess_anew_until, self._lichess_anew_failed = None, False
            self._lichess_question = ""
        else:
            await self._lichess_board_is_gone(now)

    async def _lichess_board_is_gone(self, now: float) -> None:
        if self._lichess_board_since is None:
            silent = getattr(self.dgtboard, "last_board_message", 0.0) if self._lichess_board_seen else 0.0
            # A DGT board that says nothing any more is given up only after seconds, which count as well
            self._lichess_board_since = silent if silent and now - silent < 60.0 else now
        if self._lichess_question == "":
            patience = BOARD_GONE_FOR if self._lichess_board_seen else BOARD_START_WITHIN
            if now - self._lichess_board_since < patience:
                return
            self._lichess_question = LOST
            logger.info("the electronic board is gone while lichess is switched on")
            if self.lichess.seeking:
                await self.lichess.cancel_seek()  # an opponent would wait for moves that nobody can make
            self.lichess_status_changed()  # type: ignore[attr-defined]
            await self.lichess_notice("no board")  # type: ignore[attr-defined]
        elif self._lichess_anew_until is not None and now > self._lichess_anew_until:
            self._lichess_anew_until, self._lichess_anew_failed = None, True
            self._lichess_question = LOST

    async def _lichess_look_from_screen(self, there: bool, now: float) -> None:
        if not there:
            self._lichess_board_since, self._lichess_stay = None, False  # asked again when it comes back
            self._lichess_question, self._lichess_squares, self._lichess_fits = "", None, None
            return
        if self._lichess_question == MOVING:
            if not self._lichess_game_runs() or self._lichess_look_at_pieces(now):
                await self._lichess_to_board()
            return
        if self._lichess_stay or (self._lichess_game_runs() and self._lichess_board_kind in KEEPS_ITS_OWN_GAME):
            self._lichess_question = ""
            return
        if self._lichess_board_since is None:
            self._lichess_board_since = now
        if now - self._lichess_board_since >= BOARD_BACK_FOR:
            self._lichess_question = BACK

    def _lichess_look_at_pieces(self, now: float) -> bool:
        """Compare the pieces with the game. True when they have stood as in the game for a moment."""
        state = self.state
        expect = getattr(self.dgtboard, "expect_position", None)
        wanted, pieces = state.game.board_fen(), state.dgtmenu.get_dgt_fen() or chess.BaseBoard.empty().board_fen()
        if self._lichess_fits is None or self._lichess_fits[0] != wanted + pieces:
            self._lichess_fits = (wanted + pieces, now)
            if expect is not None:
                expect(state.game.copy())  # a Sentio knows only which squares are occupied
        self._lichess_squares = differing_squares(pieces, wanted)
        if self._lichess_squares or state.done_computer_fen or state.set_position_ack_pending:
            return False
        return now - self._lichess_fits[1] >= BOARD_FITS_FOR
