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

"""The PicoChess side of a Lichess session.

``LichessHostMixin`` is mixed into ``MainLoop``. It keeps the Lichess specific
policy out of the already large main loop:

- While Lichess is switched on, PicoChess is a board and a clock, nothing else.
  ``FairPlayLock`` silences every engine, and the events that would change the
  game behind the server's back are refused.
- The opponent's moves enter the normal move flow as ``Event.BEST_MOVE``, so
  the clock, the web client and the voice announce them like an engine move.
- The clock always shows what the Lichess server says.
"""

import asyncio
import logging
import os
from typing import Any

import chess

from board_position import boards_match_position_and_history, compute_legal_fens
from dgt.api import Event, Message
from dgt.util import GameResult, Mode, PlayMode, TimeMode
from lichess.http import LichessHttp
from lichess.session import LichessGame, LichessSession, read_token_file
from lichess.texts import NOTICE_TEXT_IDS, set_menu_context
from uci.engine import FairPlayLock
from pgn import ModeInfo
from timecontrol import TimeControl
from utilities import DisplayMsg, Observable

logger = logging.getLogger(__name__)

LICHESS_EVENT_MARK = "_lichess_internal"

NOTICE_MESSAGES = {
    "no opponent": Message.ONLINE_NO_OPPONENT,
    "login error": Message.ONLINE_USER_FAILED,
}


def lichess_token_path(args: Any) -> str:
    """Return the configured token file (default: lichess.token beside picochess.py)."""
    configured = str(getattr(args, "lichess_token_file", "") or "").strip()
    if configured:
        return os.path.expanduser(configured)
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lichess.token")


def lichess_blocks_event(event: Any, game_in_progress: bool) -> bool:
    """Return whether an event must be refused while Lichess is switched on.

    Lichess owns the game: its position, its clock and its result. Anything
    that would replace the position, hand the move to an engine or leave the
    plain playing mode is refused. Events the Lichess code fires itself carry
    a mark and pass.
    """
    if getattr(event, LICHESS_EVENT_MARK, False):
        return False
    if isinstance(event, (Event.NEW_ENGINE, Event.ALTERNATIVE_MOVE, Event.SWITCH_SIDES, Event.READ_GAME)):
        return True
    if isinstance(event, Event.CONTLAST):
        return True
    if isinstance(event, (Event.PICOWATCHER, Event.PICOCOACH, Event.PICOEXPLORER, Event.PICOCOMMENT)):
        # tutor, coach, opening explorer and comments are help from the machine
        return True
    if isinstance(event, Event.SET_INTERACTION_MODE):
        return event.mode != Mode.NORMAL
    if isinstance(event, Event.SETUP_POSITION):
        return True
    if game_in_progress and isinstance(
        event, (Event.NEW_GAME, Event.TAKE_BACK, Event.PAUSE_RESUME, Event.SET_TIME_CONTROL)
    ):
        return True
    return False


def lichess_online(main: Any) -> bool:
    """Return whether Lichess is switched on for this main loop."""
    session = getattr(main, "lichess", None)
    return session is not None and session.enabled


class LichessHostMixin:
    """Lichess support for MainLoop. See the module text."""

    lichess: LichessSession | None = None
    _lichess_message = ""
    _lichess_board_game = ""  # id of the Lichess game whose position the board holds
    _lichess_own_time_control: dict | None = None  # the player's own setting, for after Lichess
    _lichess_clock_taken = False  # a Lichess game has replaced that setting

    # MainLoop provides these
    args: Any
    state: Any
    shared: dict
    engine: Any

    # ------------------------------------------------------------- switching

    def lichess_online(self) -> bool:
        """Return whether Lichess is switched on (with or without a running game)."""
        return self.lichess is not None and self.lichess.enabled

    def lichess_game_in_progress(self) -> bool:
        return self.lichess is not None and self.lichess.enabled and self.lichess.game_in_progress

    def lichess_filter_event(self, event: Any) -> bool:
        """Return whether MainLoop must drop this event while Lichess is on."""
        if lichess_blocks_event(event, self.lichess_game_in_progress()):
            return True
        if getattr(event, LICHESS_EVENT_MARK, False):
            return False
        if isinstance(event, Event.NEW_GAME):
            # a new local position: the names of the last Lichess game no longer belong to it
            self._lichess_set_headers(None)
            self._lichess_board_game = ""
        elif isinstance(event, Event.SET_TIME_CONTROL):
            # chosen by the player between two games: this is what stays after Lichess
            self._lichess_own_time_control = self._lichess_fresh_clock(event.tc_init)
            self._lichess_clock_taken = False
        return False

    @staticmethod
    def _lichess_fresh_clock(tc_init: dict) -> dict:
        """Return a time control as chosen, without the clock times of a game played with it."""
        return dict(tc_init, internal_time=None)

    def _lichess_remember_time_control(self) -> None:
        """Keep the player's own time control: Lichess games bring their own."""
        time_control = getattr(self.state, "time_control", None)
        self._lichess_clock_taken = False
        self._lichess_own_time_control = (
            self._lichess_fresh_clock(time_control.get_parameters()) if time_control is not None else None
        )

    async def _lichess_restore_time_control(self) -> None:
        """Give the engine games their time control back when Lichess is switched off."""
        own, taken = self._lichess_own_time_control, self._lichess_clock_taken
        self._lichess_own_time_control, self._lichess_clock_taken = None, False
        if own is None or not taken:
            return
        state = self.state
        state.time_control.stop_internal(log=False)
        state.time_control = TimeControl(**own)
        await DisplayMsg.show(
            Message.TIME_CONTROL(time_text=state.dgttranslate.text("N00_oktime"), show_ok=True, tc_init=own)
        )

    def _lichess_set_headers(self, game: LichessGame | None) -> None:
        """Publish the PGN tags of the attached game; server.py keeps them over rebuilds."""
        if self.shared is None:
            return
        if game is None:
            self.shared.pop("lichess_headers", None)
            return
        headers = game.pgn_headers()
        self.shared["lichess_headers"] = headers
        if "headers" in self.shared:
            from server import EventHandler  # local import, see lichess_status_changed

            self.shared["headers"].update(headers)
            EventHandler.write_to_clients({"event": "Header", "headers": dict(self.shared["headers"])})

    def lichess_status(self) -> dict[str, Any]:
        if self.lichess is None:
            return {
                "enabled": False,
                "state": "off",
                "account": "",
                "error": "",
                "seeking": "",
                "last_result": "",
                "game": None,
                "challenge": None,
            }
        return self.lichess.status()

    async def lichess_enable(self) -> str:
        """Switch Lichess on. Returns "" or a short reason why not."""
        if self.lichess_online():
            return ""
        if self.state.interaction_mode != Mode.NORMAL:
            return "Lichess needs the normal playing mode"
        if self.state.variant != "chess":
            return "Lichess needs standard chess"
        if (
            self.pgn_mode()  # type: ignore[attr-defined]
            or self.emulation_mode()  # type: ignore[attr-defined]
            or self.legacy_online_engine()  # type: ignore[attr-defined]
        ):
            return "select a normal chess engine first"
        token = read_token_file(lichess_token_path(self.args))
        if not token:
            return "no Lichess token found"
        base_url = str(getattr(self.args, "lichess_url", "") or "https://lichess.org")
        try:
            http = LichessHttp(token, base_url)
        except ValueError as exc:
            return str(exc)
        token = ""

        # From here on no engine may run, whatever else happens.
        FairPlayLock.set_active(True)
        self._invalidate_engine_search_results()  # type: ignore[attr-defined]
        await self.stop_search_and_clock()  # type: ignore[attr-defined]
        if self.state.picotutor is not None:
            await self.state.picotutor.set_analysis_enabled(False)
        self.cancel_brain_hint_timer()  # type: ignore[attr-defined]
        self.state.best_sent_depth.reset()
        self.state.pb_move = chess.Move.null()
        await DisplayMsg.show(Message.WEB_ANALYSIS(analysis={"source": "engine", "clear": True}))
        await DisplayMsg.show(Message.WEB_ANALYSIS(analysis={"source": "tutor", "clear": True}))

        ModeInfo.set_online_mode(mode=True)
        self._lichess_board_game = ""
        self._lichess_remember_time_control()
        self.state.server_clock_provider = self._lichess_clock
        self.lichess = LichessSession(http, self)  # type: ignore[arg-type]
        self.lichess.start()
        # online_mode() is true from here on: this stops a still running analysis at once
        await self._start_or_stop_analysis_as_needed()  # type: ignore[attr-defined]
        logger.info("lichess switched on; all engines are locked")
        await DisplayMsg.show(Message.SHOW_TEXT(text_string="Lichess"))
        await DisplayMsg.show(Message.ONLINE_LOGIN())
        return ""

    async def lichess_disable(self) -> str:
        """Switch Lichess off. Refused during a game: the engines would come back."""
        session = self.lichess
        if session is None or not session.enabled:
            return ""
        if session.game_in_progress:
            return "finish the Lichess game first"
        await session.stop()
        self.lichess = None
        self._lichess_set_headers(None)
        self._lichess_board_game = ""
        self.state.server_clock_provider = None
        ModeInfo.set_online_mode(mode=False)
        await self.state.stop_clock()
        await self._lichess_restore_time_control()
        FairPlayLock.set_active(False)
        tutor = self.state.picotutor
        if tutor is not None:
            if not boards_match_position_and_history(tutor.board, self.state.game):
                # It saw none of the moves made while Lichess was on, and would
                # go on to analyse a position that is no longer on the board.
                await self.set_picotutor_position()  # type: ignore[attr-defined]
            await tutor.set_analysis_enabled(
                self.tutor_analysis_enabled_for_current_mode()  # type: ignore[attr-defined]
            )
        self.lichess_status_changed()
        logger.info("lichess switched off")
        await self.lichess_notice("Lichess off")
        return ""

    async def lichess_handle_action(self, event: Any) -> None:
        """Run a command from the web page and remember why it was refused, if it was."""
        action = str(getattr(event, "action", "") or "")
        session = self.lichess
        error = ""
        if action == "on":
            error = await self.lichess_enable()
        elif action == "off":
            error = await self.lichess_disable()
        elif session is None or not session.enabled:
            error = "Lichess is switched off"
        elif action == "seek":
            try:
                minutes = int(getattr(event, "minutes", 0) or 0)
                increment = int(getattr(event, "increment", 0) or 0)
            except (TypeError, ValueError):
                minutes, increment = 0, 0
            error = await session.seek(minutes, increment, bool(getattr(event, "rated", False)))
            if not error:
                await DisplayMsg.show(Message.SEEKING())
        elif action == "cancel_seek":
            await session.cancel_seek()
        elif action == "resign":
            error = await session.resign()
        elif action == "draw":
            error = await session.offer_or_accept_draw()
        elif action == "draw_no":
            error = await session.decline_draw()
        elif action == "takeback_yes":
            error = await session.answer_takeback(True)
        elif action == "takeback_no":
            error = await session.answer_takeback(False)
        elif action == "challenge_yes":
            error = await session.answer_challenge(True)
        elif action == "challenge_no":
            error = await session.answer_challenge(False)
        else:
            error = "unknown command"
        self._lichess_message = error
        if error:
            logger.info("lichess command %s refused: %s", action, error)
            if getattr(event, "from_clock", False):
                await self.lichess_notice("refused")  # the clock has no page that shows the reason
        self.lichess_status_changed()

    async def lichess_shutdown(self) -> None:
        """Close the connections when PicoChess exits."""
        session = self.lichess
        if session is not None:
            await session.stop()

    # --------------------------------------------------- hooks from MainLoop

    def _lichess_clock(self) -> tuple[float, float, chess.Color | None] | None:
        session = self.lichess
        if session is None or session.game is None or session.game.finished:
            return None
        return session.game.clock_now()

    def lichess_position_changed(self) -> None:
        if self.lichess is not None:
            self.lichess.local_position_changed()

    def lichess_rejects_user_move(self) -> bool:
        """During a Lichess game only the own pieces may be moved."""
        session = self.lichess
        if session is None or not session.enabled or session.game is None or session.game.finished:
            return False
        return self.state.game.turn != session.game.color

    async def lichess_handle_drawresign(self, result: GameResult) -> bool:
        """Handle a result declared on the board, the clock or the main page.

        Returns True when a Lichess game is running, so that no local result is
        declared. A draw is offered or accepted. A resignation is refused: both
        kings in the middle of the board or a menu item must not lose a real
        game by accident. The Lichess page and the Lichess menu of the clock
        resign, after a question.
        """
        session = self.lichess
        if session is None or not session.enabled:
            return False
        game = session.game
        if game is None or game.finished:
            return False
        if result == GameResult.DRAW:
            error = await session.offer_or_accept_draw()
            await self.lichess_notice("draw err" if error else "draw sent")
            return True
        logger.info("ignoring local result %s during a lichess game", result)
        await self.lichess_notice("refused")
        return True

    # ---------------------------------------------------------- LichessHost

    def lichess_local_position(self) -> tuple[list[chess.Move], chess.Move | None]:
        pending = self.state.done_move if self.state.done_computer_fen else None
        return list(self.state.game.move_stack), pending or None

    def _lichess_mark(self, event: Any) -> Any:
        setattr(event, LICHESS_EVENT_MARK, True)
        return event

    async def _lichess_apply_setup(self, game: LichessGame, colour_before: PlayMode | None = None) -> None:
        """Colours, clock and legal moves for the attached game.

        ``colour_before`` is the colour the board had before a handler reset it.
        """
        state = self.state
        if colour_before is None:
            colour_before = state.play_mode
        new_on_the_board = self._lichess_board_game != game.game_id
        self._lichess_board_game = game.game_id
        if new_on_the_board and state.picotutor is not None:
            # While Lichess is on the tutor is told of no new game. What it marked
            # in the last engine game is found again by move number and move
            # alone, and would be written into the PGN of this game.
            await state.picotutor.newgame()
        self._lichess_set_headers(game)
        state.game_declared = False
        state.newgame_happened = False  # the opponent's first move is not a stale engine move
        ModeInfo.set_game_ending(result="*")
        wanted = PlayMode.USER_WHITE if game.color == chess.WHITE else PlayMode.USER_BLACK
        state.play_mode = wanted
        # The clock shows what the server says, from the first second on.
        await state.stop_clock()
        state.time_control.stop_internal(log=False)
        white, black, _running = game.clock_now()
        increment = game.increment_ms // 1000
        tc_init = TimeControl().get_parameters()
        tc_init["mode"] = TimeMode.FISCHER if increment else TimeMode.BLITZ
        tc_init["blitz"] = max(1, round(game.initial_ms / 60000))
        tc_init["fischer"] = increment
        tc_init["blitz2"] = 0
        tc_init["moves_to_go"] = 0
        tc_init["internal_time"] = {chess.WHITE: float(white), chess.BLACK: float(black)}
        state.time_control = TimeControl(**tc_init)
        self._lichess_clock_taken = True
        await DisplayMsg.show(
            Message.TIME_CONTROL(time_text=state.dgttranslate.text("N00_oktime"), show_ok=True, tc_init=tc_init)
        )
        if colour_before != wanted or new_on_the_board:
            # Said at every game start, also when the colour is the same as last time.
            # It comes after the time: the time text does not wait for its turn on
            # the clock, so a colour shown before it would be wiped off at once.
            await DisplayMsg.show(
                Message.PLAY_MODE(
                    play_mode=state.play_mode,
                    play_mode_text=state.dgttranslate.text(str(state.play_mode.value)),
                )
            )
        state.stop_fen_timer()
        # Never rely on what the last game left behind: after a game with Black the
        # list is empty, and a first move with White would not be recognised.
        own_turn = state.game.turn == game.color
        state.legal_fens = compute_legal_fens(state.game, state.get_variant_board()) if own_turn else []
        state.last_legal_fens = []

    async def lichess_game_started(self, game: LichessGame) -> None:
        logger.info("lichess game attached (%s, %s moves so far)", game.speed, len(game.moves))
        # Decide before the names are shown: a first move made meanwhile belongs to the game.
        untouched = not self.state.game.move_stack and not self.state.done_computer_fen
        await DisplayMsg.show(Message.ONLINE_NAMES(own_user=game.own_name, opp_user=game.opponent + " "))
        await asyncio.sleep(1.5)
        if untouched:
            await self._lichess_apply_setup(game)
        self.lichess_status_changed()

    async def lichess_install_position(self, game: LichessGame) -> None:
        board = game.board.copy()
        state = self.state
        correction = self._lichess_board_game == game.game_id
        if correction:
            # A takeback or a refused move inside the running game. The game goes
            # on: the handlers below must not announce and save it as aborted,
            # which they do for an undeclared game with moves.
            state.game_declared = True
        # Otherwise the moves on the board are from before this game. They end
        # under the names they were played with; the new names follow below.
        colour_before = state.play_mode
        if board.move_stack:
            event = Event.SETUP_POSITION(fen=board.fen(), uci960=False, game=board, preserve_play_mode=True)
        else:
            event = Event.NEW_GAME(pos960=518)
            if not state.game.move_stack or state.game_declared or state.game.is_game_over():
                # The handler turns the board to White and says "you play White".
                # Nothing is saved here that needs the old colour, so turn it
                # quietly: the colour of this game is said once, in the setup.
                state.play_mode = PlayMode.USER_WHITE
        # Run the handler in line: the setup below must come after it.
        try:
            await self.process_main_events(self._lichess_mark(event))  # type: ignore[attr-defined]
        finally:
            if correction:
                state.game_declared = False  # also when the handler gave up half-way
        if self.lichess is None or self.lichess.game is not game:
            return
        await self._lichess_apply_setup(game, colour_before)
        self.lichess_position_changed()

    async def lichess_opponent_move(self, game: LichessGame, move: chess.Move) -> None:
        state = self.state
        if state.set_position_ack_pending or state.done_computer_fen:
            return  # the board is still being set up; the move is offered again
        if state.interaction_mode != Mode.NORMAL or not state.is_not_user_turn():
            return
        if move not in state.game.legal_moves:
            return
        await Observable.fire(
            Event.BEST_MOVE(
                move=move,
                ponder=None,
                inbook=False,
                fen=state.get_fen(),
                search_revision=state.engine_search_revision,
            )
        )

    async def lichess_clock_changed(self, game: LichessGame) -> None:
        state = self.state
        if state.game_declared or state.done_computer_fen or state.set_position_ack_pending:
            return
        if state.interaction_mode != Mode.NORMAL:
            return
        await state.stop_clock()
        _white, _black, running = game.clock_now()
        if running is not None and running == state.game.turn:
            await state.start_clock()

    async def lichess_game_finished(self, game: LichessGame) -> None:
        state = self.state
        logger.info("lichess game finished: %s", game.status)
        self.lichess_status_changed()
        if state.game_declared:
            return
        generation = state.game_generation
        if game.board.is_game_over():
            # Ended on the board: mate, stalemate or a dead position.
            if not state.game.is_game_over():
                return  # the opponent's last move is still to be made here; that ends the game
            if state.game.turn != game.color and not state.done_computer_fen:
                # The player's own move ended it. For an online game user_move()
                # leaves the announcement to the code that talks to the server.
                game_end = state.check_game_state()
                if game_end:
                    await self._show_game_end(game_end, generation)  # type: ignore[attr-defined]
            return
        await self.stop_search_and_clock()  # type: ignore[attr-defined]
        if generation != state.game_generation:
            return
        self._clear_pending_engine_move()  # type: ignore[attr-defined]
        # The saved game is the game that was played: add what never reached the
        # board, such as an opponent's move that was announced but not yet made.
        played = len(state.game.move_stack)
        if game.moves[:played] == state.game.move_stack:
            for move in game.moves[played:]:
                state.game.push(move)
        if game.status == "outoftime":
            await DisplayMsg.show(Message.LOST_ON_TIME())
            await asyncio.sleep(1.5)
        if game.winner is not None:
            result = GameResult.WIN_WHITE if game.winner == chess.WHITE else GameResult.WIN_BLACK
        elif game.result() == "*":
            result = GameResult.ABORT
        else:
            result = GameResult.DRAW
        await self._declare_game_result(result, generation)  # type: ignore[attr-defined]

    async def lichess_notice(self, text: str) -> None:
        """Show a short notice on the clock, in the language of the clock."""
        message = NOTICE_MESSAGES.get(text)
        if message is not None:
            await DisplayMsg.show(message())
            return
        text_id = NOTICE_TEXT_IDS.get(text)
        # DgtDisplay translates a text that carries a "K20_" text id
        await DisplayMsg.show(Message.SHOW_TEXT(text_string="K20_" + text_id if text_id else text))

    def lichess_status_changed(self) -> None:
        from server import EventHandler  # local import: server imports the main loop's helpers

        status = self.lichess_status()
        status["message"] = self._lichess_message
        # while Lichess is on, the token was found; do not read the secret again for every move
        status["token_file"] = self.lichess_online() or bool(read_token_file(lichess_token_path(self.args)))
        set_menu_context(status)
        menu = getattr(self.state, "dgtmenu", None)
        if status.get("enabled") and menu is not None:
            menu.focus_lichess()  # the menu button of the clock now opens the Lichess entries
        self.shared.setdefault("system_info", {})
        self.shared["system_info"]["lichess"] = status
        EventHandler.write_to_clients({"event": "SystemInfo", "msg": {"lichess": status}})
