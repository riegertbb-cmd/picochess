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

"""Playing against the engine on the screen although an electronic board is set (screenplay.py)."""

import re
import shutil
import subprocess
import types
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import chess

import screenplay as module
from dgt.api import Event, Message
from dgt.util import EBoard, Mode, PlayMode
from lichess.screen import ANEW_WITHIN, BACK, BOARD_BACK_FOR, BOARD_FITS_FOR, BOARD_GONE_FOR, LOST, MOVING, WAITING
from screenplay import ScreenPlay, board_counts, on_engine_screen, player_is_below, set_board
from web.menu_translate import get_menu_catalog

ROOT = Path(__file__).parent.parent
LANGUAGES = ("en", "de", "nl", "fr", "es", "it")


class Main:
    """MainLoop as far as this needs it. ``connected`` is the cable, ``pieces`` what stands on the board."""

    def __init__(self, kind=EBoard.DGT, connected=False, moves="e2e4 e7e5"):
        board = chess.Board()
        for move in moves.split():
            board.push_uci(move)
        self.pieces = board.board_fen()
        self.flipped = False
        self.board_type = kind
        self.dgtboard = types.SimpleNamespace(connected=connected, connect_anew=Mock())
        self.pico_talker = types.SimpleNamespace(eboard_type=kind)
        self.lichess = self.appboard = None
        self.shared = {"system_info": {"has_board": kind != EBoard.NOEBOARD}}
        self.non_main_tasks = set()
        self.online_mode = self.pgn_mode = lambda: False
        self._clear_set_position_ack = Mock()
        self.reset_setpieces_window_switch = Mock()
        self._finish_position_checkpoint_restore = AsyncMock()
        self.running = False  # the clock
        self.state = types.SimpleNamespace(
            game=board,
            game_generation=1,
            game_started=bool(moves),
            game_declared=False,
            interaction_mode=Mode.NORMAL,
            play_mode=PlayMode.USER_WHITE,
            black_wish=None,
            done_computer_fen=None,
            set_position_ack_pending=False,
            position_checkpoint_restore_pending=False,
            takeback_active=True,
            automatic_takeback=False,
            position_mode=True,
            delay_fen_error=0,
            clock_paused_by_board_loss=False,
            error_fen="x",
            legal_fens=[],
            last_legal_fens=[1],
            stop_fen_timer=Mock(),
            is_not_user_turn=lambda: self.state.game.turn != chess.WHITE,
            get_variant_board=lambda: None,
            get_board_fen=lambda: self.state.game.board_fen(),
            start_clock=AsyncMock(side_effect=lambda: setattr(self, "running", True)),
            stop_clock=AsyncMock(side_effect=lambda: setattr(self, "running", False)),
            time_control=types.SimpleNamespace(internal_running=lambda: self.running),
            dgtmenu=types.SimpleNamespace(
                get_dgt_fen=lambda: self.pieces,
                set_dgt_fen=lambda fen: setattr(self, "pieces", fen),
                get_flip_board=lambda: self.flipped,
                set_position_reverse_flipboard=lambda flip, _side: setattr(self, "flipped", flip),
            ),
        )

    async def process_fen(self, fen, state, _flag):
        """Make the announced move of the engine."""
        for move in state.game.legal_moves:
            after = state.game.copy()
            after.push(move)
            if after.board_fen() == fen:
                state.game.push(move)
                state.done_computer_fen = None
                return


class ScreenTest(unittest.IsolatedAsyncioTestCase):
    """Gives each test a page that is open, and notes what is sent to the main loop, the clock and the pages."""

    def setUp(self):
        self.now, self.fired, self.shown, self.told = 1000.0, [], [], []
        self.clients = {object()}
        kind = [EBoard.DGT]

        async def note(into, what):
            into.append(what)

        for target, value in (
            ("screenplay.Observable.fire", lambda event: note(self.fired, event)),
            ("screenplay.DispatchDgt.fire", lambda what: note(self.shown, what)),
            ("screenplay.DisplayMsg.show", lambda what: note(self.shown, what)),
            ("screenplay.time", types.SimpleNamespace(monotonic=lambda: self.now)),
            ("screenplay.ModeInfo.get_eboard_type", lambda: kind[0]),
            ("screenplay.ModeInfo.get_game_ending", lambda: "*"),
            ("gamekeys.give_black", AsyncMock()),
            ("server.EventHandler.clients", self.clients),
            ("server.EventHandler.write_to_clients", self.told.append),
        ):
            patcher = patch(target, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.kind = kind
        self.addCleanup(setattr, module, "_host", None)

    def make(self, seen=True, **how):
        self.main = Main(**how)
        self.kind[0] = self.main.board_type
        self.play = module._host = ScreenPlay(self.main)
        self.play._seen = seen
        return self.play

    async def wait(self, seconds):
        """Look as often as the program does."""
        until = self.now + seconds
        while self.now < until:
            self.now = min(until, self.now + 0.5)
            await self.play.look(self.now)

    @property
    def status(self):
        return self.play.status()


class WithoutBoardTest(ScreenTest):
    """A move of a page must never stay without an answer: the page asks when the status says ``missing``."""

    async def test_a_page_has_to_ask_when_no_board_is_there(self):
        self.make(seen=False, moves="")
        await self.wait(60)
        self.assertTrue(self.status["missing"])
        self.assertEqual(self.status["question"], "")  # nobody has done anything, so nobody is asked
        self.assertTrue(board_counts(self.main.shared))  # and nobody has chosen the screen

    async def test_with_a_board_nothing_changes(self):
        self.make(connected=True)
        await self.wait(20)
        self.assertEqual((self.status["missing"], self.status["question"]), (False, ""))
        self.assertEqual(await self.play.command("on"), module.BOARD_IS_THERE)
        self.assertEqual(self.main.board_type, EBoard.DGT)
        self.assertTrue(self.main.shared["system_info"]["has_board"])

    async def test_an_installation_without_a_board(self):
        self.make(kind=EBoard.NOEBOARD)
        await self.wait(20)
        self.assertEqual((self.status["missing"], self.status["question"]), (False, ""))
        self.assertFalse(board_counts(self.main.shared))  # the pages take moves as ever
        self.assertEqual(await self.play.command("on"), module.NOT_NOW)

    async def test_playing_on_the_screen(self):
        self.make(moves="")
        self.assertEqual(await self.play.command("on"), "")
        self.assertEqual((self.main.board_type, set_board(self.main)), (EBoard.NOEBOARD, EBoard.DGT))
        self.assertEqual(self.main.pico_talker.eboard_type, EBoard.NOEBOARD)
        self.assertTrue(on_engine_screen(self.main) and self.status["on"] and not self.status["missing"])
        self.assertIs(self.main.shared["system_info"]["has_board"], False)
        self.assertIn({"event": "SystemInfo", "msg": {"screen_play": self.status, "has_board": False}}, self.told)
        self.assertIn(Message.EXIT_MENU, [type(what) for what in self.shown])  # "no board" goes off the clock
        self.assertEqual(await self.play.command("on"), "")  # a second page that had asked as well

    async def test_nothing_waits_for_the_board_any_more(self):
        self.make()
        await self.play.command("on")
        state = self.main.state
        self.assertFalse(state.position_mode or state.takeback_active or state.error_fen)
        self.main._clear_set_position_ack.assert_called_once()
        state.stop_fen_timer.assert_called_once()

    async def test_others_have_the_board(self):
        for what in ("lichess", "appboard"):
            self.make()
            setattr(self.main, what, object())
            await self.wait(20)
            self.assertEqual((self.status["missing"], self.status["question"]), (False, ""), what)
            self.assertEqual(await self.play.command("on"), module.NOT_NOW, what)
            for action in ("ask", "wait", "anew"):
                self.assertEqual(await self.play.command(action), module.NOT_NOW, what)
            self.assertEqual(self.status["question"], "", what)
            self.main.dgtboard.connect_anew.assert_not_called()
        self.make()
        with patch("screenplay.trainer_on", lambda _main: True):
            self.assertEqual(await self.play.command("on"), module.NOT_NOW)

    async def test_lichess_takes_the_screen(self):
        self.make()
        await self.play.command("on")
        module.leave_screen(self.main)
        self.assertTrue(self.main.shared["system_info"]["screen_play"]["missing"])
        self.main.lichess, self.main._lichess_board_kind, self.main.board_type = object(), EBoard.DGT, EBoard.NOEBOARD
        await self.wait(1)
        self.assertFalse(self.main.shared["system_info"]["screen_play"]["missing"])  # the pages are told

    async def test_only_against_the_engine(self):
        for mode in (Mode.ANALYSIS, Mode.KIBITZ, Mode.PONDER, Mode.REMOTE, Mode.OBSERVE):
            self.make()
            self.main.state.interaction_mode = mode
            await self.wait(10)
            self.assertEqual((self.status["missing"], self.status["question"]), (False, ""), mode)


class PulledOutTest(ScreenTest):
    async def test_a_loose_contact_asks_nothing(self):
        self.make(connected=True)
        await self.wait(1)
        self.main.dgtboard.connected = False
        await self.wait(BOARD_GONE_FOR - 0.5)
        self.main.dgtboard.connected = True
        await self.wait(5)
        self.assertEqual(self.status["question"], "")

    async def test_asked_once_and_the_choice_is_kept(self):
        self.make(connected=True)
        await self.wait(1)
        self.main.dgtboard.connected = False
        await self.wait(BOARD_GONE_FOR + 1)
        self.assertEqual(self.status["question"], LOST)
        await self.play.command("wait")
        await self.wait(60)
        self.assertEqual(self.status["question"], WAITING)  # a strip, no dialog
        await self.play.command("ask")
        self.assertEqual(self.status["question"], LOST)
        self.main.dgtboard.connected = True
        await self.wait(1)
        self.assertEqual(self.status["question"], "")
        self.assertEqual(self.main.board_type, EBoard.DGT)

    async def test_without_a_game_nobody_is_asked(self):
        self.make(connected=True, moves="")
        await self.wait(1)
        self.main.dgtboard.connected = False
        await self.wait(30)
        self.assertEqual(self.status["question"], "")
        self.assertTrue(self.status["missing"])  # but before a move or a new game

    async def test_the_announced_move_is_made(self):
        self.make(moves="e2e4")
        after = chess.Board()
        after.push_uci("e2e4")
        after.push_uci("g8f6")
        self.main.state.done_computer_fen = after.board_fen()
        await self.wait(3)
        self.assertEqual(len(self.main.state.game.move_stack), 1)  # it waits for hands as long as the board counts
        await self.play.command("on")
        self.assertEqual(self.main.state.game.board_fen(), after.board_fen())
        self.main.state.start_clock.assert_not_awaited()  # the move has started it

    async def test_a_move_that_is_announced_just_then(self):
        self.make(moves="e2e4")
        await self.play.command("on")
        self.main.state.done_computer_fen = "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR"
        await self.play.look(self.now)
        self.assertEqual(len(self.main.state.game.move_stack), 1)  # the main loop makes it half a second later
        await self.wait(module.MOVE_WAITS + 1)
        self.assertEqual(len(self.main.state.game.move_stack), 2)

    async def test_the_clock_goes_on(self):
        self.make()
        self.main.state.clock_paused_by_board_loss = True
        await self.play.command("on")
        self.main.state.start_clock.assert_awaited_once()

    async def test_a_clock_that_the_player_has_stopped_stays_so(self):
        self.make()
        await self.play.command("on")
        self.main.state.start_clock.assert_not_awaited()

    async def test_connecting_anew(self):
        self.make(moves="")
        await self.play.command("anew")
        self.main.dgtboard.connect_anew.assert_called_once()
        await self.wait(ANEW_WITHIN - 1)
        self.assertEqual(self.status["question"], WAITING)
        await self.wait(2)
        self.assertEqual((self.status["question"], self.status["anew_failed"]), (LOST, True))
        await self.play.command("wait")
        self.assertFalse(self.status["anew_failed"])

    async def test_a_restart_gives_the_screen_up(self):
        self.make()
        await self.play.command("on")
        self.make()  # nothing is kept in a file
        self.assertEqual(self.main.board_type, EBoard.DGT)


class BackToTheBoardTest(ScreenTest):
    async def on_screen(self, **how):
        self.make(**how)
        self.assertEqual(await self.play.command("on"), "")
        self.main.dgtboard.connected = True
        self.fired.clear()

    async def test_the_board_is_there_again(self):
        await self.on_screen()
        await self.wait(BOARD_BACK_FOR + 1)
        self.assertEqual(self.status["question"], BACK)
        self.assertEqual(self.main.board_type, EBoard.NOEBOARD)  # nothing by itself
        await self.play.command("stay")
        await self.wait(30)
        self.assertEqual(self.status["question"], "")
        self.main.dgtboard.connected = False
        await self.wait(1)
        self.main.dgtboard.connected = True
        await self.wait(BOARD_BACK_FOR + 1)
        self.assertEqual(self.status["question"], BACK)  # asked once more for each time

    async def test_the_change_waits_for_the_pieces(self):
        await self.on_screen()
        self.main.pieces, self.main.running = chess.STARTING_BOARD_FEN, True
        self.assertEqual(await self.play.command("board"), "")
        self.assertEqual(self.status["question"], MOVING)
        self.assertEqual(self.status["squares"], [["e2", "away"], ["e4", "put"], ["e5", "put"], ["e7", "away"]])
        self.assertTrue(module.board_is_awaited(self.main))
        self.assertFalse(self.main.running)  # setting up costs no time
        await self.wait(20)
        self.assertEqual(self.main.board_type, EBoard.NOEBOARD)
        self.main.pieces = self.main.state.game.board_fen()
        await self.wait(BOARD_FITS_FOR + 1)
        self.assertEqual((self.main.board_type, on_engine_screen(self.main)), (EBoard.DGT, False))
        self.assertTrue(self.main.running)
        self.assertEqual(self.fired, [])  # no new game and no move
        self.assertTrue(self.main.state.legal_fens)

    async def test_called_off_or_the_cable_comes_out(self):
        for ending in ("stay", "cable"):
            await self.on_screen()
            self.main.pieces, self.main.running = chess.STARTING_BOARD_FEN, True
            await self.play.command("board")
            if ending == "stay":
                await self.play.command("stay")
            else:
                self.main.dgtboard.connected = False
                await self.wait(1)
            self.assertEqual((self.status["question"], self.status["squares"]), ("", None), ending)
            self.assertTrue(self.main.running and self.status["on"], ending)

    async def test_a_board_that_stands_the_other_way_round(self):
        await self.on_screen()
        self.main.pieces = self.main.pieces[::-1]
        await self.play.command("board")
        self.assertEqual((self.status["squares"], self.main.flipped), ([], True))

    async def test_without_a_game_at_once(self):
        await self.on_screen(moves="")
        self.assertEqual(await self.play.command("board"), "")
        self.assertEqual(self.main.board_type, EBoard.DGT)
        self.assertEqual(self.fired, [])

    async def test_a_board_that_is_not_there(self):
        await self.on_screen()
        self.main.dgtboard.connected = False
        self.assertEqual(await self.play.command("board"), module.NOT_THERE)

    async def test_a_board_that_keeps_its_own_game(self):
        await self.on_screen(kind=EBoard.CITRINE)
        await self.wait(BOARD_BACK_FOR + 2)
        self.assertEqual(self.status["question"], "")
        self.assertEqual(await self.play.command("board"), module.CANNOT_JOIN)

    async def test_hands_on_the_board_and_no_page_to_ask(self):
        await self.on_screen(moves="")
        self.clients.clear()
        self.now += module.NO_PAGE_FOR + 1
        await self.play.look(self.now)
        self.assertTrue(self.status["on"])  # nobody has touched it
        display = types.SimpleNamespace(
            dgtmenu=types.SimpleNamespace(inside_updt_menu=lambda: False, set_dgt_fen=Mock(), get_flip_board=lambda: False)
        )
        moved = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR"
        self.assertTrue(self.play.takes_message(Message.DGT_FEN(fen=moved, raw=True), display))
        self.main.pieces = moved
        await self.play.look(self.now)
        self.assertFalse(self.status["on"])
        self.assertEqual([event.fen for event in self.fired], [moved])  # and the move counts

    async def test_lichess_or_the_trainer_begin(self):
        await self.on_screen()
        module.leave_screen(self.main)
        self.assertEqual((self.main.board_type, self.status["on"]), (EBoard.DGT, False))
        self.make()
        await self.play.command("on")
        module.leave_screen(self.main, only_for_board=True)  # the trainer can do without a board
        self.assertTrue(self.status["on"])


class WhatTheBoardSaysTest(ScreenTest):
    async def test_the_board_moves_nothing_while_the_screen_counts(self):
        self.make()
        display = types.SimpleNamespace(
            dgtmenu=types.SimpleNamespace(inside_updt_menu=lambda: False, set_dgt_fen=Mock(), get_flip_board=lambda: False)
        )
        board = Message.DGT_FEN(fen=chess.STARTING_BOARD_FEN, raw=True)
        self.assertFalse(module.screen_take_message(board, display))
        await self.play.command("on")
        self.assertTrue(module.screen_take_message(board, display))
        display.dgtmenu.set_dgt_fen.assert_called_once_with(chess.STARTING_BOARD_FEN)  # only noted
        self.assertFalse(module.screen_take_message(Message.DGT_FEN(fen=chess.STARTING_BOARD_FEN, raw=False), display))
        self.assertFalse(module.screen_take_message(Message.EXIT_MENU(), display))

    async def test_a_board_that_sends_commands(self):
        self.make(kind=EBoard.OSA)
        move = Event.KEYBOARD_MOVE(move=chess.Move.from_uci("e2e4"))
        self.main._screen_board_kind = EBoard.OSA
        self.assertTrue(module.screen_take_event(self.main, move))
        self.assertTrue(module.screen_take_event(self.main, Event.NEW_GAME(pos960=518)))
        self.assertFalse(module.screen_take_event(self.main, Event.NEW_GAME(pos960=518, player="")))  # of a page
        self.assertFalse(module.screen_take_event(self.main, Event.REMOTE_MOVE(move=move.move, fen="")))

    async def test_nobody_moves_for_the_engine(self):
        def moved(uci):
            move = chess.Move(chess.parse_square(uci[:2]), chess.parse_square(uci[2:]))
            return module.screen_take_event(self.main, Event.REMOTE_MOVE(move=move, fen=""))

        for kind in (EBoard.DGT, EBoard.NOEBOARD):
            self.make(kind=kind, moves="e2e4")
            if kind == EBoard.DGT:
                self.assertFalse(moved("a7a6"), "the board counts, and the main loop refuses it")
                await self.play.command("on")
            self.assertTrue(moved("a7a6"), kind)
            self.assertFalse(moved("a7a7"), "a tap on a square is no move")
            self.main.state.interaction_mode = Mode.ANALYSIS
            self.assertFalse(moved("a7a6"), "both sides are moved by hand there")
            self.main.state.interaction_mode = Mode.NORMAL
            self.main.online_mode = lambda: True
            self.assertFalse(moved("a7a6"), "Lichess decides for itself")
            self.main.online_mode = lambda: False
            self.main.state.game.push_uci("a7a6")
            self.assertFalse(moved("d2d4"), "the turn of the player")
            self.main.shared["system_info"]["black_comes"] = True
            self.assertTrue(moved("d2d4"), "the player gets Black in a moment")

    async def test_an_error_does_not_end_picochess(self):
        play = self.make()
        rounds = []

        async def look(_now):
            rounds.append(1)
            if len(rounds) == 3:
                raise KeyboardInterrupt
            raise ValueError

        with patch.object(play, "look", look), patch("screenplay.LOOK_EVERY", 0), patch("screenplay.logger") as log:
            with self.assertRaises(KeyboardInterrupt):
                await play.run()
        log.exception.assert_called_once()


class PageTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_the_script(self):
        run = subprocess.run(
            ["node", str(ROOT / "tests/screen_play_test.js"), str(ROOT / "web/picoweb/static/js/screen-play.js")],
            capture_output=True, text=True, timeout=60,
        )
        self.assertEqual((0, ""), (run.returncode, run.stderr))


class WordsTest(unittest.TestCase):
    def test_every_reason_and_every_word_of_the_script(self):
        script = (ROOT / "web/picoweb/static/js/screen-play.js").read_text(encoding="utf-8")
        keys = set(re.findall(r"t\('([a-z_.]*[a-z])'", script))
        keys |= {"screen." + reason for reason in (module.BOARD_IS_THERE, module.NOT_NOW, module.CANNOT_JOIN, module.NOT_THERE)}
        keys |= {"display.below", "display.below_own", "display.below_white"}
        self.assertGreater(len(keys), 15)
        english = get_menu_catalog("en")
        for language in LANGUAGES:
            catalog = get_menu_catalog(language)
            self.assertEqual([key for key in keys if not catalog.get(key)], [], language)
            if language != "en":
                self.assertEqual([key for key in keys if key.startswith("screen.") and catalog[key] == english[key]], [], language)

    def test_the_script_knows_no_other_commands(self):
        script = (ROOT / "web/picoweb/static/js/screen-play.js").read_text(encoding="utf-8")
        self.assertEqual(set(re.findall(r"send\('([a-z]+)'", script)) - set(module.ACTIONS), set())


class PlayerBelowTest(unittest.TestCase):
    def test_only_a_clear_no(self):
        for value in (True, "true", "True", "", None, "yes", "nonsense"):
            self.assertTrue(player_is_below(value), value)
        for value in (False, "false", "False", " no ", "off", "0"):
            self.assertFalse(player_is_below(value), value)

    def test_the_setting_is_offered_everywhere(self):
        for path in ROOT.glob("picochess.ini.example*"):
            self.assertIn("#player-below = True", path.read_text(encoding="utf-8"), path.name)
        for language in ("de", "es", "fr", "it", "nl"):
            text = (ROOT / f"web/settings_help/{language}.txt").read_text(encoding="utf-8")
            self.assertIn("player-below", text, language)


class HooksTest(unittest.TestCase):
    """The places in the other files. If one is missing after a merge, put it back."""

    def test_hooks(self):
        for name, hook in (
            ("picochess.py", "install_screen_play(my_main)"),
            ("picochess.py", 'shared["system_info"]["player_below"] = player_is_below(args.player_below)'),
            ("mainloop.py", "if screen_take_event(self, event):"),
            ("mainloop.py", "await start_whites_clock(self, event, wanted_generation)"),
            ("mainloop.py", "if move_generation != self.state.game_generation or not self.state.done_computer_fen:"),
            ("mainloop.py", "while self.board_type != dgt.util.EBoard.NOEBOARD and not board_connected():"),
            ("dgt/display.py", "if screen_take_message(message, self):"),
            ("dgt/display.py", "or screen_is_on()"),
            ("server.py", 'elif action == "screen_play":'),
            ("server.py", 'self.shared["system_info"]["has_board"] = board_counts(self.shared)'),
            ("server.py", 'below_entry = entries_by_key.get("player-below")'),
            ("lichess/host.py", "leave_screen(self)"),
            ("twoplayers/host.py", "leave_screen(self.main)"),
            ("trainer/host.py", "leave_screen(self.main, only_for_board=True)"),
            ("appboard/host.py", "leave_screen(self, only_for_board=True)"),
            ("web/picoweb/static/js/app.js", "await window.PicoScreenPlay.settleMove("),
            ("web/picoweb/static/js/app.js", "window.PicoScreenPlay.checkMove();"),
            ("web/picoweb/static/js/app.js", "window.PicoScreenPlay.refresh();"),
            ("web/picoweb/templates/clock.html", "/static/js/screen-play.js?v="),
            ("web/picoweb/templates/clock.html", "window.PicoScreenPlay.setWords(menuCatalog);"),
            ("web/picoweb/templates/clock.html", "key:'player-below'"),
        ):
            self.assertIn(hook, (ROOT / name).read_text(encoding="utf-8"), name)


if __name__ == "__main__":
    unittest.main()
