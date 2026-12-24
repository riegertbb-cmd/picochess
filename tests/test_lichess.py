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

import lichess as lichess_package
import tests.test_menu as menu_tests

from dgt.api import Event, Message
from dgt.menu import MenuState
from dgt.translate import DgtTranslate
from dgt.util import Game, GameResult, Mode, PlayMode, TimeMode
from lichess import LichessGame, LichessHttp, LichessHttpError, LichessSession, board_api_allows, read_token_file
from lichess.host import LichessHostMixin, lichess_blocks_event, lichess_online
from lichess.texts import (
    CLOCK_MENU_ITEMS,
    CLOCK_TEXTS,
    NOTICE_TEXT_IDS,
    PAGE_MESSAGES_DE,
    clock_text,
    menu_start_index,
    set_menu_context,
)
from pgn import ModeInfo
from picostate import PicochessState
from server import LichessActionHandler
from tests.lichess_fake import TOKEN, FakeLichess
from timecontrol import TimeControl
from uci.engine import FairPlayLock, UciEngine


class FakeHost:
    """Stands in for PicoChess: a move list, an announced move and a call log."""

    def __init__(self, execute_opponent_moves: bool = True):
        self.moves: list[chess.Move] = []
        self.pending: chess.Move | None = None
        self.execute_opponent_moves = execute_opponent_moves
        self.install_works = True  # False: PicoChess could not take the server position over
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
        if self.execute_opponent_moves:
            self.moves.append(move)
        else:
            self.pending = move

    async def lichess_clock_changed(self, game):
        self.calls.append(("clock",))

    async def lichess_game_finished(self, game):
        self.calls.append(("finished", game.status, game.winner))

    async def lichess_notice(self, text):
        self.calls.append(("notice", text))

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

    async def test_challenge_can_be_declined_or_withdrawn(self):
        await self.connect()
        self.fake.send_challenge("chal0001")
        await wait_for(lambda: self.session.challenge is not None)
        self.assertEqual("", await self.session.answer_challenge(False))
        self.assertNotIn("chal0001", self.fake.challenges)
        self.assertEqual("no challenge", await self.session.answer_challenge(True))
        self.fake.send_challenge("chal0002")
        await wait_for(lambda: self.session.challenge is not None)
        self.fake.cancel_challenge("chal0002")
        await wait_for(lambda: self.session.challenge is None)
        self.assertNotIn("started", self.host.names())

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
        self.fake.game_stream_delay = 0.0
        # the stream is late as well, so the retry comes before the news
        listeners, game.listeners = game.listeners, []
        self.host.play("e2e4")
        path = ("POST", f"/api/board/game/{game.game_id}/move/e2e4")
        await wait_for(lambda: self.fake.requests.count(path) == 2, timeout=6.0)
        await asyncio.sleep(0.3)
        game.listeners.extend(listeners)
        game.broadcast()
        await asyncio.sleep(0.3)
        self.assertNotIn("install", self.host.names())
        self.assertNotIn(("notice", "move error"), self.host.calls)
        game.push(chess.Move.from_uci("e7e5"))
        await wait_for(lambda: ("move", "e7e5") in self.host.calls)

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

    async def test_unexpected_error_does_not_end_the_connection(self):
        await self.connect()
        with patch.object(self.host, "lichess_notice", AsyncMock(side_effect=RuntimeError("display broke"))):
            with self.assertLogs("lichess.session", level=logging.ERROR):
                self.fake.send_challenge("chal0001")
                await wait_for(lambda: not self.session.connected)
        await wait_for(lambda: self.session.connected)
        game = self.fake.start_game(chess.WHITE)
        await wait_for(lambda: ("started", game.game_id) in self.host.calls)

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
        for seconds in (30, 25, 20):  # Lichess repeats it every five seconds
            game.opponent_gone(seconds)
        await wait_for(lambda: self.session.status()["game"]["opponent_gone"])
        await asyncio.sleep(0.3)
        self.assertEqual(1, self.host.calls.count(("notice", "opp. gone")))
        game.opponent_gone(None)  # back again
        await wait_for(lambda: not self.session.status()["game"]["opponent_gone"])
        game.opponent_gone(30)
        await wait_for(lambda: self.host.calls.count(("notice", "opp. gone")) == 2)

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

    async def test_answer_that_is_no_success_is_an_error(self):
        self.fake.force_status["/api/account"] = 302  # e.g. the sign-in page of a guest network
        with self.assertRaises(LichessHttpError) as caught:
            await LichessHttp(TOKEN, self.fake.url).request("GET", "/api/account")
        self.assertEqual(302, caught.exception.status)
        with self.assertRaises(LichessHttpError):
            async for _ in LichessHttp(TOKEN, self.fake.url).stream("GET", "/api/account"):
                pass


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
            self.assertEqual("", read_token_file(path))
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("  example-token-ABC123\n")
            os.chmod(path, 0o600)
            self.assertEqual("example-token-ABC123", read_token_file(path))
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("not a token!\n")
            with self.assertLogs(level=logging.ERROR) as logs:
                self.assertEqual("", read_token_file(path))
            self.assertNotIn("not a token", "".join(logs.output))


def _host_stub(shared: dict, state=None):
    """A LichessHostMixin with only what the tested method touches."""
    host = LichessHostMixin()
    host.shared = shared
    host.state = state
    host.lichess = types.SimpleNamespace(enabled=True, game_in_progress=False)  # type: ignore[assignment]
    return host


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
        )
        host = _host_stub({}, state)
        host.shown = []

        async def show_game_end(game_end, generation):
            host.shown.append((game_end, generation))

        host._show_game_end = show_game_end
        host.lichess_status_changed = lambda: None
        return host

    def _server_game(self, color: chess.Color, moves: str) -> LichessGame:
        game = LichessGame(game_id="x", color=color)
        for uci in moves.split():
            game.board.push_uci(uci)
        game.status, game.winner = "mate", not game.board.turn
        return game

    async def test_own_mating_move_is_announced(self):
        mate = "f2f3 e7e5 g2g4 d8h4"
        host = self._host(mate)
        await host.lichess_game_finished(self._server_game(chess.BLACK, mate))
        self.assertEqual([("END", 7)], host.shown)

    async def test_opponents_mating_move_is_left_to_the_board(self):
        mate = "f2f3 e7e5 g2g4 d8h4"
        for local, pending in (("f2f3 e7e5 g2g4", False), ("f2f3 e7e5 g2g4", True), (mate, False)):
            host = self._host(local, pending)
            await host.lichess_game_finished(self._server_game(chess.WHITE, mate))
            self.assertEqual([], host.shown, (local, pending))


class LichessDrawResignTest(unittest.IsolatedAsyncioTestCase):
    """Only the Lichess page resigns; board gestures and clock menu do not."""

    def _host(self, finished: bool = False, color: chess.Color = chess.WHITE):
        host = _host_stub({})
        host.lichess = types.SimpleNamespace(
            enabled=True,
            game=types.SimpleNamespace(finished=finished, color=color),
            resign=AsyncMock(return_value=""),
            offer_or_accept_draw=AsyncMock(return_value=""),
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

    async def test_the_page_still_resigns(self):
        host = self._host()
        await host.lichess_handle_action(Event.LICHESS(action="resign"))
        host.lichess.resign.assert_awaited_once_with()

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
        host.lichess = types.SimpleNamespace(enabled=True, game_in_progress=False, stop=AsyncMock())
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
        host.lichess = types.SimpleNamespace(enabled=True, game_in_progress=False, stop=AsyncMock())
        host.tutor_analysis_enabled_for_current_mode = lambda: False
        host._lichess_remember_time_control()
        await host._lichess_apply_setup(self._game("game0001", chess.WHITE))
        chosen = TimeControl(mode=TimeMode.BLITZ, blitz=3)
        event = Event.SET_TIME_CONTROL(tc_init=chosen.get_parameters(), time_text="", show_ok=False)
        self.assertFalse(host.lichess_filter_event(event))
        host.state.time_control = chosen  # what the handler in mainloop.py does with the event
        self.assertEqual("", await host.lichess_disable())
        self.assertIs(chosen, host.state.time_control)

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
        host.lichess = types.SimpleNamespace(enabled=True, game_in_progress=False, stop=AsyncMock())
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
        host.lichess = types.SimpleNamespace(enabled=True, game_in_progress=False, stop=AsyncMock())
        self.assertEqual("", await host.lichess_disable())
        self.assertEqual([("analysis", True)], calls)  # a tutor that is on the position keeps what it knows

    @staticmethod
    def _clock(host):
        time_control = host.state.time_control
        return time_control.mode, time_control.game_time, time_control.fisch_inc

    async def test_old_online_engine_has_to_go_first(self):
        host = self._host()
        host.lichess = None
        host.pgn_mode = lambda: False
        host.emulation_mode = lambda: False
        host.legacy_online_engine = lambda: True
        self.assertEqual("select a normal chess engine first", await host.lichess_enable())
        self.assertFalse(FairPlayLock.active())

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

    async def test_game_end_does_not_touch_a_board_that_went_another_way(self):
        host = self._host("d2d4")
        host.stop_search_and_clock = AsyncMock()
        host._clear_pending_engine_move = lambda: None
        host._declare_game_result = AsyncMock()
        game = self._game("game0001", chess.WHITE, "e2e4 e7e5", status="aborted")
        await host.lichess_game_finished(game)
        self.assertEqual(["d2d4"], [move.uci() for move in host.state.game.move_stack])


class LichessPageCommandTest(unittest.IsolatedAsyncioTestCase):
    """Only the Lichess page of this PicoChess may send commands, not a page from elsewhere."""

    async def _post(self, headers: dict):
        handler = Mock()
        handler.request.headers = headers
        handler.get_argument.side_effect = lambda name, default="": {"action": "resign"}.get(name, default)
        with patch("server.Observable.fire", new_callable=AsyncMock) as fire:
            await LichessActionHandler.post(handler)
        return handler, fire

    async def test_command_from_another_web_site_is_refused(self):
        for origin in ("http://evil.example", "https://picochess.local.evil.example", "null"):
            handler, fire = await self._post({"Host": "picochess.local", "Origin": origin})
            fire.assert_not_awaited()
            handler.set_status.assert_called_once_with(403)

    async def test_own_page_and_plain_clients_are_served(self):
        for headers in (
            {"Host": "picochess.local", "Origin": "http://picochess.local"},
            {"Host": "192.168.1.20:8080", "Origin": "http://192.168.1.20:8080"},
            {"Host": "PicoChess.local", "Origin": "http://picochess.local"},
            {"Host": "picochess.local"},  # curl, the MCP server: no browser, no Origin
        ):
            handler, fire = await self._post(headers)
            fire.assert_awaited_once()
            handler.set_status.assert_not_called()
            self.assertEqual("resign", fire.await_args.args[0].action)


class LichessClockTextTest(unittest.IsolatedAsyncioTestCase):
    """Texts and the Lichess submenu on the chess clock."""

    def test_every_text_fits_the_clocks(self):
        for text_id in CLOCK_TEXTS:
            forms = clock_text(text_id, "30+20")
            for web, large, medium, small in forms:
                self.assertTrue(web, text_id)
                self.assertLessEqual(len(large), 11, (text_id, large))
                self.assertLessEqual(len(medium), 8, (text_id, medium))
                self.assertLessEqual(len(small), 6, (text_id, small))
                self.assertTrue((large + medium + small).isascii(), text_id)  # the clocks have no umlauts
        self.assertTrue(set(NOTICE_TEXT_IDS.values()) <= set(CLOCK_TEXTS))
        self.assertTrue({item[1] for item in CLOCK_MENU_ITEMS} <= set(CLOCK_TEXTS))

    def test_texts_follow_the_language_of_the_clock(self):
        german = DgtTranslate("none", 0, "de", "version").text("K20_lichess_drawoffer")
        english = DgtTranslate("none", 0, "en", "version").text("K20_lichess_drawoffer")
        dutch = DgtTranslate("none", 0, "nl", "version").text("K20_lichess_drawoffer")
        self.assertEqual("Remis ?", german.medium_text)
        self.assertEqual("draw ?", english.medium_text)
        self.assertEqual("draw ?", dutch.medium_text)  # no translation yet: English
        self.assertEqual("Su 15+10", DgtTranslate("none", 0, "de", "version").text("B00_lichess_seek", "15+10").medium_text)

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
        self.assertEqual(MenuState.GAME_GAMECONTLAST, (menu.main_left(), menu.state)[1])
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
        menu.focus_lichess()
        texts = [(await menu.main_down()).medium_text.strip() for _ in range(3)]
        self.assertEqual(["Lichess", "Accept"], texts[1:])
        set_menu_context({"state": "off"})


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
        self.assertFalse(
            lichess_blocks_event(Event.SET_INTERACTION_MODE(mode=Mode.NORMAL, mode_text="", show_ok=False), True)
        )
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

    def test_page_knows_every_reason_in_german(self):
        source = "".join(
            pathlib.Path(lichess_package.__file__).with_name(name).read_text(encoding="utf-8")
            for name in ("host.py", "session.py")
        )
        reasons = set(re.findall(r'(?:return|error =) "([^"]*[A-Za-z][^"]*)"', source))
        self.assertIn("finish the Lichess game first", reasons)
        self.assertEqual(set(), reasons - set(PAGE_MESSAGES_DE))
        repo = pathlib.Path(lichess_package.__file__).parent.parent
        page = (repo / "web/picoweb/templates/lichess.html").read_text(encoding="utf-8")
        self.assertIn("{% raw messages_de %}", page)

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


if __name__ == "__main__":
    unittest.main()
