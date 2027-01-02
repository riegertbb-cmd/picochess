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

"""Lichess on the screen, a board that goes and comes, and a session that nobody uses."""

import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import chess

from dgt.api import Event, Message
from dgt.util import EBoard
from lichess import screen as module
from lichess import texts
from lichess.host import BOARD_ACTIONS, LichessHostMixin
from lichess.links import Link
from lichess.screen import (
    BACK,
    BOARD_BACK_FOR,
    BOARD_FITS_FOR,
    BOARD_GONE_FOR,
    BOARD_START_WITHIN,
    IDLE_OFF_AFTER,
    LEFT_ALONE,
    LOST,
    MOVING,
    NO_BOARD_SET,
    NO_BOARD_THERE,
    OFFLINE_AFTER,
    RESUME_WITHIN,
    WAITING,
    differing_squares,
    lichess_board_problem,
    lichess_move_problem,
    lichess_on_screen,
    note_running,
    start_event,
    was_running,
)

ROOT = Path(__file__).parent.parent
PLAYER = "0000000a"


class Session:
    """What the host knows of a session."""

    def __init__(self, running=True, moves="e2e4"):
        self.enabled = self.connected = True
        self.game_in_progress, self.unreachable, self.seeking, self.challenge = running, False, False, None
        self.seek_error = ""
        self.game = types.SimpleNamespace(color=chess.BLACK, finished=not running) if running else None
        self.cancel_seek, self.resign, self.abort = (AsyncMock(return_value="") for _ in range(3))
        self.take_over_anew = Mock()

    def status(self):
        return {"enabled": True, "state": "playing" if self.game_in_progress else "idle"}


class Host(LichessHostMixin):
    """MainLoop as far as this needs it, with a clock that the test turns on."""

    def __init__(self, test, kind=EBoard.DGT, connected=True, running=True, moves="e2e4"):
        board = chess.Board()
        for move in moves.split():
            board.push_uci(move)
        self.pieces = board.board_fen()
        self.board_type = kind
        self.dgtboard = types.SimpleNamespace(connected=connected)
        self.pico_talker = types.SimpleNamespace(eboard_type=kind)
        self.lichess = Session(running)
        self.state = types.SimpleNamespace(
            game=board,
            done_computer_fen=None,
            set_position_ack_pending=False,
            takeback_active=False,
            automatic_takeback=False,
            position_mode=False,
            error_fen="x",
            legal_fens=[],
            last_legal_fens=[],
            stop_fen_timer=Mock(),
            get_variant_board=lambda: None,
            dgtmenu=types.SimpleNamespace(get_dgt_fen=lambda: self.pieces, focus_lichess=Mock(), set_engine_restart=Mock()),
        )
        self.folder = Path(tempfile.mkdtemp())
        test.addCleanup(lambda: [entry.unlink() for entry in self.folder.iterdir()] and None)
        self.shared = {"lichess_links": types.SimpleNamespace(folder=self.folder, playing=PLAYER, get=lambda _id: Link("", ""))}
        self.lichess_status_changed = Mock()
        self.lichess_notice = AsyncMock()
        self._lichess_begin_new_game = AsyncMock()


class ScreenTest(unittest.IsolatedAsyncioTestCase):
    def host(self, *args, **kwargs) -> Host:
        host = Host(self, *args, **kwargs)
        with patch.object(module.asyncio, "create_task", lambda task, name: task.close()):
            host._lichess_start_watching(False)
        return host

    def setUp(self):
        self.current = types.SimpleNamespace(now=1000.0)
        self.shown = AsyncMock()
        self.fired = AsyncMock()
        for target, new in (
            ("lichess.screen.time", types.SimpleNamespace(monotonic=lambda: self.current.now, time=time.time)),
            ("lichess.screen.DisplayMsg.show", self.shown),
            ("lichess.screen.DispatchDgt.fire", AsyncMock()),
            ("lichess.screen.Observable.fire", self.fired),
        ):
            patcher = patch(target, new)
            patcher.start()
            self.addCleanup(patcher.stop)

    async def go(self, host, seconds):
        for _ in range(round(seconds * 2)):
            self.current.now += 0.5
            await host._lichess_look()


class BoardIsGoneTest(ScreenTest):
    async def test_a_loose_contact_asks_nothing(self):
        host = self.host()
        host.dgtboard.connected = False
        await self.go(host, BOARD_GONE_FOR - 1)
        host.dgtboard.connected = True
        await self.go(host, 1)
        host.dgtboard.connected = False
        await self.go(host, BOARD_GONE_FOR - 1)
        self.assertEqual("", host.lichess_board_status()["question"])
        host.lichess_notice.assert_not_awaited()

    async def test_the_player_is_asked_once_and_nothing_else_happens(self):
        host = self.host()
        host.dgtboard.connected = False
        await self.go(host, BOARD_GONE_FOR + 1)
        self.assertEqual(LOST, host.lichess_board_status()["question"])
        await self.go(host, 600)
        self.assertEqual(LOST, host.lichess_board_status()["question"])
        host.lichess_notice.assert_awaited_once_with("no board")
        host.lichess.resign.assert_not_awaited()
        self.assertFalse(lichess_on_screen(host))
        host.dgtboard.connected = True
        await self.go(host, 0.5)
        self.assertEqual("", host.lichess_board_status()["question"])

    async def test_a_board_that_has_been_silent_for_seconds_is_asked_about_at_once(self):
        host = self.host()
        host.dgtboard.connected, host.dgtboard.last_board_message = False, 995.0
        await self.go(host, 0.5)
        self.assertEqual(LOST, host._lichess_question)

    async def test_at_the_start_the_board_gets_its_time(self):
        host = self.host(connected=False)
        await self.go(host, BOARD_START_WITHIN - 1)
        self.assertEqual("", host._lichess_question)
        await self.go(host, 2)
        self.assertEqual(LOST, host._lichess_question)

    async def test_a_search_ends_first(self):
        host = self.host(running=False)
        host.dgtboard.connected, host.lichess.seeking = False, True
        await self.go(host, BOARD_GONE_FOR + 1)
        host.lichess.cancel_seek.assert_awaited_once()
        self.assertEqual(LOST, host._lichess_question)

    async def test_waiting_and_asking_again(self):
        host = self.host()
        host.dgtboard.connected = False
        await self.go(host, 4)
        self.assertEqual("", await host.lichess_board_action("board_wait"))
        await self.go(host, 60)
        self.assertEqual(WAITING, host._lichess_question)
        await host.lichess_board_action("board_ask")
        self.assertEqual(LOST, host._lichess_question)

    async def test_the_connection_made_anew(self):
        host = self.host()
        self.assertFalse(host.lichess_board_status()["anew"])
        host.dgtboard.connect_anew = Mock()
        self.assertTrue(host.lichess_board_status()["anew"])
        await host.lichess_board_action("board_anew")
        host.dgtboard.connect_anew.assert_not_called()  # the board is there
        host.dgtboard.connected = False
        await self.go(host, 4)
        await host.lichess_board_action("board_anew")
        host.dgtboard.connect_anew.assert_called_once_with()
        await self.go(host, 10)
        self.assertEqual((WAITING, False), (host._lichess_question, host._lichess_anew_failed))
        await self.go(host, 4)
        self.assertEqual((LOST, True), (host._lichess_question, host._lichess_anew_failed))


class OnScreenTest(ScreenTest):
    async def lost(self, **kwargs):
        host = self.host(**kwargs)
        host.dgtboard.connected = False
        await self.go(host, 4)
        self.assertEqual("", await host.lichess_board_action("play_screen"))
        return host

    async def test_going_on_without_the_board(self):
        host = await self.lost()
        self.assertTrue(lichess_on_screen(host))
        self.assertFalse(host.lichess_board_status()["there"])
        self.assertEqual((EBoard.NOEBOARD, EBoard.NOEBOARD), (host.board_type, host.pico_talker.eboard_type))
        self.assertEqual("", lichess_move_problem(host))
        self.assertEqual(NO_BOARD_THERE, lichess_board_problem(host))
        self.assertIsNone(host.state.error_fen)
        host.lichess.take_over_anew.assert_not_called()
        for event in (Event.FEN(fen="x"), Event.KEYBOARD_MOVE(move=chess.Move.null())):
            self.assertTrue(await host.lichess_gate_event(event))

    async def test_only_the_player_moves_on_the_screen(self):
        move = Event.REMOTE_MOVE(move=chess.Move.from_uci("e7e5"), fen="")
        at_board = self.host()
        self.assertTrue(await at_board.lichess_gate_event(move))  # the pieces of the board count
        host = await self.lost()
        host.state.game_declared = False
        self.assertFalse(await host.lichess_gate_event(move))
        host.state.done_computer_fen = "x"  # the move of the opponent is still on its way
        self.assertTrue(await host.lichess_gate_event(move))
        host.state.done_computer_fen, host.state.game_declared = None, True
        self.assertTrue(await host.lichess_gate_event(move))
        host.state.game_declared = False
        host.state.game.push_uci("e7e5")  # the opponent is to move
        self.assertTrue(await host.lichess_gate_event(move))
        host.state.game.pop()
        host.lichess.game_in_progress = False
        self.assertTrue(await host.lichess_gate_event(move))

    async def test_a_move_that_waited_for_the_board_is_offered_again(self):
        host = self.host()
        host.dgtboard.connected, host.state.done_computer_fen = False, "x"
        await self.go(host, 4)
        await host.lichess_board_action("play_screen")
        host.lichess.take_over_anew.assert_called_once_with()

    async def test_a_board_that_is_back_already_stays_in_use(self):
        host = self.host()
        await host.lichess_board_action("play_screen")
        self.assertFalse(lichess_on_screen(host))

    async def test_the_board_is_there_again(self):
        host = await self.lost()
        host.pieces = chess.STARTING_BOARD_FEN  # one move behind
        host.dgtboard.connected = True
        await self.go(host, BOARD_BACK_FOR + 1)
        self.assertEqual(BACK, host._lichess_question)
        self.assertTrue(lichess_on_screen(host))  # only asked
        await host.lichess_board_action("stay_screen")
        await self.go(host, 60)
        self.assertEqual("", host._lichess_question)
        # pulled out and plugged in once more: asked once more
        host.dgtboard.connected = False
        await self.go(host, 1)
        host.dgtboard.connected = True
        await self.go(host, 3)
        self.assertEqual(BACK, host._lichess_question)

    async def test_the_change_to_the_board_waits_for_the_pieces(self):
        host = await self.lost()
        host.pieces, host.dgtboard.connected = chess.STARTING_BOARD_FEN, True
        await self.go(host, 3)
        await host.lichess_board_action("play_board")
        self.assertEqual([["e2", "away"], ["e4", "put"]], host.lichess_board_status()["squares"])
        await self.go(host, 30)
        self.assertTrue(lichess_on_screen(host))  # moves are still made there
        self.assertEqual(MOVING, host._lichess_question)
        host.pieces = host.state.game.board_fen()
        await self.go(host, 0.5)
        self.assertTrue(lichess_on_screen(host))  # a hand may only pass by
        # the opponent moves in this moment: again the pieces do not fit
        host.state.game.push_uci("e7e5")
        await self.go(host, 3)
        self.assertTrue(lichess_on_screen(host))
        self.assertEqual([["e5", "put"], ["e7", "away"]], host._lichess_squares)
        host.pieces = host.state.game.board_fen()
        host.lichess.game.color = chess.WHITE
        await self.go(host, BOARD_FITS_FOR + 1)
        self.assertFalse(lichess_on_screen(host))
        self.assertEqual((EBoard.DGT, EBoard.DGT), (host.board_type, host.pico_talker.eboard_type))
        self.assertEqual(("", None), (host._lichess_question, host._lichess_squares))
        self.assertTrue(host.state.legal_fens)  # it is the player's turn
        self.assertIsInstance(self.shown.await_args_list[-1].args[0], Message.PICOTUTOR_MSG)

    async def test_a_move_under_way_holds_the_change_up(self):
        host = await self.lost()
        host.dgtboard.connected = True
        await self.go(host, 3)
        await host.lichess_board_action("play_board")
        host.state.done_computer_fen = "x"
        await self.go(host, 5)
        self.assertTrue(lichess_on_screen(host))
        host.state.done_computer_fen = None
        await self.go(host, 1)
        self.assertFalse(lichess_on_screen(host))

    async def test_the_change_can_be_called_off_and_ends_with_the_cable(self):
        host = await self.lost()
        host.pieces, host.dgtboard.connected = chess.STARTING_BOARD_FEN, True
        await self.go(host, 3)
        await host.lichess_board_action("play_board")
        await host.lichess_board_action("stay_screen")
        await self.go(host, 5)
        self.assertEqual(("", None), (host._lichess_question, host._lichess_squares))
        await host.lichess_board_action("play_board")
        self.assertEqual(MOVING, host._lichess_question)
        host.dgtboard.connected = False
        await self.go(host, 1)
        self.assertEqual(("", None), (host._lichess_question, host._lichess_squares))
        self.assertEqual(NO_BOARD_THERE, await host.lichess_board_action("play_board"))

    async def test_without_a_game_the_change_needs_no_pieces(self):
        host = await self.lost(running=False)
        host.pieces, host.dgtboard.connected = "8/8/8/8/8/8/8/8", True
        await host.lichess_board_action("play_board")
        self.assertFalse(lichess_on_screen(host))
        self.shown.assert_not_awaited()

    async def test_the_game_ends_while_the_pieces_are_set_up(self):
        host = await self.lost()
        host.pieces, host.dgtboard.connected = chess.STARTING_BOARD_FEN, True
        await host.lichess_board_action("play_board")
        host.lichess.game_in_progress, host.lichess.game.finished = False, True
        await self.go(host, 0.5)
        self.assertFalse(lichess_on_screen(host))

    async def test_a_board_that_keeps_its_own_game_cannot_join(self):
        host = await self.lost(kind=EBoard.CITRINE)
        host.dgtboard.connected = True
        await self.go(host, 10)
        self.assertEqual("", host._lichess_question)
        self.assertNotEqual("", await host.lichess_board_action("play_board"))
        host.lichess.game_in_progress = False
        await host.lichess_board_action("play_board")
        self.assertFalse(lichess_on_screen(host))

    async def test_a_sentio_is_told_the_position(self):
        host = await self.lost()
        host.dgtboard.connected, host.dgtboard.expect_position = True, Mock()
        await host.lichess_board_action("play_board")
        self.assertEqual(host.state.game.fen(), host.dgtboard.expect_position.call_args.args[0].fen())

    async def test_leaving_gives_the_board_back(self):
        host = await self.lost()
        host._lichess_leave_screen()
        self.assertEqual((EBoard.DGT, EBoard.DGT), (host.board_type, host.pico_talker.eboard_type))

    async def test_no_board_is_set_at_all(self):
        host = self.host(kind=EBoard.NOEBOARD)
        self.assertEqual(NO_BOARD_SET, lichess_board_problem(host))
        await host._lichess_to_screen()
        await self.go(host, 60)
        self.assertEqual(("", ""), (host._lichess_question, lichess_move_problem(host)))


class AroundItTest(ScreenTest):
    def test_differing_squares(self):
        board = chess.Board()
        self.assertEqual([], differing_squares(board.board_fen(), board.board_fen()))
        board.push_uci("e2e4")
        board.push_uci("d7d5")
        before = board.board_fen()
        board.push_uci("e4d5")
        # the black pawn on d5 has to go before the white one can come
        self.assertEqual([["e4", "away"], ["d5", "away"]], differing_squares(before, board.board_fen()))

    async def test_a_lost_connection_is_shown_after_a_moment(self):
        host = self.host()
        host.lichess.unreachable = True
        await self.go(host, 1)
        self.assertFalse(host.lichess_board_status()["offline"])
        await self.go(host, OFFLINE_AFTER)
        self.assertTrue(host.lichess_board_status()["offline"])
        host.lichess.unreachable = False
        await self.go(host, 0.5)
        self.assertFalse(host.lichess_board_status()["offline"])

    async def test_nobody_plays_for_half_an_hour(self):
        for busy in ("game_in_progress", "seeking", "challenge", ""):
            self.fired.reset_mock()
            host = self.host(running=False)
            if busy:
                setattr(host.lichess, busy, True)
            await self.go(host, IDLE_OFF_AFTER + 5)
            if host._lichess_off_task is not None:
                await host._lichess_off_task
            self.assertEqual(0 if busy else 1, self.fired.await_count, busy)
        event = self.fired.await_args.args[0]
        self.assertEqual(("off", LEFT_ALONE), (event.action, event.why))

    async def test_the_running_game_is_noted_for_a_restart(self):
        host = self.host()
        await self.go(host, 1)
        self.assertEqual((PLAYER, False), was_running(host.folder))
        host.dgtboard.connected = False
        await self.go(host, 4)
        await host.lichess_board_action("play_screen")
        await self.go(host, 1)
        self.assertEqual((PLAYER, True), was_running(host.folder))
        await host._lichess_stop_watching(forget=False)  # PicoChess ends
        event = start_event(host, False)
        self.assertEqual((PLAYER, True, True, True), (event.player, event.screen, event.resume, event.at_start))
        self.assertFalse(start_event(host, True).resume)  # switched on by the settings: it stays on
        host.lichess.game_in_progress = False
        host._lichess_running_noted = (PLAYER, True)
        await self.go(host, 1)
        self.assertEqual(("", False), was_running(host.folder))
        self.assertIsNone(start_event(host, False))
        self.assertEqual("", start_event(host, True).player)

    def test_an_old_or_broken_note_is_ignored(self):
        host = Host(self)
        note_running(host.folder, PLAYER, False)
        with patch("lichess.screen.time.time", lambda: 4e9):
            self.assertEqual(("", False), was_running(host.folder))
        for broken in (b"", b"[]", b"{}", b'{"player": "a"}', b"\xff\xfe", b'{"at": "x", "player": 1}'):
            (host.folder / "running").write_bytes(broken)
            self.assertEqual(("", False), was_running(host.folder), broken)
        note_running(host.folder, PLAYER, False)
        host.shared["lichess_links"].get = lambda _player: None  # the account was removed
        self.assertIsNone(start_event(host, False))

    async def test_the_game_was_over_before_the_restart(self):
        host = self.host(running=False)
        host._lichess_resume_until = self.current.now + RESUME_WITHIN
        host.lichess.connected = False
        await self.go(host, 60)  # nothing is known without a connection
        self.fired.assert_not_awaited()
        host.lichess.connected = True
        await self.go(host, RESUME_WITHIN + 1)
        await host._lichess_off_task
        event = self.fired.await_args.args[0]
        self.assertEqual(("off", "", True), (event.action, event.why, event.resume))
        # The engine answers a move that was made meanwhile
        host.lichess_disable = AsyncMock(return_value="")
        for moves, its_turn, answers in ((True, True, 1), (True, False, 0), (False, False, 0)):
            host.state.is_not_user_turn = lambda its_turn=its_turn: its_turn
            if not moves:
                host.state.game.clear_stack()
            with patch("lichess.host.Observable.fire", AsyncMock()) as fire:
                await host.lichess_handle_action(event)
                self.assertEqual(answers, fire.await_count)

    async def test_whoever_switches_it_on_after_a_restart_wants_it_to_stay(self):
        for at_start, stays in ((True, False), (False, True)):
            host = self.host(running=False)
            host._lichess_resume_until = self.current.now + RESUME_WITHIN
            host.lichess_enable = AsyncMock(return_value="")
            await host.lichess_handle_action(Event.LICHESS(action="on", at_start=at_start))
            self.assertEqual(stays, host._lichess_resume_until is None)

    async def test_the_clock_has_to_ask_twice_to_switch_off(self):
        host = self.host()
        with patch("lichess.host.DisplayMsg.show", AsyncMock()):
            self.assertTrue(await host.lichess_gate_event(Event.SHUTDOWN(dev="menu")))
            host.lichess_notice.assert_awaited_once_with("game on")
            host.state.dgtmenu.set_engine_restart.assert_called_once_with(False)  # or no button would do anything
            self.current.now += 5
            self.assertFalse(host.lichess_refuses_end(Event.SHUTDOWN(dev="menu")))
        self.current.now += 60
        self.assertTrue(host.lichess_refuses_end(Event.REBOOT(dev="menu")))
        self.assertFalse(self.host().lichess_refuses_end(Event.SHUTDOWN(dev="web")))  # the page has asked
        self.assertFalse(self.host(running=False).lichess_refuses_end(Event.SHUTDOWN(dev="menu")))

    async def test_leaving_in_the_middle_of_a_game(self):
        for how, error in (("resign", ""), ("abort", ""), ("abort", "too late"), ("", "")):
            host = self.host()
            host.lichess_disable = AsyncMock(return_value="")

            async def end(host=host, error=error):
                host.lichess.game_in_progress = bool(error)
                return error

            host.lichess.resign, host.lichess.abort = AsyncMock(side_effect=end), AsyncMock(side_effect=end)
            self.assertEqual(error, await host.lichess_leave(how))
            self.assertEqual(int(how == "resign"), host.lichess.resign.await_count)
            self.assertEqual(int(how == "abort"), host.lichess.abort.await_count)
            self.assertEqual(0 if error else 1, host.lichess_disable.await_count)

    async def test_every_answer_reaches_the_board_part(self):
        for action in BOARD_ACTIONS:
            host = self.host()
            host.lichess_board_action = AsyncMock(return_value="")
            await host.lichess_handle_action(Event.LICHESS(action=action))
            host.lichess_board_action.assert_awaited_once_with(action)

    def test_positions_are_only_noted_on_the_screen(self):
        self.addCleanup(texts.set_menu_context, {})
        display = types.SimpleNamespace(dgtmenu=Mock(), have_seen_a_fen=False)
        display.dgtmenu.inside_updt_menu.return_value = False
        display.dgtmenu.get_flip_board.return_value = True
        board = chess.Board()
        message = Message.DGT_FEN(fen=board.transform(chess.flip_vertical).board_fen(), raw=True)
        texts.set_menu_context({"enabled": True, "state": "playing", "screen": False})
        self.assertFalse(texts.take_position(message, display))
        texts.set_menu_context({"enabled": True, "state": "playing", "screen": True})
        self.assertTrue(texts.take_position(message, display))
        self.assertTrue(display.have_seen_a_fen)
        display.dgtmenu.set_dgt_fen.assert_called_once()
        self.assertFalse(texts.take_position(Message.EXIT_MENU(), display))


class HooksTest(unittest.TestCase):
    """The places in the files of the original program. If one is missing after a merge, put it back."""

    def test_hooks(self):
        for name, hook in (
            ("picochess.py", "lichess_start_event(my_main,"),
            ("dgt/display.py", "if lichess_take_position(message, self):"),
            ("dgt/display.py", "or lichess_is_on()  # fork"),
            ("dgt/board.py", "def connect_anew(self):"),
            ("server.py", 'self.shared["system_info"]["has_board"] = board_counts(self.shared)'),
        ):
            self.assertIn(hook, (ROOT / name).read_text(encoding="utf-8"), name)


if __name__ == "__main__":
    unittest.main()
