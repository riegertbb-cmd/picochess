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

"""The app board inside PicoChess.

``AppBoardHostMixin`` is mixed into ``MainLoop``. While the app board is on,
PicoChess is a board, a clock and a voice for the app on the phone and nothing
else: the app holds the game, its rules and its clock.

- ``FairPlayLock`` silences every engine. The app may be playing against a person.
- The pieces go to the app board, not to the game of PicoChess, which waits
  unchanged until the app board is switched off.
- Everything else that would start or change a game here is refused.
"""

import asyncio
import logging
import time
from typing import Any

import chess

from appboard.boards import BOARDS
from appboard.link import SOCKET_PATH
from appboard.moves import Pieces, Reading, with_turn
from appboard.session import AppBoard
from dgt.api import Event, Message
from dgt.util import EBoard, Mode
from screenplay import leave_screen, set_board
from trainer.gate import trainer_on
from twoplayers.host import two_players_hold
from uci.engine import FairPlayLock
from utilities import DisplayMsg, Observable, write_picochess_ini

logger = logging.getLogger(__name__)

# how the moves of the app are announced
ANNOUNCE = ("both", "clock", "voice", "none")

# These events have nothing to do with a game, or belong to the app board.
PASSED_ON = (
    Event.APPBOARD,
    Event.LICHESS,  # answers itself why it does not work now
    Event.KEYBOARD_BUTTON,
    Event.KEYBOARD_FEN,
    Event.EXIT_MENU,
    Event.SET_VOICE,
    Event.SHOW_ENGINENAME,
    Event.PICOCOMMENT,
    Event.EMAIL_LOG,
    Event.UPDATE_PICO,
    Event.UPDATE_ENGINES,
    Event.PROMOTION,  # the answer to a board that has asked which piece a pawn became
    Event.BOARD_CONNECTION_LOST,
    Event.BOARD_CONNECTION_RESTORED,
    Event.SHUTDOWN,
    Event.REBOOT,
    Event.RESTART,
    Event.EXIT,
)
# These come by themselves or from pieces in the middle of the board. Nobody waits for an answer.
DROPPED = (
    Event.BEST_MOVE,
    Event.NEW_PV,
    Event.NEW_SCORE,
    Event.NEW_DEPTH,
    Event.START_SEARCH,
    Event.STOP_SEARCH,
    Event.OUT_OF_TIME,
    Event.CLOCK_TIME,
    Event.DRAWRESIGN,
)
# The engine or the remote player has the board in these modes.
OTHER_MODES = (Mode.REMOTE, Mode.ENGINE_MATCH)
# An app that lights more squares than this has another position, and nobody can look at all of them.
MOST_SQUARES = 8
# What the menu knows of the pieces before the board has reported any.
NO_PIECES = "8/8/8/8/8/8/8/8"
# Switching Lichess on or off takes about a second. The app board waits this long for it.
LICHESS_TIME = 3.0

STATE_TEXTS = {
    "starting": "appboard_starting",
    "waiting": "appboard_waiting",
    "connected": "appboard_connected",
    "error": "appboard_error",
}


def appboard_on(main: Any) -> bool:
    """Return whether an app may be using the board of this main loop."""
    return getattr(main, "appboard", None) is not None


class AppBoardHostMixin:
    """The app board for MainLoop. See the module text."""

    appboard: AppBoard | None = None
    _appboard_turn: asyncio.Lock | None = None  # commands run one after the other
    _appboard_message = ""  # why the last command was refused
    _appboard_shown_state = ""
    _appboard_differs = False  # the clock has said that the app has another position, and nothing better since then

    # MainLoop provides these
    args: Any
    state: Any
    shared: dict

    # ------------------------------------------------------------- switching

    async def appboard_enable(self, key: str) -> str:
        """Show one of the boards to the phones around. Returns "" or a short reason why not."""
        if key not in BOARDS:
            return "unknown board"
        before = self.appboard
        if before is None and self._appboard_board_is_on_bluetooth():
            return "the board itself is connected over Bluetooth"
        if before is None and two_players_hold(self):
            return "two players use the board beside the chess clock"
        if before is None and trainer_on(self):
            return "the chess trainer uses the board"
        if before is None and not await self._appboard_lichess_is_off():
            return "switch Lichess off first"
        if self.state.interaction_mode in OTHER_MODES:
            return "not in this playing mode"
        leave_screen(self, only_for_board=True)
        # From here on the events of the board and of the pages are kept from the game.
        self.appboard = AppBoard(self, str(getattr(self.args, "app_board_socket", "") or SOCKET_PATH))
        if before is not None:
            await before.stop()
        else:
            await self._appboard_suspend_game()
        placement = self._appboard_placement(before)
        name = str(getattr(self.args, "app_board_name", "") or "")
        self._appboard_shown_state = ""
        await self.appboard.start(key, placement, name, bool(getattr(self.args, "app_board_classic", True)))
        logger.info("the board is shown to apps as %s", BOARDS[key].label)
        return ""

    async def _appboard_lichess_is_off(self) -> bool:
        """Return whether Lichess is off. While it is being switched, only the lock on the engines tells."""
        end = time.monotonic() + LICHESS_TIME
        while FairPlayLock.active() and not self.lichess_online():  # type: ignore[attr-defined]
            if time.monotonic() >= end:
                return False
            await asyncio.sleep(0.1)
        return not self.lichess_online()  # type: ignore[attr-defined]

    async def appboard_disable(self) -> None:
        """Give Bluetooth back and go on with the game of PicoChess."""
        board = self.appboard
        if board is None:
            return
        await board.stop()
        self.appboard = None
        self.appboard_status_changed()
        FairPlayLock.set_active(False)
        await DisplayMsg.show(Message.APPBOARD(text_id="", clock=True, voice=False))
        tutor = self.state.picotutor
        if tutor is not None:
            await tutor.set_analysis_enabled(
                self.tutor_analysis_enabled_for_current_mode()  # type: ignore[attr-defined]
            )
        await self._start_or_stop_analysis_as_needed()  # type: ignore[attr-defined]
        logger.info("the board is no longer shown to apps")
        if not self._appboard_is_virtual():
            await self._appboard_look_at_pieces()

    async def appboard_shutdown(self) -> None:
        """Give Bluetooth back when PicoChess ends."""
        if self.appboard is not None:
            await self.appboard.stop()

    async def _appboard_suspend_game(self) -> None:
        """Let the game of PicoChess rest: no engine, no clock, no timer."""
        FairPlayLock.set_active(True)
        self._invalidate_engine_search_results()  # type: ignore[attr-defined]
        await self.stop_search_and_clock()  # type: ignore[attr-defined]
        self.state.stop_fen_timer()
        if getattr(self.state, "set_position_ack_mame_start", False):
            # A retro computer was chosen and waits for its starting position. Its timer is gone, nothing would ask again.
            self._clear_set_position_ack()  # type: ignore[attr-defined]
        self.state.clock_paused_by_board_loss = False  # nobody but the player starts the clock again
        self.cancel_brain_hint_timer(resume_paused_clock=False)  # type: ignore[attr-defined]
        if self.state.picotutor is not None:
            await self.state.picotutor.set_analysis_enabled(False)
        self.state.best_sent_depth.reset()
        await self._start_or_stop_analysis_as_needed()  # type: ignore[attr-defined]
        await DisplayMsg.show(Message.WEB_ANALYSIS(analysis={"source": "engine", "clear": True}))
        await DisplayMsg.show(Message.WEB_ANALYSIS(analysis={"source": "tutor", "clear": True}))

    async def _appboard_look_at_pieces(self) -> None:
        """A DGT board reports a position once, and it went to the app: look at it for the game now."""
        placement = self._appboard_placement(None)
        if placement == self.state.game.board_fen():
            return
        if placement == chess.STARTING_BOARD_FEN:
            await Observable.fire(Event.NEW_GAME(pos960=518))
        else:
            await Observable.fire(Event.FEN(fen=placement))

    def _appboard_is_virtual(self) -> bool:
        """Return whether there is no real board, so that the page moves the pieces."""
        return getattr(self, "board_type", None) == EBoard.NOEBOARD

    def _appboard_board_is_on_bluetooth(self) -> bool:
        """Return whether the real board hangs on the Bluetooth adapter, which the phone would take away from it."""
        kind = set_board(self)
        board = getattr(self, "dgtboard", None)
        if kind == EBoard.DGT:
            return str(getattr(board, "device", "")).startswith("/dev/rfcomm")
        if kind == EBoard.CHESSLINK:  # this one has a cable as well
            transport = getattr(getattr(getattr(board, "agent", None), "cl_brd", None), "trans", None)
            return transport is not None and "bluepy" in transport.get_name()
        return kind in (EBoard.CHESSNUT, EBoard.ICHESSONE)

    def _appboard_placement(self, before: AppBoard | None) -> str:
        """Return the pieces the phone sees first."""
        if before is not None:
            return before.reader.pieces.board_fen()  # another board was shown until now
        if self._appboard_is_virtual():
            return chess.STARTING_BOARD_FEN
        placement = self.state.dgtmenu.get_dgt_fen()
        if placement in ("", NO_PIECES):  # the board has not said anything yet
            return self.state.game.board_fen()
        return placement

    # -------------------------------------------------------- what is refused

    async def appboard_gate_event(self, event: Any) -> bool:
        """What MainLoop asks for every event while the app board is on. True: it must not see it."""
        board = self.appboard
        if board is None or isinstance(event, PASSED_ON):
            return False
        if isinstance(event, Event.FEN):
            board.set_placement(event.fen)
            return True
        if isinstance(event, Event.NEW_GAME) and self._appboard_placement(None) == chess.STARTING_BOARD_FEN:
            # The pieces were set up just when the app board was switched on.
            board.set_placement(chess.STARTING_BOARD_FEN)
            return True
        if not isinstance(event, DROPPED):
            logger.info("refusing %s while the app board is on", type(event).__name__)
            await self._appboard_notice("appboard_refused")
        return True

    async def _appboard_notice(self, text_id: str) -> None:
        """Show a text for a moment, then what the clock showed before."""
        if self.appboard is not None:
            await DisplayMsg.show(Message.APPBOARD(text_id=text_id, clock=True, voice=False))
        else:
            await DisplayMsg.show(Message.SHOW_TEXT(text_string="K20_" + text_id))
            await DisplayMsg.show(Message.EXIT_MENU())

    # -------------------------------------------------------------- commands

    async def appboard_handle_action(self, event: Any) -> None:
        """Run a command from the web page or the clock and remember why it was refused, if it was.

        MainLoop handles its events at the same time, and switching on or off takes a
        moment. A second tap must not get in between.
        """
        if self._appboard_turn is None:
            self._appboard_turn = asyncio.Lock()
        async with self._appboard_turn:
            if self._appboard_message:
                self._appboard_message = ""  # the answer to the last command is old news
                self.appboard_status_changed()
            error = await self._appboard_run(event.action, event.value)
            self._appboard_message = error
            if error:
                logger.info("app board command %s refused: %s", event.action, error)
                if event.from_clock:
                    await self._appboard_notice("appboard_not_now")
            self.appboard_status_changed()

    async def _appboard_run(self, action: str, value: str) -> str:
        """Run one command. Returns "" or a short reason why not."""
        if action == "on":
            return await self.appboard_enable(value)
        if action == "off":
            await self.appboard_disable()
            return ""
        if action == "announce":
            return await self._appboard_set_announce(value)
        board = self.appboard
        if board is None:
            return "the app board is switched off"
        if not self._appboard_is_virtual():
            return "the pieces are moved on the real board"
        if action == "move":
            return await self._appboard_virtual_move(board, value)
        if action == "app_move":
            if board.reader.announced is None:
                return "the app has not shown a move"
            await board.make_move(board.reader.board.copy(), board.reader.announced)
        elif action == "new_game":
            board.set_placement(chess.STARTING_BOARD_FEN)
        elif action == "takeback":
            board.take_back()
        elif action == "take_over":
            if not await board.take_over():
                return "the app does not tell its position"
        else:
            return "unknown command"
        return ""

    async def _appboard_set_announce(self, value: str) -> str:
        if value not in ANNOUNCE:
            return "unknown command"
        self.args.app_board_announce = value
        write_picochess_ini("app-board-announce", value)
        if self.appboard is not None and not self._appboard_announces("clock"):
            # no move stays on the clock from now on
            await DisplayMsg.show(Message.APPBOARD(text_id=STATE_TEXTS[self.appboard.state], clock=True, voice=False))
        return ""

    async def _appboard_virtual_move(self, board: AppBoard, text: str) -> str:
        """Move a piece of the board on the page: as a move if it is one, else just the piece."""
        try:
            move = chess.Move.from_uci(text)
        except ValueError:
            return "this move is not possible"
        reader = board.reader
        turn = reader.board.turn
        positions = [with_turn(reader.pieces, turn), with_turn(reader.pieces, not turn)]
        if reader.pieces.board_fen() == reader.board.board_fen():
            positions.insert(0, reader.board)  # knows about castling and capturing in passing
        for position in positions:
            promotion = chess.Move(move.from_square, move.to_square, move.promotion or chess.QUEEN)
            for attempt in (move, promotion):
                if position.is_legal(attempt):
                    await board.make_move(position.copy(), attempt)
                    return ""
        piece = reader.pieces.piece_at(move.from_square)
        if piece is None or move.from_square == move.to_square:
            return "this move is not possible"
        pieces = reader.pieces.copy()
        pieces.remove_piece_at(move.from_square)
        pieces.set_piece_at(move.to_square, piece)
        board.set_placement(pieces.board_fen())
        return ""

    # ------------------------------------------------- what the app board says

    def _appboard_announces(self, how: str) -> bool:
        """Return whether moves are announced on the "clock" or by "voice"."""
        return getattr(self.args, "app_board_announce", "both") in (how, "both")

    async def appboard_state(self) -> None:
        """The state or the lit squares have changed."""
        self.appboard_status_changed()
        board = self.appboard
        if board is None or board.state == self._appboard_shown_state:
            return
        self._appboard_shown_state = board.state
        self._appboard_differs = False
        if board.state == "error":
            logger.warning("the app board does not work: %s %s", board.reason, board.detail)
        await DisplayMsg.show(Message.APPBOARD(text_id=STATE_TEXTS[board.state], clock=True, voice=False))

    async def appboard_shows(self, reading: Reading) -> None:
        """The app shows a move, or squares that are no move."""
        clock, voice = self._appboard_announces("clock"), self._appboard_announces("voice")
        if reading.move is not None:
            self._appboard_differs = False
            await DisplayMsg.show(
                Message.APPBOARD(move=reading.move, game=reading.board, by_app=True, clock=clock, voice=voice)
            )
        elif len(reading.squares) > MOST_SQUARES:
            voice = voice and not self._appboard_differs  # once is enough until the pieces are set up
            self._appboard_differs = True
            await DisplayMsg.show(Message.APPBOARD(text_id="appboard_differs", clock=clock, voice=voice))
        else:
            squares = " ".join(chess.square_name(square) for square in reading.squares[:3])
            await DisplayMsg.show(
                Message.APPBOARD(text_id="appboard_squares", argument=squares, clock=clock, voice=False)
            )
        self.appboard_status_changed()

    async def appboard_moved(self, what: Pieces, move: chess.Move | None) -> None:
        """Something has happened on the board."""
        clock, voice = self._appboard_announces("clock"), False
        your_move = self.appboard is not None and self.appboard.reader.your_move
        text_id = {
            Pieces.APP_MOVE: "appboard_your_move" if your_move else "appboard_move_ok",
            Pieces.NEW_GAME: "appboard_new_game",
            Pieces.TAKEBACK: "appboard_takeback",
            Pieces.AGREED: "appboard_agreed",
        }.get(what)
        if self._appboard_differs and what is not Pieces.NEW_GAME and text_id is not None:
            text_id, voice = "appboard_agreed", self._appboard_announces("voice")
        elif what is Pieces.APP_MOVE and getattr(self, "board_type", None) == EBoard.CITRINE:
            text_id = None  # it has made the move as soon as it shows it, and the hand follows: keep it on the clock
        if text_id is not None:
            self._appboard_differs = False
            await DisplayMsg.show(Message.APPBOARD(text_id=text_id, clock=clock, voice=voice))
        elif what is Pieces.OWN_MOVE and move is not None and self.appboard is not None:
            before = self.appboard.reader.board.copy()
            instead = self.appboard.reader.passed_over is not None  # of the move that the app has shown
            if before.move_stack and before.peek() == move:
                before.pop()
                await DisplayMsg.show(
                    Message.APPBOARD(move=move, game=before, by_app=False, instead=instead, clock=clock, voice=False)
                )
        self.appboard_status_changed()

    # ---------------------------------------------------------------- the web

    def appboard_status(self) -> dict[str, Any]:
        """Return what the web page shows."""
        board = self.appboard
        status: dict[str, Any] = {
            "enabled": board is not None,
            "state": "off",
            "announce": getattr(self.args, "app_board_announce", "both"),
            "virtual": self._appboard_is_virtual(),
            "message": self._appboard_message,
        }
        if board is None:
            return status
        reader = board.reader
        last = reader.board.move_stack[-1] if reader.board.move_stack else None
        status.update(
            board=board.key,
            label=BOARDS[board.key].label if board.key else "",
            name=board.name,
            state=board.state,
            reason=board.reason,
            detail=board.detail,
            spoken=board.spoken,
            pieces=reader.pieces.board_fen(),
            lit=[chess.square_name(square) for square in board.lit],
            app_move=reader.announced.uci() if reader.announced else "",
            differs=self._appboard_differs,
            asking=board.asking,
            can_take_over=board.can_take_over and not reader.announced and not reader.undone,
            last_move=last.uci() if last else "",
        )
        return status

    def appboard_status_changed(self) -> None:
        """Tell the web pages how things stand."""
        from server import EventHandler  # local import: server imports the main loop's helpers

        status = self.appboard_status()
        self.shared.setdefault("system_info", {})
        self.shared["system_info"]["appboard"] = status
        self.shared["appboard_log"] = self.appboard.log if self.appboard is not None else ()
        EventHandler.write_to_clients({"event": "SystemInfo", "msg": {"appboard": status}})
