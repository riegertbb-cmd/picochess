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

import asyncio
import logging
import os
import pathlib
import re
import tempfile
import time
import types
import unittest
from unittest.mock import AsyncMock, Mock, patch

import chess
import chess.pgn

import lichess as lichess_package
import tests.test_dgt_display as display_tests
import tests.test_menu as menu_tests

from dgt.api import Dgt, Event, Message
from dgt.display import DgtDisplay
from dgt.menu import MenuState
from dgt.translate import DgtTranslate
from dgt.util import EBoard, Game, GameResult, Mode, PicoCoach, PicoComment, PlayMode, TimeMode, Top
from lichess import LichessGame, LichessHttp, LichessHttpError, LichessSession, board_api_allows, read_token_file
from lichess.host import (
    ANNOUNCED_MOVE_REST,
    BOARD_ACTIONS,
    OWN_MOVE_REST,
    LichessHostMixin,
    lichess_blocks_event,
    lichess_board_problem,
    lichess_online,
)
from lichess.links import Link, Links
from lichess.page_texts import REASONS
from lichess.session import GAME_LEFT_TO_THE_APP
from lichess.web import ACTIONS
from lichess.texts import (
    CLOCK_MENU_ITEMS,
    CLOCK_TEXTS,
    CORRECTION_MEMORY,
    NOTICE_TEXT_IDS,
    clock_is_corrected,
    clock_text,
    expect_correction,
    is_correction,
    lichess_is_on,
    login_text_is_over,
    menu_start_index,
    set_clock_correction,
    set_menu_context,
    waiting_text_id,
)
from pgn import ModeInfo
from picostate import PicochessState
from mainloop import MainLoop
from picotalker import PicoTalkerDisplay
from server import (
    BookHandler,
    WebDisplay,
    _lichess_fair_play_lock,
)
from tests.lichess_fake import TOKEN, FakeLichess
from timecontrol import TimeControl
from uci.engine import FairPlayLock, UciEngine


def idle_session(game=None):
    """A session between two games, for the end of it."""
    return types.SimpleNamespace(
        enabled=True,
        game_in_progress=False,
        game=game,
        decline_before_leaving=AsyncMock(),
        stop=AsyncMock(),
    )


class FakeHost:
    """Stands in for PicoChess: a move list, an announced move and a call log."""

    def __init__(self, execute_opponent_moves: bool = True):
        self.moves: list[chess.Move] = []
        self.pending: chess.Move | None = None
        self.execute_opponent_moves = execute_opponent_moves
        self.install_works = True  # False: PicoChess could not take the server position over
        self.clock_follows = True  # False: the pieces are still being set up, the clock has to wait
        self.takes_moves = True  # False: the same for a move of the opponent
        self.look_again = False  # True: a move waits on the board, the next round has to come early
        self.looks = 0
        self.connections = 0
        self.texts_over = 0
        self.calls: list[tuple] = []
        self.session: LichessSession | None = None

    def play(self, uci: str) -> None:
        self.moves.append(chess.Move.from_uci(uci))
        assert self.session is not None
        self.session.local_position_changed()

    def execute_pending(self) -> None:
        assert self.pending is not None
        self.moves.append(self.pending)
        self.pending = None
        assert self.session is not None
        self.session.local_position_changed()

    def lichess_local_position(self):
        return list(self.moves), self.pending

    async def lichess_game_started(self, game):
        self.calls.append(("started", game.game_id))

    async def lichess_install_position(self, game):
        self.calls.append(("install", len(game.moves)))
        if self.install_works:
            self.moves = list(game.moves)
            self.pending = None

    async def lichess_opponent_move(self, game, move):
        self.calls.append(("move", move.uci()))
        if not self.takes_moves:
            return False
        if self.execute_opponent_moves:
            self.moves.append(move)
        else:
            self.pending = move
        return True

    async def lichess_look_at_board(self, game):
        self.looks += 1
        return self.look_again

    async def lichess_clock_changed(self, game):
        self.calls.append(("clock",))
        return self.clock_follows

    async def lichess_game_finished(self, game):
        self.calls.append(("finished", game.status, game.winner))

    async def lichess_notice(self, text):
        self.calls.append(("notice", text))

    async def lichess_connected(self):
        self.connections += 1

    async def lichess_text_over(self):
        self.texts_over += 1

    def lichess_status_changed(self):
        pass

    def names(self) -> list[str]:
        return [call[0] for call in self.calls]


async def wait_for(condition, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError("condition not reached in time")
        await asyncio.sleep(0.02)


class LichessSessionTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.fake = FakeLichess()
        await self.fake.start()
        self.host = FakeHost()
        self.session = LichessSession(LichessHttp(TOKEN, self.fake.url), self.host)
        self.host.session = self.session

    async def asyncTearDown(self):
        await self.session.stop()
        await self.fake.stop()

    async def connect(self):
        self.session.start()
        await wait_for(lambda: self.session.connected)

    async def test_account_is_verified_and_status_has_no_token(self):
        await self.connect()
        status = self.session.status()
        self.assertEqual("idle", status["state"])
        self.assertEqual("BoardPlayer", status["account"])
        self.assertNotIn(TOKEN, repr(status))
        self.assertNotIn(TOKEN, repr(self.session._http))

    async def test_connected_before_the_first_line_of_the_event_stream(self):
        """Without news the first line of Lichess takes seven seconds. A search must not have to wait for it."""
        self.fake.keep_alive = 60.0
        self.session.start()
        await wait_for(lambda: self.session.connected, 2.0)
        self.assertEqual("idle", self.session.status()["state"])
        self.assertEqual("", await self.session.seek(10, 5, False))
        await wait_for(lambda: "started" in self.host.names())

    async def test_own_moves_are_sent_and_replies_announced(self):
        await self.connect()
        game = self.fake.start_game(chess.WHITE)
        await wait_for(lambda: "started" in self.host.names())
        self.assertNotIn("install", self.host.names())

        self.host.play("e2e4")
        await wait_for(lambda: len(game.board.move_stack) == 1)
        game.push(chess.Move.from_uci("e7e5"))
        await wait_for(lambda: ("move", "e7e5") in self.host.calls)

        self.host.play("g1f3")
        await wait_for(lambda: len(game.board.move_stack) == 3)
        self.assertEqual(1, self.fake.requests.count(("POST", f"/api/board/game/{game.game_id}/move/e2e4")))
        self.assertEqual(1, self.fake.requests.count(("POST", f"/api/board/game/{game.game_id}/move/g1f3")))
        self.assertEqual("playing", self.session.status()["state"])

    async def test_opponent_moves_first_when_playing_black(self):
        await self.connect()
        game = self.fake.start_game(chess.BLACK)
        await wait_for(lambda: "started" in self.host.names())
        game.push(chess.Move.from_uci("d2d4"))
        await wait_for(lambda: ("move", "d2d4") in self.host.calls)
        self.assertEqual(chess.BLACK, self.session.game.color)
        self.host.play("d7d5")
        await wait_for(lambda: len(game.board.move_stack) == 2)

    async def test_announced_move_waits_for_the_board(self):
        self.host.execute_opponent_moves = False
        await self.connect()
        game = self.fake.start_game(chess.BLACK)
        game.push(chess.Move.from_uci("e2e4"))
        await wait_for(lambda: self.host.pending is not None)
        await asyncio.sleep(0.3)
        self.assertEqual(1, self.host.calls.count(("move", "e2e4")))
        self.assertNotIn("install", self.host.names())
        self.host.execute_pending()
        self.host.play("e7e5")
        await wait_for(lambda: len(game.board.move_stack) == 2)

    async def test_running_game_is_taken_over_after_a_restart(self):
        game = self.fake.start_game(chess.WHITE)
        for uci in ("e2e4", "e7e5", "g1f3"):
            game.board.push_uci(uci)
        await self.connect()
        await wait_for(lambda: ("install", 3) in self.host.calls)
        game.push(chess.Move.from_uci("b8c6"))
        await wait_for(lambda: ("move", "b8c6") in self.host.calls)

    async def test_wrong_local_move_is_replaced_by_the_server_position(self):
        await self.connect()
        game = self.fake.start_game(chess.BLACK)
        await wait_for(lambda: "started" in self.host.names())
        self.host.play("e2e4")  # the opponent's piece, moved by hand
        await wait_for(lambda: ("install", 0) in self.host.calls)
        self.assertEqual([], game.board.move_stack)

    async def test_resign_reports_the_server_result(self):
        await self.connect()
        game = self.fake.start_game(chess.WHITE)
        await wait_for(lambda: "started" in self.host.names())
        self.host.play("e2e4")
        await wait_for(lambda: len(game.board.move_stack) == 1)
        game.push(chess.Move.from_uci("e7e5"))
        await wait_for(lambda: ("move", "e7e5") in self.host.calls)
        self.assertEqual("", await self.session.resign())
        await wait_for(lambda: ("finished", "resign", chess.BLACK) in self.host.calls)
        self.assertFalse(self.session.game_in_progress)
        self.assertIn("0-1", self.session.last_result)

    async def test_abort_never_resigns(self):
        # The page asked "Really abort?", and the opponent moved while the question was open.
        game = await self.start_with_moves(chess.WHITE, "e2e4 e7e5")
        self.assertEqual("This game can no longer be aborted", await self.session.abort())
        self.assertEqual("started", game.status)
        self.session.game.moves.pop()  # the second move is still on its way to PicoChess
        self.assertEqual("This game can no longer be aborted", await self.session.abort())
        self.assertEqual("started", game.status)

    async def test_abort_ends_a_game_without_moves(self):
        await self.start_with_moves(chess.WHITE, "")
        self.assertEqual("", await self.session.abort())
        await wait_for(lambda: ("finished", "aborted", None) in self.host.calls)

    async def test_resign_before_the_second_move_aborts(self):
        await self.connect()
        game = self.fake.start_game(chess.WHITE)
        await wait_for(lambda: "started" in self.host.names())
        self.assertEqual("", await self.session.resign())
        await wait_for(lambda: ("finished", "aborted", None) in self.host.calls)
        self.assertEqual("aborted", game.status)

    async def test_mating_move_is_announced_before_the_result(self):
        await self.connect()
        game = self.fake.start_game(chess.WHITE)
        await wait_for(lambda: "started" in self.host.names())
        for own, reply in (("f2f3", "e7e5"), ("g2g4", "d8h4")):
            self.host.play(own)
            await wait_for(lambda: game.board.turn == chess.BLACK)
            game.push(chess.Move.from_uci(reply))
            await wait_for(lambda: ("move", reply) in self.host.calls)
        await wait_for(lambda: ("finished", "mate", chess.BLACK) in self.host.calls)
        self.assertLess(self.host.calls.index(("move", "d8h4")), self.host.calls.index(("finished", "mate", chess.BLACK)))

    async def test_finished_game_is_not_forced_onto_the_board_again(self):
        await self.connect()
        self.fake.start_game(chess.WHITE)
        await wait_for(lambda: "started" in self.host.names())
        await self.session.resign()
        await wait_for(lambda: "finished" in self.host.names())
        self.host.moves = [chess.Move.from_uci("d2d4")]  # the player moves pieces afterwards
        self.session.local_position_changed()
        await asyncio.sleep(0.3)
        self.assertNotIn("install", self.host.names())

    async def test_draw_offer_is_shown_and_can_be_accepted(self):
        await self.connect()
        game = self.fake.start_game(chess.WHITE)
        await wait_for(lambda: "started" in self.host.names())
        game.draw_offers.add(chess.BLACK)
        game.broadcast()
        await wait_for(lambda: ("notice", "draw?") in self.host.calls)
        self.assertTrue(self.session.status()["game"]["opponent_offers_draw"])
        self.assertEqual("", await self.session.offer_or_accept_draw())
        await wait_for(lambda: ("finished", "draw", None) in self.host.calls)

    async def test_offers_are_told_apart_when_playing_black(self):
        await self.connect()
        game = self.fake.start_game(chess.BLACK)
        game.push(chess.Move.from_uci("e2e4"))
        await wait_for(lambda: self.session.game is not None and self.session.game.moves)
        game.draw_offers.add(chess.WHITE)
        game.takeback_offers.add(chess.WHITE)
        game.broadcast()
        await wait_for(lambda: self.session.game.opponent_offers_draw)
        self.assertTrue(self.session.game.opponent_proposes_takeback)
        self.assertFalse(self.session.game.own_draw_offer)
        game.draw_offers, game.takeback_offers = {chess.BLACK}, {chess.BLACK}
        game.broadcast()
        await wait_for(lambda: self.session.game.own_draw_offer)
        self.assertFalse(self.session.game.opponent_offers_draw)
        self.assertFalse(self.session.game.opponent_proposes_takeback)

    async def test_an_offer_is_told_once_until_there_is_a_new_one(self):
        game = await self.start_with_moves(chess.WHITE, "e2e4 e7e5")
        for told in (1, 2):
            game.draw_offers.add(chess.BLACK)
            game.takeback_offers.add(chess.BLACK)
            for _ in range(3):
                game.broadcast()
                await asyncio.sleep(0.05)
            await wait_for(lambda: self.host.calls.count(("notice", "takeback?")) == told)
            self.assertEqual(told, self.host.calls.count(("notice", "draw?")))
            game.draw_offers.clear()
            game.takeback_offers.clear()
            game.broadcast()
            await wait_for(lambda: not self.session.game.opponent_proposes_takeback)
            await asyncio.sleep(0.05)

    async def test_games_the_board_cannot_play_are_only_reported(self):
        await self.connect()
        for number, (more, notice) in enumerate(
            (({"compat": {"board": False}}, "too fast"), ({"variant": {"key": "atomic"}}, "variant"))
        ):
            self.fake._broadcast_event({"type": "gameStart", "game": {"gameId": f"odd{number}", **more}})
            await wait_for(lambda: ("notice", notice) in self.host.calls)
            self.assertEqual(GAME_LEFT_TO_THE_APP[notice], self.session.status()["seek_error"])  # for the page
        self.assertFalse(self.session.game_in_progress)
        self.assertFalse([path for _method, path in self.fake.requests if "game/stream" in path])
        self.fake.start_game(chess.WHITE)
        await wait_for(lambda: "started" in self.host.names())
        self.assertEqual("", self.session.status()["seek_error"])

    async def test_game_without_a_clock_is_told_when_it_begins(self):
        # against its computer or a friend, Lichess proposes such a game
        await self.connect()
        unlimited = {"type": "gameStart", "game": {"gameId": "nolimit1", "speed": "correspondence"}}
        self.fake._broadcast_event(unlimited)  # reported with the connection: it runs in the app for days, perhaps
        await wait_for(lambda: self.session._opened_at > 0)
        await asyncio.sleep(0.1)
        self.assertNotIn("notice", self.host.names())
        self.assertEqual("", self.session.status()["seek_error"])
        with patch("lichess.session.RUNNING_GAMES_WITHIN", 0.0):
            self.fake._broadcast_event(unlimited)
            await wait_for(lambda: ("notice", "unsupported") in self.host.calls)
        self.assertEqual("the board plays only standard chess with a clock", self.session.status()["seek_error"])
        await asyncio.sleep(0.1)
        self.assertFalse([path for _method, path in self.fake.requests if "game/stream" in path])

    async def test_nothing_is_told_about_another_game_while_one_is_played(self):
        await self.start_with_moves(chess.WHITE, "")
        self.host.calls.clear()
        with patch("lichess.session.RUNNING_GAMES_WITHIN", 0.0):
            for number, more in enumerate(
                ({"speed": "correspondence"}, {"compat": {"board": False}}, {"variant": {"key": "atomic"}})
            ):
                self.fake._broadcast_event({"type": "gameStart", "game": {"gameId": f"odd{number}", **more}})
            await asyncio.sleep(0.2)
        self.assertNotIn("notice", self.host.names())
        self.assertEqual("", self.session.status()["seek_error"])
        self.assertTrue(self.session.game_in_progress)

    async def test_waiting_game_that_is_over_is_not_begun(self):
        first = await self.start_with_moves(chess.WHITE, "")
        second = self.fake.start_game(chess.BLACK)
        await wait_for(lambda: self.session._waiting_start is not None)
        self.fake._broadcast_event({"type": "gameFinish", "game": {"gameId": "another"}})
        self.fake._broadcast_event({"type": "gameFinish", "game": {"gameId": second.game_id}})
        await wait_for(lambda: self.session._waiting_start is None)
        first.finish("aborted", None)
        await wait_for(lambda: "finished" in self.host.names())
        await asyncio.sleep(0.2)
        self.assertNotIn(("started", second.game_id), self.host.calls)

    async def test_challenges_that_are_not_for_the_player_are_left_alone(self):
        await self.connect()
        for change in (
            {"direction": "out"},
            {"challenger": {"id": "BoardPlayer", "name": "BoardPlayer"}, "direction": None},  # to somebody else
            {"status": "accepted"},
            {"id": ""},
            {"initialFen": "8/8/8/4k3/8/4K3/4P3/8 w - - 0 1"},
            {"timeControl": {"type": "correspondence", "daysPerTurn": 3}},
        ):
            challenge = dict(self.fake.send_challenge("chal0009", variant="chess960"), variant={"key": "standard"})
            self.fake._broadcast_event({"type": "challenge", "challenge": {**challenge, **change}})
        await asyncio.sleep(0.2)
        self.assertIsNone(self.session.challenge)
        self.assertNotIn(("notice", "challenge"), self.host.calls)
        self.fake._broadcast_event(
            {"type": "challenge", "challenge": {**challenge, "timeControl": {"type": "clock", "limit": 900, "increment": 10}}}
        )
        await wait_for(lambda: self.session.challenge is not None)
        self.assertEqual("15+10", self.session.challenge["clock"])

    async def test_withdrawn_challenge_cannot_be_accepted(self):
        await self.connect()
        self.assertEqual("no challenge", await self.session.answer_challenge(True))
        self.fake.send_challenge("chal0001")
        await wait_for(lambda: self.session.challenge is not None)
        self.fake.challenges.clear()  # withdrawn, and the news of it are still on their way
        with self.assertLogs("lichess.session", level=logging.WARNING):
            self.assertEqual("no challenge", await self.session.answer_challenge(True))
        self.assertIsNone(self.session.challenge)
        self.assertEqual(1, self.host.texts_over)

    async def test_accepting_a_challenge_ends_the_search(self):
        self.fake.seek_delay = 30.0
        await self.connect()
        self.assertEqual("", await self.session.seek(10, 0, False))
        await wait_for(lambda: self.fake.active_seeks == 1)
        self.fake.send_challenge("chal0001")
        await wait_for(lambda: self.session.challenge is not None)
        self.assertEqual("", await self.session.answer_challenge(True))
        self.assertEqual("", self.session.seeking)
        await wait_for(lambda: self.fake.active_seeks == 0)
        await wait_for(lambda: self.session.game_in_progress)
        self.fake.send_challenge("chal0002")
        await wait_for(lambda: self.session.challenge is not None)
        self.assertEqual(1, self.host.calls.count(("notice", "challenge")))  # not during a game
        for refused in (await self.session.answer_challenge(True), await self.session.seek(10, 0, False)):
            self.assertEqual("game in progress", refused)
        self.assertIn("chal0002", self.fake.challenges)

    async def test_a_bot_account_is_turned_away(self):
        bot = {"id": "boardplayer", "username": "BoardPlayer", "title": "BOT"}
        with patch.dict(self.fake.tokens, {TOKEN: (bot, "board:play")}):
            with self.assertLogs("lichess.session", level=logging.ERROR):
                self.session.start()
                await wait_for(lambda: self.session.error == "bot account")
        await asyncio.sleep(0.1)
        self.assertFalse(self.session.connected)
        self.assertEqual(0, self.host.connections)
        self.assertEqual("not connected", await self.session.seek(10, 0, False))
        self.assertEqual([("GET", "/api/account")], self.fake.requests)

    def test_every_opponent_has_a_name(self):
        session = LichessSession(Mock(), FakeHost())
        session._account_id = "boardplayer"
        own, clock = {"id": "BoardPlayer", "name": "BoardPlayer", "rating": 1600}, {"initial": 600000, "increment": 5000}
        for other, name, rating in (
            ({"id": "x", "name": "X", "rating": 1500}, "X", 1500),
            ({"aiLevel": 3}, "Stockfish 3", None),
            ({}, "?", None),
        ):
            for color in chess.COLORS:
                players = {"white": own, "black": other} if color else {"white": other, "black": own}
                self.assertTrue(session._on_game_full("game", {**players, "clock": clock, "state": {}}))
                game = session.game
                self.assertEqual((color, "BoardPlayer", 1600), (game.color, game.own_name, game.own_rating))
                self.assertEqual((name, rating), (game.opponent, game.opponent_rating))
        for odd in ({"white": other, "black": other}, {"clock": None}, {"variant": {"key": "atomic"}}, {"initialFen": "8/8"}):
            self.assertFalse(session._on_game_full("game", {**players, "clock": clock, "state": {}, **odd}), odd)

    async def test_challenge_is_offered_and_accepted_only_on_command(self):
        await self.connect()
        self.fake.send_challenge("chal0001", minutes=5, increment=3, rated=True, challenger_color="white")
        await wait_for(lambda: ("notice", "challenge") in self.host.calls)
        challenge = self.session.status()["challenge"]
        self.assertEqual(("Opponent", 1500, "5+3", True), tuple(challenge[k] for k in ("from", "rating", "clock", "rated")))
        self.assertEqual("black", challenge["color"])  # the challenger took White
        await asyncio.sleep(0.3)
        self.assertNotIn("started", self.host.names())  # nothing is accepted by itself
        self.assertEqual("", await self.session.answer_challenge(True))
        await wait_for(lambda: "started" in self.host.names())
        self.assertIsNone(self.session.status()["challenge"])
        self.assertEqual(chess.BLACK, self.session.game.color)

    async def test_every_challenge_is_told_once(self):
        await self.connect()
        for challenge_id in ("chal0001", "chal0001", "chal0002"):  # repeated at every connection
            self.fake.send_challenge(challenge_id)
        await wait_for(lambda: self.session.challenge is not None and self.session.challenge["id"] == "chal0002")
        await asyncio.sleep(0.1)
        self.assertEqual(2, self.host.calls.count(("notice", "challenge")))
        self.fake.cancel_challenge("chal0001")  # not the one that is offered
        await asyncio.sleep(0.1)
        self.assertIsNotNone(self.session.challenge)

    async def test_offers_made_before_the_start_are_told(self):
        game = self.fake.start_game(chess.WHITE)
        game.draw_offers.add(chess.BLACK)
        game.takeback_offers.add(chess.BLACK)
        await self.connect()
        await wait_for(lambda: ("notice", "takeback?") in self.host.calls)
        self.assertIn(("notice", "draw?"), self.host.calls)

    async def test_challenge_can_be_declined_or_withdrawn(self):
        await self.connect()
        self.fake.send_challenge("chal0001")
        await wait_for(lambda: self.session.challenge is not None)
        self.assertEqual("", await self.session.answer_challenge(False))
        self.assertNotIn("chal0001", self.fake.challenges)
        self.assertEqual(1, self.host.texts_over)  # the clock goes on offering it otherwise
        self.assertEqual("no challenge", await self.session.answer_challenge(True))
        self.fake.send_challenge("chal0002")
        await wait_for(lambda: self.session.challenge is not None)
        self.fake.cancel_challenge("chal0002")
        await wait_for(lambda: self.host.texts_over == 2)
        self.assertIsNone(self.session.challenge)
        self.assertNotIn("started", self.host.names())

    async def test_challenge_accepted_in_the_app_is_not_offered_after_the_game(self):
        await self.connect()
        self.fake.send_challenge("chal0001")
        await wait_for(lambda: self.session.challenge is not None)
        self.fake.challenges.pop("chal0001")  # accepted on the phone; Lichess only tells of the game
        game = self.fake.start_game(chess.BLACK, game_id="chal0001")
        await wait_for(lambda: ("started", "chal0001") in self.host.calls)
        game.finish("resign", chess.BLACK)
        await wait_for(lambda: ("finished", "resign", chess.BLACK) in self.host.calls)
        self.assertIsNone(self.session.status()["challenge"])

    async def test_reason_of_a_refused_search_is_kept_for_the_page(self):
        await self.connect()
        reason = "Banned from playing for 29 minutes. Reason: Too many aborts, unplayed games, or rage quits."
        self.fake.refusals["/api/board/seek"] = (403, reason)
        self.assertEqual("", await self.session.seek(10, 5, False))
        await wait_for(lambda: ("notice", "seek error") in self.host.calls)
        await wait_for(lambda: self.session.status()["state"] == "idle")
        self.assertEqual(reason, self.session.status()["seek_error"])
        self.fake.refusals.clear()
        self.assertEqual("", await self.session.seek(10, 5, False))
        self.assertEqual("", self.session.status()["seek_error"])  # the next search starts afresh
        await wait_for(lambda: self.session.game_in_progress)
        self.assertEqual("", self.session.status()["seek_error"])

    async def test_too_many_requests_are_recognised_on_the_streams(self):
        # Lichess answers HTTP 406 instead when it does not find the one format it knows in the header.
        self.fake.refusals["/api/stream/event"] = (429, "Too many requests. Try again later.")
        with self.assertRaises(LichessHttpError) as refused:
            async for _line in self.session._http.stream("GET", "/api/stream/event"):
                pass
        self.assertEqual((429, "Too many requests. Try again later."), (refused.exception.status, refused.exception.message))

    async def test_challenge_the_board_cannot_play_is_left_alone(self):
        await self.connect()
        self.fake.send_challenge("chal0003", variant="chess960")
        await asyncio.sleep(0.5)
        self.assertIsNone(self.session.challenge)
        self.assertIn("chal0003", self.fake.challenges)  # neither accepted nor declined
        self.assertNotIn(("notice", "challenge"), self.host.calls)

    async def test_takeback_request_is_shown(self):
        await self.connect()
        game = self.fake.start_game(chess.WHITE)
        await wait_for(lambda: "started" in self.host.names())
        game.takeback_offers.add(chess.BLACK)
        game.broadcast()
        await wait_for(lambda: ("notice", "takeback?") in self.host.calls)

    async def test_seek_only_for_rapid_and_slower(self):
        await self.connect()
        self.assertNotEqual("", await self.session.seek(5, 0, False))
        self.assertEqual(0, self.fake.active_seeks)
        self.assertEqual("", await self.session.seek(10, 5, True))
        await wait_for(lambda: self.session.game_in_progress)
        game = next(iter(self.fake.games.values()))
        self.assertTrue(game.rated)
        self.assertEqual(600000, game.initial_ms)
        await wait_for(lambda: self.session.seeking == "")

    async def test_cancelled_seek_closes_the_connection(self):
        self.fake.seek_delay = 30.0
        await self.connect()
        self.assertEqual("", await self.session.seek(15, 10, False))
        await wait_for(lambda: self.fake.active_seeks == 1)
        await self.session.cancel_seek()
        await wait_for(lambda: self.fake.active_seeks == 0)
        self.assertEqual({}, self.fake.games)

    async def test_the_bot_api_is_never_called(self):
        await self.connect()
        game = self.fake.start_game(chess.WHITE)
        await wait_for(lambda: "started" in self.host.names())
        self.host.play("e2e4")
        await wait_for(lambda: len(game.board.move_stack) == 1)
        await self.session.resign()
        self.assertFalse([path for _method, path in self.fake.requests if "/api/bot" in path])

    async def start_with_moves(self, color: chess.Color, moves: str):
        """Attach a new game and play ``moves`` for both sides."""
        await self.connect()
        game = self.fake.start_game(color)
        await wait_for(lambda: "started" in self.host.names())
        for uci in moves.split():
            if game.board.turn == color:
                count = len(game.board.move_stack)
                self.host.play(uci)
                await wait_for(lambda: len(game.board.move_stack) == count + 1)
            else:
                game.push(chess.Move.from_uci(uci))
                await wait_for(lambda: ("move", uci) in self.host.calls)
        return game

    async def test_second_game_is_not_mixed_up_with_the_first(self):
        first = await self.start_with_moves(chess.WHITE, "e2e4 e7e5")
        first.finish("resign", chess.WHITE)
        await wait_for(lambda: "finished" in self.host.names())
        self.host.calls.clear()
        self.fake.game_stream_delay = 0.5  # the old game is still known for a while
        second = self.fake.start_game(chess.BLACK)
        await asyncio.sleep(0.2)
        self.session.local_position_changed()
        await wait_for(lambda: ("started", second.game_id) in self.host.calls)
        self.assertNotIn(("started", first.game_id), self.host.calls)
        self.assertNotIn("finished", self.host.names())
        second.finish("aborted", None)
        await wait_for(lambda: ("finished", "aborted", None) in self.host.calls)

    async def test_moves_left_on_the_board_are_not_played_in_a_new_game(self):
        self.host.moves = [chess.Move.from_uci("e2e4")]  # tried out before the game began
        await self.connect()
        game = self.fake.start_game(chess.WHITE)
        await wait_for(lambda: ("install", 0) in self.host.calls)
        await asyncio.sleep(0.2)
        self.assertEqual([], game.board.move_stack)
        self.host.play("d2d4")
        await wait_for(lambda: len(game.board.move_stack) == 1)
        self.assertEqual("d2d4", game.board.peek().uci())

    async def test_leftover_equal_to_the_server_position_is_set_up_as_well(self):
        # the same first move by chance: colour and clock still have to be set
        self.host.moves = [chess.Move.from_uci("e2e4")]
        game = self.fake.start_game(chess.BLACK)
        game.board.push_uci("e2e4")
        await self.connect()
        await wait_for(lambda: ("install", 1) in self.host.calls)

    async def test_next_move_is_sent_after_the_opponent_took_back(self):
        game = await self.start_with_moves(chess.WHITE, "e2e4 e7e5 g1f3")
        game.take_back(2)  # the opponent wants another reply than e5
        await wait_for(lambda: ("install", 1) in self.host.calls)
        game.push(chess.Move.from_uci("c7c5"))
        await wait_for(lambda: ("move", "c7c5") in self.host.calls)
        self.host.play("g1f3")
        await wait_for(lambda: len(game.board.move_stack) == 3)

    async def test_the_same_moves_can_be_played_again_after_a_takeback(self):
        game = await self.start_with_moves(chess.WHITE, "e2e4 e7e5 g1f3")
        game.take_back(2)
        await wait_for(lambda: ("install", 1) in self.host.calls)
        self.host.calls.clear()
        game.push(chess.Move.from_uci("e7e5"))
        await wait_for(lambda: ("move", "e7e5") in self.host.calls, timeout=2.0)
        self.host.play("g1f3")
        await wait_for(lambda: len(game.board.move_stack) == 3)

    async def test_own_takeback_in_the_app_reaches_the_board(self):
        game = await self.start_with_moves(chess.WHITE, "e2e4 e7e5 g1f3")
        game.take_back(1)
        await wait_for(lambda: ("install", 2) in self.host.calls)
        self.host.play("f1c4")
        await wait_for(lambda: len(game.board.move_stack) == 3)
        self.assertEqual("f1c4", game.board.peek().uci())

    async def test_another_move_can_be_sent_after_a_refused_one(self):
        game = await self.start_with_moves(chess.WHITE, "")
        self.host.play("e2e5")  # Lichess refuses it
        await wait_for(lambda: ("install", 0) in self.host.calls)
        self.host.play("e2e4")
        await wait_for(lambda: len(game.board.move_stack) == 1)

    async def test_lost_answer_does_not_take_the_move_back(self):
        game = await self.start_with_moves(chess.WHITE, "")
        self.fake.lose_move_answers = 1
        self.fake.lost_connections += 1  # the game stream does not tell either that the move has arrived
        self.host.play("e2e4")
        path = ("POST", f"/api/board/game/{game.game_id}/move/e2e4")
        with self.assertLogs("lichess.session", level=logging.WARNING):
            await wait_for(lambda: self.fake.requests.count(path) == 2, timeout=6.0)
            game.push(chess.Move.from_uci("e7e5"))
            await wait_for(lambda: ("move", "e7e5") in self.host.calls)
        self.host.play("g1f3")  # the refusal of the repeated move is settled and concerns no later move
        await wait_for(lambda: len(game.board.move_stack) == 3)
        self.assertNotIn("install", self.host.names())
        self.assertNotIn(("notice", "move error"), self.host.calls)

    async def test_answer_that_never_comes_does_not_hold_up_the_opponent(self):
        game = await self.start_with_moves(chess.WHITE, "")
        self.fake.unanswered_moves.append(True)
        with self.assertLogs("lichess.session", level=logging.WARNING):
            self.host.play("e2e4")
            await wait_for(lambda: len(game.board.move_stack) == 1)
            game.push(chess.Move.from_uci("e7e5"))
            await wait_for(lambda: ("move", "e7e5") in self.host.calls, timeout=2.0)
        self.host.play("g1f3")
        await wait_for(lambda: len(game.board.move_stack) == 3)
        self.assertEqual(1, self.fake.requests.count(("POST", f"/api/board/game/{game.game_id}/move/e2e4")))
        self.assertNotIn("install", self.host.names())

    async def test_found_opponent_exposes_a_dead_event_stream(self):
        await self.connect()
        self.fake.lost_connections += 1  # the game that was found is never announced there
        with (
            patch("lichess.session.GAME_SHOWN_WITHIN", 0.3),
            self.assertLogs("lichess.session", level=logging.WARNING),
        ):
            self.assertEqual("", await self.session.seek(10, 5, False))
            await wait_for(lambda: self.session.game_in_progress, timeout=2.0)
        self.assertNotIn(("notice", "no opponent"), self.host.calls)

    async def test_accepted_challenge_exposes_a_dead_event_stream(self):
        await self.connect()
        self.fake.send_challenge("chal0001")
        await wait_for(lambda: self.session.challenge is not None)
        self.fake.lost_connections += 1
        with (
            patch("lichess.session.GAME_SHOWN_WITHIN", 0.3),
            self.assertLogs("lichess.session", level=logging.WARNING),
        ):
            self.assertEqual("", await self.session.answer_challenge(True))
            await wait_for(lambda: ("started", "chal0001") in self.host.calls, timeout=2.0)

    async def test_game_is_expected_while_there_is_no_event_stream(self):
        await self.connect()
        port = self.fake.port
        await self.fake.stop()
        await wait_for(lambda: not self.session.connected)
        self.session._expect_game()  # between two attempts there is nothing to end
        await self.fake.start(port)
        await wait_for(lambda: self.session.connected, timeout=4.0)

    async def test_login_ends_when_the_connection_stands(self):
        """The clock shows "login" until then, but in a game it has more important things to show."""
        self.assertEqual(0, self.host.connections)
        await self.connect()
        await wait_for(lambda: self.host.connections == 1)
        port = self.fake.port
        for playing, connections in ((False, 2), (True, 2)):
            if playing:
                self.fake.start_game(chess.WHITE)
                await wait_for(lambda: self.session.game_in_progress)
            await self.fake.stop()
            await wait_for(lambda: not self.session.connected)
            await self.fake.start(port)
            await wait_for(lambda: self.session.connected, timeout=4.0)
            await asyncio.sleep(0.05)
            self.assertEqual(connections, self.host.connections)

    async def test_search_that_ends_without_a_game_is_told(self):
        await self.connect()
        with patch.object(self.fake, "start_game"), patch("lichess.session.NO_GAME_AFTER", 0.5):
            self.assertEqual("", await self.session.seek(10, 5, False))
            await wait_for(lambda: ("notice", "no opponent") in self.host.calls)
        self.assertEqual("nobody answered the search", self.session.status()["seek_error"])

    async def test_result_does_not_wait_for_an_answer_that_never_comes(self):
        game = await self.start_with_moves(chess.WHITE, "e2e4 e7e5")
        self.fake.unanswered_moves.append(False)  # it does not count: the opponent has just resigned
        with self.assertLogs("lichess.session", level=logging.WARNING):
            self.host.play("g1f3")
            await wait_for(lambda: not self.fake.unanswered_moves)
            game.finish("resign", chess.WHITE)
            await wait_for(lambda: ("finished", "resign", chess.WHITE) in self.host.calls, timeout=2.0)

    async def test_move_that_never_arrived_is_sent_again(self):
        game = await self.start_with_moves(chess.WHITE, "")
        self.fake.unanswered_moves.append(False)
        with (
            patch("lichess.session.MOVE_ANSWER_WITHIN", 0.3),
            self.assertLogs("lichess.session", level=logging.WARNING),
        ):
            self.host.play("e2e4")
            await wait_for(lambda: len(game.board.move_stack) == 1, timeout=3.5)
        self.assertNotIn("install", self.host.names())

    async def test_lost_answer_to_a_resignation_is_no_error(self):
        game = await self.start_with_moves(chess.WHITE, "e2e4 e7e5")

        async def resign_without_an_answer(_method, _path):
            game.finish("resign", chess.BLACK)
            await wait_for(lambda: self.session.game.finished)
            raise LichessHttpError(0, "connection to 127.0.0.1 failed: TimeoutError")

        with (
            patch.object(self.session._http, "request", resign_without_an_answer),
            self.assertLogs("lichess.session", level=logging.WARNING),
        ):
            self.assertEqual("", await self.session.resign())

    async def test_accepted_move_exposes_a_dead_game_stream(self):
        game = await self.start_with_moves(chess.WHITE, "")
        self.fake.lost_connections += 1
        with patch("lichess.session.MOVE_SHOWN_WITHIN", 0.3), self.assertLogs("lichess.session", level=logging.WARNING):
            self.host.play("e2e4")
            await wait_for(lambda: len(game.board.move_stack) == 1)
            game.push(chess.Move.from_uci("e7e5"))
            await wait_for(lambda: ("move", "e7e5") in self.host.calls, timeout=1.5)
        self.assertNotIn("install", self.host.names())

    async def test_refused_move_is_judged_by_the_present_state_of_the_game(self):
        game = await self.start_with_moves(chess.WHITE, "")
        self.fake.lost_connections += 1
        game.finish("resign", chess.WHITE)  # unknown here, because the stream is dead
        with self.assertLogs("lichess.session", level=logging.WARNING):
            self.host.play("e2e4")
            await wait_for(lambda: ("finished", "resign", chess.WHITE) in self.host.calls, timeout=1.5)
        self.assertNotIn(("notice", "move error"), self.host.calls)
        self.assertNotIn("install", self.host.names())

    async def test_move_sent_while_the_game_stream_is_down(self):
        game = await self.start_with_moves(chess.WHITE, "e2e4 e7e5")
        self.fake.refuse_game_streams = 500
        with self.assertLogs(level=logging.WARNING) as logs:
            for queue in game.listeners:
                queue.put_nowait(None)
            await wait_for(lambda: not game.listeners)
            self.host.play("g1f3")
            await wait_for(lambda: len(game.board.move_stack) == 3)
            await wait_for(lambda: any("game stream" in line for line in logs.output))
            game.push(chess.Move.from_uci("b8c6"))
            self.fake.refuse_game_streams = 0
            await wait_for(lambda: ("move", "b8c6") in self.host.calls)
        self.assertFalse([line for line in logs.output if line.startswith("ERROR")])
        self.assertEqual(game.board.move_stack, self.host.moves)

    async def test_silent_streams_are_replaced(self):
        self.fake.keep_alive = 0.1
        with (
            patch("lichess.session.STREAM_IDLE_TIMEOUT", 0.4),
            self.assertLogs("lichess.session", level=logging.WARNING),
        ):
            game = await self.start_with_moves(chess.WHITE, "e2e4")
            self.fake.lost_connections += 1
            game.push(chess.Move.from_uci("e7e5"))
            await wait_for(lambda: ("move", "e7e5") in self.host.calls, timeout=2.5)
            await wait_for(lambda: self.fake.requests.count(("GET", "/api/stream/event")) == 2)
            await wait_for(lambda: self.session.connected)

    async def test_correspondence_game_does_not_displace_the_live_game(self):
        self.fake.game_stream_delay = 0.3
        await self.connect()
        game = self.fake.start_game(chess.WHITE)
        self.fake._broadcast_event(
            {"type": "gameStart", "game": {"gameId": "corr0001", "speed": "correspondence", "compat": {"board": True}}}
        )
        await wait_for(lambda: ("started", game.game_id) in self.host.calls)

    async def test_game_started_during_another_one_follows_it(self):
        first = await self.start_with_moves(chess.WHITE, "")
        second = self.fake.start_game(chess.BLACK)
        await asyncio.sleep(0.2)
        self.assertEqual(first.game_id, self.session.game.game_id)
        first.finish("aborted", None)
        await wait_for(lambda: ("started", second.game_id) in self.host.calls)
        self.assertIn(("finished", "aborted", None), self.host.calls)

    async def test_event_that_cannot_be_handled_is_skipped(self):
        # Lichess repeats what is going on at every connection. If such an event ended the
        # connection, nothing after it would ever be heard.
        await self.connect()
        self.fake.odd_events.append({"type": "gameStart", "game": ["not", "a", "game"]})
        with patch.object(self.host, "lichess_notice", AsyncMock(side_effect=RuntimeError("display broke"))):
            with self.assertLogs("lichess.session", level=logging.ERROR) as logs:
                self.fake.send_challenge("chal0001")
                for queue in self.fake.event_listeners:
                    queue.put_nowait(None)  # the server closes the stream; the next one repeats it all
                await wait_for(lambda: len(logs.output) == 2)
        await wait_for(lambda: self.session.connected)
        streams = self.fake.requests.count(("GET", "/api/stream/event"))
        game = self.fake.start_game(chess.WHITE)
        await wait_for(lambda: ("started", game.game_id) in self.host.calls)
        self.assertEqual(streams, self.fake.requests.count(("GET", "/api/stream/event")))

    async def test_game_that_cannot_be_read_is_given_up(self):
        # else it would be asked for every second, for ever, and no other game could begin
        await self.connect()
        with patch("lichess.session.REFUSED_STREAM_LIMIT", 2):
            with self.assertLogs("lichess.session", level=logging.ERROR):
                odd = self.fake.start_game(chess.WHITE)
                odd.initial_ms = "soon"
                following = self.fake.start_game(chess.BLACK)
                await wait_for(lambda: ("started", following.game_id) in self.host.calls, timeout=6.0)
        self.assertIn(("notice", "unsupported"), self.host.calls)
        self.assertNotIn(("started", odd.game_id), self.host.calls)

    async def test_running_game_that_is_no_longer_supported_does_not_block_lichess(self):
        game = await self.start_with_moves(chess.WHITE, "")
        with patch.object(self.session, "_on_game_full", return_value=False):
            for queue in game.listeners:
                queue.put_nowait(None)
            await wait_for(lambda: not self.session.game_in_progress, timeout=6.0)
        self.assertIn(("notice", "unsupported"), self.host.calls)
        self.assertEqual(GAME_LEFT_TO_THE_APP["unsupported"], self.session.status()["seek_error"])

    async def test_lost_access_to_the_game_does_not_block_lichess_for_good(self):
        game = await self.start_with_moves(chess.WHITE, "")
        self.fake.refuse_game_streams = 404
        with patch("lichess.session.REFUSED_STREAM_LIMIT", 2):
            for queue in game.listeners:
                queue.put_nowait(None)
            await wait_for(lambda: not self.session.game_in_progress, timeout=6.0)
        self.assertIn(("notice", "login error"), self.host.calls)

    async def test_absent_opponent_is_reported_once(self):
        game = await self.start_with_moves(chess.WHITE, "e2e4 e7e5")
        game.opponent_gone(None)  # the first thing that is heard of it may be the return
        for seconds in (30, 25, 20):  # Lichess repeats it every five seconds
            game.opponent_gone(seconds)
        await wait_for(lambda: self.session.status()["game"]["opponent_gone"])
        await asyncio.sleep(0.3)
        self.assertEqual(1, self.host.calls.count(("notice", "opp. gone")))
        game.opponent_gone(None)  # back again
        await wait_for(lambda: not self.session.status()["game"]["opponent_gone"])
        game.opponent_gone(30)
        await wait_for(lambda: self.host.calls.count(("notice", "opp. gone")) == 2)
        # Lichess does not say when somebody is back who plays through the Board API too. It only
        # stops repeating that the opponent is away.
        with patch("lichess.session.OPPONENT_GONE_FOR", 0.3), patch("lichess.session.RECONCILE_INTERVAL", 0.1):
            self.session.local_position_changed()
            await wait_for(lambda: not self.session.status()["game"]["opponent_gone"])

    async def test_draw_offer_lichess_does_not_pass_on_is_not_reported_as_sent(self):
        game = await self.start_with_moves(chess.WHITE, "")
        with patch("lichess.session.DRAW_ANSWER_WAIT", 0.3):
            # before both have moved Lichess answers "ok" and offers nothing
            self.assertNotEqual("", await self.session.offer_or_accept_draw())
            self.host.play("e2e4")
            await wait_for(lambda: len(game.board.move_stack) == 1)
            game.push(chess.Move.from_uci("e7e5"))
            await wait_for(lambda: ("move", "e7e5") in self.host.calls)
            self.assertEqual("", await self.session.offer_or_accept_draw())
            self.assertTrue(self.session.status()["game"]["own_draw_offer"])
            self.host.play("g1f3")
            await wait_for(lambda: len(game.board.move_stack) == 3)
            self.assertNotEqual("", await self.session.offer_or_accept_draw())  # not again so soon

    async def test_takeback_can_be_allowed(self):
        game = await self.start_with_moves(chess.WHITE, "e2e4 e7e5")
        game.takeback_offers.add(chess.BLACK)
        game.broadcast()
        await wait_for(lambda: ("notice", "takeback?") in self.host.calls)
        self.assertEqual("", await self.session.answer_takeback(True))
        await wait_for(lambda: ("install", 1) in self.host.calls)
        self.assertFalse(self.session.status()["game"]["opponent_proposes_takeback"])

    async def test_move_is_not_sent_again_when_the_board_did_not_follow_a_takeback(self):
        game = await self.start_with_moves(chess.WHITE, "e2e4 e7e5 g1f3")
        self.host.install_works = False
        game.take_back(1)
        await wait_for(lambda: ("install", 2) in self.host.calls)
        for _ in range(4):
            self.session.local_position_changed()
            await asyncio.sleep(0.15)
        self.assertEqual(2, len(game.board.move_stack))  # g1f3 stays taken back

    async def test_clock_is_asked_again_until_the_board_is_set_up(self):
        self.host.clock_follows = False
        await self.connect()
        game = self.fake.start_game(chess.WHITE)
        await wait_for(lambda: "started" in self.host.names())
        self.host.play("e2e4")
        await wait_for(lambda: ("clock",) in self.host.calls)
        for _round in range(2):  # no news from the server, and still it is asked again
            asked = self.host.calls.count(("clock",))
            self.session.local_position_changed()
            await wait_for(lambda: self.host.calls.count(("clock",)) > asked)
        self.host.clock_follows = True
        self.session.local_position_changed()
        await asyncio.sleep(0.2)
        asked = self.host.calls.count(("clock",))
        self.session.local_position_changed()
        await asyncio.sleep(0.2)
        self.assertEqual(asked, self.host.calls.count(("clock",)))  # the clock has followed: no more
        self.assertEqual(1, len(game.board.move_stack))

    async def test_move_the_board_could_not_take_is_offered_again_at_once(self):
        self.host.takes_moves = False  # a position is still being set up on the board
        await self.connect()
        game = self.fake.start_game(chess.BLACK)
        await wait_for(lambda: "started" in self.host.names())
        game.push(chess.Move.from_uci("e2e4"))
        # every half second, not once in four seconds: the player's clock runs at Lichess
        await wait_for(lambda: self.host.calls.count(("move", "e2e4")) >= 3, timeout=3.0)
        self.host.takes_moves = True
        await wait_for(lambda: self.host.moves == [chess.Move.from_uci("e2e4")])
        offered = self.host.calls.count(("move", "e2e4"))
        await asyncio.sleep(1.2)
        self.assertEqual(offered, self.host.calls.count(("move", "e2e4")))  # taken: not offered any more

    async def test_board_is_looked_at_again_soon_while_a_move_waits_on_it(self):
        await self.connect()
        self.fake.start_game(chess.WHITE)
        await wait_for(lambda: "started" in self.host.names())
        await wait_for(lambda: self.host.looks >= 1)
        self.host.look_again = True
        self.session.local_position_changed()
        looks = self.host.looks
        await asyncio.sleep(1.8)
        self.assertGreaterEqual(self.host.looks - looks, 3)  # a round every half second
        self.host.look_again = False
        await asyncio.sleep(0.7)
        looks = self.host.looks
        await asyncio.sleep(1.2)
        self.assertLessEqual(self.host.looks - looks, 1)  # and every two seconds again

    async def test_board_is_looked_at_after_the_game_has_ended_at_the_server(self):
        self.host.execute_opponent_moves = False
        await self.connect()
        game = self.fake.start_game(chess.WHITE)
        await wait_for(lambda: "started" in self.host.names())
        for uci in ("f2f3", "e7e5", "g2g4"):
            if game.board.turn == chess.WHITE:
                self.host.play(uci)
                await wait_for(lambda: game.board.move_stack and game.board.move_stack[-1].uci() == uci)
            else:
                game.push(chess.Move.from_uci(uci))
                await wait_for(lambda: self.host.pending is not None)
                self.host.execute_pending()
        game.push(chess.Move.from_uci("d8h4"))  # mate; it is announced and still to be made on the board
        await wait_for(lambda: "finished" in self.host.names())
        looks = self.host.looks
        self.session.local_position_changed()
        await wait_for(lambda: self.host.looks > looks)  # the mating move may stand on the board already

    async def test_clock_follows_a_position_that_was_set_up(self):
        await self.connect()
        game = self.fake.start_game(chess.BLACK)
        await wait_for(lambda: "started" in self.host.names())
        game.push(chess.Move.from_uci("e2e4"))
        await wait_for(lambda: ("move", "e2e4") in self.host.calls)
        await wait_for(lambda: ("clock",) in self.host.calls)
        await asyncio.sleep(0.2)
        self.host.calls.clear()
        self.host.play("e2e3")  # not a move of this game: the server position is set up again
        await wait_for(lambda: ("install", 1) in self.host.calls)
        # no news from the server since, and the clock stood during the setup: it must start again
        await wait_for(lambda: ("clock",) in self.host.calls)
        self.assertLess(self.host.calls.index(("install", 1)), self.host.calls.index(("clock",)))

    async def test_clock_started_by_the_board_is_not_started_again(self):
        self.host.execute_opponent_moves = False
        await self.connect()
        game = self.fake.start_game(chess.BLACK)
        await wait_for(lambda: "started" in self.host.names())
        game.push(chess.Move.from_uci("e2e4"))
        await wait_for(lambda: self.host.pending is not None)
        self.host.calls.clear()
        # the player makes the move on the board; PicoChess starts the clock on the server's times
        self.session.clock_shown()
        self.host.execute_pending()
        await asyncio.sleep(0.3)
        self.assertNotIn(("clock",), self.host.calls)
        # a clock that starts late, or was stopped for something else, has to follow again
        for late in (lambda: self.session.clock_shown(at_once=False), self.session.clock_stopped):
            late()
            self.session.local_position_changed()
            await wait_for(lambda: ("clock",) in self.host.calls)
            self.host.calls.clear()

    async def test_answer_that_is_no_success_is_an_error(self):
        self.fake.force_status["/api/account"] = 302  # e.g. the sign-in page of a guest network
        with self.assertRaises(LichessHttpError) as caught:
            await LichessHttp(TOKEN, self.fake.url).request("GET", "/api/account")
        self.assertEqual(302, caught.exception.status)
        with self.assertRaises(LichessHttpError):
            async for _ in LichessHttp(TOKEN, self.fake.url).stream("GET", "/api/account"):
                pass


class LichessReconnectTest(unittest.IsolatedAsyncioTestCase):
    """How long the session waits before it tries to reach a running game again."""

    async def pauses(self, error: LichessHttpError, count: int) -> list[float]:
        def stream(*_args, **_kwargs):
            async def lines():
                raise error
                yield  # an async generator, as LichessHttp.stream() is

            return lines()

        session = LichessSession(Mock(stream=stream), FakeHost())
        session.enabled = True
        waits: list[float] = []

        async def pause(seconds: float) -> None:
            waits.append(seconds)
            if len(waits) == count:
                session.enabled = False  # ends the attempts

        with patch("lichess.session.asyncio.sleep", pause), self.assertLogs("lichess.session", level=logging.WARNING):
            await session._follow_game("game0001")
        return waits

    async def test_running_game_is_tried_again_every_few_seconds(self):
        """Time goes on at the server: the opponent's move must not wait long after the network is back."""
        waits = await self.pauses(LichessHttpError(0, "no connection"), 6)
        self.assertEqual([1.0, 2.0, 4.0, 4.0, 4.0, 4.0], waits)
        self.assertLessEqual(max(waits), 4.0)

    async def test_lichess_gets_its_full_minute_after_too_many_requests(self):
        waits = await self.pauses(LichessHttpError(429, "too many requests"), 3)
        self.assertEqual([60.0, 60.0, 60.0], waits)


class LichessReconcileTest(unittest.IsolatedAsyncioTestCase):
    """What one comparison of the server's moves with the board leads to."""

    def _session(self, color: chess.Color, server: str, local: str, pending: str = "", status: str = "started"):
        self.host = FakeHost()
        self.http = types.SimpleNamespace(request=AsyncMock(return_value={"ok": True}))
        session = LichessSession(self.http, self.host)  # type: ignore[arg-type]
        self.host.session = session
        self.host.moves = [chess.Move.from_uci(uci) for uci in local.split()]
        self.host.pending = chess.Move.from_uci(pending) if pending else None
        session.game = LichessGame(game_id="game0001", color=color, status=status)
        for uci in server.split():
            session.game.moves.append(session.game.board.push_uci(uci))
        return session

    def _done(self) -> list[str]:
        sent = [call.args[1].rsplit("/", 1)[-1] for call in self.http.request.await_args_list]
        return [f"sent {uci}" for uci in sent] + [f"{call[0]} {call[1]}" for call in self.host.calls if len(call) > 1]

    async def test_every_difference_has_one_answer(self):
        white, black = chess.WHITE, chess.BLACK
        for color, server, local, pending, expected in (
            # nothing to do; an announced move is on the way to the board
            (white, "e2e4", "e2e4", "", []),
            (white, "e2e4 e7e5", "e2e4", "e7e5", []),
            # the player goes on in the app while the announced move still has to be made here
            (white, "e2e4 e7e5 g1f3 b8c6", "e2e4", "e7e5", []),
            # own moves are sent
            (white, "", "e2e4", "", ["sent e2e4"]),
            (black, "e2e4", "e2e4 e7e5", "", ["sent e7e5"]),
            # moves of the opponent are announced
            (white, "e2e4 e7e5", "e2e4", "", ["move e7e5"]),
            (black, "e2e4", "", "", ["move e2e4"]),
            # an own move made in the app, or several moves at once, are set up
            (white, "e2e4 e7e5 g1f3", "e2e4 e7e5", "", ["install 3"]),
            (black, "e2e4 e7e5", "e2e4", "", ["install 2"]),
            (white, "e2e4 e7e5 g1f3 b8c6", "e2e4", "", ["install 4"]),
            # a move for the opponent and two moves at once are not sent
            (white, "e2e4", "e2e4 e7e5", "", ["install 1"]),
            (black, "", "e2e4", "", ["install 0"]),
            (white, "", "e2e4 e7e5 g1f3", "", ["install 0"]),
            # another game on the board, even if the number of moves would fit
            (white, "e2e4 e7e5", "d2d4", "", ["install 2"]),
            (white, "e2e4 c7c5", "e2e4 e7e5 g1f3", "", ["install 2"]),
            (white, "e2e4", "d2d4", "", ["install 1"]),
            # the opponent took the announced move back, or plays another one now
            (white, "e2e4", "e2e4", "e7e5", ["install 1"]),
            (white, "e2e4 c7c5", "e2e4", "e7e5", ["install 2"]),
        ):
            session = self._session(color, server, local, pending)
            await session._reconcile(session.game)
            self.assertEqual(expected, self._done(), (color, server, local, pending))

    async def test_after_the_end_nothing_is_sent_or_set_up(self):
        for server, local, pending, expected in (
            ("e2e4 e7e5", "e2e4 e7e5", "", ["finished resign"]),
            ("e2e4 e7e5", "e2e4 e7e5 g1f3", "", ["finished resign"]),  # a move that came too late
            ("e2e4 e7e5", "", "", ["finished resign"]),  # the pieces are set up again already
            ("e2e4 e7e5", "e2e4", "e7e5", ["finished resign"]),
            ("e2e4 e7e5", "e2e4", "", ["move e7e5", "finished resign"]),
        ):
            session = self._session(chess.WHITE, server, local, pending, status="resign")
            for _ in range(4):
                await session._reconcile(session.game)
            self.assertEqual(expected, self._done(), (server, local, pending))
            self.assertIn("(resign)", session.last_result)

    async def test_what_got_lost_is_repeated_after_a_while(self):
        session = self._session(chess.WHITE, "e2e4 e7e5", "e2e4")
        self.host.execute_opponent_moves = False
        await session._reconcile(session.game)
        self.host.pending = None  # the announcement got lost on its way
        await session._reconcile(session.game)
        self.assertEqual(["move e7e5"], self._done())
        session._delivered = (2, time.monotonic() - 60.0)
        await session._reconcile(session.game)
        self.assertEqual(["move e7e5"] * 2, self._done())

        session = self._session(chess.WHITE, "e2e4 e7e5", "d2d4")
        self.host.install_works = False
        for _ in range(3):
            await session._reconcile(session.game)
        self.assertEqual(["install 2"], self._done())
        session._installed = (*session._installed[:2], time.monotonic() - 60.0)
        await session._reconcile(session.game)
        self.assertEqual(["install 2"] * 2, self._done())
        self.host.moves = [chess.Move.from_uci("c2c4")]  # something else stands there now
        await session._reconcile(session.game)
        self.assertEqual(["install 2"] * 3, self._done())

    async def test_board_that_followed_a_takeback_by_hand_may_move_again(self):
        session = self._session(chess.WHITE, "e2e4 e7e5 g1f3", "e2e4 e7e5 g1f3")
        self.host.install_works = False
        session._apply_state({"moves": "e2e4 e7e5"})
        for _ in range(2):  # the piece still stands on f3: that is no new move
            await session._reconcile(session.game)
        self.assertEqual(["install 2"], self._done())
        self.host.moves.pop()  # the player puts it back
        await session._reconcile(session.game)
        self.host.moves.append(chess.Move.from_uci("g1f3"))  # and plays it once more
        await session._reconcile(session.game)
        self.assertEqual(["sent g1f3", "install 2"], self._done())

    async def test_a_move_shows_that_the_opponent_is_back(self):
        session = self._session(chess.WHITE, "e2e4", "e2e4")
        game = session.game
        for moves, away in (("e2e4", True), ("e2e4 e7e5", False), ("e2e4 e7e5 g1f3", True)):
            game.opponent_gone = True
            session._apply_state({"moves": moves})
            self.assertIs(away, game.opponent_gone, moves)

    def test_connecting_anew_keeps_the_game(self):
        # The host keeps this object while it waits for something; a new one would look like another game.
        session = self._session(chess.WHITE, "", "")
        session._account_id = "boardplayer"
        full = {"white": {"id": "boardplayer"}, "black": {"id": "x"}, "clock": {"initial": 600000}, "state": {}}
        game = session.game
        self.assertTrue(session._on_game_full("game0001", full))
        self.assertIs(game, session.game)
        self.assertTrue(session._on_game_full("game0002", full))
        self.assertIsNot(game, session.game)

    def test_move_list_that_cannot_be_replayed_changes_nothing(self):
        session = self._session(chess.WHITE, "e2e4", "e2e4")
        for moves in ("e2e4 e2e4", "e2e4 Nf6", "xyz"):
            with self.assertLogs("lichess.session", level=logging.ERROR):
                session._apply_state({"moves": moves, "status": "mate"})
            self.assertEqual((1, "started"), (len(session.game.moves), session.game.status))

    async def test_without_a_game_there_is_nothing_to_command(self):
        session = self._session(chess.WHITE, "e2e4 e7e5", "e2e4 e7e5", status="mate")
        for game in (session.game, None):
            session.game = game
            for command in (session.resign, session.abort, session.offer_or_accept_draw, session.decline_draw):
                self.assertEqual("no game", await command())
            self.assertEqual("no game", await session.answer_takeback(True))
        self.assertEqual("not connected", await session.seek(10, 0, False))
        session.enabled = True
        self.assertEqual("not connected", await session.seek(10, 0, False))
        self.http.request.assert_not_awaited()


class LichessResultTest(unittest.TestCase):
    def test_result_follows_the_winner(self):
        cases = [
            ("started", None, "*"),
            ("aborted", None, "*"),
            ("noStart", chess.BLACK, "0-1"),  # White did not make the first move in time
            ("draw", None, "1/2-1/2"),
            ("resign", chess.WHITE, "1-0"),
        ]
        for status, winner, expected in cases:
            game = LichessGame(game_id="x", color=chess.WHITE, status=status, winner=winner)
            self.assertEqual(expected, game.result(), status)


class LichessConnectTest(unittest.IsolatedAsyncioTestCase):
    async def test_player_gets_no_technical_reason_for_a_broken_connection(self):
        fake, host = FakeLichess(), FakeHost()
        await fake.start()
        session = LichessSession(LichessHttp(TOKEN, fake.url), host)
        self.addAsyncCleanup(session.stop)
        session.start()
        await wait_for(lambda: session.connected)
        fake.start_game(chess.WHITE)
        await wait_for(lambda: session.game_in_progress)
        with self.assertLogs("lichess.session", level=logging.WARNING):
            await fake.stop()
            self.assertEqual("not connected", await session.resign())

    async def test_known_address_needs_no_name_lookup(self):
        fake = FakeLichess()
        await fake.start()
        self.addAsyncCleanup(fake.stop)
        http = LichessHttp(TOKEN, f"http://localhost:{fake.port}")
        loop = asyncio.get_running_loop()
        with patch.object(loop, "getaddrinfo", wraps=loop.getaddrinfo) as lookups:
            await http.request("GET", "/api/account")
            needed = lookups.call_count
            self.assertGreater(needed, 0)
            await http.request("GET", "/api/account")
            self.assertEqual(needed, lookups.call_count)

    async def test_address_that_does_not_answer_is_looked_up_again(self):
        fake = FakeLichess()
        await fake.start()
        self.addAsyncCleanup(fake.stop)
        http = LichessHttp(TOKEN, f"http://localhost:{fake.port}")
        http._address = "127.0.0.2"  # nobody listens there
        with self.assertRaises(LichessHttpError):
            await http.request("GET", "/api/account")
        self.assertEqual("BoardPlayer", (await http.request("GET", "/api/account"))["username"])

    async def test_attempts_without_a_network_share_one_name_lookup(self):
        # Every lookup occupies a worker thread that the clock on the table needs as well.
        http = LichessHttp(TOKEN, "https://lichess.org")
        loop = asyncio.get_running_loop()
        silence = loop.create_future()

        async def no_answer(*_args, **_kwargs):
            await silence

        with (
            patch.object(loop, "getaddrinfo", side_effect=no_answer) as lookups,
            patch("lichess.http.CONNECT_TIMEOUT", 0.05),
        ):
            for _ in range(3):
                with self.assertRaises(LichessHttpError) as raised:
                    await http.request("GET", "/api/account")
                self.assertEqual(0, raised.exception.status)
        self.assertEqual(1, lookups.call_count)
        silence.cancel()


class LichessAnswerTest(unittest.IsolatedAsyncioTestCase):
    """The ways in which an answer can be framed, and broken ones."""

    async def _ask(self, answer: bytes, stream: bool = False, server_closes: bool = True, form: dict | None = None):
        """Get ``answer`` from a server; the client has to close the connection in every case."""
        self.requests: list[str] = []
        closed = asyncio.Event()

        async def serve(reader, writer):
            head = (await reader.readuntil(b"\r\n\r\n")).decode()
            length = re.search(r"Content-Length: (\d+)", head)
            self.requests.append(head + (await reader.readexactly(int(length[1])) if length else b"").decode())
            writer.write(answer)
            await writer.drain()
            if server_closes:
                writer.write_eof()
            await reader.read()
            closed.set()
            writer.close()

        server = await asyncio.start_server(serve, "127.0.0.1", 0)
        try:
            self.port = server.sockets[0].getsockname()[1]
            http = LichessHttp(TOKEN, f"http://127.0.0.1:{self.port}")
            method = "GET" if form is None else "POST"
            if stream:
                return [item async for item in http.stream(method, "/some/path", form)]
            return await asyncio.wait_for(http.request(method, "/some/path", form), 2.0)
        finally:
            await asyncio.wait_for(closed.wait(), 2.0)
            server.close()
            await server.wait_closed()

    async def test_what_is_asked(self):
        answer = b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n"
        always = [f"Authorization: Bearer {TOKEN}", "Connection: close"]
        for form, stream, expected, body in (
            (None, False, ["GET /some/path HTTP/1.1", "Accept: application/json"], ""),
            (None, True, ["GET /some/path HTTP/1.1", "Accept: application/x-ndjson"], ""),
            (
                {"time": "10", "color": "a b"},
                False,
                [
                    "POST /some/path HTTP/1.1",
                    "Accept: application/json",
                    "Content-Type: application/x-www-form-urlencoded",
                    "Content-Length: 17",
                ],
                "time=10&color=a+b",
            ),
        ):
            await self._ask(answer, stream, server_closes=False, form=form)
            head, _, sent = self.requests[0].partition("\r\n\r\n")
            lines = [line for line in head.split("\r\n") if not line.startswith("User-Agent")]
            self.assertEqual(sorted([*always, *expected, f"Host: 127.0.0.1:{self.port}"]), sorted(lines))
            self.assertEqual(body, sent)
        for url in ("ftp://localhost", "lichess.org", "https://", ""):
            with self.assertRaises(ValueError):
                LichessHttp(TOKEN, url)
        for url, port in (("https://lichess.org", 443), ("http://localhost", 80), ("https://localhost:9663", 9663)):
            self.assertEqual(port, LichessHttp(TOKEN, url)._port)

    async def test_answer_is_read_however_it_is_framed(self):
        for headers, body, server_closes in (
            (b"Content-Length: 11\r\n", b'{"ok":true}and more', False),
            (b"Content-Length: 11\r\n", b'{"ok":true}', False),
            (b"Content-Length: 99\r\n", b'{"ok":true}', True),
            (b"Content-Length: many\r\n", b'{"ok":true}', True),
            (b"", b'{"ok":true}', True),
            (b"Transfer-Encoding: chunked\r\n", b'4;x=y\r\n{"ok\r\n7\r\n":true}\r\n0\r\n\r\nand more', False),
            (b"Transfer-Encoding: Chunked\r\nContent-Length: 3\r\n", b'b\r\n{"ok":true}\r\n0\r\n\r\n', False),
            (b"Transfer-Encoding: chunked\r\n", b'b\r\n{"ok":true}\r\n', True),
        ):
            answer = b"HTTP/1.1 200 OK\r\n" + headers + b"\r\n" + body
            self.assertEqual({"ok": True}, await self._ask(answer, server_closes=server_closes), (headers, body))

    async def test_refusal_has_the_reason_of_the_server(self):
        for status, body, message in (
            (400, b'{"error":"Not your turn"}', "Not your turn"),
            (404, b"<html>", "HTTP 404"),
            (429, b'["error"]', "HTTP 429"),
            (302, b"", "HTTP 302"),  # the login page of a guest network is no success
        ):
            for stream in (False, True):
                with self.assertRaises(LichessHttpError) as raised:
                    await self._ask(
                        b"HTTP/1.1 %d X\r\nContent-Length: %d\r\n\r\n%s" % (status, len(body), body), stream, False
                    )
                self.assertEqual((status, message), (raised.exception.status, raised.exception.reason))

    async def test_answer_without_json_is_an_empty_one(self):
        for body in (b"", b"<html>", b"  "):
            self.assertEqual({}, await self._ask(b"HTTP/1.1 200 OK\r\n\r\n" + body))

    async def test_broken_answer_is_an_error_with_a_reason(self):
        for answer, message in (
            (b"", "malformed answer"),
            (b"SSH-2.0-OpenSSH\r\n", "malformed answer"),
            (b"HTTP/1.1 OK\r\n\r\n", "malformed answer"),
            (b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\nzz\r\n{}", "malformed chunked answer"),
        ):
            for stream in (False, True):
                with self.assertRaises(LichessHttpError) as raised:
                    await self._ask(answer, stream)
                self.assertEqual((0, message), (raised.exception.status, raised.exception.message))
                self.assertEqual("not connected", raised.exception.reason)
        with patch("lichess.http.MAX_BODY_BYTES", 10), self.assertRaises(LichessHttpError) as raised:
            await self._ask(b'HTTP/1.1 200 OK\r\n\r\n{"ok":true}')
        self.assertEqual("answer too large", raised.exception.message)

    async def test_stream_ends_with_the_connection_and_skips_what_it_cannot_read(self):
        with self.assertLogs("lichess.http", level=logging.WARNING) as logs:
            lines = await self._ask(b'HTTP/1.1 200 OK\r\n\r\n\n{"a":1}\nnonsense\n[1]\r\n{"b":2}\n{"cut', stream=True)
        self.assertEqual([None, {"a": 1}, {"b": 2}], lines)
        self.assertEqual(1, len(logs.output))
        with patch("lichess.http.MAX_LINE_BYTES", 30), self.assertRaises(LichessHttpError) as raised:
            await self._ask(b"HTTP/1.1 200 OK\r\n\r\n" + b"x" * 31, stream=True)
        self.assertEqual("stream line too long", raised.exception.message)


class LichessTokenTest(unittest.IsolatedAsyncioTestCase):
    async def test_rejected_token_stops_quietly_and_is_not_logged(self):
        fake = FakeLichess()
        await fake.start()
        host = FakeHost()
        secret = "wrong-SECRET-value-42"
        session = LichessSession(LichessHttp(secret, fake.url), host)
        with self.assertLogs(level=logging.DEBUG) as logs:
            session.start()
            await wait_for(lambda: session.error != "")
            await session.stop()
        await fake.stop()
        self.assertEqual("token rejected", session.error)
        self.assertEqual(1, fake.rejected_tokens)
        self.assertIn(("notice", "login error"), host.calls)
        self.assertFalse([line for line in logs.output if secret in line])

    async def test_connection_errors_do_not_contain_the_token(self):
        http = LichessHttp(TOKEN, "http://127.0.0.1:9")
        with self.assertRaises(LichessHttpError) as raised:
            await http.request("GET", "/api/account")
        self.assertEqual(0, raised.exception.status)
        self.assertNotIn(TOKEN, str(raised.exception))

    def test_token_only_travels_encrypted(self):
        with self.assertRaises(ValueError):
            LichessHttp(TOKEN, "http://lichess.org")
        LichessHttp(TOKEN, "https://lichess.org")

    def test_token_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "lichess.token")
            self.assertEqual(("", "no Lichess token found"), read_token_file(path))

            def write(content: bytes) -> None:
                with open(path, "wb") as handle:
                    handle.write(content)
                os.chmod(path, 0o600)

            for good in (b"  example-token-ABC123\n", b"\xef\xbb\xbfexample-token-ABC123\r\n"):  # the mark of an editor
                write(good)
                with self.assertNoLogs():
                    self.assertEqual(("example-token-ABC123", ""), read_token_file(path))
            for mode in (0o640, 0o604):
                os.chmod(path, mode)
                with self.assertLogs(level=logging.WARNING) as logs:  # everybody can read it
                    self.assertEqual(("example-token-ABC123", ""), read_token_file(path))
                self.assertNotIn("ABC123", "".join(logs.output))
            # a wrong text, nothing, a file of the Windows shell, a letter of another encoding, a note below
            for bad in (
                b"not a token!\n",
                b"",
                "example-token-ABC123\r\n".encode("utf-16"),
                b"Schl\xfcssel example-token-ABC123",
                b"example-token-ABC123\nLichess\n",
            ):
                write(bad)
                with self.assertLogs(level=logging.ERROR) as logs:
                    self.assertEqual(("", "the Lichess token file holds no valid token"), read_token_file(path))
                self.assertNotIn("ABC123", "".join(logs.output))
                self.assertNotIn("not a token", "".join(logs.output))
            with patch("lichess.session.open", create=True, side_effect=PermissionError(13, "Permission denied")):
                with self.assertLogs(level=logging.ERROR) as logs:  # written with sudo, for example
                    self.assertEqual(("", "the Lichess token file cannot be read"), read_token_file(path))
            self.assertIn(path, "".join(logs.output))

    async def test_lichess_without_a_player_stays_off(self):
        """On the clock and at the start of PicoChess nobody says who plays."""
        links = Links(pathlib.Path("/nonexistent"))
        links._links = {PLAYER: Link(TOKEN, "BoardPlayer"), "0000000b": Link("other", "Other")}
        host = LichessHostMixin()
        host.shared = {"lichess_links": links}
        host.state = types.SimpleNamespace(dgtmenu=None, variant="chess", interaction_mode=Mode.NORMAL)
        host.args = types.SimpleNamespace()
        host.lichess, host.board_type, host.dgtboard = None, EBoard.DGT, types.SimpleNamespace(connected=True)
        host.pgn_mode = host.emulation_mode = host.legacy_online_engine = lambda: False
        self.assertEqual("choose who plays", await host.lichess_enable())
        self.assertEqual("no Lichess account is connected", await host.lichess_enable("0000000c"))
        self.assertFalse(FairPlayLock.active())
        self.assertEqual("", links.playing)


PLAYER = "0000000a"  # a user of PicoChess with a Lichess account


def _host_stub(shared: dict, state=None):
    """A LichessHostMixin with only what the tested method touches."""
    host = LichessHostMixin()
    host.shared = shared
    links = shared["lichess_links"] = Links(pathlib.Path("/nonexistent"))
    links._links = {PLAYER: Link(TOKEN, "BoardPlayer", here=True)}
    host.state = state
    host.lichess = types.SimpleNamespace(enabled=True, game_in_progress=False, game=None)  # type: ignore[assignment]
    host.board_type = EBoard.DGT  # type: ignore[attr-defined]
    host.dgtboard = types.SimpleNamespace(connected=True)  # type: ignore[attr-defined]
    return host


class LichessNeedsABoardTest(unittest.IsolatedAsyncioTestCase):
    """Without an electronic board that answers nobody gets into a game."""

    AWAY = "connect the electronic board first"
    NONE = "no electronic board is set, so you play on the screen"

    def _host(self, board_type=EBoard.DGT, connected=False):
        host = _host_stub({}, types.SimpleNamespace(interaction_mode=Mode.NORMAL, variant="chess", dgtmenu=None))
        host.board_type, host.dgtboard.connected = board_type, connected
        host.args = types.SimpleNamespace(lichess_url="")
        host.pgn_mode = host.emulation_mode = host.legacy_online_engine = lambda: False
        host.lichess_notice, host.lichess_status_changed = AsyncMock(), Mock()
        return host

    async def test_every_driver_says_whether_its_board_is_there(self):
        """The drivers themselves, not stand-ins: a new name for the value would lock everybody out."""
        from dgt.board import DgtBoard
        from eboard.certabo.board import CertaboBoard
        from eboard.chesslink.board import ChessLinkBoard
        from eboard.chessnut.board import ChessnutBoard
        from eboard.citrine.board import NovagBoard
        from eboard.ichessone.board import IChessOneBoard
        from eboard.osa.board import OsaBoard

        loop = asyncio.get_running_loop()
        boards = {
            EBoard.DGT: DgtBoard("", True, False, True, loop, 0),
            EBoard.CERTABO: CertaboBoard(loop),
            EBoard.CHESSLINK: ChessLinkBoard(loop),
            EBoard.CHESSNUT: ChessnutBoard(loop),
            EBoard.ICHESSONE: IChessOneBoard(loop),
            EBoard.CITRINE: NovagBoard(loop),
            EBoard.OSA: OsaBoard(loop),
        }
        self.assertEqual(set(EBoard) - {EBoard.NOEBOARD}, set(boards))
        for board_type, driver in boards.items():
            main = types.SimpleNamespace(board_type=board_type, dgtboard=driver)
            driver.is_connected = Mock(side_effect=AssertionError("asking the driver of a DGT board starts a search"))
            self.assertEqual(self.AWAY, lichess_board_problem(main), board_type)
            name = "connected" if hasattr(driver, "connected") else "_connected"
            self.assertIs(False, getattr(driver, name), board_type)
            setattr(driver, name, True)
            if board_type in (EBoard.CITRINE, EBoard.OSA):  # its port is open, but it has not said anything yet
                self.assertEqual(self.AWAY, lichess_board_problem(main))
                driver._heard = True
            self.assertEqual("", lichess_board_problem(main), board_type)
            main.board_type = EBoard.NOEBOARD
            self.assertEqual(self.NONE, lichess_board_problem(main))
        self.assertEqual(self.NONE, lichess_board_problem(object()))

    async def test_lichess_stays_off(self):
        for board_type, reason in ((EBoard.DGT, self.AWAY), (EBoard.NOEBOARD, self.NONE)):
            for from_clock in (False, True):
                host = self._host(board_type)
                host.lichess = None
                await host.lichess_handle_action(Event.LICHESS(action="on", player=PLAYER, from_clock=from_clock))
                self.assertEqual(reason, host._lichess_message)
                self.assertIsNone(host.lichess)
                self.assertFalse(FairPlayLock.active())
                self.assertEqual([(("no board",),)] if from_clock else [], host.lichess_notice.await_args_list)

    async def test_at_the_start_the_board_may_still_come(self):
        self.addCleanup(FairPlayLock.set_active, False)
        self.addCleanup(ModeInfo.set_online_mode, mode=False)
        for board_type, on in ((EBoard.DGT, True), (EBoard.NOEBOARD, False)):
            host = self._host(board_type)
            host.lichess, host.state = None, Mock(interaction_mode=Mode.NORMAL, variant="chess", picotutor=None)
            host._invalidate_engine_search_results = host.cancel_brain_hint_timer = Mock()
            host.stop_search_and_clock = host._start_or_stop_analysis_as_needed = AsyncMock()
            host._clear_set_position_ack = Mock()
            host._lichess_uncover_clock_menu, host._lichess_remember_time_control = AsyncMock(), Mock()
            with (
                patch("lichess.host.LichessSession"),
                patch("lichess.links.write_file"),
                patch("lichess.host.DisplayMsg.show", new_callable=AsyncMock),
            ):
                await host.lichess_handle_action(Event.LICHESS(action="on", at_start=True))
            self.assertEqual("" if on else self.NONE, host._lichess_message)
            self.assertEqual(on, FairPlayLock.active())  # a game may have been running before the start
            FairPlayLock.set_active(False)

    async def test_no_new_opponent_without_a_board(self):
        for action in ("seek", "challenge_yes"):
            host = self._host()
            host.lichess = Mock(enabled=True, status=lambda: {"state": "idle"})
            await host.lichess_handle_action(Event.LICHESS(action=action, minutes=10, increment=5, from_clock=True))
            self.assertEqual(self.AWAY, host._lichess_message)
            host.lichess.seek.assert_not_called()
            host.lichess.answer_challenge.assert_not_called()
            host.lichess_notice.assert_awaited_once_with("no board")

    async def test_a_running_game_can_be_ended_without_a_board(self):
        for action, method in (
            ("resign", "resign"), ("abort", "abort"), ("draw", "offer_or_accept_draw"),
            ("cancel_seek", "cancel_seek"), ("challenge_no", "answer_challenge"),
        ):
            host = self._host()
            host.lichess_text_over = AsyncMock()
            host.lichess = Mock(enabled=True, **{method: AsyncMock(return_value="")})
            await host.lichess_handle_action(Event.LICHESS(action=action))
            getattr(host.lichess, method).assert_awaited_once()
            self.assertEqual("", host._lichess_message)

    async def test_another_refusal_does_not_speak_of_the_board(self):
        host = self._host()
        host.lichess = Mock(enabled=True, status=lambda: {"state": "idle"}, resign=AsyncMock(return_value="no game"))
        await host.lichess_handle_action(Event.LICHESS(action="resign", from_clock=True))
        host.lichess_notice.assert_awaited_once_with("refused")


class LichessGameEndTest(unittest.IsolatedAsyncioTestCase):
    """The board ends a game with the last move; everything else comes from the server."""

    def _host(self, local_moves: str, pending: bool = False):
        board = chess.Board()
        for uci in local_moves.split():
            board.push_uci(uci)
        state = types.SimpleNamespace(
            game=board,
            game_declared=False,
            game_generation=7,
            done_computer_fen="x" if pending else None,
            check_game_state=lambda: "END" if board.is_game_over() else False,
            stop_clock=AsyncMock(),
        )
        host = _host_stub({}, state)
        host.shown = []

        async def show_game_end(game_end, generation):
            host.shown.append((game_end, generation, [move.uci() for move in state.game.move_stack]))

        host._show_game_end = show_game_end
        host.lichess_status_changed = lambda: None
        host.stop_search_and_clock = AsyncMock()
        host._clear_pending_engine_move = lambda: setattr(state, "done_computer_fen", None)
        host._lichess_board_game = "x"
        return host

    def _server_game(self, color: chess.Color, moves: str) -> LichessGame:
        game = LichessGame(game_id="x", color=color)
        for uci in moves.split():
            game.moves.append(game.board.push_uci(uci))
        game.status, game.winner = "mate", not game.board.turn
        return game

    MATE = "f2f3 e7e5 g2g4 d8h4"

    async def test_own_mating_move_is_announced(self):
        host = self._host(self.MATE)
        await host.lichess_game_finished(self._server_game(chess.BLACK, self.MATE))
        self.assertEqual([("END", 7, self.MATE.split())], host.shown)
        # a clock that was started again while the move was on its way must not run on
        host.state.stop_clock.assert_awaited_once()

    async def test_opponents_mating_move_is_left_to_the_board(self):
        for local, pending in (("f2f3 e7e5 g2g4", False), ("f2f3 e7e5 g2g4", True), (self.MATE, False)):
            host = self._host(local, pending)
            await host.lichess_game_finished(self._server_game(chess.WHITE, self.MATE))
            self.assertEqual([], host.shown, (local, pending))

    async def _mated_but_not_made(self):
        """The opponent has mated; the clock shows the move, the player has not made it."""
        host = self._host("f2f3 e7e5 g2g4", pending=True)
        await host.lichess_game_finished(self._server_game(chess.WHITE, self.MATE))
        self.assertEqual([], host.shown)
        return host

    async def test_mate_that_was_not_made_on_the_board_is_no_aborted_game(self):
        host = await self._mated_but_not_made()
        with patch("lichess.host.asyncio.sleep", new=AsyncMock()):
            # the player sets up the pieces: the game ends as it did, with the mating move
            self.assertFalse(await host.lichess_gate_event(Event.NEW_GAME(pos960=518)))
        self.assertEqual([("END", 7, self.MATE.split())], host.shown)
        self.assertIsNone(host.state.done_computer_fen)
        host.stop_search_and_clock.assert_awaited_once()
        with patch("lichess.host.asyncio.sleep", new=AsyncMock()):
            await host.lichess_gate_event(Event.NEW_GAME(pos960=518))
        self.assertEqual(1, len(host.shown))  # once

    async def test_mate_that_was_made_on_the_board_is_not_ended_twice(self):
        host = await self._mated_but_not_made()
        host.state.game.push_uci("d8h4")  # the normal move flow has announced the end
        host.state.done_computer_fen = None
        await host.lichess_gate_event(Event.NEW_GAME(pos960=518))
        self.assertEqual([], host.shown)
        host.stop_search_and_clock.assert_not_awaited()

    async def test_only_lost_time_is_said_before_the_result(self):
        for status, winner, result in (
            ("outoftime", chess.WHITE, GameResult.WIN_WHITE),
            ("outoftime", None, GameResult.DRAW),
            ("resign", chess.BLACK, GameResult.WIN_BLACK),
            ("draw", None, GameResult.DRAW),
            ("aborted", None, GameResult.ABORT),
        ):
            host = self._host("e2e4 e7e5")
            order: list = []
            host._declare_game_result = AsyncMock(side_effect=lambda *args, order=order: order.append(args))
            game = self._server_game(chess.WHITE, "e2e4 e7e5")
            game.status, game.winner = status, winner
            shown = AsyncMock(side_effect=lambda message, order=order: order.append(type(message)))
            with (
                patch("lichess.host.DisplayMsg.show", new=shown),
                patch("lichess.host.asyncio.sleep", new=AsyncMock()),
                patch("lichess.host.flag_falls") as falls,
            ):
                await host.lichess_game_finished(game)
            self.assertEqual([Message.LOST_ON_TIME] * (status == "outoftime") + [(result, 7)], order)
            if status == "outoftime":
                # Hands on the main page: of the loser, and of the side to move when the winner could not mate.
                falls.assert_called_once_with(host, chess.BLACK if winner else chess.WHITE, gong=False)
            else:
                falls.assert_not_called()

    async def test_open_mate_can_be_closed_without_an_event(self):
        host = await self._mated_but_not_made()
        with patch("lichess.host.asyncio.sleep", new=AsyncMock()) as pause:
            await host._lichess_close_open_end()
        self.assertEqual([("END", 7, self.MATE.split())], host.shown)
        pause.assert_awaited_once()  # time to save the game before its names are replaced

    async def test_open_mate_is_over_on_the_board_before_anything_else_can_run(self):
        host = await self._mated_but_not_made()
        seen: list = []

        async def another_new_game_is_handled_meanwhile():
            # what its handler decides from: an open game with moves is announced as aborted
            seen.append((host.state.game.is_game_over(), len(host.shown)))

        host.stop_search_and_clock = another_new_game_is_handled_meanwhile
        with patch("lichess.host.asyncio.sleep", new=AsyncMock()):
            await host._lichess_close_open_end()
        self.assertEqual([(True, 1)], seen)

    async def _finished(self, local, server, placement, status="draw", menu_is_open=False, **changes):
        """The end of a game becomes known while the pieces show ``placement``. Returns what followed."""
        host = self._host(local)
        for name, value in changes.items():
            setattr(host, name, value)
        host.state.dgtmenu = types.SimpleNamespace(
            get_dgt_fen=lambda: placement, inside_main_menu=lambda: menu_is_open
        )
        host._declare_game_result = AsyncMock(side_effect=lambda result, _generation: order.append(result))
        order: list = []
        game = self._server_game(chess.WHITE, server)
        game.status, game.winner = status, None
        host.lichess.game = game
        # the pieces are set up before the end was declared: the result comes first
        self.assertTrue(await host.lichess_gate_event(Event.NEW_GAME(pos960=518)))
        with patch("lichess.host.Observable.fire", new=AsyncMock(side_effect=order.append)):
            with patch("lichess.host.asyncio.sleep", new=AsyncMock()):
                await host.lichess_game_finished(game)
        self.assertFalse(await host.lichess_gate_event(Event.NEW_GAME(pos960=518)))  # from now on as always
        return order

    async def test_pieces_already_set_up_begin_a_new_game_after_the_result(self):
        # The board reports the starting position once. That was refused (the game was
        # still going on here), or it never left it: nobody made the first move.
        for local, server, status, result in (
            ("e2e4 e7e5", "e2e4 e7e5", "resign", GameResult.DRAW),
            ("", "e2e4", "aborted", GameResult.ABORT),
            ("g1f3 g8f6 f3g1", "g1f3 g8f6 f3g1 f6g8", "draw", GameResult.DRAW),
        ):
            order = await self._finished(local, server, chess.STARTING_BOARD_FEN, status)
            self.assertEqual(result, order[0])
            self.assertEqual([518], [event.pos960 for event in order[1:]], server)

    async def test_new_game_waits_for_the_pieces_after_the_result(self):
        moves = "e2e4 e7e5"
        after = self._server_game(chess.WHITE, moves).board.board_fen()
        self.assertEqual([GameResult.DRAW], await self._finished(moves, moves, after))
        # nothing was moved, so nothing has to be put right
        self.assertEqual([GameResult.ABORT], await self._finished("", "", chess.STARTING_BOARD_FEN, "aborted"))
        # without a board the page begins its games itself
        order = await self._finished(moves, moves, chess.STARTING_BOARD_FEN, board_type=EBoard.NOEBOARD)
        self.assertEqual([GameResult.DRAW], order)

    async def test_new_game_does_not_close_the_menu_in_which_the_next_search_is_chosen(self):
        start = chess.STARTING_BOARD_FEN
        self.assertEqual([GameResult.ABORT], await self._finished("", "e2e4", start, "aborted", menu_is_open=True))

    async def test_open_mate_leaves_a_board_alone_that_holds_another_game(self):
        for change in ("other game", "other moves", "declared"):
            host = await self._mated_but_not_made()
            if change == "other game":
                host._lichess_board_game = "y"
            elif change == "other moves":
                host.state.game = chess.Board()
                host.state.game.push_uci("d2d4")
            else:
                host.state.game_declared = True
            await host._lichess_close_open_end()
            self.assertEqual([], host.shown, change)
            host.stop_search_and_clock.assert_not_awaited()


class LichessDrawResignTest(unittest.IsolatedAsyncioTestCase):
    """What the commands of the Lichess page and of the clock do. Board gestures never resign."""

    def _host(self, finished: bool = False, color: chess.Color = chess.WHITE):
        host = _host_stub({})
        host.lichess = types.SimpleNamespace(
            enabled=True,
            game=types.SimpleNamespace(finished=finished, color=color),
            resign=AsyncMock(return_value=""),
            offer_or_accept_draw=AsyncMock(return_value=""),
            status=lambda: {"state": "playing"},
        )
        host.lichess_notice = AsyncMock()
        host.lichess_status_changed = lambda: None
        return host

    async def test_a_declared_win_or_loss_never_resigns(self):
        for color in chess.COLORS:
            for result in (GameResult.WIN_WHITE, GameResult.WIN_BLACK):
                host = self._host(color=color)
                self.assertTrue(await host.lichess_handle_drawresign(result))
                host.lichess.resign.assert_not_awaited()
                host.lichess.offer_or_accept_draw.assert_not_awaited()
                host.lichess_notice.assert_awaited_once_with("refused")

    async def test_a_declared_draw_is_offered(self):
        host = self._host()
        self.assertTrue(await host.lichess_handle_drawresign(GameResult.DRAW))
        host.lichess.offer_or_accept_draw.assert_awaited_once_with()
        host.lichess.resign.assert_not_awaited()
        host.lichess_notice.assert_awaited_once_with("draw sent")

    async def test_every_command_does_its_own_thing(self):
        commands = {
            "seek": ("seek", (10, 5, True)),
            "cancel_seek": ("cancel_seek", ()),
            "resign": ("resign", ()),
            "abort": ("abort", ()),
            "draw": ("offer_or_accept_draw", ()),
            "draw_no": ("decline_draw", ()),
            "takeback_yes": ("answer_takeback", (True,)),
            "takeback_no": ("answer_takeback", (False,)),
            "challenge_yes": ("answer_challenge", (True,)),
            "challenge_no": ("answer_challenge", (False,)),
        }
        self.assertEqual(set(ACTIONS), {"on", "off", *BOARD_ACTIONS, *commands})
        names = {name for name, _arguments in commands.values()}
        for action, (method, arguments) in commands.items():
            host = self._host()
            host.lichess = Mock(enabled=True, **{name: AsyncMock(return_value="") for name in names})
            with patch("lichess.host.DisplayMsg.show", new_callable=AsyncMock) as show:
                await host.lichess_handle_action(
                    Event.LICHESS(action=action, minutes="10", increment="5", rated=True, from_clock=True)
                )
            self.assertEqual({method}, {name for name in names if getattr(host.lichess, name).await_count}, action)
            getattr(host.lichess, method).assert_awaited_once_with(*arguments)
            self.assertEqual("", host._lichess_message)
            host.lichess_notice.assert_not_awaited()
            self.assertEqual(action == "seek", show.await_count == 1)

    async def test_a_refused_command_is_told_where_it_was_given(self):
        for from_clock in (False, True):
            host = self._host()
            host.lichess.resign.return_value = "no game"
            await host.lichess_handle_action(Event.LICHESS(action="resign", from_clock=from_clock))
            self.assertEqual("no game", host._lichess_message)  # the page shows it
            self.assertEqual(int(from_clock), host.lichess_notice.await_count)
        for event in (Event.LICHESS(action="berserk"), Event.LICHESS(action="seek", minutes="ten", increment="5")):
            host = self._host()
            host.lichess.seek = AsyncMock(return_value="too fast for the Board API")
            await host.lichess_handle_action(event)
            self.assertNotEqual("", host._lichess_message)
        host.lichess.seek.assert_awaited_once_with(0, 0, False)
        host.lichess = None
        await host.lichess_handle_action(Event.LICHESS(action="resign"))
        self.assertEqual("Lichess is switched off", host._lichess_message)

    async def test_without_a_running_game_the_result_stays_local(self):
        host = self._host(finished=True)
        self.assertFalse(await host.lichess_handle_drawresign(GameResult.WIN_BLACK))
        host.lichess_notice.assert_not_awaited()


class LichessBoardSetupTest(unittest.IsolatedAsyncioTestCase):
    """How a Lichess game is put onto the board and taken off it again."""

    def setUp(self):
        self.shown: list = []
        self.events: list = []
        self.colour_at_event: list = []
        patcher = patch("lichess.host.DisplayMsg.show", new=AsyncMock(side_effect=self.shown.append))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(ModeInfo.set_online_mode, False)

    def _host(self, local_moves: str = "", play_mode: PlayMode = PlayMode.USER_WHITE):
        board = chess.Board()
        for uci in local_moves.split():
            board.push_uci(uci)
        state = types.SimpleNamespace(
            game=board,
            game_declared=False,
            game_generation=3,
            newgame_happened=True,
            play_mode=play_mode,
            interaction_mode=Mode.NORMAL,
            variant="chess",
            legal_fens=[],
            last_legal_fens=["x"],
            done_computer_fen=None,
            done_move=chess.Move.null(),
            time_control=TimeControl(mode=TimeMode.FIXED, fixed=5),
            picotutor=None,
            server_clock_provider=None,
            dgtmenu=None,
            dgttranslate=types.SimpleNamespace(text=lambda *args: "text"),
            stop_clock=AsyncMock(),
            stop_fen_timer=lambda: None,
            get_variant_board=lambda: None,
        )
        shared: dict = {"headers": {"White": "Me", "Black": "Engine"}}
        host = _host_stub(shared, state)
        host.args = types.SimpleNamespace(lichess_token_file="/nonexistent/lichess.token")
        host.lichess_status_changed = lambda: None
        host.lichess_position_changed = lambda: None

        async def process_main_events(event):
            # what the handlers in mainloop.py decide from, and the position they leave behind
            setup = isinstance(event, Event.SETUP_POSITION)
            name = "SETUP_POSITION" if setup else "NEW_GAME"
            self.events.append((name, state.game_declared, dict(shared["headers"])))
            self.colour_at_event.append(state.play_mode)
            state.game = event.game.copy() if setup else chess.Board()
            state.game_declared = False
            if not setup and state.play_mode != PlayMode.USER_WHITE:
                # a new game on the board is a game with White, and the handler says so
                state.play_mode = PlayMode.USER_WHITE
                self.shown.append(Message.PLAY_MODE(play_mode=state.play_mode, play_mode_text="text"))

        host.process_main_events = process_main_events
        return host

    @staticmethod
    def _game(game_id: str, color: chess.Color, moves: str = "", status: str = "started") -> LichessGame:
        game = LichessGame(game_id=game_id, color=color, initial_ms=600000, increment_ms=5000)
        game.own_name, game.opponent, game.status = "Me", "Other", status
        game.wtime_ms = game.btime_ms = 600000
        for uci in moves.split():
            game.moves.append(game.board.push_uci(uci))
        return game

    def _play_modes(self) -> list:
        return [message.play_mode for message in self.shown if isinstance(message, Message.PLAY_MODE)]

    async def test_first_move_is_recognised_whatever_was_played_before(self):
        host = self._host(play_mode=PlayMode.USER_BLACK)  # the last game was played with Black
        await host._lichess_apply_setup(self._game("game0001", chess.WHITE))
        self.assertEqual(20, len(host.state.legal_fens))
        self.assertEqual([], host.state.last_legal_fens)
        await host._lichess_apply_setup(self._game("game0002", chess.BLACK))
        self.assertEqual([], host.state.legal_fens)  # the opponent moves first

    async def test_what_was_seen_on_the_board_before_a_setup_is_forgotten(self):
        host = self._host()
        # a move that was taken again in the last game; the same one may be made early in this game
        host._lichess_unnoticed = (("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR", 0, "x"), 0.0, True)
        await host._lichess_apply_setup(self._game("game0001", chess.BLACK))
        self.assertIsNone(host._lichess_unnoticed)

    async def test_colour_is_said_at_every_game_start(self):
        host = self._host(play_mode=PlayMode.USER_WHITE)
        game = self._game("game0001", chess.WHITE)
        await host._lichess_apply_setup(game)
        self.assertEqual([PlayMode.USER_WHITE], self._play_modes())  # although it did not change
        await host._lichess_apply_setup(game)  # the same game again, after a takeback
        self.assertEqual([PlayMode.USER_WHITE], self._play_modes())
        await host._lichess_apply_setup(self._game("game0002", chess.WHITE))
        self.assertEqual([PlayMode.USER_WHITE] * 2, self._play_modes())

    async def test_colour_is_the_last_word_at_a_game_start(self):
        host = self._host()
        await host._lichess_apply_setup(self._game("game0001", chess.BLACK))
        said = [type(m) for m in self.shown if isinstance(m, (Message.TIME_CONTROL, Message.PLAY_MODE))]
        # the time text does not wait on the clock: it wipes off a colour shown before it
        self.assertEqual([Message.TIME_CONTROL, Message.PLAY_MODE], said)

    async def test_colour_is_said_once_after_a_game_with_black(self):
        host = self._host("e2e4 e7e5", play_mode=PlayMode.USER_BLACK)
        host._lichess_board_game = "game0001"
        host.state.game_declared = True  # that game is over; its moves are still on the board
        game = host.lichess.game = self._game("game0002", chess.BLACK)
        await host.lichess_install_position(game)
        # not "you play White" from the handler first and the true colour after it
        self.assertEqual([PlayMode.USER_BLACK], self._play_modes())
        self.assertEqual(PlayMode.USER_BLACK, host.state.play_mode)

    async def test_takeback_to_the_start_says_no_colour(self):
        host = self._host("e2e4", play_mode=PlayMode.USER_BLACK)
        await host._lichess_apply_setup(self._game("game0001", chess.BLACK, "e2e4"))
        self.shown.clear()
        game = host.lichess.game = self._game("game0001", chess.BLACK)  # the opponent took the move back
        await host.lichess_install_position(game)
        self.assertEqual([], self._play_modes())
        self.assertEqual(PlayMode.USER_BLACK, host.state.play_mode)
        self.assertEqual([], host.state.legal_fens)  # the opponent moves again

    async def test_moves_from_before_the_game_are_saved_with_their_colour(self):
        host = self._host("d2d4 d7d5", play_mode=PlayMode.USER_BLACK)  # not over, not declared
        game = host.lichess.game = self._game("game0001", chess.WHITE)
        await host.lichess_install_position(game)
        # the handler saves them: the names in that PGN follow the colour they were played with
        self.assertEqual([PlayMode.USER_BLACK], self.colour_at_event)
        self.assertEqual(PlayMode.USER_WHITE, host.state.play_mode)
        self.assertEqual(PlayMode.USER_WHITE, self._play_modes()[-1])

    async def test_last_game_gets_its_result_before_the_next_one_is_set_up(self):
        host = self._host("e2e4 e7e5")
        host._lichess_board_game = "game0001"
        order: list = []
        host._lichess_close_open_end = AsyncMock(side_effect=lambda: order.append("closed"))
        game = host.lichess.game = self._game("game0002", chess.WHITE)
        await host.lichess_install_position(game)
        self.assertEqual(["closed"], order)
        self.assertEqual(1, len(self.events))  # and the handler ran after it
        # a takeback inside the running game closes nothing
        game = host.lichess.game = self._game("game0002", chess.WHITE, "e2e4")
        host.state.game.push_uci("e2e4")
        host.state.game.push_uci("e7e5")
        await host.lichess_install_position(game)
        self.assertEqual(["closed"], order)

    async def test_last_game_gets_its_result_before_lichess_goes_off(self):
        host = self._host("e2e4 e7e5")
        order: list = []
        host._lichess_close_open_end = AsyncMock(side_effect=lambda: order.append("closed"))
        host.lichess = types.SimpleNamespace(
            enabled=True,
            game_in_progress=False,
            game=None,
            decline_before_leaving=AsyncMock(side_effect=lambda: order.append("declined")),
            stop=AsyncMock(side_effect=lambda: order.append("stopped")),
        )
        host.tutor_analysis_enabled_for_current_mode = lambda: False
        self.assertEqual("", await host.lichess_disable())
        self.assertEqual(["closed", "declined", "stopped"], order)

    async def test_switching_off_waits_for_the_result_and_begins_a_new_game(self):
        host = self._host("e2e4")
        host.state.dgtmenu = types.SimpleNamespace(
            get_dgt_fen=lambda: chess.STARTING_BOARD_FEN, inside_main_menu=lambda: False
        )
        host.lichess = idle_session(self._game("x", chess.BLACK, "e2e4", "aborted"))
        host._lichess_board_game = "x"
        host.tutor_analysis_enabled_for_current_mode = lambda: False
        with patch("lichess.host.Observable.fire", new=AsyncMock()) as fire:
            going_off = asyncio.create_task(host.lichess_disable())
            await asyncio.sleep(0.15)
            self.assertTrue(host.lichess_online())  # the result was not declared yet
            host._lichess_ended_game = "x"
            self.assertEqual("", await going_off)
        self.assertFalse(host.lichess_online())
        # Without it the first move against the engine would be taken for a wrong one.
        self.assertEqual([518], [call.args[0].pos960 for call in fire.await_args_list])

    async def test_takeback_is_no_new_game_for_the_speaker_and_names_no_time(self):
        host = self._host("e2e4 e7e5 g1f3")
        await host._lichess_apply_setup(self._game("game0001", chess.WHITE, "e2e4 e7e5 g1f3"))
        self.assertEqual(1, len([m for m in self.shown if isinstance(m, Message.TIME_CONTROL)]))
        self.shown.clear()
        game = host.lichess.game = self._game("game0001", chess.WHITE, "e2e4 e7e5")
        await host.lichess_install_position(game)
        # "time control okay" belongs to the start of a game, not into the middle of it
        self.assertEqual([], [m for m in self.shown if isinstance(m, Message.TIME_CONTROL)])
        self.assertEqual(TimeMode.FISCHER, host.state.time_control.mode)  # the clock has the times all the same
        self.assertTrue(is_correction(game.board.fen()))
        # a game that is new on the board is announced as one
        other = host.lichess.game = self._game("game0002", chess.WHITE, "d2d4 d7d5")
        await host.lichess_install_position(other)
        self.assertFalse(is_correction(other.board.fen()))
        self.assertEqual(1, len([m for m in self.shown if isinstance(m, Message.TIME_CONTROL)]))

    async def test_opponents_move_made_while_picochess_was_off_is_announced(self):
        moves = "e2e4 e7e5 g1f3"
        before = chess.Board()
        for uci in moves.split()[:-1]:
            before.push_uci(uci)
        after = before.copy()
        after.push_uci("g1f3")
        for pieces, expected in ((before.board_fen(), 2), (after.board_fen(), 3), (chess.STARTING_BOARD_FEN, 3)):
            self.events.clear()
            host = self._host()  # after a restart: nothing on the board is known
            host.state.dgtmenu = types.SimpleNamespace(get_dgt_fen=lambda pieces=pieces: pieces)
            game = host.lichess.game = self._game("game0001", chess.BLACK, moves)
            await host.lichess_install_position(game)
            # The pieces stand as before the move: that position is set up, and the move
            # is announced like every other one instead of a bare "set pieces".
            self.assertEqual(expected, len(host.state.game.move_stack), pieces)
            self.assertEqual(3, len(game.board.move_stack))  # the game itself is not touched
            self.assertEqual(expected == 3, bool(host.state.legal_fens), pieces)
        # the own last move is never held back: it has been played
        host = self._host()
        own = chess.Board()
        own.push_uci("e2e4")
        host.state.dgtmenu = types.SimpleNamespace(get_dgt_fen=lambda: own.board_fen())
        game = host.lichess.game = self._game("game0001", chess.BLACK, "e2e4 e7e5")
        await host.lichess_install_position(game)
        self.assertEqual(2, len(host.state.game.move_stack))

    async def test_refused_command_gives_the_clock_back_to_the_game(self):
        host = self._host()
        for event in (Event.SWITCH_SIDES(), Event.ALTERNATIVE_MOVE()):
            self.shown.clear()
            with self.assertLogs("lichess.host", level="INFO") as logs:
                self.assertTrue(await host.lichess_gate_event(event))
            # The word alone would stay on a clock that stands, in place of the announced move.
            self.assertEqual([Message.SHOW_TEXT, Message.EXIT_MENU], [type(message) for message in self.shown])
            self.assertEqual("Lichess", self.shown[0].text_string)
            self.assertIn("while Lichess is switched on", logs.output[0])
        self.shown.clear()
        self.assertFalse(await host.lichess_gate_event(Event.NEW_GAME(pos960=518)))
        self.assertEqual([], self.shown)

    async def test_pieces_set_up_for_a_game_that_has_begun_are_confirmed(self):
        # The next game begins while the pieces still show the last one. A start position on
        # the board means "new game" to PicoChess, which is refused: that game runs already.
        host = self._host()
        host.lichess.game_in_progress = True
        host.state.dgtmenu = types.SimpleNamespace(get_dgt_fen=lambda: chess.STARTING_BOARD_FEN)
        self.assertTrue(await host.lichess_gate_event(Event.NEW_GAME(pos960=518)))
        self.assertEqual([Message.PICOTUTOR_MSG, Message.EXIT_MENU], [type(message) for message in self.shown])
        self.assertEqual("POSOK", self.shown[0].eval_str)
        # in the middle of the game, or from the page while the pieces show something else, it is refused
        for local_moves, pieces in (("e2e4", chess.STARTING_BOARD_FEN), ("", "8/8/8/8/8/8/8/8")):
            self.shown.clear()
            host = self._host(local_moves)
            host.lichess.game_in_progress = True
            host.state.dgtmenu = types.SimpleNamespace(get_dgt_fen=lambda pieces=pieces: pieces)
            self.assertTrue(await host.lichess_gate_event(Event.NEW_GAME(pos960=518)))
            self.assertEqual([Message.SHOW_TEXT, Message.EXIT_MENU], [type(message) for message in self.shown])

    async def test_text_that_is_over_leaves_the_clock(self):
        """The clock on the table stands and would go on showing "seeking" or a withdrawn challenge."""
        host = self._host()
        await host.lichess_text_over()
        self.assertEqual([Message.EXIT_MENU], [type(message) for message in self.shown])

    async def test_connection_takes_only_the_login_text_off_the_clock(self):
        """A game may end during an outage, and then its result stands there."""
        self.addCleanup(set_menu_context, {"state": "off"})
        self.addCleanup(login_text_is_over)
        host = self._host()
        login_text_is_over()  # whatever was shown before this test
        for a_button_was_pressed in (False, True, False):
            self.shown.clear()
            set_menu_context({"state": "connecting"})
            if a_button_was_pressed:
                self.assertEqual("N00_login", waiting_text_id())  # which the display shows then
            await host.lichess_connected()
            shown = [Message.EXIT_MENU] if a_button_was_pressed else []
            self.assertEqual(shown, [type(message) for message in self.shown])

    async def test_search_that_was_stopped_leaves_the_clock(self):
        host = self._host()
        for playing, shown in ((False, [Message.EXIT_MENU]), (True, [])):  # the search has just found a game
            self.shown.clear()
            host.lichess = types.SimpleNamespace(enabled=True, game_in_progress=playing, cancel_seek=AsyncMock())
            await host.lichess_handle_action(Event.LICHESS(action="cancel_seek"))
            host.lichess.cancel_seek.assert_awaited_once()
            self.assertEqual(shown, [type(message) for message in self.shown])

    async def test_search_from_the_page_does_not_hide_an_open_menu(self):
        host = self._host()
        for is_open, shown in ((False, [Message.SEEKING]), (True, [Message.SEEKING, Message.EXIT_MENU])):
            self.shown.clear()
            host.state.dgtmenu = types.SimpleNamespace(inside_main_menu=lambda is_open=is_open: is_open)
            host.lichess = types.SimpleNamespace(enabled=True, seek=AsyncMock(return_value=""))
            await host.lichess_handle_action(Event.LICHESS(action="seek", minutes="10", increment="5", rated=False))
            host.lichess.seek.assert_awaited_once_with(10, 5, False)
            self.assertEqual(shown, [type(message) for message in self.shown])

    async def test_page_shows_why_a_search_ended(self):
        self.addCleanup(set_menu_context, {"state": "off"})
        host = self._host()
        del host.lichess_status_changed  # the real one
        host.args = types.SimpleNamespace(lichess_token_file="/nowhere")
        host.lichess = types.SimpleNamespace(
            enabled=True, game_in_progress=False, seek_error="HTTP 500", decline_draw=AsyncMock(return_value="")
        )
        host.lichess.status = lambda: {"enabled": True, "state": "idle", "seek_error": host.lichess.seek_error}
        with patch("server.EventHandler.write_to_clients") as sent:
            host.lichess_status_changed()
            self.assertEqual("HTTP 500", sent.call_args.args[0]["msg"]["lichess"]["message"])
            await host.lichess_handle_action(Event.LICHESS(action="draw_no"))
            self.assertEqual("", sent.call_args.args[0]["msg"]["lichess"]["message"])  # old news by then

    async def test_page_forgets_a_refusal_with_the_state_it_came_from(self):
        self.addCleanup(set_menu_context, {"state": "off"})
        host = self._host()
        del host.lichess_status_changed  # the real one
        host.args = types.SimpleNamespace(lichess_token_file="/nowhere")
        state = ["connecting"]
        host.lichess = types.SimpleNamespace(
            enabled=True, game_in_progress=False, seek_error="", seek=AsyncMock(return_value="not connected")
        )
        host.lichess.status = lambda: {"enabled": True, "state": state[0], "seek_error": ""}
        search = Event.LICHESS(action="seek", minutes="10", increment="5", rated=False)
        with patch("server.EventHandler.write_to_clients") as sent:

            def told():
                return sent.call_args.args[0]["msg"]["lichess"]["message"]

            await host.lichess_handle_action(search)
            self.assertEqual("not connected", told())
            host.lichess_status_changed()  # something else has changed
            self.assertEqual("not connected", told())
            state[0] = "idle"  # the connection stands by now
            host.lichess_status_changed()
            self.assertEqual("", told())
            state[0] = "connecting"
            host.lichess_status_changed()
            self.assertEqual("", told())  # and it does not come back

    async def test_takeback_does_not_end_the_game_on_the_board(self):
        host = self._host("e2e4 e7e5 g1f3")
        await host._lichess_apply_setup(self._game("game0001", chess.WHITE, "e2e4 e7e5 g1f3"))
        game = host.lichess.game = self._game("game0001", chess.WHITE, "e2e4 e7e5")
        await host.lichess_install_position(game)
        name, declared, _headers = self.events[-1]
        # a declared game is neither announced nor saved as aborted by the handler
        self.assertEqual(("SETUP_POSITION", True), (name, declared))
        self.assertFalse(host.state.game_declared)
        self.assertEqual(2, len(host.state.game.move_stack))
        self.assertEqual(host.state.game.legal_moves.count(), len(host.state.legal_fens))

    async def test_moves_from_before_the_game_end_under_their_own_names(self):
        host = self._host("d2d4 d7d5")  # played against the engine, or tried out
        game = host.lichess.game = self._game("game0001", chess.BLACK)
        await host.lichess_install_position(game)
        name, declared, headers = self.events[-1]
        self.assertEqual(("NEW_GAME", False), (name, declared))
        self.assertEqual("Engine", headers["Black"])
        self.assertNotIn("Site", headers)
        self.assertEqual("https://lichess.org/game0001", host.shared["headers"]["Site"])
        self.assertEqual("Other", host.shared["headers"]["White"])

    async def test_move_made_while_the_names_are_shown_still_gets_the_game_set_up(self):
        host = self._host()

        async def player_moves_at_once(_seconds):
            host.state.game.push_uci("e2e4")

        with patch("lichess.host.asyncio.sleep", new=player_moves_at_once):
            await host.lichess_game_started(self._game("game0001", chess.WHITE))
        self.assertEqual(TimeMode.FISCHER, host.state.time_control.mode)
        self.assertEqual([PlayMode.USER_WHITE], self._play_modes())
        self.assertEqual([], host.state.legal_fens)  # it is the opponent's turn now

    async def test_own_time_control_returns_when_lichess_is_switched_off(self):
        host = self._host()
        host.lichess = idle_session()
        host.tutor_analysis_enabled_for_current_mode = lambda: False
        host._lichess_remember_time_control()
        await host._lichess_apply_setup(self._game("game0001", chess.WHITE))
        self.assertEqual((TimeMode.FISCHER, 10, 5), self._clock(host))
        self.assertEqual("", await host.lichess_disable())
        self.assertEqual((TimeMode.FIXED, 5), (host.state.time_control.mode, host.state.time_control.move_time))
        restored = [message for message in self.shown if isinstance(message, Message.TIME_CONTROL)][-1]
        self.assertEqual(TimeMode.FIXED, restored.tc_init["mode"])

    async def test_time_control_chosen_while_lichess_is_on_is_kept(self):
        host = self._host()
        host.lichess = idle_session()
        host.tutor_analysis_enabled_for_current_mode = lambda: False
        host._lichess_remember_time_control()
        await host._lichess_apply_setup(self._game("game0001", chess.WHITE))
        chosen = TimeControl(mode=TimeMode.BLITZ, blitz=3)
        event = Event.SET_TIME_CONTROL(tc_init=chosen.get_parameters(), time_text="", show_ok=False)
        self.assertFalse(host.lichess_filter_event(event))
        host.state.time_control = chosen  # what the handler in mainloop.py does with the event
        self.assertEqual("", await host.lichess_disable())
        self.assertIs(chosen, host.state.time_control)
        # and also when another game follows
        host.lichess = idle_session()
        self.assertFalse(host.lichess_filter_event(event))
        await host._lichess_apply_setup(self._game("game0002", chess.WHITE))
        self.assertEqual((TimeMode.FISCHER, 10, 5), self._clock(host))
        self.assertEqual("", await host.lichess_disable())
        self.assertEqual((TimeMode.BLITZ, 3, 0), self._clock(host))

    async def test_tutor_forgets_the_last_game_when_a_lichess_game_starts(self):
        host = self._host()
        tutor = host.state.picotutor = types.SimpleNamespace(newgame=AsyncMock())
        game = self._game("game0001", chess.WHITE)
        await host._lichess_apply_setup(game)
        # its marks are found again by move number and move: they would land in the PGN of this game
        tutor.newgame.assert_awaited_once()
        await host._lichess_apply_setup(game)  # the same game again, after a takeback
        tutor.newgame.assert_awaited_once()
        await host._lichess_apply_setup(self._game("game0002", chess.WHITE))
        self.assertEqual(2, tutor.newgame.await_count)

    async def test_tutor_stands_on_the_board_again_after_lichess(self):
        host = self._host("e2e4 e7e5")  # played while Lichess was on: the tutor saw none of it
        host.lichess = idle_session()
        host.tutor_analysis_enabled_for_current_mode = lambda: True
        calls: list = []
        tutor = host.state.picotutor = types.SimpleNamespace(board=chess.Board())

        async def set_picotutor_position(new_game=False, position=None):
            calls.append(("position", FairPlayLock.active(), host.lichess))
            tutor.board = host.state.game.copy()

        async def set_analysis_enabled(enabled):
            calls.append(("analysis", enabled))

        host.set_picotutor_position = set_picotutor_position
        tutor.set_analysis_enabled = set_analysis_enabled
        self.assertEqual("", await host.lichess_disable())
        # first the position (Lichess is off by then), then the analysis
        self.assertEqual([("position", False, None), ("analysis", True)], calls)
        calls.clear()
        host.lichess = idle_session()
        self.assertEqual("", await host.lichess_disable())
        self.assertEqual([("analysis", True)], calls)  # a tutor that is on the position keeps what it knows

    @staticmethod
    def _clock(host):
        time_control = host.state.time_control
        return time_control.mode, time_control.game_time, time_control.fisch_inc

    async def test_only_a_normal_game_with_a_normal_engine_can_be_left_for_lichess(self):
        engine = "select a normal chess engine first"
        for owner, name, value, reason in (
            ("state", "interaction_mode", Mode.ANALYSIS, "Lichess needs the normal playing mode"),
            ("state", "variant", "atomic", "Lichess needs standard chess"),
            ("host", "pgn_mode", lambda: True, engine),
            ("host", "emulation_mode", lambda: True, engine),
            ("host", "legacy_online_engine", lambda: True, engine),
            ("args", "lichess_url", "http://lichess.org", "plain http is only allowed for a local test server"),
        ):
            host = self._host()
            host.lichess = None
            host.pgn_mode = host.emulation_mode = host.legacy_online_engine = lambda: False
            setattr({"host": host, "state": host.state, "args": host.args}[owner], name, value)
            self.assertEqual(reason, await host.lichess_enable())
            self.assertEqual("", host.shared["lichess_links"].playing)
            self.assertFalse(FairPlayLock.active())
            self.assertFalse(host.lichess_online())

    async def test_every_engine_is_locked_from_switching_on_to_switching_off(self):
        self.addCleanup(FairPlayLock.set_active, False)
        host = self._host("e2e4 e7e5")  # an engine game that is still running
        host.lichess = None
        host.pgn_mode = host.emulation_mode = host.legacy_online_engine = lambda: False
        locked: list = []
        note = lambda *_args, **_kwargs: locked.append(FairPlayLock.active())  # noqa: E731
        host._invalidate_engine_search_results = host.cancel_brain_hint_timer = note
        host.stop_search_and_clock = AsyncMock(side_effect=note)
        host._start_or_stop_analysis_as_needed = AsyncMock(side_effect=note)
        host.tutor_analysis_enabled_for_current_mode = lambda: "as before"
        host.set_picotutor_position = AsyncMock()
        state = host.state
        state.best_sent_depth, state.dgtmenu = Mock(), Mock()
        tutor = state.picotutor = types.SimpleNamespace(board=chess.Board(), set_analysis_enabled=AsyncMock())
        with patch("lichess.host.LichessSession") as new, patch("lichess.links.write_file") as saved:
            new.return_value.game_in_progress, new.return_value.game = False, None
            new.return_value.stop = new.return_value.decline_before_leaving = AsyncMock()
            # the connection may stand within a moment and has to find "login..." shown, or that stays
            shown_before: list = []
            new.return_value.start = lambda: shown_before.append(type(self.shown[-1]))
            self.assertEqual("", await host.lichess_enable())
            self.assertEqual([Message.ONLINE_LOGIN], shown_before)
            self.assertTrue(login_text_is_over())
            # the clock menu is open here: its entry must not stay hidden behind "login..."
            self.assertEqual(
                [Message.SHOW_TEXT, Message.ONLINE_LOGIN, Message.EXIT_MENU], [type(message) for message in self.shown[-3:]]
            )
            self.assertEqual("", await host.lichess_enable())  # twice is no error
            self.assertEqual("", await host.lichess_enable(PLAYER))
            # one board, one game: somebody else has to wait
            self.assertEqual("somebody else plays on Lichess", await host.lichess_enable("0000000b"))
        self.assertEqual(PLAYER.encode(), saved.call_args.args[1])  # who plays the next time on the clock
        self.assertEqual(PLAYER, host.shared["lichess_links"].playing)
        new.assert_called_once()
        self.assertEqual([True] * 4, locked)  # the lock comes first, before anything is stopped
        self.assertTrue(FairPlayLock.active())
        self.assertTrue(ModeInfo.get_online_mode())
        self.assertIsNotNone(state.server_clock_provider)
        tutor.set_analysis_enabled.assert_awaited_once_with(False)
        cleared = [message.analysis for message in self.shown if isinstance(message, Message.WEB_ANALYSIS)]
        self.assertEqual([{"source": source, "clear": True} for source in ("engine", "tutor")], cleared)
        host.lichess.game_in_progress = True
        self.assertEqual("finish the Lichess game first", await host.lichess_disable())
        self.assertTrue(FairPlayLock.active())
        self.assertEqual(PLAYER, host.shared["lichess_links"].playing)
        host.lichess.game_in_progress = False
        self.assertEqual("", await host.lichess_disable())
        self.assertEqual("", host.shared["lichess_links"].playing)
        self.assertFalse(FairPlayLock.active())
        self.assertFalse(ModeInfo.get_online_mode())
        self.assertIsNone(state.server_clock_provider)
        self.assertEqual("as before", tutor.set_analysis_enabled.await_args.args[0])
        self.assertEqual("", await host.lichess_disable())

    async def test_switching_on_and_off_comes_one_after_the_other(self):
        """Every event has a task of its own, and switching takes a moment."""
        host = self._host()
        host.lichess = None
        log: list = []

        async def enable(player="", *_more):
            log.append(f"on {player}")
            await asyncio.sleep(0.01)
            log.append("done")
            return ""

        async def disable():
            log.append("off")
            await asyncio.sleep(0.01)
            log.append("done")
            return ""

        host.lichess_enable, host.lichess_disable, host.lichess_status_changed = enable, disable, Mock()
        events = [Event.LICHESS(action="on", player="a"), Event.LICHESS(action="off"), Event.LICHESS(action="on", player="b")]
        await asyncio.gather(*(host.lichess_handle_action(event) for event in events))
        self.assertEqual(["on a", "done", "off", "done", "on b", "done"], log)

    async def test_position_of_lichess_passes_where_one_of_the_player_is_refused(self):
        host = self._host()
        host.lichess.game_in_progress = True
        for event in (Event.NEW_GAME(pos960=518), Event.SETUP_POSITION(fen=chess.STARTING_FEN, uci960=False, game=None)):
            self.assertTrue(host.lichess_filter_event(event))
            self.assertFalse(host.lichess_filter_event(host._lichess_mark(event)))
        # the end of a game that was not declared here yet does not hold it up either
        host.lichess.game, host._lichess_board_game = self._game("x", chess.WHITE, "e2e4", "resign"), "x"
        self.assertFalse(await host.lichess_gate_event(host._lichess_mark(Event.NEW_GAME(pos960=518))))
        self.assertEqual([], self.shown)

    async def test_the_result_is_due_only_for_the_game_on_the_board(self):
        for status, board_game, ended_game, due in (
            ("resign", "x", "", True),
            ("started", "x", "", False),
            ("resign", "another", "", False),
            ("resign", "x", "x", False),
        ):
            host = self._host("e2e4")
            host.lichess.game = self._game("x", chess.WHITE, "e2e4", status)
            host._lichess_board_game, host._lichess_ended_game = board_game, ended_game
            self.assertIs(due, host._lichess_end_is_due(), (status, board_game, ended_game))
        host.lichess = None
        self.assertFalse(host._lichess_end_is_due())

    async def test_setup_that_is_given_up_half_way(self):
        for game_id, declared in (("game0001", False), ("game0002", True)):  # the running game; another one
            host = self._host("e2e4 e7e5 g1f3")
            host._lichess_board_game, host.state.game_declared = "game0001", True
            host.process_main_events = AsyncMock()  # returns without having done anything
            game = self._game(game_id, chess.WHITE, "e2e4 e7e5")
            host.lichess.game = None  # and Lichess has ended the game meanwhile
            await host.lichess_install_position(game)
            self.assertIs(declared, host.state.game_declared)
            event = host.process_main_events.await_args.args[0]
            self.assertEqual((game.board.fen(), False, True), (event.fen, event.uci960, event.preserve_play_mode))
            self.assertEqual("game0001", host._lichess_board_game)  # the setup did not go on
            self.assertEqual([], self.shown)

    async def test_game_that_starts_with_moves_on_the_board_is_set_up_later(self):
        # The session has the position of the server installed after it; the colours of the new
        # game do not belong to the moves that stand there.
        for moves, pending, set_up in (("", None, True), ("e2e4", None, False), ("", "x", False)):
            host = self._host(moves)
            host.state.done_computer_fen = pending
            host._lichess_apply_setup = AsyncMock()
            with patch("lichess.host.asyncio.sleep", new=AsyncMock()):
                await host.lichess_game_started(self._game("game0001", chess.WHITE))
            self.assertEqual(set_up, host._lichess_apply_setup.await_count == 1)

    async def test_engine_game_waits_while_lichess_is_on(self):
        """The coach stops the clock for a hint and starts it again after it, but not when Lichess was switched on."""
        host = self._host()
        host.lichess = None
        host.pgn_mode = host.emulation_mode = host.legacy_online_engine = lambda: False
        host._invalidate_engine_search_results = Mock()
        host.stop_search_and_clock = host._start_or_stop_analysis_as_needed = AsyncMock()
        host.cancel_brain_hint_timer = types.MethodType(MainLoop.cancel_brain_hint_timer, host)
        host._resume_clock_after_brain_hint_cancel = AsyncMock()
        state = host.state
        state.interaction_mode, state.variant, state.best_sent_depth = Mode.NORMAL, "chess", Mock()
        state.dgtmenu = Mock()
        state.picotutor = state.brain_hint_task = None
        state.brain_hint_clock_paused = True
        self.addCleanup(FairPlayLock.set_active, False)
        self.addCleanup(ModeInfo.set_online_mode, mode=False)
        with patch("lichess.links.write_file"), patch("lichess.host.LichessSession") as session:
            self.assertEqual("", await host.lichess_enable())
        session.return_value.start.assert_called_once_with()
        self.assertFalse(state.brain_hint_clock_paused)
        host._resume_clock_after_brain_hint_cancel.assert_not_called()

    async def test_saved_game_has_the_move_the_board_never_saw(self):
        host = self._host("e2e4 e7e5 g1f3")
        host.state.done_computer_fen = "announced, not yet made on the board"
        host.stop_search_and_clock = AsyncMock()
        host._clear_pending_engine_move = lambda: setattr(host.state, "done_computer_fen", None)
        saved: list = []

        async def declare(result, generation):
            saved.append((result, [move.uci() for move in host.state.game.move_stack]))

        host._declare_game_result = declare
        game = self._game("game0001", chess.WHITE, "e2e4 e7e5 g1f3 b8c6", status="resign")
        game.winner = chess.BLACK
        await host.lichess_game_finished(game)
        self.assertEqual([(GameResult.WIN_BLACK, ["e2e4", "e7e5", "g1f3", "b8c6"])], saved)

    async def test_saved_game_leaves_out_a_move_that_came_too_late(self):
        # The opponent resigns, or the time runs out, while the player's move is on its way.
        host = self._host("e2e4 e7e5 g1f3")
        host.stop_search_and_clock = AsyncMock()
        host._clear_pending_engine_move = lambda: None
        saved: list = []

        async def declare(result, generation):
            saved.append((result, [move.uci() for move in host.state.game.move_stack]))

        host._declare_game_result = declare
        game = self._game("game0001", chess.WHITE, "e2e4 e7e5", status="resign")
        game.winner = chess.WHITE
        await host.lichess_game_finished(game)
        self.assertEqual([(GameResult.WIN_WHITE, ["e2e4", "e7e5"])], saved)

    async def test_game_end_does_not_touch_a_board_that_went_another_way(self):
        host = self._host("d2d4")
        host.stop_search_and_clock = AsyncMock()
        host._clear_pending_engine_move = lambda: None
        host._declare_game_result = AsyncMock()
        game = self._game("game0001", chess.WHITE, "e2e4 e7e5", status="aborted")
        await host.lichess_game_finished(game)
        self.assertEqual(["d2d4"], [move.uci() for move in host.state.game.move_stack])


class LichessClockFollowTest(unittest.IsolatedAsyncioTestCase):
    """When the clock on the table is stopped and started for the server's clock."""

    def _host(self, moves: str = "e2e4", server_runs: bool = True):
        board = chess.Board()
        for uci in moves.split():
            board.push_uci(uci)
        calls: list = []
        time_control = types.SimpleNamespace(internal_running=lambda: False)

        async def stop_clock():
            calls.append("stop")

        async def start_clock():
            calls.append("start")

        state = types.SimpleNamespace(
            game=board,
            game_declared=False,
            done_computer_fen=None,
            set_position_ack_pending=False,
            interaction_mode=Mode.NORMAL,
            time_control=time_control,
            stop_clock=stop_clock,
            start_clock=start_clock,
        )
        host = _host_stub({}, state)
        host.calls = calls
        game = LichessGame(game_id="x", color=chess.BLACK, initial_ms=600000, increment_ms=0)
        game.wtime_ms = game.btime_ms = 600000
        game.status = "started"
        for uci in moves.split():
            game.moves.append(game.board.push_uci(uci))
        if not server_runs:
            game.moves, game.board = [], chess.Board()  # the clock at the server starts with the second move
            state.game = chess.Board()
        host.lichess = types.SimpleNamespace(enabled=True, game=game, clock_shown=Mock())
        return host, game

    async def test_clock_is_started_for_the_side_the_server_times(self):
        host, game = self._host("e2e4 e7e5")
        self.assertEqual(chess.WHITE, game.clock_now()[2])
        self.assertTrue(await host.lichess_clock_changed(game))
        self.assertEqual(["stop", "start"], host.calls)

    async def test_clock_waits_while_a_move_or_a_position_is_to_be_made_on_the_board(self):
        for waiting in ("done_computer_fen", "set_position_ack_pending"):
            host, game = self._host("e2e4 e7e5")
            setattr(host.state, waiting, True)
            # False: the session asks again; a clock started now would run during the setup
            self.assertFalse(await host.lichess_clock_changed(game), waiting)
            self.assertEqual([], host.calls)
        for over in ("game_declared", "interaction_mode"):
            host, game = self._host("e2e4 e7e5")
            setattr(host.state, over, True if over == "game_declared" else Mode.ANALYSIS)
            self.assertTrue(await host.lichess_clock_changed(game), over)  # nothing to wait for
            self.assertEqual([], host.calls)

    async def test_clock_waits_until_a_text_on_it_is_over(self):
        host, game = self._host("e2e4 e7e5")
        host.dgtdispatcher = types.SimpleNamespace(maxtimer_running={"web": False, "ser": True})
        self.assertFalse(await host.lichess_clock_changed(game))  # asked again
        self.assertEqual([], host.calls)
        host.dgtdispatcher.maxtimer_running["ser"] = False
        self.assertTrue(await host.lichess_clock_changed(game))
        self.assertEqual(["stop", "start"], host.calls)

    async def test_clock_that_stands_at_the_server_and_here_is_left_alone(self):
        host, game = self._host(server_runs=False)
        self.assertIsNone(game.clock_now()[2])
        self.assertTrue(await host.lichess_clock_changed(game))
        self.assertEqual([], host.calls)  # no stop message, and none of its pauses
        host.state.time_control.internal_running = lambda: True
        self.assertTrue(await host.lichess_clock_changed(game))
        self.assertEqual(["stop"], host.calls)

    async def test_clock_is_not_started_over_something_that_happened_while_it_stopped(self):
        for happened in ("done_computer_fen", "set_position_ack_pending", "game_declared"):
            host, game = self._host("e2e4 e7e5")

            async def stop_clock(happened=happened, host=host):
                host.calls.append("stop")
                setattr(host.state, happened, True)  # stopping takes most of a second

            host.state.stop_clock = stop_clock
            self.assertTrue(await host.lichess_clock_changed(game))
            self.assertEqual(["stop"], host.calls, happened)

    async def test_clock_is_started_only_for_the_side_that_is_to_move_after_it_stopped(self):
        for later, calls in (("g1f3", ["stop"]), ("", ["stop", "start"])):
            host, game = self._host("e2e4 e7e5")

            async def stop_clock(host=host, game=game, later=later):
                host.calls.append("stop")
                for uci in later.split():  # meanwhile the server has a move more
                    game.moves.append(game.board.push_uci(uci))

            host.state.stop_clock = stop_clock
            self.assertTrue(await host.lichess_clock_changed(game))
            self.assertEqual(calls, host.calls)

    async def test_clock_leaves_an_open_menu_alone(self):
        host, game = self._host("e2e4 e7e5")
        host.state.dgtmenu = types.SimpleNamespace(inside_main_menu=lambda: True)
        # False: the session asks again; the times would cover the entry, and the next
        # button would choose something that the player does not see
        self.assertFalse(await host.lichess_clock_changed(game))
        self.assertEqual([], host.calls)
        host.state.dgtmenu.inside_main_menu = lambda: False
        self.assertTrue(await host.lichess_clock_changed(game))
        self.assertEqual(["stop", "start"], host.calls)

    @patch("lichess.host.DisplayMsg.show", new_callable=AsyncMock)
    async def test_menu_opened_just_before_the_clock_is_set_stays_open(self, show):
        """The player reads a question on the clock and presses the button when the clock is set after it."""
        for server_runs in (True, False):
            host, game = self._host("e2e4 e7e5", server_runs)
            host.state.time_control.internal_running = lambda: True
            host.state.dgtmenu = types.SimpleNamespace(inside_main_menu=lambda host=host: bool(host.calls))
            corrected = []

            async def stop_clock(host=host, corrected=corrected):
                host.calls.append("stop")
                corrected.append(clock_is_corrected())

            host.state.stop_clock = stop_clock
            show.reset_mock()
            self.assertTrue(await host.lichess_clock_changed(game))
            self.assertEqual([True], corrected)  # DgtDisplay leaves the menu open then
            self.assertFalse(clock_is_corrected())
            # the start gives the clock back to the menu; without a start nothing else would
            self.assertEqual([] if server_runs else [Message.EXIT_MENU], [type(c.args[0]) for c in show.call_args_list])

    @patch("lichess.host.DisplayMsg.show", new_callable=AsyncMock)
    async def test_notice_gives_the_clock_back_to_an_open_menu(self, show):
        host, _game = self._host("e2e4 e7e5")
        host.state.dgtmenu = types.SimpleNamespace(inside_main_menu=lambda: True)
        for notice, message in (("draw?", Message.SHOW_TEXT), ("login error", Message.ONLINE_USER_FAILED)):
            show.reset_mock()
            await host.lichess_notice(notice)
            self.assertEqual([message, Message.EXIT_MENU], [type(call.args[0]) for call in show.await_args_list])
        host.state.done_computer_fen = "8/8/8/8/8/8/8/8"  # the announced move stands on the clock, not the menu
        show.reset_mock()
        await host.lichess_notice("draw?")
        self.assertEqual([Message.SHOW_TEXT], [type(call.args[0]) for call in show.await_args_list])

    def test_clock_stands_without_a_game(self):
        """The board may still finish the last move of the engine game that Lichess has ended."""
        host, game = self._host("e2e4 e7e5")
        host.state.time_control = TimeControl(mode=TimeMode.BLITZ, blitz=5)
        host.state.time_control.internal_time[chess.BLACK] = 123.5
        game.status = "resign"
        self.assertEqual((300.0, 123.5, None), host._lichess_clock())
        host.lichess.game = None
        self.assertEqual((300.0, 123.5, None), host._lichess_clock())
        host.lichess.clock_shown.assert_not_called()
        host.lichess = None
        self.assertIsNone(host._lichess_clock())

    def test_clock_started_on_the_server_times_is_up_to_date(self):
        host, game = self._host("e2e4 e7e5")
        self.assertEqual(chess.WHITE, host._lichess_clock()[2])
        # White is to move here as well: the clock starts
        host.lichess.clock_shown.assert_called_once_with(at_once=True)
        host.lichess.clock_shown.reset_mock()
        host.dgtdispatcher = types.SimpleNamespace(maxtimer_running={"web": False, "ser": True})
        host._lichess_clock()  # it starts when the text on it is over, on times that are old by then
        host.lichess.clock_shown.assert_called_once_with(at_once=False)
        host.lichess.clock_shown.reset_mock()
        host.state.game.pop()  # the move of the opponent is not on the board yet
        self.assertEqual(chess.WHITE, host._lichess_clock()[2])
        host.lichess.clock_shown.assert_not_called()  # the clock stays stopped and has to follow later
        host, game = self._host(server_runs=False)
        self.assertIsNone(host._lichess_clock()[2])
        host.lichess.clock_shown.assert_not_called()


class LichessBoardLookTest(unittest.IsolatedAsyncioTestCase):
    """A DGT board reports a position once. A move it reported too early is taken again."""

    def _host(self, moves: str = "e2e4 e7e5", color: chess.Color = chess.WHITE):
        board = chess.Board()
        for uci in moves.split():
            board.push_uci(uci)
        state = types.SimpleNamespace(
            game=board,
            game_declared=False,
            set_position_ack_pending=False,
            set_position_ack_ready=True,
            interaction_mode=Mode.NORMAL,
            done_computer_fen=None,
            legal_fens=[],
            legal_fens_after_cmove=[],
            flag_premove=True,
        )
        host = _host_stub({}, state)
        host.board_type = EBoard.DGT
        host._lichess_board_game = "x"
        host.pieces = board.board_fen()  # what the board reported last
        state.dgtmenu = types.SimpleNamespace(get_dgt_fen=lambda: host.pieces)
        game = LichessGame(game_id="x", color=color)
        game.status = "started"
        for uci in moves.split():
            game.moves.append(game.board.push_uci(uci))
        return host, game

    @staticmethod
    def _after(board: chess.Board, *ucis: str) -> str:
        later = board.copy()
        for uci in ucis:
            later.push_uci(uci)
        return later.board_fen()

    def _own_move_waits(self, host):
        """The player's move stands on the board and PicoChess knows the legal moves."""
        board = host.state.game
        host.state.legal_fens = [self._after(board, move.uci()) for move in board.legal_moves]
        host.pieces = self._after(board, "g1f3")

    def _rested(self, host, seconds: float):
        seen, since, taken = host._lichess_unnoticed
        host._lichess_unnoticed = (seen, since - seconds, taken)

    @patch("lichess.host.Observable.fire", new_callable=AsyncMock)
    async def test_announced_move_that_stands_on_the_board_already_is_taken(self, fire):
        # The Lichess app was open too: the opponent's move was made before the clock announced it.
        host, game = self._host("e2e4", color=chess.BLACK)
        game.moves.pop()
        game.board.pop()
        host.state.game = chess.Board()
        host.pieces = self._after(chess.Board(), "e2e4")
        self.assertFalse(await host.lichess_look_at_board(game))  # not announced yet: nothing to take
        host.state.done_computer_fen = host.pieces
        self.assertTrue(await host.lichess_look_at_board(game))  # seen; a board report may be on its way
        fire.assert_not_awaited()
        self._rested(host, ANNOUNCED_MOVE_REST + 0.01)
        self.assertFalse(await host.lichess_look_at_board(game))
        event = fire.await_args.args[0]
        self.assertIsInstance(event, Event.FEN)
        self.assertEqual(host.pieces, event.fen)
        self.assertFalse(lichess_blocks_event(event, True))
        self.assertFalse(await host.lichess_look_at_board(game))
        self.assertEqual(1, fire.await_count)  # once: what PicoChess refuses is left to its own messages

    @patch("lichess.host.Observable.fire", new_callable=AsyncMock)
    async def test_own_move_that_went_unnoticed_is_taken_when_it_has_rested(self, fire):
        host, game = self._host()
        self._own_move_waits(host)
        self.assertTrue(await host.lichess_look_at_board(game))
        self._rested(host, ANNOUNCED_MOVE_REST + 0.01)
        self.assertTrue(await host.lichess_look_at_board(game))  # an own move takes most of a second anyway
        fire.assert_not_awaited()
        self._rested(host, OWN_MOVE_REST)
        self.assertFalse(await host.lichess_look_at_board(game))
        self.assertEqual(host.pieces, fire.await_args.args[0].fen)

    @patch("lichess.host.Observable.fire", new_callable=AsyncMock)
    async def test_move_that_picochess_takes_itself_is_not_taken_twice(self, fire):
        host, game = self._host()
        self._own_move_waits(host)
        self.assertTrue(await host.lichess_look_at_board(game))
        host.state.game.push_uci("g1f3")  # the normal way: the move is in the game a moment later
        self._rested(host, OWN_MOVE_REST + 1)
        self.assertFalse(await host.lichess_look_at_board(game))
        self.assertIsNone(host._lichess_unnoticed)
        fire.assert_not_awaited()

    @patch("lichess.host.Observable.fire", new_callable=AsyncMock)
    async def test_rest_starts_again_when_something_else_stands_on_the_board(self, fire):
        host, game = self._host()
        self._own_move_waits(host)
        self.assertTrue(await host.lichess_look_at_board(game))
        self._rested(host, OWN_MOVE_REST + 1)
        host.pieces = self._after(host.state.game, "b1c3")  # the player put the piece back and moved another
        self.assertTrue(await host.lichess_look_at_board(game))
        fire.assert_not_awaited()

    @patch("lichess.host.Observable.fire", new_callable=AsyncMock)
    async def test_both_moves_made_before_the_announcement_are_taken(self, fire):
        host, game = self._host("e2e4", color=chess.BLACK)
        local = chess.Board()
        host.state.game = local
        host.state.done_computer_fen = self._after(local, "e2e4")
        host.state.legal_fens_after_cmove = [self._after(local, "e2e4", "e7e5")]
        host.pieces = self._after(local, "e2e4", "e7e5")
        self.assertTrue(await host.lichess_look_at_board(game))
        self._rested(host, ANNOUNCED_MOVE_REST + 0.01)
        self.assertFalse(await host.lichess_look_at_board(game))
        self.assertEqual(host.pieces, fire.await_args.args[0].fen)
        host._lichess_unnoticed = None
        host.state.flag_premove = False  # PicoChess would not accept the two moves in one
        self.assertFalse(await host.lichess_look_at_board(game))

    @patch("lichess.host.Observable.fire", new_callable=AsyncMock)
    async def test_board_is_left_alone_when_there_is_nothing_to_take(self, fire):
        def waiting():
            host, game = self._host()
            self._own_move_waits(host)
            return host, game

        host, game = self._host()
        self.assertFalse(await host.lichess_look_at_board(game))  # the pieces show the game
        host.pieces = "8/8/8/8/8/8/8/8"
        self.assertFalse(await host.lichess_look_at_board(game))  # no move: "set pieces" is PicoChess' business
        for name, value in (
            ("game_declared", True),
            ("set_position_ack_pending", True),
            ("interaction_mode", Mode.ANALYSIS),
            ("dgtmenu", None),
        ):
            host, game = waiting()
            setattr(host.state, name, value)
            self.assertFalse(await host.lichess_look_at_board(game), name)
        host, game = waiting()
        host._lichess_board_game = "the game before"  # this game is not on the board yet
        self.assertFalse(await host.lichess_look_at_board(game))
        host, game = waiting()
        host.board_type = EBoard.NOEBOARD  # no pieces: the page makes its moves itself
        self.assertFalse(await host.lichess_look_at_board(game))
        host, game = waiting()
        game.status = "resign"  # over at the server: no move is sent any more
        self.assertFalse(await host.lichess_look_at_board(game))
        host, game = waiting()
        game.color = chess.BLACK  # not the player's move
        self.assertFalse(await host.lichess_look_at_board(game))
        host, game = waiting()
        host.state.done_computer_fen = "something else"  # the announced move was made wrongly
        self.assertFalse(await host.lichess_look_at_board(game))
        fire.assert_not_awaited()

    @patch("lichess.host.Observable.fire", new_callable=AsyncMock)
    async def test_mating_move_that_stands_on_the_board_is_taken_after_the_game_ended(self, fire):
        host, game = self._host("f2f3 e7e5 g2g4 d8h4")
        game.status, game.winner = "mate", chess.BLACK
        host.state.game.pop()
        host.state.done_computer_fen = host.pieces = game.board.board_fen()
        self.assertTrue(await host.lichess_look_at_board(game))
        self._rested(host, ANNOUNCED_MOVE_REST + 0.01)
        self.assertFalse(await host.lichess_look_at_board(game))
        self.assertEqual(host.pieces, fire.await_args.args[0].fen)

    @patch("lichess.host.Observable.fire", new_callable=AsyncMock)
    async def test_opponents_next_move_made_before_a_takeback_was_set_up(self, fire):
        # Takeback; the opponent moves again at once, and the player sets the pieces up with that move
        # in one go. The board never reports the position PicoChess waits for.
        host, game = self._host("e2e4 e7e5 g1f3 d7d6")
        host.state.game.pop()  # after the takeback of another move, before d7d6
        host.state.set_position_ack_pending = True
        target = host.state.game.board_fen()
        host.pieces = game.board.board_fen()
        host.state.set_position_ack_ready = False  # the position is still being prepared
        self.assertFalse(await host.lichess_look_at_board(game))
        host.state.set_position_ack_ready = True
        self.assertTrue(await host.lichess_look_at_board(game))
        self._rested(host, ANNOUNCED_MOVE_REST + 0.01)
        self.assertFalse(await host.lichess_look_at_board(game))
        self.assertEqual(target, fire.await_args.args[0].fen)  # PicoChess takes the setup as done
        self.assertEqual(1, fire.await_count)

    @patch("lichess.host.Observable.fire", new_callable=AsyncMock)
    async def test_pieces_on_their_way_to_a_taken_back_position_are_no_move(self, fire):
        # While the pieces are set back they show "position plus own move" for a moment. That is the
        # move which was just taken back, and it must not be sent to Lichess again.
        host, game = self._host("e2e4 e7e5")
        host.state.set_position_ack_pending = True
        self._own_move_waits(host)
        self.assertFalse(await host.lichess_look_at_board(game))
        # the opponent has not moved on: the position itself has to be set up
        host.pieces = self._after(chess.Board(), "e2e4")
        self.assertFalse(await host.lichess_look_at_board(game))
        # the opponent has moved on, but the pieces show something else
        game.moves += [chess.Move.from_uci("g1f3"), chess.Move.from_uci("d7d6")]
        host.pieces = self._after(host.state.game, "g1f3", "d7d6")
        self.assertFalse(await host.lichess_look_at_board(game))
        # the pieces show what the server has, but one move of the opponent does not lead there
        for server, local in (
            ("e2e4 e7e5 g1f3 d7d6", "e2e4 e7e5"),  # two moves
            ("e2e4 e7e5 g1f3", "e2e4 e7e5"),  # an own move, made in the app
            ("e2e4 e7e5 g1f3 d7d6", "g1f3 e7e5 e2e4"),  # a game that went another way
        ):
            host, game = self._host(server)
            host.state.set_position_ack_pending = True
            host.state.game = chess.Board()
            for uci in local.split():
                host.state.game.push_uci(uci)
            self.assertFalse(await host.lichess_look_at_board(game), (server, local))
        fire.assert_not_awaited()

    @patch("lichess.host.Observable.fire", new_callable=AsyncMock)
    async def test_early_move_is_looked_at_again_right_away(self, fire):
        host, _game = self._host()
        host.lichess_early_move("the position")
        await host._lichess_early
        event = fire.await_args.args[0]
        self.assertIsInstance(event, Event.FEN)
        self.assertEqual("the position", event.fen)

    @patch("mainloop.Observable.fire", new_callable=AsyncMock)
    async def test_main_loop_hands_an_early_move_to_lichess(self, fire):
        # PicoChess notices the case itself and looks at the position again. On Lichess the host does it.
        early = "rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R"
        for lichess_on, calls in ((True, 1), (False, 0)):
            controller = object.__new__(MainLoop)
            menu = Mock()
            menu.get_dgt_fen.return_value = early
            controller.state = types.SimpleNamespace(error_fen=early, legal_fens=[early], dgtmenu=menu, game=chess.Board())
            controller.lichess = types.SimpleNamespace(enabled=lichess_on)
            controller.lichess_early_move = Mock()
            fire.reset_mock()
            await controller._retry_early_user_fen()
            self.assertEqual(calls, controller.lichess_early_move.call_count)
            self.assertEqual(1 - calls, fire.await_count)
            if calls:
                controller.lichess_early_move.assert_called_once_with(early)
        controller.state.legal_fens = []  # not a move: nothing is taken
        controller.lichess = types.SimpleNamespace(enabled=True)
        await controller._retry_early_user_fen()
        controller.lichess_early_move.assert_not_called()

    async def test_opponents_move_tells_whether_it_was_taken(self):
        host, game = self._host("e2e4", color=chess.BLACK)
        host.state.game = chess.Board()
        host.state.is_not_user_turn = lambda: True
        host.state.get_fen = host.state.game.fen
        host.state.engine_search_revision = 3
        move = chess.Move.from_uci("e2e4")
        with patch("lichess.host.Observable.fire", new_callable=AsyncMock) as fire:
            for name, value in (
                ("set_position_ack_pending", True),
                ("done_computer_fen", "x"),
                ("interaction_mode", Mode.ANALYSIS),
                ("is_not_user_turn", lambda: False),
            ):
                before = getattr(host.state, name)
                setattr(host.state, name, value)
                self.assertFalse(await host.lichess_opponent_move(game, move), name)  # offered again
                setattr(host.state, name, before)
            self.assertFalse(await host.lichess_opponent_move(game, chess.Move.from_uci("e2e5")))
            fire.assert_not_awaited()
            self.assertTrue(await host.lichess_opponent_move(game, move))
            self.assertIsInstance(fire.await_args.args[0], Event.BEST_MOVE)


class LichessClockButtonsTest(unittest.IsolatedAsyncioTestCase):
    """The lever and the middle button of the clock have no meaning on Lichess."""

    def setUp(self):
        loop = asyncio.new_event_loop()
        self.addCleanup(loop.close)
        self.addCleanup(set_menu_context, {"state": "off"})
        menu = display_tests.DummyMenu()
        menu._mode = Mode.NORMAL
        menu.inside_main_menu = lambda: False
        menu.inside_picochess_time = lambda dev: False
        self.display = DgtDisplay(display_tests.DummyTranslate(), menu, TimeControl(), loop)
        self.display._exit_display = AsyncMock()
        self.display.play_move = chess.Move.from_uci("e7e5")  # announced, to be made on the board

    def test_clock_knows_whether_lichess_is_on(self):
        set_menu_context({"state": "off"})
        self.assertFalse(lichess_is_on())
        for state in ("connecting", "idle", "seeking", "playing", "error"):
            set_menu_context({"state": state})
            self.assertTrue(lichess_is_on(), state)

    async def test_lever_leaves_the_announced_move_on_the_clock(self):
        set_menu_context({"state": "playing", "game": {}})
        with patch("dgt.display.Observable.fire", new=AsyncMock()) as fire:
            for right_side_down in (True, False):
                await self.display._process_lever(right_side_down=right_side_down, dev="ser")
        fire.assert_not_awaited()
        self.assertEqual("e7e5", self.display.play_move.uci())
        set_menu_context({"state": "off"})  # without Lichess the lever changes sides, as ever
        with patch("dgt.display.Observable.fire", new=AsyncMock()) as fire:
            await self.display._process_lever(right_side_down=True, dev="ser")
        self.assertIsInstance(fire.await_args.args[0], Event.SWITCH_SIDES)
        self.assertFalse(self.display.play_move)

    async def test_middle_button_shows_the_announced_move_again(self):
        set_menu_context({"state": "playing", "game": {}})
        with patch("dgt.display.Observable.fire", new=AsyncMock()) as fire:
            await self.display._process_button2("ser")
        fire.assert_not_awaited()
        self.display._exit_display.assert_awaited_once()
        self.assertEqual("e7e5", self.display.play_move.uci())
        set_menu_context({"state": "off"})  # without Lichess it asks the engine for another move
        with patch("dgt.display.Observable.fire", new=AsyncMock()) as fire, patch(
            "dgt.display.DispatchDgt.fire", new=AsyncMock()
        ):
            await self.display._process_button2("ser")
        self.assertIsInstance(fire.await_args.args[0], Event.ALTERNATIVE_MOVE)

    async def test_fixed_seconds_per_move_do_not_reset_the_clock(self):
        """The player's own time control for the engine says nothing about the times of Lichess."""
        self.display.dgtmenu.get_time_mode = lambda: TimeMode.FIXED
        self.display._exit_menu = AsyncMock()
        self.display._display_confirm = AsyncMock()
        self.display._set_clock = AsyncMock()
        for state, resets in (("playing", 0), ("off", 1)):  # an engine game goes on as ever
            set_menu_context({"state": state})
            await self.display._process_computer_move_done()
            self.assertEqual(resets, self.display._set_clock.await_count, state)
        self.display.dgtmenu.get_time_mode = lambda: TimeMode.BLITZ
        await self.display._process_computer_move_done()
        self.assertEqual(1, self.display._set_clock.await_count)  # that game's times go on

    async def test_what_covers_an_open_menu_closes_it(self):
        menu = self.display.dgtmenu
        menu.exit_menu = Mock()
        menu.get_engine_restart = lambda: True  # leaves out what the display does with a result
        self.display._process_computer_move = AsyncMock()
        self.display._process_start_new_game = AsyncMock()
        board = chess.Board()
        messages = (
            Message.CLOCK_STOP(devs={"ser"}),  # shows the times, most of a second before the move or the result
            Message.COMPUTER_MOVE(move=None, ponder=None, game=board, wait=False, is_user_move=False),
            Message.START_NEW_GAME(game=board, newgame=True),
            Message.GAME_ENDS(tc_init={}, result=GameResult.DRAW, play_mode=None, game=board, mode=Mode.NORMAL),
        )
        for state, closes in (("playing", True), ("off", False)):  # an engine game goes on as ever
            set_menu_context({"state": state})
            for message in messages:
                menu.exit_menu.reset_mock()
                await self.display._process_message(message)
                self.assertEqual(closes, menu.exit_menu.called, (state, message))
        # a clock that stops only to be set starts again at once and gives the menu back
        set_menu_context({"state": "playing", "game": {}})
        set_clock_correction(True)
        self.addCleanup(set_clock_correction, False)
        menu.exit_menu.reset_mock()
        await self.display._process_message(messages[0])
        menu.exit_menu.assert_not_called()
        await self.display._process_message(messages[1])
        menu.exit_menu.assert_called_once()

    async def test_move_of_the_abandoned_engine_game_leaves_the_clock(self):
        """Lichess was switched on before the player made it. It must not come back after "login..."."""
        with patch("dgt.display.DispatchDgt.fire", new=AsyncMock()) as fire:
            await self.display._process_message(Message.ONLINE_LOGIN())
        fire.assert_awaited_once()  # the text
        self.assertFalse(self.display.play_move)

    async def test_announced_move_stays_on_the_display_without_a_clock(self):
        """A DGT clock keeps the text, the display goes back to the times when the text has a time of its own."""
        self.display.dgttranslate.bl = Mock(return_value=False)
        self.display.dgttranslate.notation = self.display.dgttranslate.capital = False
        for state, seconds in (("playing", 0), ("off", 1)):
            set_menu_context({"state": state, "game": {}})
            with patch("dgt.display.DispatchDgt.fire", new=AsyncMock()) as fire:
                await DgtDisplay._exit_display(self.display)
            told = [call.args[0] for call in fire.await_args_list if isinstance(call.args[0], Dgt.DISPLAY_MOVE)]
            self.assertEqual([seconds], [text.maxtime for text in told], state)

    async def test_clock_tells_what_it_waits_for(self):
        """Without a game: "login..." without a connection and "seeking" as long as that lasts, else the times."""
        menu = self.display.dgtmenu
        text = Mock(side_effect=lambda text_id, *_args, **_kwargs: types.SimpleNamespace(text_id=text_id, wait=False))
        self.display.dgttranslate.text = text
        self.display.play_move = chess.Move.null()
        entry = types.SimpleNamespace(text_id="entry", wait=False)
        menu.get_current_text = lambda: entry
        for state, menu_is_open, shown in (
            ("connecting", False, "N00_login"),
            ("seeking", False, "N00_seeking"),
            ("seeking", True, "entry"),
            ("idle", False, None),
            ("playing", False, None),
            ("error", False, None),
            ("off", False, None),
        ):
            set_menu_context({"state": state, "game": {}})
            menu.inside_main_menu = lambda menu_is_open=menu_is_open: menu_is_open
            with patch("dgt.display.DispatchDgt.fire", new=AsyncMock()) as fire:
                await DgtDisplay._exit_display(self.display)
            told = fire.await_args.args[0]
            self.assertTrue(told.wait, state)  # after a text that is still shown
            self.assertEqual(shown == "N00_login", login_text_is_over(), state)  # it goes with the connection
            if shown is None:
                self.assertIsInstance(told, Dgt.DISPLAY_TIME)
            else:
                self.assertEqual(shown, told.text_id)

    async def test_menu_opened_while_the_clock_was_set_is_shown_again(self):
        """The started clock shows the times, and the next button would choose an entry that nobody sees."""
        self.display._set_clock = AsyncMock(side_effect=lambda **_kwargs: self.display._exit_display.assert_not_awaited())
        message = Message.CLOCK_START(turn=chess.WHITE, tc_init=TimeControl().get_parameters(), devs={"ser"})
        for state, is_open, shown in (("playing", True, 1), ("playing", False, 0), ("off", True, 0)):
            set_menu_context({"state": state})
            self.display.dgtmenu.inside_main_menu = lambda is_open=is_open: is_open
            self.display._exit_display.reset_mock()
            await self.display._process_message(message)
            self.assertEqual(shown, self.display._exit_display.await_count, (state, is_open))  # after the clock


class LichessRefusedChoiceTest(unittest.IsolatedAsyncioTestCase):
    """The clock menu notes a choice before Lichess refuses it. Nothing of it may stay behind."""

    TIME = {
        "mode": TimeMode.BLITZ,
        "fixed": 0,
        "blitz": 5,
        "fischer": 0,
        "moves_to_go": 0,
        "blitz2": 0,
        "depth": 0,
        "node": 0,
        "internal_time": None,
    }

    def setUp(self):
        self.addCleanup(set_menu_context, {"state": "off"})
        set_menu_context({"state": "playing", "game": {}})
        with patch("platform.machine") as machine:
            self.menu = menu_tests.TestDgtMenu.create_menu(self, machine)
        self.menu.set_mode(Mode.NORMAL)
        self.menu.set_time_control(self.TIME)
        self.menu.set_state_current_engine("a-stockf")
        self.menu.enter_top_menu()
        self.engine = self.menu.get_engine()["file"]
        self.ini: dict = {}
        for module in ("dgt.menu", "lichess.host"):
            patcher = patch(module + ".write_picochess_ini", new=self.ini.__setitem__)
            patcher.start()
            self.addCleanup(patcher.stop)
        state = types.SimpleNamespace(
            dgtmenu=self.menu, interaction_mode=Mode.NORMAL, engine_file=self.engine, engine_level=""
        )
        self.host = _host_stub({}, state)
        self.host.lichess.game_in_progress = True
        self.host._lichess_own_time_control = dict(self.TIME)
        self.host._lichess_tutor_settings = (True, PicoCoach.COACH_LIFT, False, PicoComment.COM_ON_ENG)
        self.host.get_engine_level_dict = AsyncMock(return_value=({}, None))

    async def _choose(self, menu_state: MenuState) -> list:
        """Accept the entry of this menu, let Lichess refuse it and return what the clock is told."""
        self.menu.state = menu_state
        with patch("dgt.menu.Observable.fire", new=AsyncMock()) as fire, patch(
            "dgt.menu.DispatchDgt.fire", new=AsyncMock()
        ):
            await self.menu.main_down()
        with patch("lichess.host.DisplayMsg.show", new=AsyncMock()) as show:
            for call in fire.await_args_list:
                self.assertTrue(await self.host.lichess_gate_event(call.args[0]), call.args[0])
        self.assertTrue(fire.await_args_list)
        self.assertFalse(self.menu.inside_main_menu())
        self.assertEqual((Top.GAME, Game.LICHESS), (self.menu.menu_top, self.menu.menu_game))  # the next press
        return [type(call.args[0]) for call in show.await_args_list]

    REFUSAL = [Message.SHOW_TEXT, Message.EXIT_MENU]  # the answer comes once

    async def test_mode(self):
        for mode in (Mode.PONDER, Mode.NORMAL):
            self.menu.menu_mode = mode
            self.assertEqual(self.REFUSAL, await self._choose(MenuState.MODE_TYPE))
            self.assertEqual(Mode.NORMAL, self.menu.get_mode())
        self.assertEqual(self.REFUSAL, await self._choose(MenuState.MODE_PGNREPLAY_FAST))
        self.assertEqual(Mode.NORMAL, self.menu.get_mode())

    async def test_engine(self):
        for index in range(2):  # with levels and without
            self.menu.menu_modern_engine_index = index
            for menu_state in (MenuState.ENG_MODERN_NAME, MenuState.ENG_MODERN_NAME_LEVEL):
                self.menu.menu_modern_engine_level = 0
                self.menu.state = menu_state
                if menu_state == MenuState.ENG_MODERN_NAME and self.menu.enter_modern_eng_name_level_menu():
                    continue  # asks for the level first
                self.host.state.engine_level = "Elo@1800"
                self.host.get_engine_level_dict = AsyncMock(return_value=({}, 2))
                self.menu.set_engine_level(1)
                self.assertEqual(self.REFUSAL, await self._choose(menu_state))
                self.assertFalse(self.menu.get_engine_restart())  # else no button of the clock works any more
                self.assertEqual(self.engine, self.menu.get_engine()["file"])
                self.host.get_engine_level_dict.assert_awaited_once_with("Elo@1800")
                self.assertEqual(2, self.menu.get_engine_level())
                self.assertNotIn("engine-level", self.ini)  # nothing saved it, nothing to put back

    async def test_time(self):
        self.menu.menu_time_mode = TimeMode.FIXED
        self.assertEqual(self.REFUSAL, await self._choose(MenuState.TIME_FIXED_CTRL))
        self.assertEqual(TimeMode.BLITZ, self.menu.get_time_mode())

    async def test_tutor(self):
        self.menu.menu_picotutor_picowatcher = False
        self.assertEqual(self.REFUSAL, await self._choose(MenuState.PICOTUTOR_PICOWATCHER_ONOFF))
        self.assertEqual(self.REFUSAL, await self._choose(MenuState.PICOTUTOR_PICOCOACH_BRAIN))
        self.assertEqual(self.REFUSAL, await self._choose(MenuState.PICOTUTOR_PICOCOMMENT_ON_ALL))
        self.menu.menu_picotutor_picoexplorer = True
        self.assertEqual(self.REFUSAL, await self._choose(MenuState.PICOTUTOR_PICOEXPLORER_ONOFF))
        menu = self.menu
        self.assertEqual((True, PicoCoach.COACH_LIFT), (menu.get_picowatcher(), menu.get_picocoach()))
        self.assertEqual((False, PicoComment.COM_ON_ENG), (menu.get_picoexplorer(), menu.get_picocomment()))
        self.assertEqual((True, "lift"), (self.ini["tutor-watcher"], self.ini["tutor-coach"]))
        self.assertEqual((False, "single"), (self.ini["tutor-explorer"], self.ini["tutor-comment"]))

    async def test_position(self):
        """The board must not be read the other way round because of a position that was refused."""
        for state, flipped in (("playing", False), ("off", True)):  # without Lichess it is, as ever
            set_menu_context({"state": state})
            self.menu.set_position_reverse_flipboard(False, PlayMode.USER_WHITE)
            self.menu.set_dgt_fen("4k3/8/8/8/8/8/4P3/4K3")
            self.menu.menu_position_reverse = True
            await self._choose(MenuState.POS_READ)
            self.assertEqual(flipped, self.menu.get_flip_board())

    async def test_middle_button_in_the_position_menu(self):
        """It reads the position at once, as it did before the menu became asynchronous."""
        set_menu_context({"state": "off"})
        for menu_state in (MenuState.POS, MenuState.POS_COL, MenuState.POS_REV, MenuState.POS_UCI, MenuState.POS_READ):
            self.menu.set_dgt_fen("4k3/8/8/8/8/8/4P3/4K3")
            self.menu.state = menu_state
            with patch("dgt.menu.Observable.fire", new=AsyncMock()) as fire, patch(
                "dgt.menu.DispatchDgt.fire", new=AsyncMock()
            ):
                self.assertFalse(asyncio.iscoroutine(await self.menu.main_middle("ser")), menu_state)
            self.assertIsInstance(fire.await_args.args[0], Event.SETUP_POSITION)
            self.assertFalse(self.menu.inside_main_menu())

    def test_mode_that_was_only_looked_at(self):
        self.menu.menu_mode = Mode.PONDER
        self.menu.enter_top_menu()  # nothing chosen
        self.menu.save_choices()  # later something else is chosen, such as another volume
        self.assertEqual(Mode.NORMAL, self.menu.get_mode())

    async def test_mode_that_the_engine_cannot_play_closes_the_menu(self):
        """The clock shows the times then, and no button may act on an entry nobody sees."""
        self.menu.engine_has_ponder = False
        self.menu.state = MenuState.MODE_TYPE
        self.menu.menu_mode = Mode.BRAIN
        with patch("dgt.menu.Observable.fire", new=AsyncMock()) as fire, patch(
            "dgt.menu.DispatchDgt.fire", new=AsyncMock()
        ):
            self.assertIsInstance(await self.menu.main_down(), Dgt.DISPLAY_TIME)
        fire.assert_not_awaited()
        self.assertFalse(self.menu.inside_main_menu())
        self.assertEqual(Mode.NORMAL, self.menu.menu_mode)

    async def test_saving_the_game_starts_the_clock_again(self):
        self.host.lichess.clock_stopped = Mock()
        self.assertFalse(await self.host.lichess_gate_event(Event.SAVE_GAME(pgn_filename="picochess_game_1.pgn")))
        self.host.lichess.clock_stopped.assert_called_once_with()


class TakebackVoiceTest(unittest.TestCase):
    """A position set up inside a running game is no new game for the speaker."""

    def _talker(self):
        talker = Mock()
        talker.talk = AsyncMock()
        talker.comment = AsyncMock()
        talker.play_game = "the move announced before the takeback"
        return talker

    def _new_game(self, talker, board):
        message = Message.START_NEW_GAME(game=board.copy(), newgame=True)
        asyncio.run(PicoTalkerDisplay.process_picotalker_messages(talker, message))

    def test_takeback_is_not_called_a_new_game(self):
        board = chess.Board()
        board.push_uci("e2e4")
        talker = self._talker()
        expect_correction(board.fen())
        self._new_game(talker, board)
        talker.talk.assert_not_awaited()
        talker.comment.assert_not_awaited()
        self.assertIsNone(talker.play_game)  # the move it would repeat is gone
        self._new_game(talker, board)  # the same position once more, now as a new game
        self.assertEqual(
            [["new_game.ogg"], ["newgame.ogg"]], [call.args[0] for call in talker.talk.await_args_list]
        )
        self.assertEqual(["newgame", "uwhite"], [call.args[0] for call in talker.comment.await_args_list])

    def test_note_of_a_takeback_is_read_once_and_does_not_stay(self):
        expect_correction("fen")
        self.assertTrue(is_correction("fen"))
        self.assertFalse(is_correction("fen"))
        self.assertFalse(is_correction("another fen"))
        expect_correction("fen")
        with patch("lichess.texts.time.monotonic", return_value=time.monotonic() + CORRECTION_MEMORY + 1):
            self.assertFalse(is_correction("fen"))  # a setup that never came must not silence a later game
        self.assertFalse(is_correction("fen"))

    def test_note_is_used_up_by_a_setup_that_is_not_announced(self):
        board = chess.Board()
        talker = self._talker()
        expect_correction(board.fen())
        message = Message.START_NEW_GAME(game=board.copy(), newgame=False)
        asyncio.run(PicoTalkerDisplay.process_picotalker_messages(talker, message))
        self._new_game(talker, board)
        talker.talk.assert_any_await(["newgame.ogg"])


class LichessBookTest(unittest.IsolatedAsyncioTestCase):
    async def test_opening_book_is_closed_during_lichess(self):
        books = [{"index": 0, "file": "books/a.bin", "label": "A"}]
        for lichess_on, looked_up in ((True, 0), (False, 1)):
            handler = types.SimpleNamespace(
                shared={"system_info": {"lichess": {"enabled": lichess_on}}},
                get_argument=lambda name, default="": default,
                set_header=Mock(),
                write=Mock(),
                _get_polyglot_moves=Mock(return_value=[{"move": "e2e4"}]),
            )
            with patch("server._web_book_choices", return_value=books):
                await BookHandler.get(handler)
            answer = handler.write.call_args.args[0]
            self.assertEqual("books/a.bin", answer["book"]["file"])
            self.assertEqual([{"move": "e2e4"}] * looked_up, answer["data"])
            self.assertEqual(looked_up, handler._get_polyglot_moves.call_count)

    async def test_live_game_names_the_opponent_and_not_the_engine(self):
        names = {"White": "Me", "Black": "Other", "Site": "https://lichess.org/abcd1234"}
        shared = {
            "system_info": {"engine_name": "Stockfish", "engine_elo": "2500", "user_name": "User"},
            "game_info": {"interaction_mode": Mode.NORMAL, "play_mode": PlayMode.USER_WHITE},
        }
        display = WebDisplay(shared, asyncio.get_running_loop())
        for headers in (names, None):
            shared["lichess_headers"] = headers
            game = chess.pgn.Game()
            display._build_game_header(game)
            self.assertIs(headers is not None, names.items() <= dict(game.headers).items())

    def test_page_that_asked_about_aborting_never_resigns(self):
        root = pathlib.Path(__file__).parents[1]
        page = (root / "web/picoweb/static/js/lichess.js").read_text(encoding="utf-8")
        self.assertIn("if (abortable) { action = 'abort'; }", page)
        self.assertLess(page.index("action = 'abort'"), page.index("t('confirm_' + action)"))
        self.assertIn("abort", ACTIONS)

    def test_main_page_knows_of_the_lock_before_it_looks_anything_up(self):
        root = pathlib.Path(__file__).parents[1]
        page = (root / "web/picoweb/templates/clock.html").read_text(encoding="utf-8")
        script = (root / "web/picoweb/static/js/app.js").read_text(encoding="utf-8")
        lock = 'window.picoWebConfig.lichessLock = {{ "true" if lichess_lock else "false" }};'
        self.assertLess(page.index(lock), page.index("/static/js/app.js"))
        self.assertIn(
            "lichess_lock=_lichess_fair_play_lock(self.shared)", (root / "server.py").read_text(encoding="utf-8")
        )
        self.assertIn("return Boolean((window.picoWebConfig || {}).lichessLock);", script)
        for on in (False, True):
            self.assertIs(on, _lichess_fair_play_lock({"system_info": {"lichess": {"enabled": on}}}))
        self.assertFalse(_lichess_fair_play_lock({}))


class LichessClockTextTest(unittest.IsolatedAsyncioTestCase):
    """Texts and the Lichess submenu on the chess clock."""

    def test_every_text_fits_the_clocks(self):
        for text_id in CLOCK_TEXTS:
            forms = clock_text(text_id, "30+20")
            for web, large, medium, small in forms:
                self.assertTrue(web, text_id)
                self.assertLessEqual(len(web), 38, (text_id, web))  # DgtTranslate cuts off the rest
                self.assertLessEqual(len(large), 11, (text_id, large))
                self.assertLessEqual(len(medium), 8, (text_id, medium))
                self.assertLessEqual(len(small), 6, (text_id, small))
                self.assertTrue((large + medium + small).isascii(), text_id)  # the clocks have no umlauts
        self.assertTrue(set(NOTICE_TEXT_IDS.values()) <= set(CLOCK_TEXTS))
        self.assertTrue({item[1] for item in CLOCK_MENU_ITEMS} <= set(CLOCK_TEXTS))

    def test_every_clock_gets_its_own_form_of_a_text(self):
        for index, language in enumerate(("en", "de")):
            translate = DgtTranslate("none", 0, language, "version")
            for text_id in CLOCK_TEXTS:
                text = translate.text("B00_" + text_id, "30+20")
                shown = (text.web_text, text.large_text, text.medium_text, text.small_text)
                forms = clock_text(text_id, "30+20")[index]
                self.assertEqual([form.strip() for form in forms], [form.strip() for form in shown], text_id)

    def test_texts_follow_the_language_of_the_clock(self):
        german = DgtTranslate("none", 0, "de", "version").text("K20_lichess_drawoffer")
        english = DgtTranslate("none", 0, "en", "version").text("K20_lichess_drawoffer")
        dutch = DgtTranslate("none", 0, "nl", "version").text("K20_lichess_drawoffer")
        self.assertEqual("Remis ?", german.medium_text)
        self.assertEqual("draw ?", english.medium_text)
        self.assertEqual("Remise ?", dutch.medium_text)  # dgt/fork_texts.py
        self.assertEqual("Su 15+10", DgtTranslate("none", 0, "de", "version").text("B00_lichess_seek", "15+10").medium_text)
        # what the clock shows after "Su 15+10" was chosen
        self.assertEqual("Suche...", DgtTranslate("none", 0, "de", "version").text("C10_seeking").medium_text)
        self.assertEqual("seeking ", DgtTranslate("none", 0, "en", "version").text("C10_seeking").medium_text)

    @patch("platform.machine")
    async def test_clock_menu_resigns_only_after_a_question(self, machine_mock):
        self.assertEqual("resign", CLOCK_MENU_ITEMS[-1][0])
        menu = menu_tests.TestDgtMenu.create_menu(self, machine_mock)
        with patch("dgt.menu.Observable.fire", new=AsyncMock()) as fire, patch(
            "dgt.menu.DispatchDgt.fire", new=AsyncMock()
        ) as shown:

            async def open_question():
                menu.menu_lichess = len(CLOCK_MENU_ITEMS) - 1
                self.assertEqual("Resign", menu.enter_game_lichess_item_menu().medium_text.strip())
                self.assertEqual("Sure no", (await menu.main_down()).medium_text.strip())

            await open_question()
            await menu.main_down()  # "no" plays on
            self.assertEqual(MenuState.TOP, menu.state)
            self.assertEqual("Play on", shown.await_args.args[0].medium_text.strip())
            await open_question()
            self.assertEqual("Sure yes", menu.main_right().medium_text.strip())
            self.assertEqual("Resign", menu.main_up().medium_text.strip())  # back out
            await open_question()  # starts with "no" again
            self.assertEqual("Sure yes", menu.main_left().medium_text.strip())
            fire.assert_not_awaited()
            await menu.main_down()
        event = fire.await_args.args[0]
        self.assertEqual(("resign", True), (event.action, event.from_clock))
        self.assertEqual(MenuState.TOP, menu.state)

    def test_resigning_is_never_the_suggested_entry(self):
        for state in ("off", "connecting", "idle", "seeking", "playing", "error"):
            set_menu_context({"state": state, "game": {}})
            self.assertNotEqual("resign", CLOCK_MENU_ITEMS[menu_start_index()][0], state)
        set_menu_context({"state": "off"})

    @patch("platform.machine")
    async def test_clock_menu_reaches_lichess_and_fires_commands(self, machine_mock):
        menu = menu_tests.TestDgtMenu.create_menu(self, machine_mock)
        menu.enter_game_menu()
        menu.menu_game = Game.NEW
        await menu.main_down()
        self.assertEqual(MenuState.GAME_GAMENEW, menu.state)
        self.assertEqual("Lichess", menu.main_left().medium_text.strip())
        self.assertEqual(MenuState.GAME_APPBOARD, (menu.main_left(), menu.state)[1])
        self.assertEqual(MenuState.GAME_GAMECONTLAST, (menu.main_left(), menu.state)[1])
        self.assertEqual("AppBoard", menu.main_right().medium_text.strip())
        self.assertEqual("Lichess", menu.main_right().medium_text.strip())
        self.assertEqual(MenuState.GAME_GAMENEW, (menu.main_right(), menu.state)[1])
        menu.main_left()
        set_menu_context({"state": "off"})
        self.assertEqual("Lich on", (await menu.main_down()).medium_text.strip())
        self.assertEqual("Sk 10+0", menu.main_right().medium_text.strip())
        self.assertEqual("Sk 10+5", menu.main_right().medium_text.strip())
        self.assertEqual("Sk 10+0", menu.main_left().medium_text.strip())
        menu.main_left()
        self.assertEqual("Resign", menu.main_left().medium_text.strip())  # wraps around
        self.assertEqual("Lich off", menu.main_left().medium_text.strip())
        self.assertEqual("Lichess", menu.main_up().medium_text.strip())
        # the submenu opens with the likely next step
        for status, first in (
            ({"state": "idle", "challenge": {"id": "x"}}, "Accept"),
            ({"state": "seeking"}, "noSearch"),
            ({"state": "playing", "game": {}}, "Draw"),
            ({"state": "playing", "game": {"opponent_proposes_takeback": True}}, "Tb yes"),
            ({"state": "error"}, "Lich off"),
            ({"state": "idle"}, "Sk 10+0"),
        ):
            set_menu_context(status)
            self.assertEqual(first, (await menu.main_down()).medium_text.strip(), status)
            menu.main_up()
        await menu.main_down()
        self.assertEqual("Sk 10+5", menu.main_right().medium_text.strip())
        with patch("dgt.menu.Observable.fire", new=AsyncMock()) as fire, patch(
            "dgt.menu.DispatchDgt.fire", new=AsyncMock()
        ):
            await menu.main_down()
        event = fire.await_args.args[0]
        self.assertEqual(
            ("seek", 10, 5, False, True),
            (event.action, event.minutes, event.increment, event.rated, event.from_clock),
        )
        self.assertEqual(MenuState.TOP, menu.state)
        # while Lichess is on, the menu button leads straight to its entries
        set_menu_context({"state": "idle", "challenge": {"id": "x"}})
        menu.menu_top, menu.menu_game = Top.MODE, Game.NEW  # left there the last time
        menu.focus_lichess()
        texts = [(await menu.main_down()).medium_text.strip() for _ in range(3)]
        self.assertEqual(["Lichess", "Accept"], texts[1:])
        for state, top in (("playing", Top.GAME), ("off", Top.SYSTEM)):  # the player looked at something else
            set_menu_context({"state": state, "game": {}})
            menu.state, menu.menu_top, menu.menu_game = MenuState.SYS, Top.SYSTEM, Game.NEW
            menu.exit_menu()
            self.assertEqual(top, menu.menu_top, state)


class LichessRulesTest(unittest.TestCase):
    def test_board_api_time_controls(self):
        self.assertTrue(board_api_allows(600, 0))
        self.assertTrue(board_api_allows(300, 5))  # 5+5 counts as rapid on Lichess
        self.assertTrue(board_api_allows(1800, 20))
        self.assertFalse(board_api_allows(300, 0))
        self.assertFalse(board_api_allows(180, 2))
        self.assertFalse(board_api_allows(60, 0))

    def test_clock_follows_the_server(self):
        game = LichessGame(game_id="x", color=chess.WHITE)
        game.wtime_ms, game.btime_ms = 600000, 590000
        game.clock_stamp = 100.0
        game.board.push_uci("e2e4")
        game.moves = list(game.board.move_stack)
        self.assertEqual((600.0, 590.0, None), game.clock_now(now=130.0))  # clocks start after move two
        game.board.push_uci("e7e5")
        game.moves = list(game.board.move_stack)
        self.assertEqual((570.0, 590.0, chess.WHITE), game.clock_now(now=130.0))
        game.status = "resign"
        self.assertEqual((600.0, 590.0, None), game.clock_now(now=130.0))

    def test_results(self):
        game = LichessGame(game_id="x", color=chess.WHITE)
        self.assertEqual("*", game.result())
        game.status, game.winner = "outoftime", chess.BLACK
        self.assertEqual("0-1", game.result())
        game.status, game.winner = "draw", None
        self.assertEqual("1/2-1/2", game.result())
        game.status = "aborted"
        self.assertEqual("*", game.result())

    def test_events_that_would_bypass_the_server_are_refused(self):
        for event in (
            Event.NEW_ENGINE(eng={}, eng_text="", options={}, show_ok=False),
            Event.ALTERNATIVE_MOVE(),
            Event.SWITCH_SIDES(),
            Event.SET_INTERACTION_MODE(mode=Mode.ANALYSIS, mode_text="", show_ok=False),
            Event.SET_INTERACTION_MODE(mode=Mode.PONDER, mode_text="", show_ok=False),
            Event.SETUP_POSITION(fen=chess.STARTING_FEN, uci960=False),
            Event.PICOWATCHER(picowatcher=True),
            Event.PICOCOACH(picocoach=2),
            Event.PICOEXPLORER(picoexplorer=True),
        ):
            self.assertTrue(lichess_blocks_event(event, game_in_progress=False), type(event).__name__)
        for event in (Event.NEW_GAME(pos960=518), Event.TAKE_BACK(take_back=""), Event.PAUSE_RESUME()):
            self.assertFalse(lichess_blocks_event(event, game_in_progress=False))
            self.assertTrue(lichess_blocks_event(event, game_in_progress=True))
        for event in (
            # the mode it is in already: the handler would take the side to move for the player's colour
            Event.SET_INTERACTION_MODE(mode=Mode.NORMAL, mode_text="", show_ok=False),
            Event.PICOCOMMENT(picocomment=PicoComment.COM_ON_ALL),
            Event.LEVEL(options={}, level_text=None, level_name="Elo@1500"),  # comes before a new engine
            Event.SET_PGN_REPLAY_TUTOR_REGENERATION(enabled=True),  # comes before the replay mode
        ):
            self.assertTrue(lichess_blocks_event(event, game_in_progress=False), type(event).__name__)
        for event in (
            Event.PICOCOMMENT(picocomment="ok"),  # only makes the voice confirm something harmless
            Event.LEVEL(options={"Skill": "3"}, level_text=None, level_name="3"),  # of the present engine
            Event.CONTLAST(contlast=True),
            Event.SAVE_GAME(pgn_filename="picochess_game_1.pgn"),
        ):
            self.assertFalse(lichess_blocks_event(event, game_in_progress=True), type(event).__name__)
        own = Event.NEW_GAME(pos960=518)
        setattr(own, "_lichess_internal", True)
        self.assertFalse(lichess_blocks_event(own, game_in_progress=True))

    def test_saved_game_names_the_people_who_played(self):
        game = LichessGame(game_id="abcd1234", color=chess.BLACK)
        game.own_name, game.own_rating, game.opponent, game.opponent_rating = "Me", 1480, "Other", 1525
        game.rated, game.speed, game.initial_ms, game.increment_ms = True, "rapid", 900000, 10000
        headers = game.pgn_headers()
        self.assertEqual(("Other", "Me"), (headers["White"], headers["Black"]))
        self.assertEqual(("1525", "1480"), (headers["WhiteElo"], headers["BlackElo"]))
        self.assertEqual("Rated rapid game", headers["Event"])
        self.assertEqual("https://lichess.org/abcd1234", headers["Site"])
        self.assertEqual("900+10", headers["TimeControl"])

    def test_headers_follow_the_attached_game_only(self):
        shared: dict = {}
        host = _host_stub(shared)
        game = LichessGame(game_id="abcd1234", color=chess.WHITE)
        game.own_name, game.opponent = "Me", "Other"
        host._lichess_set_headers(game)
        self.assertEqual("Other", shared["lichess_headers"]["Black"])
        own = Event.NEW_GAME(pos960=518)
        setattr(own, "_lichess_internal", True)
        self.assertFalse(host.lichess_filter_event(own))
        self.assertIn("lichess_headers", shared)
        self.assertFalse(host.lichess_filter_event(Event.NEW_GAME(pos960=518)))  # a local game after it
        self.assertNotIn("lichess_headers", shared)

    def test_page_knows_every_reason(self):
        source = "".join(
            pathlib.Path(lichess_package.__file__).with_name(name).read_text(encoding="utf-8")
            for name in ("host.py", "session.py", "links.py", "web.py", "screen.py")
        )
        reasons = set(re.findall(r'(?:return|return "",|error =) "([^"]*[A-Za-z][^"]*)"', source))
        reasons.update(re.findall(r'(?:LinkError|self\.refuse)\("([^"]*)"', source), re.findall(r'"(Lichess does not answer)"', source))
        reasons.update(GAME_LEFT_TO_THE_APP.values())
        self.assertIn("finish the Lichess game first", reasons)
        self.assertIn("the Lichess token file cannot be read", reasons)
        self.assertIn("wrong password", reasons)
        self.assertEqual(set(), reasons - set(REASONS))

    def test_lichess_online_tolerates_objects_without_a_session(self):
        self.assertFalse(lichess_online(object()))
        self.assertTrue(lichess_online(types.SimpleNamespace(lichess=types.SimpleNamespace(enabled=True))))


class FairPlayLockTest(unittest.IsolatedAsyncioTestCase):
    def tearDown(self):
        FairPlayLock.set_active(False)

    async def test_no_engine_searches_or_analyses_while_locked(self):
        engine = types.SimpleNamespace(whoami="test")  # the lock is checked before anything else is touched
        FairPlayLock.set_active(True)
        self.assertFalse(await UciEngine.go(engine, {}, chess.Board(), asyncio.Queue(), None))
        self.assertFalse(await UciEngine.start_analysis(engine, chess.Board()))
        FairPlayLock.set_active(False)
        with self.assertRaises(AttributeError):
            await UciEngine.go(engine, {}, chess.Board(), asyncio.Queue(), None)

    def test_server_clock_overrides_the_local_clock(self):
        state = types.SimpleNamespace(game=chess.Board(), server_clock_provider=None)
        time_control = TimeControl()
        self.assertTrue(PicochessState._apply_server_clock(state, time_control))
        state.server_clock_provider = lambda: (431.5, 388.0, chess.WHITE)
        self.assertTrue(PicochessState._apply_server_clock(state, time_control))
        self.assertEqual({chess.WHITE: 431.5, chess.BLACK: 388.0}, time_control.internal_time)
        self.assertEqual({chess.WHITE: 431, chess.BLACK: 388}, time_control.clock_time)
        state.server_clock_provider = lambda: (600.0, 600.0, None)  # server clock not running yet
        self.assertFalse(PicochessState._apply_server_clock(state, time_control))
        state.server_clock_provider = lambda: (431.5, 388.0, chess.BLACK)  # other side's clock runs
        self.assertFalse(PicochessState._apply_server_clock(state, time_control))

    async def test_clock_stands_as_long_as_it_stands_at_the_server(self):
        for running, starts in ((None, 0), (chess.BLACK, 0), (chess.WHITE, 1)):
            time_control = Mock()
            state = types.SimpleNamespace(
                game=chess.Board(),
                interaction_mode=Mode.NORMAL,
                time_control=time_control,
                main_loop=None,
                clock_settle_until=0.0,
                server_clock_provider=lambda running=running: (600.0, 600.0, running),
            )
            state._apply_server_clock = types.MethodType(PicochessState._apply_server_clock, state)
            with patch("picostate.DisplayMsg.show", new_callable=AsyncMock) as show:
                await PicochessState.start_clock(state, settle=False)
            self.assertEqual(starts, time_control.start_internal.call_count)
            self.assertEqual(starts, show.await_count)


class LichessHooksTest(unittest.IsolatedAsyncioTestCase):
    """The places in the files of the original where Lichess joins in.

    The original is merged into this fork from time to time. These tests tell when a
    hook got lost on the way, above all those that keep every engine out of a game.
    """

    def setUp(self):
        self.addCleanup(ModeInfo.set_online_mode, mode=False)
        self.addCleanup(ModeInfo.set_game_ending, result="*")
        patcher = patch("mainloop.DisplayMsg.show", new_callable=AsyncMock)
        self.show = patcher.start()
        self.addCleanup(patcher.stop)

    def _controller(self, lichess_on=True, engine="Stockfish 17", **state):
        controller = object.__new__(MainLoop)
        controller.lichess = types.SimpleNamespace(enabled=lichess_on)
        controller.shared = {}
        controller.engine = Mock()
        controller.engine.get_name.return_value = engine
        controller.state = types.SimpleNamespace(position_checkpoint_restore_pending=False, **state)
        return controller

    def _shown(self, message_class):
        return [call.args[0] for call in self.show.await_args_list if isinstance(call.args[0], message_class)]

    async def test_a_move_against_a_person_starts_no_search(self):
        for message in (Message.CLOCK_STOP(devs={"ser"}), None):
            controller = self._controller(engine_search_revision=7)
            controller._set_game_started = Mock()
            controller.lichess_position_changed = Mock()
            self.show.reset_mock()
            await controller.think(message)
            self.assertEqual([message] if message else [], [call.args[0] for call in self.show.await_args_list])
            controller._set_game_started.assert_called_once_with(True)
            controller.lichess_position_changed.assert_called_once_with()  # this sends the move
            self.assertEqual([], controller.engine.mock_calls)
            self.assertEqual(7, controller.state.engine_search_revision)

    def test_no_engine_and_no_tutor_analyses_in_any_mode(self):
        for mode in Mode:
            controller = self._controller(interaction_mode=mode)
            self.assertTrue(controller.online_mode())
            self.assertFalse(controller.need_engine_analyser(), mode)
            self.assertFalse(controller.tutor_analysis_enabled_for_current_mode(), mode)

    def test_online_mode_is_true_for_lichess_and_for_the_old_online_engines(self):
        self.assertFalse(self._controller(lichess_on=False).online_mode())
        self.assertTrue(self._controller(lichess_on=False, engine="Online FICS").online_mode())
        self.assertFalse(self._controller(lichess_on=True).legacy_online_engine())

    async def test_coach_gives_no_hint(self):
        for lichess_on, stops in ((True, 0), (False, 1)):
            controller = self._controller(
                lichess_on,
                interaction_mode=Mode.NORMAL,
                game=chess.Board(),
                play_mode=PlayMode.USER_WHITE,
                coach_triggered=False,
                get_fen=lambda: "",
                get_board_fen=lambda: "",
                user_move_revision=0,
                variant="chess",
                stop_clock=AsyncMock(),
            )
            controller._coach_may_continue = AsyncMock(return_value=False)
            with patch("mainloop.asyncio.sleep", new_callable=AsyncMock):
                await controller.call_pico_coach()
            self.assertEqual(stops, controller.state.stop_clock.await_count)

    async def test_move_for_the_opponent_is_refused(self):
        class Accepted(Exception):
            """The move went on to where PicoChess takes it over."""

        for lichess_on, opponents_turn, accepted in ((True, True, False), (True, False, True), (False, True, True)):
            board = chess.Board()
            controller = self._controller(
                lichess_on,
                interaction_mode=Mode.NORMAL,
                game_declared=False,
                get_move_check_board=lambda board=board: board,
                user_move_revision=0,
                dgtmenu=types.SimpleNamespace(get_picocoach=Mock(side_effect=Accepted)),
            )
            controller._release_coach_position_mode_for_move = Mock()
            controller.cancel_brain_hint_timer = Mock()
            controller.lichess_rejects_user_move = Mock(return_value=opponents_turn)
            try:
                self.assertIs(False, await controller.user_move(chess.Move.from_uci("e2e4"), sliding=False))
                self.assertFalse(accepted)
            except Accepted:
                self.assertTrue(accepted)
            self.assertEqual([], board.move_stack)

    async def test_every_event_passes_the_gate_first(self):
        for lichess_on, refused, handled in ((True, True, 0), (True, False, 1), (False, True, 1)):
            controller = self._controller(lichess_on)
            controller.lichess_gate_event = AsyncMock(return_value=refused)
            controller.lichess_handle_action = AsyncMock()
            event = Event.LICHESS(action="on")
            await controller.process_main_events(event)
            self.assertEqual(handled, controller.lichess_handle_action.await_count)
            self.assertEqual(int(lichess_on), controller.lichess_gate_event.await_count)
            if handled:
                controller.lichess_handle_action.assert_awaited_once_with(event)

    async def test_the_server_declares_the_result(self):
        for lichess_on, taken, declared in ((True, True, 0), (True, False, 1), (False, True, 1)):
            controller = self._controller(lichess_on, game_declared=False, game_generation=0)
            controller.lichess_gate_event = AsyncMock(return_value=False)
            controller.lichess_handle_drawresign = AsyncMock(return_value=taken)
            controller.stop_search_and_clock = AsyncMock()
            controller._declare_game_result = AsyncMock()
            await controller.process_main_events(Event.DRAWRESIGN(result=GameResult.WIN_BLACK))
            self.assertEqual(declared, controller._declare_game_result.await_count)
            self.assertEqual(int(lichess_on), controller.lichess_handle_drawresign.await_count)

    def _new_game_controller(self, lichess_on):
        """A main loop with a game on the board, ready for NEW_GAME."""
        controller = self._controller(lichess_on)
        controller.lichess_gate_event = AsyncMock(return_value=False)
        controller.opp_user = controller.own_user = ""
        board = chess.Board()
        board.push_uci("e2e4")
        controller.state = Mock(
            position_checkpoint_restore_pending=False,
            game=board,
            game_generation=0,
            user_move_revision=0,
            interaction_mode=Mode.NORMAL,
            play_mode=PlayMode.USER_WHITE,
            game_declared=True,
            variant="chess",
            picotutor=None,
            stop_clock=AsyncMock(),
            get_variant_board=lambda: None,
        )
        controller.engine = Mock(newgame=AsyncMock())
        controller.engine.get_name.return_value = "Stockfish 17"
        controller.engine.is_mame_engine.return_value = False
        controller.engine.is_mame = False
        controller.engine.has_chess960.return_value = False
        for name in ("get_rid_of_engine_move", "stop_search_and_clock", "update_elo_display", "set_wait_state"):
            setattr(controller, name, AsyncMock())
        for name in (
            "_clear_set_position_ack",
            "_clear_position_checkpoint",
            "_set_game_started",
            "_set_pgn_replay_autoplay",
            "_reset_loaded_pgn_lifecycle",
            "reset_setpieces_window_switch",
            "_update_variant_shared",
            "game_end_event",
        ):
            setattr(controller, name, Mock())
        controller.pgn_mode = lambda: False
        controller.picotutor_mode = lambda: False
        return controller

    async def test_new_game_on_lichess_is_none_of_the_old_online_engines(self):
        for lichess_on in (True, False):
            ModeInfo.set_online_mode(mode=lichess_on)
            controller = self._new_game_controller(lichess_on)
            self.show.reset_mock()
            with patch("mainloop.read_online_user_info") as old_way, patch(
                "mainloop.asyncio.sleep", new_callable=AsyncMock
            ):
                await controller.process_main_events(Event.NEW_GAME(pos960=518))
            old_way.assert_not_called()
            self.assertEqual([], self._shown(Message.SEEKING))
            controller.engine.newgame.assert_awaited_once()
            controller.set_wait_state.assert_awaited_once()
            self.assertEqual([], controller.state.game.move_stack)
            self.assertIs(lichess_on, ModeInfo.get_online_mode())

    async def test_untouched_board_needs_no_new_game(self):
        for lichess_on in (True, False):
            ModeInfo.set_online_mode(mode=lichess_on)
            controller = self._new_game_controller(lichess_on)
            state = controller.state
            state.game, state.best_move_posted, state.done_computer_fen = chess.Board(), False, None
            state.interaction_mode = Mode.NORMAL
            state.game_declared = False  # a game that is over needs a new one
            self.show.reset_mock()
            with patch("mainloop.read_online_user_info") as old_way, patch(
                "mainloop.asyncio.sleep", new_callable=AsyncMock
            ):
                await controller.process_main_events(Event.NEW_GAME(pos960=518))
            old_way.assert_not_called()
            self.assertEqual([], self._shown(Message.SEEKING))
            controller.engine.newgame.assert_not_awaited()
            self.assertIs(lichess_on, ModeInfo.get_online_mode())

    async def test_only_the_server_says_that_the_time_is_over(self):
        # The clock on the table may be ahead of the server, which also makes up for the
        # delay of the network. From the second game on PicoChess said "time" of its own.
        for lichess_on, announced in ((True, 0), (False, 1)):
            controller = self._new_game_controller(lichess_on)
            ModeInfo.set_online_mode(mode=lichess_on)
            controller.state.local_timeout_reported = False
            with patch("mainloop.asyncio.sleep", new_callable=AsyncMock):
                await controller.process_main_events(Event.NEW_GAME(pos960=518))
            self.show.reset_mock()
            controller.state.stop_clock.reset_mock()
            await controller.process_main_events(Event.OUT_OF_TIME(color=chess.BLACK))
            self.assertEqual(announced, len(self._shown(Message.LOST_ON_TIME)))
            self.assertEqual(announced, controller.state.stop_clock.await_count)

    async def test_shutdown_closes_the_connection(self):
        for lichess_on in (True, False):
            controller = self._controller(lichess_on, fen_timer_running=False, stop_clock=AsyncMock(), picotutor=None)
            controller.engine = None
            controller.shutdown_requested = asyncio.Event()
            controller._stop_engine_match = AsyncMock()
            controller.lichess_shutdown = AsyncMock()
            await controller.pre_exit_or_reboot_cleanups()
            self.assertEqual(int(lichess_on), controller.lichess_shutdown.await_count)


if __name__ == "__main__":
    unittest.main()
