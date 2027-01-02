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

"""The keys of the main page that begin and end a game: the page, the answer of the engine, the player's colour."""

import asyncio
import contextlib
import re
import shutil
import subprocess
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import chess
from chess.engine import Cp, Mate, PovScore

import gamekeys
from dgt.api import Event, Message
from dgt.translate import DgtTranslate
from dgt.util import EBoard, GameResult, Mode, PlayMode
from gamekeys import BlackWish, Opinion, give_black, handle_draw_offer, note_new_game, note_opinion, start_whites_clock, takes_draw
from picostate import PicochessState
from pgn import ModeInfo
from server import ChannelHandler, WebDisplay
from web.game_texts import CLOCK_TEXTS, DRAW_REFUSED_TEXT_ID, GAME_TEXTS
from web.menu_translate import ENGLISH, SUPPORTED_LANGUAGES, get_menu_catalog

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = (ROOT / "web/picoweb/static/js/game-keys.js").read_text(encoding="utf-8")
PAGE = (ROOT / "web/picoweb/templates/clock.html").read_text(encoding="utf-8")


def make_main(**more) -> SimpleNamespace:
    """The parts of the main loop that gamekeys.py looks at."""
    state = SimpleNamespace(
        game=chess.Board(),
        game_generation=1,
        game_declared=False,
        game_started=True,
        play_mode=PlayMode.USER_WHITE,
        interaction_mode=Mode.NORMAL,
        black_wish=None,
        engine_opinion=None,
        dgtmenu=Mock(),
    )
    state.dgtmenu.get_dgt_fen.return_value = chess.STARTING_BOARD_FEN
    main = SimpleNamespace(
        state=state, board_type=EBoard.DGT, online_mode=lambda: False, pgn_mode=lambda: False,
        lichess_handle_drawresign=AsyncMock(), lichess=None, shared={},
    )
    for name, value in more.items():
        setattr(state if hasattr(state, name) else main, name, value)
    return main


def board_after(plies: int) -> chess.Board:
    board = chess.Board()
    for number in range(plies):
        board.push_uci(("g1f3", "g8f6", "f3g1", "f6g8")[number % 4])
    return board


class PageTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_the_script(self):
        run = subprocess.run(
            ["node", str(ROOT / "tests/game_keys_test.js"), str(ROOT / "web/picoweb/static/js/game-keys.js")],
            capture_output=True, text=True, timeout=60,
        )
        self.assertEqual((0, ""), (run.returncode, run.stderr))

    def test_every_language_has_every_word_and_none_is_left_over(self):
        self.assertEqual(set(SUPPORTED_LANGUAGES), set(GAME_TEXTS))
        for language, texts in GAME_TEXTS.items():
            self.assertEqual(set(GAME_TEXTS["en"]), set(texts), language)
            self.assertTrue(all(text.strip() for text in texts.values()), language)
        used = set(re.findall(r"'((?:play|game|common|tile|system)\.\w+)'", SCRIPT)) | set(re.findall(r'data-gk="([\w.]+)"', PAGE))
        self.assertEqual(set(), used - set(ENGLISH))
        self.assertEqual(set(), {key for key in GAME_TEXTS["en"] if key.startswith("play.")} - used)
        self.assertEqual("Remis anbieten", get_menu_catalog("de")["play.offer_draw"])

    def test_the_words_of_the_menu_are_translated(self):
        for word in ("Offer Draw", "Set Result", "Resign", "New Game", "Retro Computers", "Sound"):
            self.assertIn(f"{word}'", PAGE, word)

    def test_the_clock_has_the_answer_in_every_length(self):
        for form in CLOCK_TEXTS:
            for text, length in zip(form[1:], (11, 8, 6)):
                self.assertLessEqual(len(text), length, text)
                self.assertTrue(text.isascii(), text)
        for language, words in (("en", "Draw declined"), ("de", "Remis abgelehnt"), ("fr", "Nulle refusée")):
            translate = DgtTranslate("none", 0, language, "test")
            self.assertEqual(words, translate.text(DRAW_REFUSED_TEXT_ID).web_text)


class HooksTest(unittest.TestCase):
    """The few lines in the original files. When one is missing after a merge from
    upstream, put it back; do not change this test."""

    def _has(self, name: str, *texts: str) -> str:
        source = (ROOT / name).read_text(encoding="utf-8")
        for text in texts:
            self.assertTrue(text in source, f"{name}: {text}")
        return source

    def test_the_main_loop(self):
        main = self._has(
            "mainloop.py",
            "note_opinion(self, info, analysed_fen or search_fen)",
            "or replaces_black",
            "elif isinstance(event, Event.OFFER_DRAW):\n            await handle_draw_offer(self)",
            "elif should_reject_user_move_after_game_end(\n                self.state.interaction_mode, "
            "self.state.game_declared, ModeInfo.get_game_ending()\n            ):\n"
            '                logger.debug("the game is over, no clock and no search")',
        )
        order = [
            main.index(text)
            for text in (
                "self.state.game_generation += 1\n            wanted_generation = self.state.game_generation\n",
                "replaces_black = note_new_game(self, event)",
                "or replaces_black",
                "await give_black(self, wanted_generation)",
                "elif isinstance(event, Event.PAUSE_RESUME):",
            )
        ]
        self.assertEqual(sorted(order), order, "the wish is noted before anything waits, and fulfilled at the end")
        state = PicochessState(None, Mock(), Mock())
        self.assertEqual((None, None), (state.black_wish, state.engine_opinion))

    def test_the_page(self):
        self._has("web/picoweb/static/js/app.js", "case 'DrawRefused':", "window.PicoGame.drawRefused();")
        self._has(
            "web/picoweb/templates/clock.html",
            "window.PicoGame.refresh();", "window.PicoGame.setWords(menuCatalog);", "css/game-keys.css?v=",
            "window.PicoGame.newGame(); return;", "window.PicoGame.resign(); return;",
            "window.PicoGame.offerDraw(); return;", "window.PicoGame.setResult(",
        )
        order = [PAGE.index(name) for name in ("js/ivory.js?v=", "js/game-keys.js?v=", "js/app.js?v=")]
        self.assertEqual(sorted(order), order)
        for name in ("newGameBtn", "drawBtn", "resignBtn"):
            self.assertEqual(1, PAGE.count(f'id="{name}"'), name)

    def test_nothing_else_on_the_page_starts_or_ends_a_game(self):
        everything = PAGE + (ROOT / "web/picoweb/static/js/app.js").read_text(encoding="utf-8")
        for action in ("action=new_game'", "action=resign_game", "'new_game'", "'resign_game'"):
            self.assertFalse(action in everything, f"{action} without the question of game-keys.js")


class ChannelTest(unittest.IsolatedAsyncioTestCase):
    async def _fired(self, name="Ada", address="192.168.1.7", host="picochess.local", /, **arguments) -> list:
        handler = ChannelHandler.__new__(ChannelHandler)
        handler.shared, handler.request = {}, Mock(remote_ip=address, host_name=host)
        guard = SimpleNamespace(name=AsyncMock(return_value=name))
        handler.application = Mock(settings={"guard": guard})
        with (
            patch.object(ChannelHandler, "get_argument", lambda _, name, default=None: arguments.get(name, default)),
            patch.object(ChannelHandler, "write", Mock()),
            patch("server.Observable.fire", AsyncMock()) as fire,
        ):
            await handler.post()
        return [call.args[0] for call in fire.call_args_list]

    async def test_the_colour_goes_with_the_new_game(self):
        for side, wanted in (("black", "black"), ("white", "white"), ("", ""), ("green", "")):
            (event,) = await self._fired(action="new_game", side=side)
            self.assertIsInstance(event, Event.NEW_GAME)
            self.assertEqual((518, wanted), (event.pos960, getattr(event, "side", "")), side)
            self.assertEqual("Ada", event.player)
            self.assertFalse(event.guest)

    async def test_who_starts_a_game_without_a_name(self):
        for address, host, guest in (("127.0.0.1", "localhost", False), ("192.168.1.7", "picochess.local", True)):
            for side in ("white", ""):
                (event,) = await self._fired("", address, host, action="new_game", side=side)
                self.assertEqual(("", guest), (event.player, event.guest), host)

    async def test_a_draw_offer(self):
        (event,) = await self._fired(action="offer_draw")
        self.assertIsInstance(event, Event.OFFER_DRAW)


class DrawOfferTest(unittest.IsolatedAsyncioTestCase):
    def test_what_the_engine_takes(self):
        for centipawns, plies, age, wanted in (
            (0, 10, 1, False), (-149, 10, 1, False), (-150, 10, 1, True), (500, 10, 1, False),
            (15, 58, 2, True), (16, 58, 2, False), (0, 57, 1, False),  # move 30 begins after 58 half-moves
            (-900, 10, 4, True), (-900, 10, 5, False), (-900, 10, -1, False),  # too old, and taken back since
        ):
            opinion = Opinion(1, plies - age, centipawns)
            self.assertEqual(wanted, takes_draw(opinion, 1, board_after(plies)), (centipawns, plies, age))
        self.assertFalse(takes_draw(None, 1, board_after(70)), "a retro computer without evaluation")
        self.assertFalse(takes_draw(Opinion(1, 9, -900), 2, board_after(10)), "of another game")

    def test_the_opinion_is_that_of_the_engine(self):
        main = make_main(game_generation=7)
        after_e4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"
        note_opinion(main, {"score": PovScore(Cp(40), chess.WHITE)}, after_e4)
        self.assertEqual(Opinion(7, 1, -40), main.state.engine_opinion)
        note_opinion(main, {"score": PovScore(Mate(3), chess.WHITE)}, chess.STARTING_FEN)
        self.assertEqual((0, 99997), (main.state.engine_opinion.ply, main.state.engine_opinion.centipawns))
        for info, fen in ((None, after_e4), ({}, after_e4), ({"score": PovScore(Cp(1), chess.WHITE)}, "")):
            main.state.engine_opinion = Opinion(7, 1, 0)
            note_opinion(main, info, fen)  # a book move says nothing about the position
            self.assertIsNone(main.state.engine_opinion)

    async def _offer(self, main, online=False):
        with (
            patch.object(gamekeys, "lichess_online", return_value=online),
            patch.object(gamekeys.Observable, "fire", AsyncMock()) as fire,
            patch.object(gamekeys.DisplayMsg, "show", AsyncMock()) as show,
            patch.object(gamekeys.EventHandler, "write_to_clients") as send,
        ):
            await handle_draw_offer(main)
        return [call.args[0] for call in fire.call_args_list], show.call_args_list, send.call_args_list

    async def test_accepted_or_declined(self):
        main = make_main(game=board_after(10), engine_opinion=Opinion(1, 9, -300))
        (event,), shown, sent = await self._offer(main)
        self.assertEqual((GameResult.DRAW, [], []), (event.result, shown, sent))
        main.state.engine_opinion = Opinion(1, 9, 20)
        fired, (shown,), (sent,) = await self._offer(main)
        self.assertEqual(([], {"event": "DrawRefused"}), (fired, sent.args[0]))
        self.assertIsInstance(shown.args[0], Message.SHOW_TEXT)
        self.assertEqual(DRAW_REFUSED_TEXT_ID, shown.args[0].text_string)

    async def test_two_people_agree_and_other_modes_have_no_draw(self):
        for mode in (Mode.ANALYSIS, Mode.KIBITZ, Mode.OBSERVE, Mode.REMOTE):
            fired, _, _ = await self._offer(make_main(interaction_mode=mode))
            self.assertEqual(1, len(fired), mode)
        for mode in (Mode.PONDER, Mode.PGNREPLAY):
            self.assertEqual(([], [], []), await self._offer(make_main(interaction_mode=mode)), mode)
        fired, shown, _ = await self._offer(make_main(interaction_mode=Mode.ENGINE_MATCH))
        self.assertEqual(([], 1), (fired, len(shown)))

    async def test_without_a_game_nothing_happens(self):
        for more in ({"game_started": False}, {"game_declared": True}, {"pgn_mode": lambda: True}):
            main = make_main(engine_opinion=Opinion(1, 0, -900), **more)
            self.assertEqual(([], [], []), await self._offer(main), more)

    async def test_lichess_asks_the_opponent(self):
        main = make_main(engine_opinion=Opinion(1, 0, -900))
        self.assertEqual(([], [], []), await self._offer(main, online=True))
        main.lichess_handle_drawresign.assert_awaited_once_with(GameResult.DRAW)


class ServerTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.addCleanup(ModeInfo.set_game_ending, ModeInfo.get_game_ending())
        self.display = WebDisplay.__new__(WebDisplay)
        self.display.shared = {}

    def test_the_pages_know_when_the_game_is_over(self):
        with patch("server.EventHandler.write_to_clients") as send:
            for ending in ("*", "1-0", "1-0", "*"):
                ModeInfo.set_game_ending(ending)
                self.display._publish_game_over()
        self.assertEqual([True, False], [call.args[0]["msg"]["game_over"] for call in send.call_args_list])

    async def test_the_wait_for_black_ends(self):
        loaded = Message.START_NEW_GAME(game=board_after(4), newgame=True)
        untouched = Message.START_NEW_GAME(game=chess.Board(), newgame=True)
        white = Message.PLAY_MODE(play_mode=PlayMode.USER_WHITE, play_mode_text="")
        black = Message.PLAY_MODE(play_mode=PlayMode.USER_BLACK, play_mode_text="")
        for message, waits in ((untouched, True), (white, True), (black, False), (loaded, False)):
            self.display.shared = {"system_info": {"black_comes": True}, "headers": {}, "game_info": {}}
            with patch("server.EventHandler.write_to_clients"), contextlib.suppress(KeyError, AttributeError):
                await self.display.task(message)  # the rest of the page is missing here
            self.assertEqual(waits, self.display.shared["system_info"]["black_comes"], repr(message))

    async def test_the_consumer_tells_it_after_every_message(self):
        self.display.msg_queue = asyncio.Queue()
        self.display.task = AsyncMock(side_effect=[RuntimeError, asyncio.CancelledError])
        self.display._publish_game_over = Mock()
        await self.display.msg_queue.put(Mock())
        await self.display.msg_queue.put(Mock())
        with self.assertLogs("server", "ERROR"), contextlib.suppress(asyncio.CancelledError):
            await self.display.message_consumer()
        self.display._publish_game_over.assert_called_once_with()


class ColourTest(unittest.IsolatedAsyncioTestCase):
    """The main loop is played through by hand; tests with the real one need a board."""

    async def _new_game(self, main, side="", ready=True) -> tuple[bool, bool]:
        """What the handler of Event.NEW_GAME does: (the running game is replaced, sides are changed)."""
        main.state.game_generation += 1
        generation = main.state.game_generation
        replaces = note_new_game(main, Event.NEW_GAME(pos960=518, side=side) if side else Event.NEW_GAME(pos960=518))
        main.state.game = chess.Board()
        main.state.play_mode = PlayMode.USER_WHITE
        main.state.dgtmenu.get_dgt_fen.return_value = chess.STARTING_BOARD_FEN if ready else "8/8/8/8/8/8/8/8"
        with patch.object(gamekeys.Observable, "fire", AsyncMock()) as fire:
            await give_black(main, generation)
        for call in fire.call_args_list:
            self.assertIsInstance(call.args[0], Event.SWITCH_SIDES)
            main.state.play_mode = PlayMode.USER_BLACK
        return replaces, bool(fire.call_args_list)

    async def test_black_at_once_when_the_pieces_are_ready(self):
        main = make_main()
        self.assertEqual((False, True), await self._new_game(main, "black"))
        self.assertEqual((True, False), await self._new_game(main, "white"), "the engine thinks about its first move")
        self.assertEqual((False, False), await self._new_game(main))

    async def test_black_waits_until_the_pieces_are_set_up(self):
        main = make_main()
        self.assertEqual((False, False), await self._new_game(main, "black", ready=False))
        self.assertEqual((False, True), await self._new_game(main), "setting up is a new game of its own")
        main.state.game.push_uci("e2e4")
        self.assertEqual((False, False), await self._new_game(main), "the next game is an ordinary one")

    async def test_the_board_may_report_the_position_twice(self):
        main = make_main()
        await self._new_game(main, "black")
        self.assertEqual((False, True), await self._new_game(main), "nothing was played yet")

    async def test_sides_changed_by_hand_count_more(self):
        main = make_main()
        await self._new_game(main, "black")
        main.state.play_mode = PlayMode.USER_WHITE
        self.assertEqual((False, False), await self._new_game(main))

    async def test_a_wish_is_forgotten_after_another_game(self):
        main = make_main()
        await self._new_game(main, "black", ready=False)
        main.state.game_generation += 1  # a game was loaded meanwhile
        self.assertEqual((False, False), await self._new_game(main))

    async def test_no_physical_board_and_no_engine(self):
        main = make_main(board_type=EBoard.NOEBOARD, game_started=False)
        self.assertEqual((False, True), await self._new_game(main, "black", ready=False))
        for more in (
            {"interaction_mode": Mode.ANALYSIS}, {"online_mode": lambda: True}, {"pgn_mode": lambda: True},
        ):
            main = make_main(**more)
            self.assertEqual((False, False), await self._new_game(main, "black"), more)
            self.assertIsNone(main.state.black_wish)

    async def test_the_pages_know_that_black_comes(self):
        main = make_main()
        with patch.object(gamekeys.EventHandler, "write_to_clients") as send:
            await self._new_game(main, "black", ready=False)
            self.assertEqual({"black_comes": True}, main.shared["system_info"])
            await self._new_game(main)  # the pieces are set up; the message about the colour ends it, see server.py
            self.assertTrue(main.shared["system_info"]["black_comes"])
            await self._new_game(main, "white")
        self.assertEqual([True, False], [call.args[0]["msg"]["black_comes"] for call in send.call_args_list])

    async def test_an_older_new_game_does_nothing(self):
        main = make_main(game_generation=5, black_wish=BlackWish(5))
        with patch.object(gamekeys.Observable, "fire", AsyncMock()) as fire:
            await give_black(main, 4)
        fire.assert_not_called()

    async def test_a_game_with_white_on_the_screen_can_be_replaced_while_its_clock_runs(self):
        main = make_main(board_type=EBoard.NOEBOARD, game_started=True)
        self.assertEqual((True, False), await self._new_game(main, "white"), "nothing was moved, but time has gone by")
        main.board_type = EBoard.DGT
        self.assertEqual((False, False), await self._new_game(main, "white"))


class WhitesClockTest(unittest.IsolatedAsyncioTestCase):
    """The own time runs from "Start game" on, in a game with White on the screen and only there."""

    async def _started(self, side="white", running=False, generation=1, played=(), **more) -> bool:
        main = make_main(**{"board_type": EBoard.NOEBOARD, "game_started": False, **more})
        for move in played:
            main.state.game.push_uci(move)
        main.state.time_control = Mock(internal_running=lambda: running)
        main.state.start_clock = AsyncMock()
        main._set_game_started = Mock()
        event = Event.NEW_GAME(pos960=518, side=side) if side else Event.NEW_GAME(pos960=518)
        await start_whites_clock(main, event, generation)
        self.assertEqual(main._set_game_started.called, main.state.start_clock.await_count == 1)
        return main.state.start_clock.await_count == 1

    async def test_at_once_on_the_screen(self):
        self.assertTrue(await self._started())

    async def test_not_in_any_other_case(self):
        for why, more in (
            ("nobody has pressed a key", {"side": ""}),
            ("the engine begins", {"side": "black"}),
            ("the hands begin on a board", {"board_type": EBoard.DGT}),
            ("a newer game has begun", {"generation": 0}),
            ("no game against the engine", {"interaction_mode": Mode.ANALYSIS}),
            ("Lichess has a clock of its own", {"online_mode": lambda: True}),
            ("a game is replayed", {"pgn_mode": lambda: True}),
            ("a move was made meanwhile", {"played": ["e2e4"]}),
            ("the result is there", {"game_declared": True}),
            ("it runs already", {"running": True}),
        ):
            self.assertFalse(await self._started(**more), why)


if __name__ == "__main__":
    unittest.main()
