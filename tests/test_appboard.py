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


"""The app board inside PicoChess: session, main loop, clock, voice, menu and web pages.

The process that has the Bluetooth adapter is replaced by a socket that the tests
speak for. The Bluetooth side has its own tests in test_appboard_radio.py.
"""

import asyncio
import inspect
import json
import pathlib
import re
import shutil
import subprocess
import tempfile
import types
import unittest
from unittest.mock import AsyncMock, Mock, patch

import chess
import tornado.testing

import tests.test_dgt_display as display_tests
import tests.test_menu as menu_tests
from announcements import Announcements
from appboard.boards import BOARDS
from appboard.clock import MENU_ITEMS, NOTICES
from appboard.host import ANNOUNCE, NO_PIECES, STATE_TEXTS, AppBoardHostMixin, appboard_on
from appboard.moves import Pieces, changed_squares
from appboard.session import AppBoard
from appboard.texts import (
    CLOCK_TEXTS,
    DETAILS_DE,
    NO_HELPER_YET,
    PAGE_MESSAGES_DE,
    REASONS,
    clock_text,
    detail_text,
    reason_text,
)
from appliance.web import app_board_on
from configuration import Configuration
from dgt.api import Dgt, Event, Message
from dgt.board import DgtBoard
from dgt.display import DgtDisplay
from dgt.menu import MenuState
from dgt.translate import DgtTranslate
from dgt.util import EBoard, Game, Mode
from eboard.chesslink import chess_link_bluepy, chess_link_usb
from eboard.chesslink.board import ChessLinkBoard
from eboard.chesslink.chess_link import ChessLink
from eboard.chesslink.chess_link_agent import ChessLinkAgent
from eboard.citrine import board as citrine
from lichess.host import LichessHostMixin
from mainloop import MainLoop
from picotalker import PicoTalkerDisplay
from server import APPBOARD_REFUSES, AppBoardActionHandler, ChannelHandler, WebServer, _lichess_fair_play_lock
from tests.appboard_table import after, names_of
from timecontrol import TimeControl
from uci.engine import FairPlayLock
from web.menu_translate import SUPPORTED_LANGUAGES, get_menu_source_map

REPO = pathlib.Path(__file__).parent.parent
START = chess.STARTING_BOARD_FEN
AFTER_E4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR"
AFTER_E4_E5 = "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR"


async def until(condition, seconds: float = 5.0):
    """Wait for something and return it."""
    async with asyncio.timeout(seconds):
        while not (found := condition()):
            await asyncio.sleep(0.01)
    return found


class FakeHelper:
    """Stands in for the process with the Bluetooth adapter."""

    def __init__(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = self.directory.name + "/socket"
        self.requests: list[dict] = []
        self.closed = 0
        self._writer: asyncio.StreamWriter | None = None

    async def start(self) -> None:
        self.server = await asyncio.start_unix_server(self._client, path=self.path)

    async def stop(self) -> None:
        self.hang_up()
        self.server.close()
        self.directory.cleanup()

    async def _client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self._writer = writer
        while line := await reader.readline():
            self.requests.append(json.loads(line))
            self.heard(self.requests[-1])
        self.closed += 1
        writer.close()

    def heard(self, request: dict) -> None:
        """There is no app that would see it."""

    def write(self, line: bytes) -> None:
        assert self._writer is not None
        self._writer.write(line + b"\n")

    def say(self, **event) -> None:
        self.write(json.dumps(event).encode())

    def state(self, state: str, reason: str = "", detail: str = "") -> None:
        self.say(event="state", state=state, reason=reason, detail=detail)

    def light(self, names: str) -> None:
        self.say(event="lights", lit=[chess.parse_square(name) for name in names.split()], corners=False, brief=False)

    def hang_up(self) -> None:
        if self._writer is not None:
            self._writer.close()


class HelperWithMirror(FakeHelper):
    """With an app that lights all squares on which the pieces differ from those of its game."""

    def __init__(self):
        super().__init__()
        self.game = chess.Board()
        self.pieces = chess.BaseBoard()
        self.silent = False

    def heard(self, request: dict) -> None:
        """The board tells the app its pieces."""
        if "placement" in request:
            self.pieces.set_board_fen(request["placement"])
            self.look()

    def look(self) -> None:
        """The app compares them and sets its lamps."""
        if not self.silent:
            self.light(names_of(chess.scan_forward(changed_squares(self.game, self.pieces))))


def hurry(case: unittest.TestCase) -> None:
    """Let the app and the board need less time than they do with a phone."""
    for name, value in (
        ("moves.SQUARES_AFTER", 0.1),
        ("moves.BLINK_TIME", 0.1),
        ("moves.LATENCY", 0.05),
        ("session.HAND_PAUSE", 0.01),
        ("session.ANSWER_SETTLED", 0.02),
        ("session.ANSWER_LOOK", 0.01),
        ("session.ANSWER_TIME", 0.3),
    ):
        patcher = patch("appboard." + name, value)
        patcher.start()
        case.addCleanup(patcher.stop)


class Listener:
    """Writes down what an AppBoard says."""

    def __init__(self):
        self.app_board: AppBoard | None = None
        self.news: list[tuple] = []

    async def appboard_state(self) -> None:
        assert self.app_board is not None
        self.news.append(("state", self.app_board.state, self.app_board.reason))

    async def appboard_shows(self, reading) -> None:
        self.news.append(("shows", reading.move.uci() if reading.move else reading.squares))

    async def appboard_moved(self, what: Pieces, move: chess.Move | None) -> None:
        self.news.append(("moved", what, move.uci() if move else ""))


class SessionTest(unittest.IsolatedAsyncioTestCase):
    """AppBoard between the helper and its listener."""

    async def asyncSetUp(self):
        self.helper = FakeHelper()
        await self.helper.start()
        self.listener = Listener()
        self.board = self.listener.app_board = AppBoard(self.listener, self.helper.path)

    async def asyncTearDown(self):
        await self.board.stop()
        await self.helper.stop()

    async def test_a_move_of_the_app_and_the_answer(self):
        await self.board.start("pegasus", START)
        await until(lambda: self.helper.requests)
        self.assertEqual(
            self.helper.requests[0],
            {"do": "start", "board": "pegasus", "placement": START, "name": "", "classic": True},
        )
        self.assertEqual(self.board.name, BOARDS["pegasus"].default_name)
        self.helper.state("starting")
        self.helper.state("waiting", detail="visible")
        self.helper.state("connected")
        self.helper.say(event="command", text="listens to 6e400003")
        await until(lambda: ("state", "connected", "") in self.listener.news)
        self.assertFalse(self.board.spoken)  # the phone is there, but no app has said anything
        self.helper.say(event="command", text="version")
        await until(lambda: self.board.spoken)
        self.helper.light("e2 e4")
        await until(lambda: ("shows", "e2e4") in self.listener.news)
        self.assertEqual(self.board.lit, (chess.E2, chess.E4))
        self.board.set_placement(AFTER_E4)
        self.board.set_placement(AFTER_E4_E5)
        await until(lambda: self.listener.news[-1][:1] == ("moved",) and self.listener.news[-1][2] == "e7e5")
        self.assertEqual(
            [news for news in self.listener.news if news[0] == "moved"],
            [("moved", Pieces.APP_MOVE, "e2e4"), ("moved", Pieces.OWN_MOVE, "e7e5")],
        )
        await until(lambda: len(self.helper.requests) == 3)
        self.assertEqual(self.helper.requests[-1], {"do": "position", "placement": AFTER_E4_E5})
        self.assertIn("the app shows e2e4", [text for _when, text in self.board.log])
        # "starting" was not told twice, although both sides say it
        self.assertEqual(self.listener.news.count(("state", "starting", "")), 1)

    async def test_an_app_that_is_ahead(self):
        """It lights every square on which its game and the board differ. The log tells how many moves are missing."""
        await self.board.start("chessnut", START)
        await until(lambda: self.helper.requests)
        self.helper.state("connected")
        self.helper.light("e2 e4")
        await until(lambda: ("shows", "e2e4") in self.listener.news)
        self.helper.light("e2 e4 e7 e5")
        self.helper.light("e2 e4 e7 e5 g1 f3")
        await until(lambda: len(self.board.lit) == 6)
        self.board.set_placement(AFTER_E4)
        await until(lambda: ("shows", "e7e5") in self.listener.news)
        self.board.set_placement(AFTER_E4_E5)
        await until(lambda: ("shows", "g1f3") in self.listener.news)
        self.assertEqual(
            [news[1:] for news in self.listener.news if news[0] != "state"],
            [("e2e4",), (Pieces.APP_MOVE, "e2e4"), ("e7e5",), (Pieces.APP_MOVE, "e7e5"), ("g1f3",)],
        )
        self.assertEqual(
            [text for _when, text in self.board.log if text.startswith("the app is ahead")],
            ["the app is ahead by " + moves for moves in ("e2e4 e7e5", "e2e4 e7e5 g1f3", "e7e5 g1f3")],
        )

    async def test_pieces_that_are_put_where_the_app_has_them(self):
        """Not move by move. The listener hears that the board has caught up."""
        await self.board.start("chessnut", START)
        await until(lambda: self.helper.requests)
        self.helper.state("connected")
        for names in ("e2 e4", "e2 e4 e7 e5", "e2 e4 e7 e5 g1 f3"):
            self.helper.light(names)
            await until(lambda: len(self.board.lit) == len(names.split()))
        with patch("appboard.moves.LATENCY", 0.05):
            self.board.set_placement("rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R")
            await until(lambda: ("moved", Pieces.APP_MOVE, "g1f3") in self.listener.news)
        self.assertEqual(len(self.board.reader.board.move_stack), 3)

    async def test_moves_that_are_taken_back_in_the_app(self):
        """The log tells which ones. A board without pieces takes them back together."""
        await self.board.start("chessnut", START)
        await until(lambda: self.helper.requests)
        self.helper.state("connected")
        self.board.take_back()  # there is nothing to take back
        self.board.set_placement(AFTER_E4)
        self.board.set_placement(AFTER_E4_E5)
        self.helper.light("e2 e4 e7 e5")
        await until(lambda: self.board.reader.undone)
        self.helper.light("d2 d4 e2 e4 e7 e5")
        await until(lambda: len(self.board.lit) == 6)
        self.assertEqual(
            [text for _when, text in self.board.log if text.startswith("the app does not have")],
            ["the app does not have e2e4 e7e5", "the app does not have e2e4 e7e5 but d2d4"],
        )
        self.board.take_back()
        self.assertEqual(self.helper.requests[-1], {"do": "position", "placement": AFTER_E4_E5})
        await until(lambda: self.helper.requests[-1] == {"do": "position", "placement": START})
        self.helper.light("d2 d4")
        await until(lambda: ("shows", "d2d4") in self.listener.news)
        self.assertIn(("moved", Pieces.NEW_GAME, ""), self.listener.news)

    async def test_what_the_app_does_not_see_on_a_pegasus(self):
        """A square on which something was captured stays occupied, so that it is not lit when that is taken back."""
        await self.board.start("pegasus", START)
        await until(lambda: self.helper.requests)
        self.helper.state("connected")
        moves = "e2e4 d7d5 e4d5 d8d5".split()
        for count in range(1, 5):
            self.board.set_placement(after(" ".join(moves[:count])))
        lit = [chess.E4, chess.D8]
        self.helper.say(event="lights", lit=lit, corners=False, brief=False, occupied_only=True)
        await until(lambda: self.board.reader.undone)
        await until(lambda: "the app does not have e4d5 d8d5" in [text for _when, text in self.board.log])

    async def test_a_move_from_where_the_app_has_gone_back_to(self):
        """The pieces have never shown the position before it. The listener hears of it once the app agrees."""
        await self.board.start("chessnut", START)
        await until(lambda: self.helper.requests)
        self.helper.state("connected")
        self.board.set_placement(AFTER_E4)
        self.board.set_placement(AFTER_E4_E5)
        self.helper.light("e2 e4 e7 e5")
        await until(lambda: self.board.reader.undone)
        with patch("appboard.moves.BLINK_TIME", 0.05):
            self.board.set_placement("rnbqkbnr/pppppppp/8/8/3P4/8/PPP1PPPP/RNBQKBNR")
            self.helper.light("")
            await until(lambda: ("moved", Pieces.OWN_MOVE, "d2d4") in self.listener.news)

    async def test_a_phone_that_goes_takes_its_lamps_with_it(self):
        await self.board.start("chessnut", START)
        await until(lambda: self.helper.requests)
        self.helper.state("connected")
        self.helper.light("a1")
        await until(lambda: self.board.lit)
        self.helper.state("waiting", detail="ended by the app")
        await until(lambda: self.board.state == "waiting")
        self.assertEqual((self.board.lit, self.board.spoken), ((), False))

    async def test_without_a_helper(self):
        self.board = self.listener.app_board = AppBoard(self.listener, "/nonexistent/socket")
        await self.board.start("pegasus", START)
        await until(lambda: ("state", "error", "no helper") in self.listener.news)
        self.board.set_placement(AFTER_E4)  # goes nowhere, and nothing happens

    async def test_the_helper_dies(self):
        await self.board.start("pegasus", START)
        await until(lambda: self.helper.requests)
        self.helper.hang_up()
        await until(lambda: ("state", "error", "helper gone") in self.listener.news)

    async def test_a_helper_that_died_is_started_again(self):
        with patch("appboard.session.RETRY_AFTER", (0.01, 0.01)):
            await self.board.start("pegasus", START, "My board", False)
            await until(lambda: len(self.helper.requests) == 1)
            self.board.set_placement(AFTER_E4)
            await until(lambda: len(self.helper.requests) == 2)
            self.helper.hang_up()
            await until(lambda: len(self.helper.requests) == 3)
            again = {"do": "start", "board": "pegasus", "placement": AFTER_E4, "name": "My board", "classic": False}
            self.assertEqual(self.helper.requests[-1], again)
            self.helper.state("waiting")
            await until(lambda: self.board.state == "waiting")
            self.helper.hang_up()
            await until(lambda: len(self.helper.requests) == 4)
            with self.assertLogs("appboard.session", "WARNING"):  # the tries are used up
                self.helper.hang_up()
                await until(lambda: self.board.state == "error" and not self.board._gone.is_set())
                await asyncio.sleep(0.05)
            self.assertEqual((len(self.helper.requests), self.board.reason), (4, "helper gone"))

    async def test_a_helper_that_ran_for_long_gets_all_tries_again(self):
        with patch("appboard.session.RETRY_AFTER", (0.01,)), patch("appboard.session.STEADY_TIME", -1):
            await self.board.start("pegasus", START)
            for number in range(1, 4):
                await until(lambda: len(self.helper.requests) == number)
                self.helper.hang_up()
            await until(lambda: len(self.helper.requests) == 4)

    async def test_a_helper_that_ran_for_long_and_cannot_be_reached_any_more_is_given_up(self):
        with patch("appboard.session.RETRY_AFTER", (0.001, 0.001)), patch("appboard.session.STEADY_TIME", 0.2):
            await self.board.start("pegasus", START)
            await until(lambda: self.helper.requests)
            await asyncio.sleep(0.25)
            with patch.object(self.board._link, "open", AsyncMock(side_effect=OSError("no socket"))) as opened:
                with self.assertLogs("appboard.session", "WARNING"):
                    self.helper.hang_up()
                    await until(lambda: opened.await_count >= 2 and not self.board._gone.is_set())
                await asyncio.sleep(0.05)
                self.assertEqual((2, "error"), (opened.await_count, self.board.state))

    async def test_no_try_after_switching_off(self):
        with patch("appboard.session.RETRY_AFTER", (0.05,)):
            await self.board.start("pegasus", START)
            await until(lambda: self.helper.requests)
            self.helper.hang_up()
            await until(lambda: self.board.state == "error")
            await self.board.stop()
            await asyncio.sleep(0.1)
        self.assertEqual((self.board.state, len(self.helper.requests)), ("off", 1))

    async def test_nonsense_from_the_helper_does_no_harm(self):
        await self.board.start("pegasus", START)
        await until(lambda: self.helper.requests)
        with self.assertLogs("appboard.link", "WARNING"):
            self.helper.write(b"nonsense")
            self.helper.state("waiting")
            await until(lambda: self.board.state == "waiting")

    async def test_a_message_that_cannot_be_used_does_not_end_the_reading(self):
        # as after an update of one side only: without the next message the board would look connected for ever
        await self.board.start("pegasus", START)
        await until(lambda: self.helper.requests)
        self.helper.state("connected")
        for odd in (b"5", b'{"event": "state"}', b'{"event": "lights", "lit": 5}', b'{"event": "command"}'):
            with self.subTest(odd=odd), self.assertLogs("appboard.link", "ERROR"):
                self.helper.write(odd)
                self.helper.light("e2 e4")
                await until(lambda: self.board.lit == (chess.E2, chess.E4))
                self.helper.light("")
                await until(lambda: not self.board.lit)

    async def test_a_line_without_an_end_is_a_helper_that_is_gone(self):
        await self.board.start("pegasus", START)
        await until(lambda: self.helper.requests)
        self.helper.write(b'{"event": "command", "text": "' + b"x" * 100_000 + b'"}')
        await until(lambda: ("state", "error", "helper gone") in self.listener.news)

    async def test_a_listener_that_stumbles_hears_the_next_news(self):
        await self.board.start("pegasus", START)
        await until(lambda: self.listener.news)
        with (
            patch.object(self.listener, "appboard_moved", side_effect=[RuntimeError("oops")]),
            self.assertLogs("appboard.session", "ERROR"),
        ):
            self.board.set_placement(AFTER_E4)
            await until(self.board._news.empty)
            await asyncio.sleep(0.05)
        self.board.set_placement(AFTER_E4_E5)
        await until(lambda: self.listener.news[-1] == ("moved", Pieces.OWN_MOVE, "e7e5"))

    async def test_a_virtual_hand_lifts_and_puts_down(self):
        await self.board.start("pegasus", START)
        board = chess.Board()
        with patch("appboard.session.HAND_PAUSE", 0):
            await self.board.make_move(board, chess.Move.from_uci("e2e4"))
        await until(lambda: len(self.helper.requests) == 3)
        self.assertEqual([item["placement"] for item in self.helper.requests[1:]][-1], AFTER_E4)
        self.assertNotIn("P", self.helper.requests[1]["placement"].split("/")[6][4])  # in the air

    async def test_stopping_gives_the_adapter_back(self):
        await self.board.start("pegasus", START)
        await until(lambda: self.helper.requests)
        self.board.set_placement(AFTER_E4)  # this news is never told
        await self.board.stop()
        await until(lambda: self.helper.closed)
        self.assertEqual(self.board.state, "off")

    async def test_stopping_while_it_starts(self):
        starting = asyncio.create_task(self.board.start("pegasus", START))
        await asyncio.sleep(0)  # on its way to the helper
        await self.board.stop()
        await starting
        await until(lambda: self.helper.closed)
        self.assertEqual(self.helper.requests, [])
        self.assertEqual(self.board.state, "off")


class Host(AppBoardHostMixin):
    """The part of the main loop that the app board needs."""

    def __init__(self, path: str, placement: str = START, board_type: EBoard = EBoard.DGT):
        self.args = types.SimpleNamespace(
            app_board_socket=path, app_board_announce="both", app_board_name="", app_board_classic=True
        )
        self.shared: dict = {}
        self.board_type = board_type
        self.placement = placement
        self.calls: list = []
        self.lichess_is_on = False
        self.state = types.SimpleNamespace(
            interaction_mode=Mode.NORMAL,
            game=chess.Board(),
            dgtmenu=types.SimpleNamespace(get_dgt_fen=lambda: self.placement),
            stop_fen_timer=lambda: self.calls.append("fen timer"),
            clock_paused_by_board_loss=True,
            picotutor=types.SimpleNamespace(
                set_analysis_enabled=AsyncMock(side_effect=lambda on: self.calls.append(("tutor", on)))
            ),
            best_sent_depth=types.SimpleNamespace(reset=lambda: None),
        )

    def lichess_online(self) -> bool:
        return self.lichess_is_on

    def _invalidate_engine_search_results(self) -> None:
        self.calls.append("search")

    async def stop_search_and_clock(self) -> None:
        self.calls.append("clock")

    def cancel_brain_hint_timer(self, resume_paused_clock: bool = True) -> None:
        self.calls.append(("hint", resume_paused_clock))

    async def _start_or_stop_analysis_as_needed(self) -> None:
        self.calls.append("analysis")

    def tutor_analysis_enabled_for_current_mode(self) -> bool:
        return not appboard_on(self)


class HostTest(unittest.IsolatedAsyncioTestCase):
    """The app board and the game of PicoChess."""

    async def asyncSetUp(self):
        self.helper = FakeHelper()
        await self.helper.start()
        self.shown: list = []
        self.fired: list = []
        self.pages: list = []
        self.written: list = []
        for target, record in (
            ("appboard.host.DisplayMsg.show", AsyncMock(side_effect=self.shown.append)),
            ("appboard.host.Observable.fire", AsyncMock(side_effect=self.fired.append)),
            ("server.EventHandler.write_to_clients", Mock(side_effect=self.pages.append)),
            ("appboard.host.write_picochess_ini", Mock(side_effect=lambda *item: self.written.append(item))),
        ):
            patcher = patch(target, new=record)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.host = Host(self.helper.path)

    async def asyncTearDown(self):
        await self.host.appboard_shutdown()
        FairPlayLock.set_active(False)
        await self.helper.stop()

    def texts(self) -> list[str]:
        """Return the app board's messages to clock and voice, in short."""
        found = []
        for message in self.shown:
            if not isinstance(message, Message.APPBOARD):
                continue
            what = message.move.uci() if getattr(message, "move", None) else message.text_id
            found.append(what + ("" if message.clock else " -clock") + (" +voice" if message.voice else ""))
        return found

    async def command(self, action: str, value: str = "", from_clock: bool = False) -> str:
        """Do what the page or the clock wants; returns why it was refused."""
        await self.host.appboard_handle_action(Event.APPBOARD(action=action, value=value, from_clock=from_clock))
        return self.host.shared["system_info"]["appboard"]["message"]

    async def switch_on(self, key: str = "pegasus") -> None:
        self.assertEqual(await self.command("on", key), "")
        await until(lambda: self.helper.requests)
        self.helper.state("connected")
        await until(lambda: "appboard_connected" in self.texts())

    async def test_a_retro_computer_that_waits_for_its_starting_position_waits_no_longer(self):
        cleared = []
        self.host._clear_set_position_ack = lambda: cleared.append(True)
        await self.host._appboard_suspend_game()
        self.assertEqual(cleared, [])
        self.host.state.set_position_ack_mame_start = True
        await self.host._appboard_suspend_game()
        self.assertEqual(cleared, [True])  # process_fen() would wait for the starting position for ever

    async def test_switching_on_puts_the_game_to_rest(self):
        self.host.placement = AFTER_E4
        await self.switch_on()
        self.assertTrue(FairPlayLock.active())
        self.assertEqual(
            self.host.calls, ["search", "clock", "fen timer", ("hint", False), ("tutor", False), "analysis"]
        )
        self.assertFalse(self.host.state.clock_paused_by_board_loss)
        self.assertEqual(self.helper.requests[0]["placement"], AFTER_E4)
        self.assertEqual(self.host.state.game, chess.Board())
        self.assertEqual(self.texts()[0], "appboard_starting")  # what tells the clock that it is on

    async def test_updates_wait_until_it_is_switched_off(self):
        """An appliance asks this before it stops PicoChess or speaks of updates."""
        await self.switch_on()
        self.assertTrue(app_board_on(self.host.shared))
        await self.command("off")
        self.assertFalse(app_board_on(self.host.shared))

    async def test_switching_off_goes_on_with_the_game(self):
        await self.switch_on()
        self.host.calls.clear()
        self.assertEqual(await self.command("off"), "")
        self.assertFalse(FairPlayLock.active())
        self.assertFalse(appboard_on(self.host))
        self.assertEqual(self.host.calls, [("tutor", True), "analysis"])
        self.assertEqual(self.texts()[-1], "")
        self.assertEqual(self.fired, [])  # the pieces stand as they did before
        self.assertFalse(self.host.shared["system_info"]["appboard"]["enabled"])
        self.assertEqual(await self.command("off"), "")  # once more does nothing

    async def test_the_pieces_are_looked_at_after_switching_off(self):
        """A DGT board reports a position once, and that went to the app."""
        self.host.state.game.push_uci("e2e4")
        for placement, event in ((START, Event.NEW_GAME), (AFTER_E4_E5, Event.FEN), (AFTER_E4, None)):
            with self.subTest(placement=placement):
                await self.switch_on()
                self.fired.clear()
                self.host.placement = placement
                await self.command("off")
                if event is None:
                    self.assertEqual(self.fired, [])
                else:
                    self.assertIsInstance(self.fired[0], event)
                self.helper.requests.clear()
                self.shown.clear()

    async def test_what_stands_in_the_way(self):
        self.assertEqual(await self.command("on", "centaur"), "unknown board")
        self.host.lichess_is_on = True
        self.assertEqual(await self.command("on", "pegasus"), "switch Lichess off first")
        self.host.lichess_is_on = False
        for mode in (Mode.REMOTE, Mode.ENGINE_MATCH):
            self.host.state.interaction_mode = mode
            self.assertEqual(await self.command("on", "pegasus"), "not in this playing mode")
        self.assertFalse(appboard_on(self.host))
        self.assertFalse(FairPlayLock.active())
        self.assertEqual(self.shown, [])  # the page shows the reason by itself
        await self.command("on", "pegasus", from_clock=True)
        self.assertEqual(self.shown[0].text_string, "K20_appboard_not_now")

    async def test_two_players_have_the_board(self):
        """They play beside the chess clock of the display. The lock on the engines is theirs then."""
        has_begun = True
        players = types.SimpleNamespace(main=self.host, holds=lambda: has_begun)
        FairPlayLock.set_active(True)
        with patch("twoplayers.host._host", players), patch("appboard.host.LICHESS_TIME", 0.0):
            self.assertEqual(await self.command("on", "pegasus"), "two players use the board beside the chess clock")
            self.assertFalse(appboard_on(self.host))
            has_begun = False
            FairPlayLock.set_active(False)
            self.assertEqual(await self.command("on", "pegasus"), "")

    async def test_a_board_on_bluetooth_cannot_be_lent(self):
        """It would lose the adapter that the phone needs."""

        def millennium(way) -> types.SimpleNamespace:
            found = types.SimpleNamespace(get_name=lambda: way.Transport.get_name(None))
            return types.SimpleNamespace(agent=types.SimpleNamespace(cl_brd=types.SimpleNamespace(trans=found)))

        reason = "the board itself is connected over Bluetooth"
        for board_type, board, answer in (
            (EBoard.CHESSNUT, None, reason),
            (EBoard.ICHESSONE, None, reason),
            (EBoard.CHESSLINK, millennium(chess_link_bluepy), reason),
            (EBoard.CHESSLINK, millennium(chess_link_usb), ""),
            (EBoard.CHESSLINK, types.SimpleNamespace(agent=None), ""),  # not found yet, so nobody can tell
            (EBoard.DGT, types.SimpleNamespace(device="/dev/rfcomm123"), reason),
            (EBoard.DGT, types.SimpleNamespace(device="/dev/ttyACM0"), ""),
            (EBoard.DGT, types.SimpleNamespace(device=None), ""),
            (EBoard.CERTABO, None, ""),
        ):
            with self.subTest(board_type=board_type, board=board):
                self.host.board_type, self.host.dgtboard = board_type, board
                self.assertEqual(await self.command("on", "pegasus"), answer)
                self.assertEqual(FairPlayLock.active(), not answer)
                await self.command("off")

    async def test_lichess_is_just_being_switched(self):
        """It is not online then, but the lock on the engines is its own."""
        for is_on, answer in ((True, "switch Lichess off first"), (False, "")):
            with self.subTest(is_on=is_on):
                self.host.lichess_is_on = False
                FairPlayLock.set_active(True)
                switching = asyncio.create_task(self.command("on", "pegasus"))
                await asyncio.sleep(0.05)
                self.assertFalse(appboard_on(self.host))
                if not is_on:  # the page must not show the last answer while it waits for this one
                    self.assertEqual(self.host.shared["system_info"]["appboard"]["message"], "")
                self.host.lichess_is_on = is_on
                FairPlayLock.set_active(is_on)
                self.assertEqual(await switching, answer)
                self.assertEqual(appboard_on(self.host), not is_on)
                self.assertTrue(FairPlayLock.active())
        await self.command("off")
        FairPlayLock.set_active(True)
        with patch("appboard.host.LICHESS_TIME", 0.0):  # it does not come to an end
            self.assertEqual(await self.command("on", "pegasus"), "switch Lichess off first")

    async def test_a_second_tap_waits_for_its_turn(self):
        """The main loop handles its events at the same time, and stopping the clock takes a moment."""

        async def stop_search_and_clock() -> None:
            await asyncio.sleep(0.05)

        self.host.stop_search_and_clock = stop_search_and_clock
        await asyncio.gather(self.command("on", "pegasus"), self.command("on", "chessnut"))
        await until(lambda: len(self.helper.requests) == 2)
        self.assertEqual([request["board"] for request in self.helper.requests], ["pegasus", "chessnut"])
        self.assertEqual(self.host.appboard.key, "chessnut")
        await asyncio.gather(self.command("off"), self.command("on", "pegasus"), self.command("off"))
        await until(lambda: self.helper.closed == 3)
        self.assertFalse(appboard_on(self.host))
        self.assertFalse(FairPlayLock.active())

    async def test_another_board_takes_over_the_position(self):
        await self.switch_on("pegasus")
        self.host.appboard.set_placement(AFTER_E4)
        self.host.calls.clear()
        self.assertEqual(await self.command("on", "millennium"), "")
        await until(lambda: self.helper.requests[-1].get("board") == "millennium")
        self.assertEqual(self.helper.requests[-1]["placement"], AFTER_E4)
        self.assertEqual(self.helper.closed, 1)
        self.assertEqual(self.host.calls, [])  # the game rests already

    async def test_moves_are_announced_as_chosen(self):
        for how, app_move, own_move in (
            ("both", "e2e4 +voice", "e7e5"),
            ("clock", "e2e4", "e7e5"),
            ("voice", "e2e4 -clock +voice", "e7e5 -clock"),
            ("none", "e2e4 -clock", "e7e5 -clock"),
        ):
            with self.subTest(how=how):
                await self.switch_on()
                self.host.appboard.set_placement(START)
                self.assertEqual(await self.command("announce", how), "")
                self.shown.clear()
                self.helper.light("e2 e4")
                await until(self.texts)
                self.host.appboard.set_placement(AFTER_E4)
                await until(lambda: len(self.texts()) == 2)
                self.host.appboard.set_placement(AFTER_E4_E5)
                await until(lambda: len(self.texts()) == 3)
                quiet = "" if how in ("both", "clock") else " -clock"
                self.assertEqual(self.texts(), [app_move, "appboard_your_move" + quiet, own_move])
                self.assertEqual(self.shown[0].game.board_fen(), START)
                self.assertEqual(self.shown[2].game.board_fen(), AFTER_E4)
                await self.command("off")
                self.helper.requests.clear()
                self.shown.clear()
        self.assertEqual([item[1] for item in self.written], list(ANNOUNCE))
        self.assertEqual({item[0] for item in self.written}, {"app-board-announce"})
        self.assertEqual(await self.command("announce", "loudly"), "unknown command")

    async def test_another_move_than_the_app_has_shown(self):
        await self.switch_on()
        self.host.appboard.set_placement(START)
        self.helper.light("d2 d4")
        await until(lambda: "d2d4 +voice" in self.texts())
        self.host.appboard.set_placement(AFTER_E4)
        await until(lambda: self.texts()[-1] == "e2e4")
        self.assertTrue(self.shown[-1].instead)
        self.host.appboard.set_placement(AFTER_E4_E5)
        await until(lambda: self.texts()[-1] == "e7e5")
        self.assertFalse(self.shown[-1].instead)

    async def test_whose_turn_it_is(self):
        """Moves of both sides may be made in the app. The clock only says "your move" when that is right."""
        await self.switch_on()
        for names, uci, placement, text in (
            ("e2 e4", "e2e4", AFTER_E4, "appboard_your_move"),  # the app has White, as far as one can tell
            ("e7 e5", "e7e5", AFTER_E4_E5, "appboard_move_ok"),
        ):
            self.shown.clear()
            self.helper.light(names)
            await until(lambda: self.texts() == [uci + " +voice"])
            self.host.appboard.set_placement(placement)
            await until(lambda: self.texts() == [uci + " +voice", text])

    async def test_a_board_that_makes_the_move_of_the_app_itself(self):
        """The Citrine has it as soon as its lamps show it. The player still has to read it from the clock."""
        self.host.board_type = EBoard.CITRINE
        await self.switch_on()
        self.shown.clear()
        self.helper.light("e2 e4")
        await until(self.texts)
        self.host.appboard.set_placement(AFTER_E4)
        await until(lambda: self.host.shared["system_info"]["appboard"]["last_move"] == "e2e4")
        self.host.appboard.set_placement(AFTER_E4_E5)
        await until(lambda: len(self.texts()) > 1)
        self.assertEqual(self.texts(), ["e2e4 +voice", "e7e5"])

    async def test_squares_that_are_no_move(self):
        await self.switch_on()
        with patch("appboard.moves.SQUARES_AFTER", 0.1):
            self.helper.light("a3 c5 d6 h8")
            await until(lambda: "appboard_squares" in self.texts())
            self.assertEqual(self.shown[-1].argument, "a3 c5 d6")
            self.helper.light("a1 b1 c1 d1 e1 f1 g1 h1 a2")  # nobody can look at all of them
            await until(lambda: self.texts()[-1] == "appboard_differs +voice")

    async def use_mirror(self, board_type: EBoard) -> None:
        """Go on with an app that lights all differences to its game."""
        await self.helper.stop()
        self.helper = HelperWithMirror()
        await self.helper.start()
        self.host = Host(self.helper.path, board_type=board_type)
        hurry(self)

    async def test_the_app_has_another_position(self):
        """It is set up on the board, and then the game goes on with either side."""
        await self.use_mirror(EBoard.DGT)
        await self.switch_on("chessnut")
        board, page = self.host.appboard, self.host.shared["system_info"]
        for uci in "e2e4 e7e5 g1f3 b8c6 f1c4 g8f6 f3g5".split():
            self.helper.game.push_uci(uci)
        self.helper.look()
        await until(lambda: self.texts()[-1] == "appboard_differs +voice")
        self.assertTrue(page["appboard"]["differs"])
        board.set_placement("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQK3")  # somebody sets it up
        await until(lambda: self.texts()[-1] == "appboard_differs")  # the voice has said so already
        board.set_placement(self.helper.game.board_fen())
        await until(lambda: self.texts()[-1] == "appboard_agreed +voice")
        self.assertFalse(page["appboard"]["differs"])
        fen = self.helper.game.fen().split()
        self.helper.game.push_uci("d7d5")
        self.helper.look()
        await until(lambda: self.texts()[-1] == "d7d5 +voice")
        self.assertEqual(self.shown[-1].game.fen().split()[:2], fen[:2])  # Black is to move
        board.set_placement(self.helper.game.board_fen())
        await until(lambda: self.texts()[-1] == "appboard_your_move")
        await self.command("announce", "clock")
        self.helper.game.reset()
        self.helper.look()
        await until(lambda: self.texts()[-1] == "appboard_differs")

    async def test_the_events_of_the_main_loop(self):
        gate = self.host.appboard_gate_event
        self.assertFalse(await gate(Event.PAUSE_RESUME()))  # off: everything passes
        await self.switch_on()
        self.shown.clear()
        for event in (
            Event.LICHESS(action="on"),
            Event.APPBOARD(action="off", value="", from_clock=False),
            Event.SET_VOICE(type="", lang="", speaker="", speed=0),
            Event.PROMOTION(move=None, fen=""),
            Event.BOARD_CONNECTION_LOST(),
            Event.SHUTDOWN(dev="web"),
        ):
            self.assertFalse(await gate(event), type(event).__name__)
        for event in (
            Event.BEST_MOVE(move=None, ponder=None, inbook=False),
            Event.OUT_OF_TIME(color=chess.WHITE),
            Event.DRAWRESIGN(result=None),
        ):
            self.assertTrue(await gate(event), type(event).__name__)
        self.assertEqual(self.shown, [])
        for event in (
            Event.PAUSE_RESUME(),
            Event.TAKE_BACK(take_back=""),
            Event.NEW_ENGINE(eng={}, eng_text="", options={}, show_ok=False),
            Event.SET_INTERACTION_MODE(mode=Mode.PONDER, mode_text="", show_ok=False),
            Event.SETUP_POSITION(fen=chess.STARTING_FEN, uci960=False),
            Event.SWITCH_SIDES(),
        ):
            self.assertTrue(await gate(event), type(event).__name__)
            self.assertEqual(self.texts()[-1], "appboard_refused")

    async def test_the_pieces_go_to_the_app(self):
        await self.switch_on()
        self.assertTrue(await self.host.appboard_gate_event(Event.FEN(fen=AFTER_E4)))
        await until(lambda: self.helper.requests[-1] == {"do": "position", "placement": AFTER_E4})
        self.assertEqual(self.host.state.game, chess.Board())
        # the pieces were set up again just when the mode was switched on
        self.assertTrue(await self.host.appboard_gate_event(Event.NEW_GAME(pos960=518)))
        await until(lambda: self.helper.requests[-1] == {"do": "position", "placement": START})
        self.assertNotIn("appboard_refused", self.texts())
        # but the "new game" of the menu, with other pieces on the board, is refused
        self.host.placement = AFTER_E4
        self.assertTrue(await self.host.appboard_gate_event(Event.NEW_GAME(pos960=518)))
        self.assertIn("appboard_refused", self.texts())

    async def test_moving_on_the_page_needs_a_board_without_pieces(self):
        await self.switch_on()
        for action in ("move", "app_move", "new_game", "takeback", "take_over"):
            self.assertEqual(await self.command(action, "e2e4"), "the pieces are moved on the real board")
        await self.command("off")
        self.assertEqual(await self.command("move", "e2e4"), "the app board is switched off")

    async def test_moving_on_the_page(self):
        self.host = Host(self.helper.path, placement=AFTER_E4, board_type=EBoard.NOEBOARD)
        await self.switch_on()
        self.assertEqual(self.helper.requests[0]["placement"], START)  # there is no board to look at
        reader = self.host.appboard.reader
        with patch("appboard.session.HAND_PAUSE", 0):
            self.assertEqual(await self.command("app_move"), "the app has not shown a move")
            self.assertEqual(await self.command("move", "e2e4"), "")
            self.assertEqual(reader.board.board_fen(), AFTER_E4)
            self.helper.light("e7 e5")
            await until(lambda: reader.announced)
            self.assertEqual(await self.command("app_move"), "")
            self.assertEqual(reader.board.board_fen(), AFTER_E4_E5)
            self.assertEqual(await self.command("takeback"), "")
            self.assertEqual(reader.board.board_fen(), AFTER_E4)
            for text in ("", "e4", "e9e4", "h5h6", "a1a1"):
                self.assertEqual(await self.command("move", text), "this move is not possible")
            self.assertEqual(await self.command("move", "a1a5"), "")  # no move, but the piece is moved
            self.assertEqual(reader.pieces.piece_at(chess.A5), chess.Piece.from_symbol("R"))
            self.assertEqual(await self.command("new_game"), "")
            self.assertEqual(reader.board, chess.Board())
            self.assertEqual(await self.command("takeback"), "")  # nothing to take back
            self.assertEqual(await self.command("dance"), "unknown command")
        self.fired.clear()
        await self.command("off")
        self.assertEqual(self.fired, [])  # no real pieces to look at

    async def test_the_page_takes_over_the_position_of_the_app(self):
        await self.use_mirror(EBoard.NOEBOARD)
        await self.switch_on("chessnut")
        status, page = self.host.appboard_status, self.host.shared["system_info"]
        pieces, reason = "4k3/8/8/3q4/8/8/4P3/R3K3", "the app does not tell its position"
        self.assertFalse(status()["can_take_over"])
        self.assertEqual(await self.command("take_over"), reason)  # nothing is lit
        self.helper.game.set_board_fen(pieces)
        self.helper.look()
        await until(lambda: status()["differs"])
        self.assertTrue(status()["can_take_over"])
        taking = asyncio.create_task(self.command("take_over"))
        await until(lambda: page["appboard"]["asking"])
        self.assertFalse(page["appboard"]["can_take_over"])
        self.assertEqual(await taking, "")
        self.assertEqual(status()["pieces"], pieces)
        await until(lambda: self.texts()[-1] == "appboard_agreed +voice")
        self.assertFalse(page["appboard"]["asking"])
        self.helper.silent = True
        self.helper.light("e2 e4 a1 a5 h7")
        await until(lambda: status()["can_take_over"])
        self.assertEqual(await self.command("take_over"), reason)
        self.assertEqual(status()["pieces"], pieces)

    async def test_a_board_that_has_not_reported_yet(self):
        """PicoChess has empty squares for it then. The app gets the pieces of the game."""
        self.host.state.game.push_uci("e2e4")
        self.host.placement = NO_PIECES
        await self.switch_on()
        self.assertEqual(self.helper.requests[0]["placement"], AFTER_E4)
        await self.command("off")
        self.assertEqual(self.fired, [])

    async def test_a_promotion_on_the_page_is_a_queen(self):
        self.host = Host(self.helper.path, board_type=EBoard.NOEBOARD)
        await self.switch_on()
        reader = self.host.appboard.reader
        with patch("appboard.session.HAND_PAUSE", 0):
            self.host.appboard.set_placement("7k/P7/8/8/8/8/8/K7")
            self.assertEqual(await self.command("move", "a7a8"), "")
        self.assertEqual(reader.pieces.piece_at(chess.A8), chess.Piece.from_symbol("Q"))

    async def test_the_page_is_told_everything(self):
        await self.switch_on("chessnut")
        self.helper.light("e2 e4")
        status = self.host.appboard_status
        await until(lambda: status()["app_move"])
        self.assertEqual(
            {key: status()[key] for key in ("enabled", "state", "board", "label", "name", "announce", "virtual")},
            {
                "enabled": True,
                "state": "connected",
                "board": "chessnut",
                "label": "Chessnut Air",
                "name": "Chessnut Air",
                "announce": "both",
                "virtual": False,
            },
        )
        self.assertEqual((status()["lit"], status()["app_move"], status()["pieces"]), (["e2", "e4"], "e2e4", START))
        json.dumps(status())
        self.assertEqual(self.pages[-1]["event"], "SystemInfo")
        self.assertTrue(self.host.shared["appboard_log"])

    async def test_an_error_is_shown_once(self):
        self.assertEqual(await self.command("on", "pegasus"), "")
        await until(lambda: self.helper.requests)
        with self.assertLogs("appboard.host", "WARNING"):
            self.helper.state("error", "busy", "[Errno 16]")
            await until(lambda: "appboard_error" in self.texts())
        self.assertEqual(self.host.appboard_status()["reason"], "busy")

    async def test_lichess_has_to_wait(self):
        await self.switch_on()
        self.assertEqual(await LichessHostMixin.lichess_enable(self.host), "switch the app board off first")

    async def test_no_engine_is_asked_for_an_analysis(self):
        await self.switch_on()
        self.host.online_mode = lambda: False
        self.assertFalse(MainLoop.need_engine_analyser(self.host))
        self.assertFalse(MainLoop.tutor_analysis_enabled_for_current_mode(self.host))
        self.assertIsNone(await MainLoop.analyse(self.host))


class ClockTest(unittest.IsolatedAsyncioTestCase):
    """What the DGT clock shows, and what its buttons do."""

    def setUp(self):
        loop = asyncio.new_event_loop()
        self.addCleanup(loop.close)
        menu = display_tests.DummyMenu()
        menu._mode = Mode.NORMAL
        menu.exit_menu = Mock()
        menu.inside_main_menu = lambda: False
        menu.inside_picochess_time = lambda dev: False
        menu.inside_updt_menu = lambda: False
        self.display = DgtDisplay(DgtTranslate("some", 0x0F, "de", "version"), menu, TimeControl(), loop)
        self.clock: list = []
        self.fired: list = []
        for target, record in (("utilities.DispatchDgt.fire", self.clock), ("utilities.Observable.fire", self.fired)):
            patcher = patch(target, new=AsyncMock(side_effect=record.append))
            patcher.start()
            self.addCleanup(patcher.stop)

    async def show(self, text_id: str = "", **fields) -> None:
        await self.display._process_message(
            Message.APPBOARD(text_id=text_id, **({"clock": True, "voice": False} | fields))
        )

    async def show_move(self, uci: str, by_app: bool, board: chess.Board | None = None, clock: bool = True) -> None:
        await self.show(move=chess.Move.from_uci(uci), game=board or chess.Board(), by_app=by_app, clock=clock)

    def on_clock(self) -> str:
        """Return what the clock shows in the end, as text or as move."""
        for command in reversed(self.clock):
            if isinstance(command, Dgt.DISPLAY_MOVE):
                return command.move.uci()
            if isinstance(command, Dgt.DISPLAY_TEXT):
                return command.medium_text.strip()
        return ""

    async def press(self, *buttons: int) -> None:
        for button in buttons:
            await self.display._process_button(Message.DGT_BUTTON(button=button, dev="ser"))

    async def test_a_move_stays_until_the_next_news(self):
        await self.show("appboard_connected")
        self.assertTrue(self.display.appboard_is_on())
        self.assertEqual(self.on_clock(), "App da")
        await self.show_move("e2e4", by_app=True)
        moves = [command for command in self.clock if isinstance(command, Dgt.DISPLAY_MOVE)]
        self.assertEqual((moves[-1].maxtime, moves[-1].beep), (0, True))
        lights = [command for command in self.clock if isinstance(command, Dgt.LIGHT_SQUARES)]
        self.assertEqual(lights[-1].uci_move, "e2e4")  # for boards that do have lamps
        await self.show("appboard_your_move")
        self.assertEqual(self.on_clock(), "dein Zug")
        board = chess.Board()
        board.push_uci("e2e4")
        await self.show_move("e7e5", by_app=False, board=board)
        self.assertEqual((self.on_clock(), self.clock[-1].beep), ("e7e5", False))

    async def test_moves_are_kept_from_the_clock(self):
        await self.show("appboard_connected")
        await self.show_move("e2e4", by_app=True, clock=False)
        self.assertEqual(self.on_clock(), "App da")
        self.assertEqual(self.clock[-1].uci_move, "e2e4")  # a board with lamps shows it all the same
        await self.show("appboard_your_move", clock=False)
        self.assertIsInstance(self.clock[-1], Dgt.LIGHT_CLEAR)

    async def test_switching_off(self):
        self.display._exit_display = AsyncMock()
        await self.show("appboard_connected")
        await self.show_move("e2e4", by_app=True)
        await self.show()
        self.assertFalse(self.display.appboard_is_on())
        self.assertEqual(self.on_clock(), "App aus")
        self.display._exit_display.assert_awaited()

    async def test_a_notice_does_not_switch_it_on(self):
        for text_id in NOTICES:
            await self.show(text_id)
            self.assertFalse(self.display.appboard_is_on())
        await self.show("appboard_connected")
        await self.show_move("e2e4", by_app=True)
        await self.show("appboard_refused")
        texts = [command.medium_text.strip() for command in self.clock if isinstance(command, Dgt.DISPLAY_TEXT)]
        self.assertEqual(texts[-1], "AppBrett")
        self.assertEqual(self.on_clock(), "e2e4")  # the move comes back after it
        self.assertTrue(self.clock[-1].wait)

    async def test_the_menu(self):
        await self.show("appboard_connected")
        await self.press(4)
        self.assertEqual(self.on_clock(), "App aus")
        seen = []
        for _ in MENU_ITEMS:
            await self.press(3)
            seen.append(self.on_clock())
        self.assertEqual(
            seen,
            ["Uhr+Stim", "nur Uhr", "nur Stim", "ohneAnsg", "Pegasus", "Millenni", "Chessnut", "App aus"],
        )
        await self.press(1)
        self.assertEqual(self.on_clock(), "Chessnut")
        await self.press(0)
        self.assertEqual(self.on_clock(), "App da")
        self.assertEqual(self.fired, [])
        await self.press(4, 3, 3, 4)
        self.assertEqual(
            (self.fired[-1].action, self.fired[-1].value, self.fired[-1].from_clock), ("announce", "clock", True)
        )
        self.assertEqual(self.on_clock(), "App da")
        await self.press(4, 4)
        self.assertEqual(self.fired[-1].action, "off")

    async def test_a_move_covers_the_menu(self):
        await self.show("appboard_connected")
        await self.press(4)
        await self.show("appboard_waiting")  # not worth it
        self.assertEqual(self.on_clock(), "App aus")
        await self.show_move("e2e4", by_app=True)
        self.assertEqual(self.on_clock(), "e2e4")
        await self.press(3)  # not a menu any more
        self.assertEqual((self.on_clock(), self.fired), ("e2e4", []))

    async def test_the_left_button_repeats_the_last_move(self):
        await self.show("appboard_connected")
        await self.press(0)
        self.assertEqual(self.on_clock(), "App da")  # there is none yet
        await self.show_move("e2e4", by_app=True)
        await self.show("appboard_your_move")
        self.clock.clear()
        await self.press(0)
        self.assertEqual(self.clock[0].move.uci(), "e2e4")
        self.assertEqual(self.on_clock(), "dein Zug")
        self.assertTrue(self.clock[-1].wait)

    async def test_the_left_button_after_a_wrong_move(self):
        """The hand has put the opponent's piece on a wrong square, and the player wants to know where it belongs."""
        board = chess.Board()
        board.push_uci("e2e4")
        await self.show_move("g8f6", by_app=True, board=board)
        await self.show(move=chess.Move.from_uci("g8h6"), game=board, by_app=False, instead=True)
        self.assertEqual(self.on_clock(), "g8h6")
        self.clock.clear()
        await self.press(0)
        self.assertEqual(self.clock[0].move.uci(), "g8f6")
        self.assertEqual(self.on_clock(), "g8h6")

    async def test_the_other_buttons_and_the_lever_do_nothing(self):
        await self.show("appboard_connected")
        self.clock.clear()
        await self.press(1, 2, 3, 0x40, -0x40)
        self.assertEqual((self.clock, self.fired), ([], []))

    async def test_no_position_is_a_command(self):
        """Without the app board, queens and kings in the middle are commands of their own."""
        await self.show("appboard_connected")
        for placement in (START, "8/8/8/8/3K4/4k3/8/8", "rnbqkbnr/pppppppp/8/q7/8/8/PPPPPPPP/RNBQKBNR"):
            self.fired.clear()
            await self.display._process_fen(Message.DGT_FEN(fen=placement, raw=False))
            self.assertEqual([type(event) for event in self.fired], [Event.FEN])
            self.assertEqual(self.fired[0].fen, placement)
            self.assertTrue(self.display.have_seen_a_fen)  # commands are only taken after a first position

    async def test_nothing_else_writes_on_the_clock(self):
        await self.show("appboard_connected")
        await self.show_move("e2e4", by_app=True)
        self.clock.clear()
        await self.display._process_once_per_second()
        self.assertEqual(self.clock, [])
        await self.display._exit_display()
        self.assertEqual(self.on_clock(), "e2e4")
        # the board was away: its name is shown, but not the last move of the game that rests
        self.display.last_move, self.display.last_fen = chess.Move.from_uci("d2d4"), chess.STARTING_FEN
        self.clock.clear()
        name = Dgt.DISPLAY_TEXT(web_text="", large_text="USB e-Board", medium_text="USBboard", small_text="ok usb")
        await self.display._process_message(Message.DGT_EBOARD_VERSION(text=name, channel="USB"))
        self.assertIs(self.clock[0], name)
        self.assertEqual([command.move.uci() for command in self.clock[1:]], ["e2e4"])


class CitrineTest(unittest.IsolatedAsyncioTestCase):
    """A board that keeps the game itself. For an app it reports positions, and it is told the moves of the app."""

    async def asyncSetUp(self):
        self.fired, self.shown, self.sent = [], [], []
        for name, record in (("Observable.fire", self.fired), ("DisplayMsg.show", self.shown)):
            patcher = patch(f"eboard.citrine.board.{name}", new=AsyncMock(side_effect=record.append))
            patcher.start()
            self.addCleanup(patcher.stop)
        self.board = citrine.NovagBoard(asyncio.get_running_loop())
        self.board._heard = self.board._connected = True
        self.board._send = AsyncMock(side_effect=self.sent.append)
        display = citrine.NovagDisplay(self.board, asyncio.get_running_loop())
        self.queue = display.msg_queue
        consumer = asyncio.create_task(display.message_consumer())
        self.addCleanup(consumer.cancel)

    async def hear(self, *messages) -> None:
        """PicoChess says something: a move of the app, or how things stand."""
        for message in messages:
            if isinstance(message, str):
                message = Message.APPBOARD(text_id=message, clock=True, voice=False)
            await self.queue.put(message)
        await self.queue.join()

    async def move_of_the_app(self, uci: str) -> None:
        """Say it like the main loop does, and let the Citrine report it at once."""
        game = self.board._game.copy()
        move = chess.Move.from_uci(uci)
        await self.hear(Message.APPBOARD(move=move, game=game, by_app=True, instead=False, clock=True, voice=True))
        await self.board._handle_line(f"M {game.fullmove_number:3}{' ' if game.turn else ','}  {uci[:2]}-{uci[2:]}")

    def positions(self) -> list[str]:
        return [message.fen for message in self.shown if isinstance(message, Message.DGT_FEN)]

    async def test_an_app_gets_positions_and_the_engine_moves(self):
        game = chess.Board()
        await self.hear("appboard_starting", "appboard_waiting", "appboard_connected")
        self.assertEqual(self.positions(), [START])  # what it has reported to the engine were moves
        for by_app, uci in enumerate(("e2e4", "e7e5")):
            game.push_uci(uci)
            if by_app:
                await self.move_of_the_app(uci)
            else:
                await self.board._handle_line("M   1   e2-e4")
            self.assertEqual(self.positions()[-1], game.board_fen())
        self.assertEqual(self.sent, ["me7e5"] * 2)  # twice, or its lamps stay dark
        await self.hear(NOTICES[0], "appboard_takeback")
        await self.board._handle_line("T   1,  e7-e5")
        self.assertEqual(self.positions()[-1], AFTER_E4)
        await self.board._handle_line("New Game")
        self.assertEqual(self.positions()[-1], START)
        self.assertEqual(self.fired, [])
        await self.hear("", NOTICES[0])  # it is switched off, and a late notice changes nothing
        reported = len(self.positions())
        await self.board._handle_line("M   1   d2-d4")
        self.assertEqual([event.move.uci() for event in self.fired], ["d2d4"])
        self.assertEqual(len(self.positions()), reported)

    async def test_the_app_has_white(self):
        """The Citrine is told before the first move, like for an engine that plays White."""
        await self.hear("appboard_connected")
        await self.move_of_the_app("e2e4")
        await self.board._handle_line("M   1,  e7-e5")
        await self.move_of_the_app("g1f3")
        self.assertEqual(self.sent, ["F", "me2e4", "me2e4", "mg1f3", "mg1f3"])
        self.assertEqual(len(self.positions()), 4)


class VoiceTest(unittest.TestCase):
    """The moves of the app are spoken, and that it has another position."""

    def _speak(self, **fields) -> list:
        talker = Mock()
        talker.talk = AsyncMock()
        talker.talk_if_recorded = lambda clip: talker.talk([clip])
        talker.say_last_move = lambda game: [game.peek().uci()]
        talker.say_state = lambda game: []
        talker._lacks_one = lambda needed, dev: False
        talker.announcements = Announcements({"system_info": {}})
        for name in "say_move", "say_needed", "_tell_needed":
            setattr(talker, name, getattr(PicoTalkerDisplay, name).__get__(talker))
        asyncio.run(PicoTalkerDisplay.process_picotalker_messages(talker, Message.APPBOARD(**fields)))
        return [call.args[0] for call in talker.talk.await_args_list]

    def test_a_move(self):
        move, board = chess.Move.from_uci("e2e4"), chess.Board()
        said = self._speak(move=move, game=board, by_app=True, clock=True, voice=True)
        self.assertEqual(said, [["computer_move.ogg"], ["e2e4"]])
        self.assertEqual(board, chess.Board())  # the message is for others, too
        self.assertEqual(self._speak(move=move, game=board, by_app=True, clock=True, voice=False), [])
        self.assertEqual(self._speak(text_id="appboard_connected", clock=True, voice=False), [])

    def test_another_position(self):
        for text_id, clip in ("appboard_differs", "position_setup.ogg"), ("appboard_agreed", "ok.ogg"):
            self.assertEqual(self._speak(text_id=text_id, clock=True, voice=True), [[clip]])
            self.assertEqual(self._speak(text_id=text_id, clock=True, voice=False), [])
            for speaker in (REPO / "talker" / "voices" / "de").iterdir():
                self.assertTrue((speaker / clip).is_file(), speaker)


class MenuTest(unittest.IsolatedAsyncioTestCase):
    @patch("platform.machine")
    async def test_the_clock_menu_leads_to_the_boards(self, machine_mock):
        menu = menu_tests.TestDgtMenu.create_menu(self, machine_mock)
        menu.enter_game_menu()
        menu.menu_game = Game.APPBOARD
        self.assertEqual("AppBoard", (await menu.main_down()).medium_text.strip())
        self.assertEqual(MenuState.GAME_APPBOARD, menu.state)
        self.assertEqual("Pegasus", (await menu.main_down()).medium_text.strip())
        self.assertEqual("Chessnut", menu.main_left().medium_text.strip())
        self.assertEqual("Pegasus", menu.main_right().medium_text.strip())
        self.assertEqual("Millenni", menu.main_right().medium_text.strip())
        with patch("dgt.menu.Observable.fire", new=AsyncMock()) as fire, patch(
            "dgt.menu.DispatchDgt.fire", new=AsyncMock()
        ):
            await menu.main_down()
        event = fire.await_args.args[0]
        self.assertEqual(("on", "millennium", True), (event.action, event.value, event.from_clock))
        self.assertEqual(MenuState.TOP, menu.state)
        menu.enter_game_appboard_item_menu()
        self.assertEqual("AppBoard", menu.main_up().medium_text.strip())
        self.assertEqual("Game", menu.main_up().medium_text.strip()[:4])


class WebTest(unittest.IsolatedAsyncioTestCase):
    """The page and what the main page may still do."""

    async def _post(self, handler_class, arguments: dict, headers: dict | None = None, shared: dict | None = None):
        handler = Mock()
        handler.request.headers = headers or {"Host": "picochess.local", "Origin": "http://picochess.local"}
        handler.request.remote_ip = handler.request.host_name = "127.0.0.1"
        handler.get_argument.side_effect = lambda name, default="": arguments.get(name, default)
        handler.shared = shared or {}
        with patch("server.Observable.fire", new_callable=AsyncMock) as fire, patch(
            "server.DisplayMsg.show", new_callable=AsyncMock
        ) as show:
            await handler_class.post(handler)
        return handler, fire, show

    async def test_commands_of_the_page(self):
        handler, fire, _show = await self._post(AppBoardActionHandler, {"action": "on", "value": "pegasus"})
        event = fire.await_args.args[0]
        self.assertEqual((event.action, event.value, event.from_clock), ("on", "pegasus", False))
        handler.set_status.assert_not_called()

    async def test_what_is_refused(self):
        handler, fire, _show = await self._post(AppBoardActionHandler, {"action": "dance"})
        fire.assert_not_awaited()
        handler.set_status.assert_called_once_with(400)
        headers = {"Host": "picochess.local", "Origin": "http://evil.example"}
        handler, fire, _show = await self._post(AppBoardActionHandler, {"action": "off"}, headers)
        fire.assert_not_awaited()
        handler.set_status.assert_called_once_with(403)

    async def test_the_main_page_cannot_touch_the_game(self):
        shared = {"system_info": {"appboard": {"enabled": True, "state": "connected"}}}
        for action in sorted(APPBOARD_REFUSES):
            with self.subTest(action=action):
                handler, fire, show = await self._post(ChannelHandler, {"action": action}, shared=shared)
                fire.assert_not_awaited()
                handler.set_status.assert_called_once_with(409)
                self.assertEqual(show.await_args.args[0].text_id, "appboard_refused")

    async def test_which_piece_a_pawn_became(self):
        """The answer to a board that only knows occupied squares. Without it the board does not go on."""
        answer = {"action": "promotion", "source": "e7", "target": "e8", "promotion": "n", "fen": ""}
        shared = {"system_info": {"appboard": {"enabled": True, "state": "connected"}}}
        _handler, fire, _show = await self._post(ChannelHandler, answer, shared=shared)
        self.assertIsInstance(fire.await_args.args[0], Event.PROMOTION)
        self.assertEqual(fire.await_args.args[0].move.uci(), "e7e8n")

    def test_no_playing_help_is_served(self):
        self.assertFalse(_lichess_fair_play_lock({"system_info": {"appboard": {"enabled": False}}}))
        self.assertTrue(_lichess_fair_play_lock({"system_info": {"appboard": {"enabled": True}}}))

    @unittest.skipUnless(shutil.which("node"), "Node.js required")
    def test_the_browser_gives_no_help_either(self):
        script = (REPO / "web/picoweb/static/js/app.js").read_text(encoding="utf-8")
        start = script.index("function lichessFairPlayLock(")
        lock = script[start:].split("\n}")[0] + "\n}"
        for app_board, lichess in ((True, False), (False, True), (False, False)):
            status = json.dumps({"appboard": {"enabled": app_board}, "lichess": {"enabled": lichess}})
            program = f"var window = {{_picoSystemInfo: {status}}};\n{lock}\nconsole.log(lichessFairPlayLock());"
            answer = subprocess.run(["node", "-e", program], capture_output=True, text=True, check=True, timeout=10)
            self.assertEqual(answer.stdout.strip(), "true" if app_board or lichess else "false")

    def test_the_main_page_leads_to_it(self):
        page = (REPO / "web/picoweb/templates/clock.html").read_text(encoding="utf-8")
        self.assertIn("value:'appboard'", page)
        self.assertIn("item.value === 'appboard'", page)
        self.assertIn("App Board'", page)
        for language in SUPPORTED_LANGUAGES:
            translated = get_menu_source_map(language)["App Board"]
            self.assertEqual(translated == "App Board", language == "en", language)


class PagesTest(tornado.testing.AsyncHTTPTestCase):
    """The page as the web server delivers it."""

    def get_app(self):
        shared = {
            "system_info": {"appboard": {"enabled": True, "state": "waiting", "board": "pegasus"}},
            "appboard_log": [(0.0, "app: 40")],
        }
        return WebServer().make_app("dark", "merida", "dgt", shared)

    def test_the_page(self):
        answer = self.fetch("/appboard")
        self.assertEqual(answer.code, 200)
        page = answer.body.decode("utf-8")
        for key, board in BOARDS.items():
            self.assertIn(f'data-value="{key}"', page)
            self.assertIn(board.label, page)
        for german in PAGE_MESSAGES_DE.values():
            self.assertIn(json.dumps(german, ensure_ascii=False), page)

    def test_an_appliance_sets_the_service_up_by_itself(self):
        def message() -> list[str]:
            page = self.fetch("/appboard").body.decode("utf-8")
            return json.loads(page.split("MESSAGES = ")[1].split(";\n")[0])["no helper"]

        self.assertEqual(message(), list(REASONS["no helper"]))
        with patch("appliance.common.installed", return_value=True):
            self.assertEqual(message(), list(NO_HELPER_YET))

    def test_the_status(self):
        status = json.loads(self.fetch("/appboard/status").body)
        self.assertEqual((status["enabled"], status["state"], status["board"]), (True, "waiting", "pegasus"))
        self.assertEqual([line.split(" ", 1)[1] for line in status["log"]], ["app: 40"])

    def test_a_command(self):
        with patch("server.Observable.fire", new_callable=AsyncMock) as fire:
            answer = self.fetch("/appboard/action", method="POST", body="action=on&value=chessnut")
        self.assertEqual((answer.code, fire.await_args.args[0].value), (200, "chessnut"))


class HooksTest(unittest.IsolatedAsyncioTestCase):
    """The places in the files of the original where the app board joins in.

    The original is merged into this fork from time to time. These tests tell when a hook
    got lost on the way. The hooks that are not here are needed by the tests above.
    """

    def _main_loop(self, board: Mock | None, **state) -> MainLoop:
        main = object.__new__(MainLoop)
        main.appboard, main.lichess, main.engine, main.shared, main.board_type = board, None, None, {}, EBoard.DGT
        main.args = types.SimpleNamespace(app_board_announce="both")
        main.state = types.SimpleNamespace(**state)
        return main

    async def test_a_position_goes_to_the_app_and_not_to_the_game(self):
        board = Mock()
        await self._main_loop(board).process_main_events(Event.FEN(fen=AFTER_E4))
        board.set_placement.assert_called_once_with(AFTER_E4)

    async def test_a_command_is_carried_out(self):
        main = self._main_loop(None, position_checkpoint_restore_pending=False)
        with patch("appboard.host.write_picochess_ini"), patch("server.EventHandler.write_to_clients"):
            await main.process_main_events(Event.APPBOARD(action="announce", value="voice", from_clock=False))
        self.assertEqual(main.args.app_board_announce, "voice")

    async def test_bluetooth_is_given_back_when_picochess_ends(self):
        board = Mock(stop=AsyncMock())
        main = self._main_loop(board, fen_timer_running=False, stop_clock=AsyncMock(), picotutor=None)
        main.shutdown_requested, main._stop_engine_match = asyncio.Event(), AsyncMock()
        await main.pre_exit_or_reboot_cleanups()
        board.stop.assert_awaited_once_with()

    def test_the_options(self):
        given = {
            "app-board": "chessnut",
            "app-board-announce": "voice",
            "app-board-name": "Board 7",
            "app-board-classic": "false",
            "app-board-socket": "/tmp/board.sock",
        }
        with patch("sys.argv", ["picochess.py"] + [f"--{name}={value}" for name, value in given.items()]):
            options = Configuration()
        found = {name: getattr(options._args, name.replace("-", "_")) for name in given}
        self.assertEqual(found, given | {"app-board-classic": False})
        defaults = {name: options.parser.get_default(name.replace("-", "_")) for name in given}
        self.assertEqual(list(defaults.values()), ["", "both", "", True, ""])
        choices = {action.dest: action.choices for action in options.parser._actions}
        self.assertEqual(choices["app_board"], ["", *BOARDS])
        self.assertEqual(choices["app_board_announce"], list(ANNOUNCE))

    def test_where_a_board_says_how_it_is_connected(self):
        """The app board looks there before it takes the Bluetooth adapter."""
        connecting = inspect.getsource(DgtBoard._setup_serial_port)
        self.assertIn("self.device = device", connecting)
        self.assertIn('_success("/dev/rfcomm123")', connecting)
        self.assertIn("self.agent = ", inspect.getsource(ChessLinkBoard))
        self.assertIn("self.cl_brd = ", inspect.getsource(ChessLinkAgent))
        self.assertIn("self.trans = ", inspect.getsource(ChessLink))

    def test_the_start_of_picochess(self):
        """It cannot run here, so this is only a look at what is written there."""
        start = (REPO / "picochess.py").read_text(encoding="utf-8")
        self.assertIn("my_main.appboard_status_changed()", start)
        self.assertIn('Observable.fire(Event.APPBOARD(action="on", value=args.app_board, from_clock=False))', start)


class TextTest(unittest.TestCase):
    """Texts in both languages, and in step with the code."""

    def test_every_text_fits_the_clocks(self):
        for text_id in CLOCK_TEXTS:
            argument = "a1 b2" if text_id == "appboard_squares" else ""  # the clock shows as much as fits
            for web, large, medium, small in clock_text(text_id, argument):
                self.assertTrue(web, text_id)
                self.assertLessEqual(len(large), 11, (text_id, large))
                self.assertLessEqual(len(medium), 8, (text_id, medium))
                self.assertLessEqual(len(small), 6, (text_id, small))
                self.assertTrue((large + medium + small).isascii(), text_id)  # the clocks have no umlauts

    def test_every_text_that_is_used_exists(self):
        used = {item[2] for item in MENU_ITEMS} | set(STATE_TEXTS.values()) | set(NOTICES)
        used |= {"appboard_" + key for key in BOARDS} | {"appboard_" + how for how in ANNOUNCE}
        for name in ("host.py", "clock.py"):
            source = (REPO / "appboard" / name).read_text(encoding="utf-8")
            used |= set(re.findall(r'"(?:[A-Z]\d\d_)?(appboard_[a-z_]*[a-z])"', source)) - {"appboard_log"}
        self.assertEqual(used - set(CLOCK_TEXTS), set())
        self.assertEqual(set(CLOCK_TEXTS) - used - {"appboard_menu"}, set())

    def test_the_language_of_the_clock(self):
        for language, text in (("de", "dein Zug"), ("en", "yourmove"), ("nl", "jouw zet")):
            shown = DgtTranslate("none", 0, language, "version").text("N00_appboard_your_move")
            self.assertEqual(shown.medium_text, text)

    def test_the_page_knows_every_reason_in_german(self):
        source = (REPO / "appboard/host.py").read_text(encoding="utf-8")
        reasons = set(re.findall(r'(?:return|error =) "([^"]*[A-Za-z][^"]*)"', source))
        self.assertIn("unknown board", reasons)
        self.assertEqual(reasons, set(PAGE_MESSAGES_DE))

    def test_every_reason_for_an_error_has_a_sentence(self):
        reasons = set()
        for name, pattern in (
            ("adapter.py", r'errno\.\w+: "(\w+)"|AdapterError\("(\w+)"|\.get\(problem\.errno or 0, "(\w+)"\)'),
            ("helper.py", r'self\.state\("error", "([a-z ]+)"|session\.state\("error", "([a-z ]+)"|AdapterError\("(\w+)"'),
            ("session.py", r'_set_state\("error", "([a-z ]+)"'),
            ("link.py", r'"reason": "([a-z ]+)", "detail"'),
        ):
            source = (REPO / "appboard" / name).read_text(encoding="utf-8")
            for found in re.findall(pattern, source):
                reasons |= {found} if isinstance(found, str) else set(found)
        self.assertEqual(reasons - {""}, set(REASONS))
        self.assertEqual(reason_text("busy", True), REASONS["busy"][1])
        self.assertEqual(reason_text("something new", True), "something new")

    def test_what_the_radio_says_about_a_phone(self):
        source = (REPO / "appboard/radio.py").read_text(encoding="utf-8")
        said = set(re.findall(r'0x[0-9A-F]{2}: "([^"]+)"', source))
        self.assertEqual(said, set(DETAILS_DE))
        self.assertEqual(detail_text("out of range", False), "out of range")
        self.assertEqual(detail_text("out of range", True), "keine Verbindung mehr")


if __name__ == "__main__":
    unittest.main()
