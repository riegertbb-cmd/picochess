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
import time
from typing import Any

import chess

from appboard.host import appboard_on
from board_position import boards_match_position_and_history, compute_legal_fens
from clockhands import flag_falls
from dgt.api import Event, Message
from dgt.util import EBoard, GameResult, Mode, PicoCoach, PicoComment, PlayMode, TimeMode
from lichess.http import LichessHttp
from lichess.screen import NO_BOARD_THERE, LichessScreenMixin, lichess_board_problem, lichess_move_problem, lichess_on_screen
from lichess.session import LichessGame, LichessSession
from lichess.texts import (
    NOTICE_TEXT_IDS,
    expect_correction,
    login_text_is_over,
    login_text_shown,
    set_clock_correction,
    set_menu_context,
)
from uci.engine import FairPlayLock
from pgn import ModeInfo
from timecontrol import TimeControl
from screenplay import board_counts, leave_screen
from trainer.gate import trainer_on
from twoplayers.host import two_players_hold
from utilities import DisplayMsg, Observable, write_picochess_ini

logger = logging.getLogger(__name__)

LICHESS_EVENT_MARK = "_lichess_internal"
# How long a move may stand on the board without PicoChess acting on it before the
# board is looked at again. An own move normally takes most of a second (the clock
# is stopped first); the announced move of the opponent is taken at once.
OWN_MOVE_REST = 1.5
ANNOUNCED_MOVE_REST = 0.5
# What the player answers when the board is gone or there again, see screen.py
BOARD_ACTIONS = ("play_screen", "stay_screen", "play_board", "board_wait", "board_ask", "board_anew")
RESULT_WITHIN = 5  # seconds in which the end of a game at the server is always declared here
RESULT_SHOWN_FOR = 2.0  # before a new game takes the result off the clock

# how picochess.ini names the settings of coach and comments
COACH_IN_INI = {
    PicoCoach.COACH_OFF: "off",
    PicoCoach.COACH_ON: "on",
    PicoCoach.COACH_LIFT: "lift",
    PicoCoach.COACH_BRAIN: "brain",
    PicoCoach.COACH_HAND: "hand",
}
COMMENT_IN_INI = {PicoComment.COM_OFF: "off", PicoComment.COM_ON_ENG: "single", PicoComment.COM_ON_ALL: "all"}

NOTICE_MESSAGES = {
    "no opponent": Message.ONLINE_NO_OPPONENT,
    "login error": Message.ONLINE_USER_FAILED,
}


def lichess_token_path(args: Any) -> str:
    """Return the file with the token of the time before each user had one (default: lichess.token beside picochess.py)."""
    configured = str(getattr(args, "lichess_token_file", "") or "").strip()
    if configured:
        return os.path.expanduser(configured)
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lichess.token")


# These only prepare the change of the engine or of the mode that follows at once, and that
# is refused and answered. A level with options of its own is one for the present engine.
LICHESS_FORERUNNERS = (Event.LEVEL, Event.SET_PGN_REPLAY_TUTOR_REGENERATION)


# On the screen the pieces of the board move nothing
FROM_THE_BOARD = (Event.FEN, Event.KEYBOARD_FEN, Event.KEYBOARD_MOVE)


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
    if isinstance(event, (Event.PICOWATCHER, Event.PICOCOACH, Event.PICOEXPLORER)):
        # tutor, coach and opening explorer are help from the machine
        return True
    if isinstance(event, Event.PICOCOMMENT):
        # The same goes for its comments. Without a setting the event only makes the
        # voice say "ok" to something harmless, such as another side for the clock.
        return isinstance(event.picocomment, PicoComment)
    if isinstance(event, (Event.SET_INTERACTION_MODE, Event.SETUP_POSITION)):
        # Not even the normal mode, which it is already: PicoChess would stop the clock
        # and give the player the colour of the side to move.
        return True
    if isinstance(event, LICHESS_FORERUNNERS):
        return not getattr(event, "options", None)
    if game_in_progress and isinstance(
        event, (Event.NEW_GAME, Event.TAKE_BACK, Event.PAUSE_RESUME, Event.SET_TIME_CONTROL)
    ):
        return True
    return False


def lichess_online(main: Any) -> bool:
    """Return whether Lichess is switched on for this main loop."""
    session = getattr(main, "lichess", None)
    return session is not None and session.enabled


class LichessHostMixin(LichessScreenMixin):
    """Lichess support for MainLoop. See the module text."""

    lichess: LichessSession | None = None
    _lichess_message = ""  # why the last command did not work, for the page
    _lichess_message_state = "off"  # the state in which that was so
    _lichess_board_game = ""  # id of the Lichess game whose position the board holds
    _lichess_own_time_control: dict | None = None  # the player's own setting, for after Lichess
    _lichess_clock_taken = False  # a Lichess game has replaced that setting
    # what was set for tutor, coach, opening explorer and comments when Lichess was switched on
    _lichess_tutor_settings: tuple[bool, PicoCoach, bool, PicoComment] | None = None
    # a game that ended at the server with a move that is announced but not yet made on the board
    _lichess_open_end: LichessGame | None = None
    _lichess_ended_game = ""  # id of the last game whose end was taken over here
    # a move that stands on the board without PicoChess having acted on it: what was
    # seen, since when, and whether the board was looked at again for it
    _lichess_unnoticed: tuple[tuple, float, bool] | None = None
    _lichess_early: asyncio.Task | None = None
    _lichess_switching: asyncio.Lock | None = None  # see lichess_handle_action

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

    async def lichess_gate_event(self, event: Any) -> bool:
        """What MainLoop asks for every event while Lichess is on. True: the event was refused."""
        if lichess_on_screen(self) and isinstance(event, FROM_THE_BOARD):
            return True  # reported before the change to the screen
        if isinstance(event, Event.REMOTE_MOVE) and not self._lichess_screen_may_move():
            logger.info("ignoring a move of the page: nobody waits for one of the player")
            return True
        if self.lichess_refuses_end(event):
            await self.lichess_notice("game on")
            await DisplayMsg.show(Message.EXIT_MENU())
            return True
        if isinstance(event, Event.NEW_GAME):
            if self._lichess_end_is_due() and not getattr(event, LICHESS_EVENT_MARK, False):
                # The result comes first, else the game would be announced and saved as
                # aborted. lichess_game_finished() looks at the pieces after it.
                return True
            # The pieces are set up again or the next game begins: the last game gets its result first.
            await self._lichess_close_open_end()
        if not self.lichess_filter_event(event):
            return False
        logger.info("refusing %s while Lichess is switched on", type(event).__name__)
        if isinstance(event, LICHESS_FORERUNNERS):
            return True
        await self._lichess_forget_choice(event)
        if isinstance(event, Event.NEW_GAME) and self._lichess_pieces_set_up():
            # The player has set the pieces up for the game that has just begun.
            await DisplayMsg.show(Message.PICOTUTOR_MSG(eval_str="POSOK"))
        else:
            await DisplayMsg.show(Message.SHOW_TEXT(text_string="Lichess"))
        # Then back to what the clock showed: an announced move or the times. A clock that
        # stands keeps its last text, and the player would look for the move in vain.
        await DisplayMsg.show(Message.EXIT_MENU())
        return True

    async def _lichess_forget_choice(self, event: Any) -> None:
        """Take a refused choice out of the clock menu again.

        The clock menu, a queen put on the board and the web page note a choice before the
        main loop is asked. Left there it takes effect all the same: after a change of the
        engine all buttons of the clock would wait for the new engine, and after a change of
        the mode the clock would show evaluations, of which there are none, but no times.
        """
        menu = self.state.dgtmenu
        if isinstance(event, Event.SET_INTERACTION_MODE):
            menu.set_mode(self.state.interaction_mode)
        elif isinstance(event, Event.NEW_ENGINE):
            menu.set_state_current_engine(self.state.engine_file)
            _options, level = await self.get_engine_level_dict(self.state.engine_level)  # type: ignore[attr-defined]
            menu.set_engine_level(level)
            menu.exit_menu()
            menu.set_engine_restart(False)
        elif isinstance(event, Event.SET_TIME_CONTROL):
            if self._lichess_own_time_control is not None:
                menu.set_time_control(self._lichess_own_time_control)
        elif isinstance(event, (Event.PICOWATCHER, Event.PICOCOACH, Event.PICOEXPLORER, Event.PICOCOMMENT)):
            if self._lichess_tutor_settings is not None:
                watcher, coach, explorer, comment = self._lichess_tutor_settings
                menu.set_picowatcher(watcher)
                menu.set_picocoach(coach)
                menu.set_picoexplorer(explorer)
                menu.set_picocomment(comment)
                write_picochess_ini("tutor-watcher", watcher)
                write_picochess_ini("tutor-coach", COACH_IN_INI[coach])
                write_picochess_ini("tutor-explorer", explorer)
                write_picochess_ini("tutor-comment", COMMENT_IN_INI[comment])

    def _lichess_end_is_due(self) -> bool:
        """Return whether the game on the board is over at the server and that was not declared here yet."""
        game = self.lichess.game if self.lichess is not None else None
        return (
            game is not None
            and game.finished
            and self._lichess_board_game == game.game_id
            and self._lichess_ended_game != game.game_id
        )

    def _lichess_pieces_set_up(self) -> bool:
        """Return whether the pieces show the start of a Lichess game without a move on the board."""
        state = self.state
        return (
            not state.game.move_stack
            and state.dgtmenu is not None
            and state.dgtmenu.get_dgt_fen() == state.game.board_fen()
        )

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
        elif isinstance(event, Event.SAVE_GAME) and self.lichess is not None:
            self.lichess.clock_stopped()  # PicoChess stops it for that, and Lichess does not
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
                **self.lichess_board_status(),
                "enabled": False,
                "state": "off",
                "account": "",
                "error": "",
                "seeking": "",
                "last_result": "",
                "game": None,
                "challenge": None,
            }
        return {**self.lichess_board_status(), **self.lichess.status()}

    async def lichess_enable(
        self, player: str = "", at_start: bool = False, screen: bool = False, resume: bool = False
    ) -> str:
        """Switch Lichess on for a user. Returns "" or a short reason why not.

        lichess/web.py has made sure that ``player`` is who asks. Without one (the clock on
        the table, the start of PicoChess) it is who allows that without a password.

        Without a board nobody can play, unless the player wants to move the pieces on the ``screen``.
        At the start of PicoChess (``at_start``) the board only has to be one that may still answer: it
        takes a moment. The engines are locked at once all the same, because a game may have been running
        before the start; ``resume`` means that Lichess comes back only for that one.
        """
        if self.lichess_online():
            return "somebody else plays on Lichess" if player and self.shared["lichess_links"].playing != player else ""
        if appboard_on(self):
            return "switch the app board off first"
        if self.state.interaction_mode != Mode.NORMAL:
            return "Lichess needs the normal playing mode"
        if self.state.variant != "chess":
            return "Lichess needs standard chess"
        if two_players_hold(self):
            return "two players use the board beside the chess clock"
        if trainer_on(self):
            return "the chess trainer uses the board"
        if (
            self.pgn_mode()  # type: ignore[attr-defined]
            or self.emulation_mode()  # type: ignore[attr-defined]
            or self.legacy_online_engine()  # type: ignore[attr-defined]
        ):
            return "select a normal chess engine first"
        problem = lichess_board_problem(self)
        if problem and not screen and not (at_start and problem == NO_BOARD_THERE):
            return problem
        links = self.shared["lichess_links"]  # the accounts of the users, see links.py
        player = player or links.clock_player()
        link = links.get(player)
        if link is None:
            return "no Lichess account is connected" if player else "choose who plays"
        base_url = str(getattr(self.args, "lichess_url", "") or "https://lichess.org")
        try:
            http = LichessHttp(link.token, base_url)
        except ValueError as exc:
            return str(exc)

        # From here on no engine may run, whatever else happens.
        FairPlayLock.set_active(True)
        leave_screen(self)  # a game against the engine was played there; Lichess asks for itself
        links.playing = player
        self._invalidate_engine_search_results()  # type: ignore[attr-defined]
        await self.stop_search_and_clock()  # type: ignore[attr-defined]
        if self.state.picotutor is not None:
            await self.state.picotutor.set_analysis_enabled(False)
        if getattr(self.state, "set_position_ack_mame_start", False):
            self._clear_set_position_ack()  # type: ignore[attr-defined]  # a retro computer asks for its starting position
        # A hint of the coach may have paused the clock. It must not go on now: this game waits.
        self.cancel_brain_hint_timer(resume_paused_clock=False)  # type: ignore[attr-defined]
        self.state.best_sent_depth.reset()
        self.state.pb_move = chess.Move.null()
        await DisplayMsg.show(Message.WEB_ANALYSIS(analysis={"source": "engine", "clear": True}))
        await DisplayMsg.show(Message.WEB_ANALYSIS(analysis={"source": "tutor", "clear": True}))

        ModeInfo.set_online_mode(mode=True)
        self._lichess_board_game = self._lichess_ended_game = ""
        self._lichess_remember_time_control()
        menu = self.state.dgtmenu
        self._lichess_tutor_settings = (
            menu.get_picowatcher(),
            menu.get_picocoach(),
            menu.get_picoexplorer(),
            menu.get_picocomment(),
        )
        self.state.server_clock_provider = self._lichess_clock
        self.lichess = LichessSession(http, self)  # type: ignore[arg-type]
        self._lichess_start_watching(resume)
        if problem and screen:
            await self._lichess_to_screen()
        await DisplayMsg.show(Message.SHOW_TEXT(text_string="Lichess"))
        await DisplayMsg.show(Message.ONLINE_LOGIN())  # before the connection can take it off again
        login_text_shown()
        self.lichess.start()
        await self._lichess_uncover_clock_menu()  # switched on from the page while the menu was open
        # online_mode() is true from here on: this stops a still running analysis at once
        await self._start_or_stop_analysis_as_needed()  # type: ignore[attr-defined]
        logger.info("lichess switched on; all engines are locked")
        await links.note_playing(player)
        return ""

    async def lichess_disable(self) -> str:
        """Switch Lichess off. Refused during a game: the engines would come back."""
        session = self.lichess
        if session is None or not session.enabled:
            return ""
        if session.game_in_progress:
            return "finish the Lichess game first"
        for _tenth in range(RESULT_WITHIN * 10):
            if not self._lichess_end_is_due():
                break
            await asyncio.sleep(0.1)  # the result of the game that has just ended comes first
        await self._lichess_close_open_end()
        await self._lichess_stop_watching(forget=True)
        await session.decline_before_leaving()
        await session.stop()
        self.lichess = None
        was_on_screen = lichess_on_screen(self)
        self._lichess_leave_screen()
        self.shared["lichess_links"].stopped()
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
        await self._lichess_begin_new_game()
        if was_on_screen and not lichess_board_problem(self):
            # The board was not listened to: PicoChess looks at the pieces once, as if they were reported now
            pieces = self.state.dgtmenu.get_dgt_fen()
            if pieces and pieces not in (chess.STARTING_BOARD_FEN, self.state.game.board_fen()):
                await Observable.fire(Event.FEN(fen=pieces))
        return ""

    async def lichess_leave(self, how: str) -> str:
        """Switch Lichess off, and give a running game up first if the player has said so.

        ``how`` is "resign", "abort" (only before both have moved) or "" for no game. The answer of
        Lichess comes first: the engines stay locked as long as the game may still be running.
        """
        session = self.lichess
        if session is not None and session.game_in_progress and how in ("resign", "abort"):
            error = await (session.resign() if how == "resign" else session.abort())
            if error:
                return error
            for _tenth in range(RESULT_WITHIN * 10):
                if not session.game_in_progress:
                    break
                await asyncio.sleep(0.1)
        return await self.lichess_disable()

    async def lichess_handle_action(self, event: Any) -> None:
        """Run a command from the web page and remember why it was refused, if it was."""
        action = str(getattr(event, "action", "") or "")
        session = self.lichess
        if session is not None:
            session.seek_error = ""  # with the next command the last search is old news
        self._lichess_idle_since = None  # somebody is there
        if not getattr(event, "at_start", False):
            self._lichess_resume_until = None  # and wants Lichess for more than the game before the restart
        error = why = ""
        if action in ("on", "off"):
            # Every event has a task of its own, and switching takes a moment. A second "on" would begin
            # another connection, perhaps with the account of somebody else, and the end of an "off"
            # would release the engines after the next "on" has locked them.
            if self._lichess_switching is None:
                self._lichess_switching = asyncio.Lock()
            async with self._lichess_switching:
                if action == "on":
                    error = await self.lichess_enable(
                        str(getattr(event, "player", "") or ""),
                        bool(getattr(event, "at_start", False)),
                        bool(getattr(event, "screen", False)),
                        bool(getattr(event, "resume", False)),
                    )
                else:
                    error = await self.lichess_leave(str(getattr(event, "how", "") or ""))
                    why = "" if error else str(getattr(event, "why", "") or "")
                    if getattr(event, "resume", False) and not error:
                        await self._lichess_engine_answers()
        elif session is None or not session.enabled:
            error = "Lichess is switched off"
        elif action in BOARD_ACTIONS:
            error = await self.lichess_board_action(action)
        elif action in ("seek", "challenge_yes") and lichess_move_problem(self):
            error = lichess_move_problem(self)  # an opponent would wait for moves that nobody can make
        elif action == "seek":
            try:
                minutes = int(getattr(event, "minutes", 0) or 0)
                increment = int(getattr(event, "increment", 0) or 0)
            except (TypeError, ValueError):
                minutes, increment = 0, 0
            error = await session.seek(minutes, increment, bool(getattr(event, "rated", False)))
            if not error:
                await DisplayMsg.show(Message.SEEKING())
                await self._lichess_uncover_clock_menu()
        elif action == "cancel_seek":
            await session.cancel_seek()
            if not session.game_in_progress:
                await self.lichess_text_over()
        elif action == "resign":
            error = await session.resign()
        elif action == "abort":
            error = await session.abort()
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
        self._lichess_message = error or why
        if why:
            self._lichess_message_state = self.lichess_status()["state"]
        if error:
            self._lichess_message_state = self.lichess_status()["state"]
            logger.info("lichess command %s refused: %s", action, error)
            if getattr(event, "from_clock", False):
                # the clock has no page that shows the reason; a missing board is the one that can be helped at once
                await self.lichess_notice("no board" if error == lichess_move_problem(self) else "refused")
        self.lichess_status_changed()

    async def _lichess_engine_answers(self) -> None:
        """Lichess was on for a moment after the start, and nobody had asked for it.

        The player may have begun a game against the engine meanwhile, which could not answer.
        """
        if self.state.game.move_stack and self.state.is_not_user_turn():
            await Observable.fire(Event.PAUSE_RESUME())

    async def lichess_shutdown(self) -> None:
        """Close the connections when PicoChess exits."""
        session = self.lichess
        if session is not None:
            await self._lichess_stop_watching(forget=not session.game_in_progress)
            await session.stop()

    # --------------------------------------------------- hooks from MainLoop

    def _lichess_clock(self) -> tuple[float, float, chess.Color | None] | None:
        """The server's clock, for PicochessState.start_clock()."""
        session = self.lichess
        if session is None:
            return None
        if session.game is None or session.game.finished:
            # No game, no clock. The board may still finish the last move of the engine game
            # that ended when Lichess was switched on.
            left = self.state.time_control.internal_time
            return left[chess.WHITE], left[chess.BLACK], None
        reading = session.game.clock_now()
        if reading[2] is not None and reading[2] == self.state.game.turn:
            # start_clock() starts the clock on these times: it is up to date, and the
            # session need not stop and start it again for the same reading. A text on the
            # clock comes first, though: the clock then starts seconds later on old times.
            session.clock_shown(at_once=not self._lichess_text_is_shown())
        return reading

    def _lichess_text_is_shown(self) -> bool:
        """Return whether a text stays on the clock for some seconds. The clock can only start after it."""
        dispatcher = getattr(self, "dgtdispatcher", None)
        return dispatcher is not None and any(dispatcher.maxtimer_running.values())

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
        if new_on_the_board:
            # Not for a takeback: the time control is the same, and "time control okay"
            # would be said in the middle of the game. The clock takes the times at its next start.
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
        self._lichess_unnoticed = None  # what was seen on the board belongs to the position before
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
        if not correction:
            await self._lichess_close_open_end()
        if (
            board.move_stack
            and board.turn == game.color
            and not game.finished
            and state.dgtmenu is not None
            and self._lichess_position_before_last_move(board) == state.dgtmenu.get_dgt_fen()
        ):
            # The pieces show the position before the opponent's last move, for example
            # after a restart in the middle of a game. Set up that position: the move is
            # then announced like every move, instead of a bare "set pieces".
            board.pop()
        if correction:
            # A takeback or a refused move inside the running game. The game goes
            # on: the handlers below must not announce and save it as aborted,
            # which they do for an undeclared game with moves.
            state.game_declared = True
            expect_correction(board.fen())  # and the speaker must not call it a new game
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

    async def lichess_opponent_move(self, game: LichessGame, move: chess.Move) -> bool:
        """Announce the opponent's move. False: not now, the move is offered again."""
        state = self.state
        if state.set_position_ack_pending or state.done_computer_fen:
            return False  # the board is still being set up
        if state.interaction_mode != Mode.NORMAL or not state.is_not_user_turn():
            return False
        if move not in state.game.legal_moves:
            return False
        await Observable.fire(
            Event.BEST_MOVE(
                move=move,
                ponder=None,
                inbook=False,
                fen=state.get_fen(),
                search_revision=state.engine_search_revision,
            )
        )
        return True

    def _lichess_unnoticed_move(self, game: LichessGame) -> tuple | None:
        """The position PicoChess has to look at again, if the pieces show a move it should have acted on."""
        state = self.state
        if getattr(self, "board_type", None) == EBoard.NOEBOARD or state.dgtmenu is None:
            return None  # no pieces: the page makes its moves itself
        if state.game_declared or state.interaction_mode != Mode.NORMAL:
            return None
        if self._lichess_board_game != game.game_id:
            return None  # the board holds another game; this one is set up first
        placement = state.dgtmenu.get_dgt_fen()
        if state.set_position_ack_pending:
            # After a takeback the position is to be set up. If the opponent has moved on and
            # the pieces show that move as well, the board never reported the position itself.
            # PicoChess is told that it was there; the move is announced and taken after that.
            overtaken = (
                state.set_position_ack_ready
                and len(game.moves) == len(state.game.move_stack) + 1
                and game.moves[:-1] == state.game.move_stack
                and game.board.turn == game.color
                and placement == game.board.board_fen()
            )
            return (state.game.board_fen(), len(state.game.move_stack), placement) if overtaken else None
        if not placement or placement == state.game.board_fen():
            return None  # the pieces show the position of the game
        if state.done_computer_fen:
            # the announced move, alone or already followed by the player's answer
            known = placement == state.done_computer_fen or (
                state.flag_premove and placement in state.legal_fens_after_cmove
            )
        else:
            known = not game.finished and state.game.turn == game.color and placement in state.legal_fens
        return (placement, len(state.game.move_stack), state.done_computer_fen) if known else None

    async def lichess_look_at_board(self, game: LichessGame) -> bool:
        """Take a move again that stands on the board and went unnoticed. True: look again soon.

        A DGT board reports a position once, when the pieces have come to rest. If
        PicoChess could not use it at that moment, nothing would happen until a piece
        is touched again, with the clock running at Lichess. That is the case when
        the opponent's move is made on the board before the clock announces it (the
        Lichess app is open as well), or when a move arrives while another one is
        still being taken over.
        """
        seen = self._lichess_unnoticed_move(game)
        if seen is None:
            self._lichess_unnoticed = None
            return False
        now = time.monotonic()
        if self._lichess_unnoticed is None or self._lichess_unnoticed[0] != seen:
            self._lichess_unnoticed = (seen, now, False)
            return True
        _seen, since, taken = self._lichess_unnoticed
        if taken:
            return False  # once is enough; a position PicoChess refuses is left to its own messages
        if now - since < (ANNOUNCED_MOVE_REST if seen[2] else OWN_MOVE_REST):
            return True  # a board report for it may still be on its way through PicoChess
        self._lichess_unnoticed = (seen, since, True)
        logger.info("a move on the board went unnoticed; looking at the board again")
        await Observable.fire(Event.FEN(fen=seen[0]))
        return False

    def lichess_early_move(self, fen: str) -> None:
        """The player's move stood on the board before the opponent's move was taken over.

        PicoChess could not use the position then and waits for the board to report
        it again, which a DGT board does not do. Have it looked at again right away:
        the player's clock is running at Lichess.
        """
        logger.info("taking the early move on the board again")
        self._lichess_early = asyncio.ensure_future(Observable.fire(Event.FEN(fen=fen)))

    async def lichess_clock_changed(self, game: LichessGame) -> bool:
        """Bring the clock up to date with the server. False: not now, ask again."""
        state = self.state
        if state.game_declared or state.interaction_mode != Mode.NORMAL:
            return True
        if state.done_computer_fen or state.set_position_ack_pending:
            # The clock stands while a move or a position waits to be made on the board.
            return False
        if self._lichess_clock_menu_is_open() or self._lichess_text_is_shown():
            return False  # the times would cover the entry that the player is reading, or start late
        _white, _black, running = game.clock_now()
        if running is None and not state.time_control.internal_running():
            return True  # it stands at the server and here
        set_clock_correction(True)
        try:
            await state.stop_clock()
            if state.game_declared or state.done_computer_fen or state.set_position_ack_pending:
                return True  # something happened on the board meanwhile; that code owns the clock now
            _white, _black, running = game.clock_now()
            if running is not None and running == state.game.turn:
                await state.start_clock()
            else:
                await self._lichess_uncover_clock_menu()
        finally:
            set_clock_correction(False)
        return True

    def _lichess_clock_menu_is_open(self) -> bool:
        menu = getattr(self.state, "dgtmenu", None)
        return menu is not None and menu.inside_main_menu()

    async def _lichess_uncover_clock_menu(self) -> None:
        """Show the entry of an open clock menu again after a text or the times covered it.

        The menu stays open underneath, and the next button would act on an entry that
        the player does not see any more.
        """
        if self._lichess_clock_menu_is_open() and not self.state.done_computer_fen:
            await DisplayMsg.show(Message.EXIT_MENU())

    async def lichess_game_finished(self, game: LichessGame) -> None:
        try:
            await self._lichess_take_over_end(game)
        finally:
            self._lichess_ended_game = game.game_id
        if self._lichess_pieces_wait_for_new_game():
            await asyncio.sleep(RESULT_SHOWN_FOR)
            if not self._lichess_clock_menu_is_open():  # else the next search is being chosen there already
                await self._lichess_begin_new_game()

    def _lichess_pieces_wait_for_new_game(self) -> bool:
        """Return whether the pieces show the starting position while PicoChess holds a finished game.

        They were set up before the end was known here, or the player never made the
        first move. A DGT board reports a position once, so nothing would begin a new
        game, and the first move against the engine would be taken for a wrong one.
        """
        menu = getattr(self.state, "dgtmenu", None)
        return (
            getattr(self, "board_type", None) != EBoard.NOEBOARD
            and menu is not None
            and menu.get_dgt_fen() == chess.STARTING_BOARD_FEN
            and bool(self.state.game.move_stack)
        )

    async def _lichess_begin_new_game(self) -> None:
        if self._lichess_pieces_wait_for_new_game():
            await Observable.fire(Event.NEW_GAME(pos960=518))

    async def _lichess_take_over_end(self, game: LichessGame) -> None:
        """Declare the result of the game that is over at the server."""
        state = self.state
        logger.info("lichess game finished: %s", game.status)
        self.lichess_status_changed()
        if state.game_declared:
            return
        generation = state.game_generation
        if game.board.is_game_over():
            # Ended on the board: mate, stalemate or a dead position.
            if not state.game.is_game_over():
                # The opponent's last move is announced and still to be made here; that
                # ends the game. If the player does not make it, the game is closed when
                # the pieces are set up again, the next game begins or Lichess is switched off.
                self._lichess_open_end = game
                return
            if state.game.turn != game.color and not state.done_computer_fen:
                # The player's own move ended it. For an online game user_move()
                # leaves the announcement to the code that talks to the server.
                # The clock may have been started again while the move was on its way.
                await state.stop_clock()
                if generation != state.game_generation:
                    return
                game_end = state.check_game_state()
                if game_end:
                    await self._show_game_end(game_end, generation)  # type: ignore[attr-defined]
            return
        await self.stop_search_and_clock()  # type: ignore[attr-defined]
        if generation != state.game_generation:
            return
        self._clear_pending_engine_move()  # type: ignore[attr-defined]
        # The saved game is the game that was played: add what never reached the
        # board, such as an opponent's move that was announced but not yet made, and
        # leave out an own move that reached the server after the end.
        played = len(state.game.move_stack)
        if game.moves[:played] == state.game.move_stack:
            for move in game.moves[played:]:
                state.game.push(move)
        elif state.game.move_stack[: len(game.moves)] == game.moves:
            for _late in range(played - len(game.moves)):
                state.game.pop()
        if game.status == "outoftime":
            late = game.board.turn if game.winner is None else not game.winner
            flag_falls(self, late, gong=False)  # the clock with hands on the main page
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
        else:
            text_id = NOTICE_TEXT_IDS.get(text)
            # DgtDisplay translates a text that carries a "K20_" text id
            await DisplayMsg.show(Message.SHOW_TEXT(text_string="K20_" + text_id if text_id else text))
        await self._lichess_uncover_clock_menu()

    async def lichess_connected(self) -> None:
        """Take "login..." off the clock, but not the result of a game that ended during an outage."""
        if login_text_is_over():
            await self.lichess_text_over()

    async def lichess_text_over(self) -> None:
        """Take "login...", "seeking" or a challenge off the clock: one that stands keeps its last text."""
        await DisplayMsg.show(Message.EXIT_MENU())

    @staticmethod
    def _lichess_position_before_last_move(board: chess.Board) -> str:
        """The placement of the pieces before the last move of ``board``."""
        before = board.copy()
        before.pop()
        return before.board_fen()

    async def _lichess_close_open_end(self) -> None:
        """Give a game its result that ended at the server by a move not made on the board.

        The opponent mates, the clock shows the move, and the player sets up the
        pieces without making it. Without this the game would be announced and
        saved as aborted, under the names of an engine game.
        """
        game, self._lichess_open_end = self._lichess_open_end, None
        state = self.state
        if game is None or state.game_declared or state.game.is_game_over():
            return
        played = len(state.game.move_stack)
        if self._lichess_board_game != game.game_id or game.moves[:played] != state.game.move_stack:
            return  # the board no longer holds that game
        # Without a pause up to the announcement: a New Game handled meanwhile must find
        # a game that is over, or it would announce and save it as aborted after all.
        self._clear_pending_engine_move()  # type: ignore[attr-defined]
        for move in game.moves[played:]:
            state.game.push(move)
        game_end = state.check_game_state()
        if game_end:
            logger.info("lichess game closed with the moves that were not made on the board")
            await self._show_game_end(game_end, state.game_generation)  # type: ignore[attr-defined]
        await self.stop_search_and_clock()  # type: ignore[attr-defined]
        await asyncio.sleep(0.5)  # the game is saved under its names before they are replaced

    def lichess_status_changed(self) -> None:
        from server import EventHandler  # local import: server imports the main loop's helpers

        status = self.lichess_status()
        if status["state"] != self._lichess_message_state:
            self._lichess_message = ""  # old news: the connection is back, or the game is over
        status["message"] = self._lichess_message or status.get("seek_error", "")
        set_menu_context(status)
        menu = getattr(self.state, "dgtmenu", None)
        if status.get("enabled") and menu is not None:
            menu.focus_lichess()  # the menu button of the clock now opens the Lichess entries
        self.shared.setdefault("system_info", {})
        self.shared["system_info"]["lichess"] = status
        news: dict[str, Any] = {"lichess": status}
        has_board = board_counts(self.shared)
        if self.shared["system_info"].get("has_board", has_board) != has_board:
            # the pages take moves from now on, or not any more
            self.shared["system_info"]["has_board"] = news["has_board"] = has_board
        EventHandler.write_to_clients({"event": "SystemInfo", "msg": news})
