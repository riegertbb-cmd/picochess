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


"""The menu Sound > Announcements: announcements.py, what the talker makes of it, and the ways to change it."""

import asyncio
import base64
import configparser
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import chess
import tornado.testing
import tornado.web

import mainloop
import server
import tests.test_retro_view as retro_tests
from announcements import CHOICES, Announcements, IllegalMoves, from_settings, is_illegal_move
from dgt.api import Event, Message
from configuration import Configuration
from dgt.util import Beep, GameResult, PicoCoach, PlayMode, Voice
from movespeech import Style
from picotalker import PicoTalker, PicoTalkerDisplay

ROOT = Path(__file__).resolve().parents[1]


DELIVERED = {
    "moves": "opponent",
    "pawn": True,
    "captures": "natural",
    "origin": False,
    "castling_name": "short",
    "castling": "rochade",
    "tones": "wood",
    "offered": [],
}


def shared_state(**info) -> dict:
    return {"system_info": dict(info)}


class ChoicesTest(unittest.TestCase):
    def test_as_delivered(self):
        shared = shared_state()
        choices = Announcements(shared)
        self.assertEqual(DELIVERED, shared["system_info"]["announcements"])
        self.assertEqual(("", Style()), (choices.variant, choices.style))
        self.assertEqual((False, True), (choices.move_is_spoken(own=True), choices.move_is_spoken(own=False)))

    def test_a_change_goes_to_the_file_and_to_the_pages(self):
        shared = shared_state()
        choices = Announcements(shared)
        choices.tell, choices.on_change = Mock(), Mock()
        self.assertEqual(("announce-moves", "both"), choices.set("moves", "Both"))
        self.assertEqual(("castling-voice", "roschade"), choices.set("castling", "roschade"))
        self.assertEqual(["moves", "castling"], [call.args[0] for call in choices.on_change.call_args_list])
        expected = {**DELIVERED, "moves": "both", "castling": "roschade"}
        choices.tell.assert_called_with({"announcements": expected})
        self.assertEqual(expected, shared["system_info"]["announcements"])

    def test_the_same_choice_again_is_no_news(self):
        """The settings page sends every line with each save: the word for castling must not be said each time."""
        choices = Announcements(shared_state(), castling="roschade", moves="both")
        choices.tell, choices.on_change = Mock(), Mock()
        self.assertEqual(("castling-voice", "roschade"), choices.set("castling", "roschade"))
        self.assertEqual(("announce-moves", "both"), choices.set("moves", "both"))
        choices.tell.assert_not_called()
        choices.on_change.assert_not_called()

    def test_nonsense_changes_nothing(self):
        choices = Announcements(shared_state())
        choices.tell = Mock()
        for name, value in (("moves", "maybe"), ("own_moves", "true"), ("castling", "true"), ("shared", "x"), ("", "")):
            self.assertIsNone(choices.set(name, value))
        choices.tell.assert_not_called()

    def test_the_moves_of_a_replay_are_nobodys_own(self):
        shared = shared_state(interaction_mode="pgnreplay")
        self.assertTrue(Announcements(shared).move_is_spoken(own=True))
        self.assertFalse(Announcements(shared, moves="none").move_is_spoken(own=True))
        shared["system_info"]["interaction_mode"] = "analysis"
        self.assertFalse(Announcements(shared).move_is_spoken(own=True))

    def test_settings_of_an_older_version(self):
        def chosen(*options):
            with patch.object(sys, "argv", ["picochess.py", *options]):
                args = Configuration()._args
            return Announcements(shared_state(), **from_settings(args)).chosen["moves"]

        for options, expected in (
            ([], "opponent"),
            (["--announce-own-moves", "False"], "opponent"),
            (["--announce-own-moves", "True"], "both"),
            (["--announce-own-moves", "True", "--announce-moves", "none"], "none"),
            (["--announce-moves", "opponent"], "opponent"),
        ):
            self.assertEqual(expected, chosen(*options), options)


class IllegalMoveTest(unittest.TestCase):
    def after(self, fen, *changes):
        """The placement after pieces were put by hand: "e2e5" moves one, "xe5" takes one away."""
        board = chess.Board(fen)
        return is_illegal_move(board, self.placement(board, *changes))

    @staticmethod
    def placement(board, *changes):
        pieces = chess.BaseBoard(board.board_fen())
        for change in changes:
            if change.startswith("x"):
                pieces.remove_piece_at(chess.parse_square(change[1:]))
            else:
                piece = pieces.remove_piece_at(chess.parse_square(change[:2]))
                pieces.set_piece_at(chess.parse_square(change[2:]), piece)
        return pieces.board_fen()

    def test_moves(self):
        castles = "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1"
        passing = "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1"
        promotes = "7k/P7/8/8/8/8/8/K7 w - - 0 1"
        for expected, fen, *changes in (
            (True, chess.STARTING_FEN, "e2e5"),
            (True, chess.STARTING_FEN, "e7e5"),  # not their turn
            (True, castles, "a1b8"),
            (True, castles, "a1h8"),  # with a piece of the other side on it
            (False, chess.STARTING_FEN, "e2e4"),
            (False, chess.STARTING_FEN),
            (False, chess.STARTING_FEN, "xe2"),  # in the hand
            (False, chess.STARTING_FEN, "a1b1"),  # the own piece has gone: somebody sets the pieces up
            (False, chess.STARTING_FEN, "e2e5", "d2d5"),
            (False, castles, "e1g1"),
            (False, passing, "e5d6"),
            (False, promotes, "a7a8"),
            (False, "R5k1/5ppp/8/8/8/8/8/K7 b - - 0 1", "g8g5"),  # the game is over
        ):
            with self.subTest(fen=fen, changes=changes):
                self.assertEqual(expected, self.after(fen, *changes))


    def test_a_move_that_is_taken_back(self):
        taking = "4k3/8/8/3r4/8/8/8/3QK3 w - - 0 1"
        castling = "4k3/p7/8/8/8/8/8/R3K2R w KQ - 0 1"
        for expected, fen, moves, *changes in (
            (False, taking, "d1d5", "d5d1"),  # the rook is still missing
            (False, "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1", "e5d6", "d6e5"),
            (False, castling, "e1g1", "g1e1"),  # the rook comes after the king
            (False, castling, "e1g1", "f1h1"),
            (False, chess.STARTING_FEN, "e2e4 e7e5", "e4e2"),  # both moves, the player's first
            (False, chess.STARTING_FEN, "e2e4 e7e5", "e5e7"),
            (True, chess.STARTING_FEN, "e2e4 e7e5", "e4e3"),
            (True, chess.STARTING_FEN, "e2e4 e7e5 g1f3 g8f6", "e4e2"),  # older than that
        ):
            with self.subTest(fen=fen, moves=moves, changes=changes):
                board = chess.Board(fen)
                for move in moves.split():
                    board.push_uci(move)
                before = board.copy()
                self.assertEqual(expected, is_illegal_move(board, self.placement(board, *changes)))
                self.assertEqual(before.move_stack, board.move_stack)

    def test_castling_in_chess960(self):
        board = chess.Board("5k2/8/8/8/8/8/8/1K4R1 w G - 0 1", chess960=True)  # c-side is not possible
        self.assertFalse(is_illegal_move(board, "5k2/8/8/8/8/8/8/1K3R2"))  # the rook first: a move of its own
        board = chess.Board("5k2/8/8/8/8/8/8/3K3R w H - 0 1", chess960=True)
        self.assertFalse(is_illegal_move(board, "5k2/8/8/8/8/8/8/6KR"))  # the king first
        self.assertTrue(is_illegal_move(board, "5k2/8/8/8/8/8/8/5K1R"))

    def test_it_is_told_once(self):
        board, moves = chess.Board(), IllegalMoves()
        wrong, other = self.placement(board, "a1a5"), self.placement(board, "a1a6")
        self.assertFalse(moves.is_new(board, self.placement(board, "xa1")))
        self.assertEqual([True, False, False], [moves.is_new(board, wrong) for _ in range(3)])
        self.assertTrue(moves.is_new(board, other))
        moves.fits()
        self.assertTrue(moves.is_new(board, other))
        board.push_uci("e2e4")
        self.assertTrue(moves.is_new(board, self.placement(board, "a1a6")))

    def test_the_last_of_several_wrong_pieces(self):
        board, moves = chess.Board(), IllegalMoves()
        self.assertFalse(moves.is_new(board, self.placement(board, "a1a5", "h1h5")))
        self.assertFalse(moves.is_new(board, self.placement(board, "a1a5")))  # the other one was put back
        moves.fits()
        self.assertTrue(moves.is_new(board, self.placement(board, "a1a5")))


class IllegalMoveOnTheBoardTest(unittest.IsolatedAsyncioTestCase):
    """The pieces of an electronic board have rested for some seconds, and they do not fit."""

    def setUp(self):
        mainloop.ILLEGAL_MOVES.fits()

    async def _told(self, *squares: chess.Square, **state) -> list:
        """What PicoChess says when a piece was carried from the first to the second square, or only lifted."""
        controller = retro_tests.TestProcessFenGesture.make(Mock())
        coach = state.pop("coach", None)
        controller.state.__dict__.update(
            fen_timer_running=True, flag_flexible_ponder=False, hand_coach_task=None, last_hand_coach_move=None, **state
        )
        controller.state.dgtmenu.get_picocoach = Mock(return_value=coach)
        controller.call_hand_coach = AsyncMock()
        controller.state.stop_clock = AsyncMock()
        controller.cancel_brain_hint_timer = Mock()
        pieces = chess.BaseBoard(retro_tests.GAME)
        piece = pieces.remove_piece_at(squares[0])
        if len(squares) > 1:
            pieces.set_piece_at(squares[1], piece)
        controller.state.error_fen = pieces.board_fen()
        with patch.object(mainloop.DisplayMsg, "show") as show, patch.object(mainloop.asyncio, "sleep"):
            await controller.expired_fen_timer()
        return [type(call.args[0]) for call in show.call_args_list]

    async def test_the_message_comes_with_the_request_to_set_the_pieces(self):
        both = [type(Message.ILLEGAL_MOVE()), type(Message.WRONG_FEN())]
        self.assertEqual(both, (await self._told(chess.A1, chess.A5))[:2])

    async def test_a_piece_in_the_hand_is_no_move(self):
        told = await self._told(chess.A2)
        self.assertIn(type(Message.WRONG_FEN()), told)
        self.assertNotIn(type(Message.ILLEGAL_MOVE()), told)

    async def test_a_piece_that_was_held_for_long(self):
        """PicoChess names the wrong squares then, once a second."""
        expected = [type(Message.ILLEGAL_MOVE()), type(Message.POSITION_FAIL(fen_result=""))]
        self.assertEqual(expected, await self._told(chess.A1, chess.A5, position_mode=True))
        self.assertEqual(expected[1:], await self._told(chess.A1, chess.A5, position_mode=True))

    async def test_with_the_coach_that_looks_at_the_hand(self):
        self.assertIn(type(Message.ILLEGAL_MOVE()), await self._told(chess.A1, chess.A5, coach=PicoCoach.COACH_HAND))

    async def test_not_while_a_position_is_set_up(self):
        told = await self._told(chess.A1, chess.A5, position_mode=True, set_position_ack_pending=True)
        self.assertNotIn(type(Message.ILLEGAL_MOVE()), told)

    async def test_nothing_is_illegal_after_the_end(self):
        self.assertNotIn(type(Message.ILLEGAL_MOVE()), await self._told(chess.A1, chess.A5, game_declared=True))


class TalkerTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.addCleanup(setattr, PicoTalker, "variant", PicoTalker.variant)
        self.addCleanup(setattr, PicoTalker, "style", PicoTalker.style)

    def talker(self, choices, user="de:thorsten", computer="de:thorsten"):
        return PicoTalkerDisplay(
            user, computer, 0, "sox", Mock(), True, None, None, False, 0, False, 0, None,
            asyncio.get_running_loop(), choices,
        )  # fmt: skip

    async def said(self, talker, *messages):
        with patch.object(talker, "pico3_sound_player") as player:
            consumer = asyncio.create_task(talker.message_consumer())
            for message in messages:
                await talker.msg_queue.put(message)
            for _ in range(20):
                await asyncio.sleep(0.01)
            consumer.cancel()
            await talker.exit_or_reboot_cleanups()
        return ["+".join(Path(file).stem for file in call.args) for call in player.call_args_list]

    async def test_a_speaker_who_lacks_the_word(self):
        """en:oldman has "white wins", but not "checkmate": the free speaker says that, in the same order."""
        choices = Announcements(shared_state(), moves="both")
        told = []
        choices.on_needed = told.append
        talker = self.talker(choices, "en:oldman", "en:oldman")
        talker.play_mode = PlayMode.USER_WHITE
        mate = chess.Board("4k3/Q7/4K3/8/8/8/8/8 w - - 0 1")
        mate.push_uci("a7e7")
        ends = Message.GAME_ENDS(tc_init={}, result=GameResult.MATE, play_mode=PlayMode.USER_WHITE, game=mate, mode=None)
        self.assertEqual(["checkmate", "whitewins"], (await self.said(talker, ends))[:2])
        talker = self.talker(choices, "en:oldman", "en:oldman")
        own = Message.USER_MOVE_DONE(move=mate.peek(), fen="", turn=chess.WHITE, game=mate)
        self.assertEqual(["checkmate", "whitewins"], (await self.said(talker, own))[-2:])
        self.assertEqual([["mate", "white_wins"]] * 2, [news["what"] for news in told])
        self.assertTrue(all(news["spoken"] for news in told))

    def message(self, kind, moves):
        game = chess.Board()
        for san in moves.split():
            game.push_san(san)
        before = game.copy()
        move = before.pop()
        return kind(move=move, fen=before.fen(), turn=before.turn, game=game)

    async def test_own_moves(self):
        quiet = "e4"
        check = "e4 f6 Qh5"
        mate = "f3 e5 g4 Qh4"
        for kind in (Message.USER_MOVE_DONE, Message.REVIEW_MOVE_DONE):
            for own, moves, expected in (
                ("none", quiet, []),
                ("none", check, ["check"]),
                ("opponent", quiet, []),
                ("opponent", check, ["check"]),
                ("opponent", mate, ["checkmate", "blackwins"]),
                ("both", quiet, ["pawn-e-4"]),
                ("both", check, ["queen-h-5", "check"]),
            ):
                with self.subTest(kind=kind, own=own, moves=moves):
                    talker = self.talker(Announcements(shared_state(), moves=own))
                    self.assertEqual(expected, await self.said(talker, self.message(kind, moves)))

    def computer_move(self, fen, move):
        return Message.COMPUTER_MOVE(
            move=chess.Move.from_uci(move), ponder=None, game=chess.Board(fen), wait=False, is_user_move=False
        )

    async def test_the_moves_of_the_engine(self):
        quiet = self.computer_move(chess.STARTING_FEN, "e2e4")
        check = self.computer_move("4k3/8/8/8/8/8/8/R3K3 w - - 0 1", "a1a8")
        for moves, message, expected in (
            ("opponent", quiet, ["pawn-e-4"]),
            ("both", check, ["rook-a-8", "check"]),
            ("none", quiet, []),
            ("none", check, ["check"]),
        ):
            with self.subTest(moves=moves, expected=expected):
                talker = self.talker(Announcements(shared_state(), moves=moves))
                self.assertEqual(expected, await self.said(talker, message))

    async def test_no_moves_means_no_remarks_and_no_move_again(self):
        talker = self.talker(Announcements(shared_state(), moves="none"))
        talker.calc_comment = Mock(return_value="ok.ogg")
        talker.setpieces_voice = True
        said = await self.said(talker, self.computer_move(chess.STARTING_FEN, "e2e4"), Message.WRONG_FEN())
        self.assertEqual(["setpieces"], said)

    async def test_the_moves_of_an_app(self):
        """Only the voice was chosen for them: without it nobody would know the move."""
        for clock, expected in ((True, []), (False, ["pawn-e-4"])):
            talker = self.talker(Announcements(shared_state(), moves="none"))
            move = chess.Move.from_uci("e2e4")
            message = Message.APPBOARD(move=move, game=chess.Board(), by_app=True, clock=clock, voice=True)
            self.assertEqual(expected, await self.said(talker, message))

    async def told(self, message, voice="de:thorsten", volume=10, moves="none"):
        """What the pages are told."""
        choices = Announcements(shared_state(), moves=moves)
        choices.on_needed = Mock()
        talker = self.talker(choices, voice, voice)
        talker.volume_factor_getter = lambda: volume
        await talker.process_picotalker_messages(message)
        talker.common_queue.put_nowait(None)
        return [tuple(call.args[0].values()) for call in choices.on_needed.call_args_list]

    async def test_what_has_to_be_known_goes_to_the_pages(self):
        board = chess.Board()
        ends = lambda result: Message.GAME_ENDS(result=result, play_mode=PlayMode.USER_WHITE, game=board)
        offer = Message.SHOW_TEXT(text_string="K20_lichess_drawoffer")
        for message, expected in (
            (self.message(Message.USER_MOVE_DONE, "e4"), None),
            (self.message(Message.USER_MOVE_DONE, "e4 f6 Qh5"), ["check"]),
            (self.message(Message.USER_MOVE_DONE, "f3 e5 g4 Qh4"), ["mate", "black_wins"]),
            (self.computer_move("4k3/8/8/8/8/8/8/R3K3 w - - 0 1", "a1a8"), ["check"]),
            (ends(GameResult.OUT_OF_TIME), ["time", "black_wins"]),
            (ends(GameResult.STALEMATE), ["stalemate"]),
            (ends(GameResult.DRAW), ["draw"]),
            (ends(GameResult.INSUFFICIENT_MATERIAL), ["material", "draw"]),
            (ends(GameResult.FIVEFOLD_REPETITION), ["repetition", "draw"]),
            (ends(GameResult.WIN_BLACK), ["black_wins"]),
            (ends(GameResult.ABORT), None),
            (Message.ILLEGAL_MOVE(), ["illegal"]),
            (offer, ["draw_offer"]),
            (Message.SHOW_TEXT(text_string="K20_lichess_error"), None),
        ):
            with self.subTest(message=str(message), expected=expected):
                for voice, volume, heard in (("de:thorsten", 10, (True, False)), ("de:thorsten", 0, (True, True)),
                                             (None, 10, (False, True))):
                    told = [(expected, *heard)] if expected else []
                    self.assertEqual(told, await self.told(message, voice, volume))

    async def test_a_player_without_a_voice_stays_without_one(self):
        talker = self.talker(Announcements(shared_state(), moves="both"), user=None)
        self.assertEqual([], await self.said(talker, self.message(Message.USER_MOVE_DONE, "e4 f6 Qh5")))

    async def test_the_word_for_castling_counts_at_once(self):
        choices = Announcements(shared_state(), moves="both")
        talker = self.talker(choices)
        choices.set("castling", "roschade")
        castles = self.message(Message.USER_MOVE_DONE, "e4 e5 Nf3 Nf6 Bc4 Bc5 O-O")
        self.assertEqual(["castlekingside_roschade"], await self.said(talker, castles))
        choices.set("castling_name", "small")
        self.assertEqual(["castlekingside_small_roschade"], await self.said(self.talker(choices), castles))
        choices.set("castling", "rochade")
        self.assertEqual(["castlekingside_small"], await self.said(self.talker(choices), castles))

    async def test_what_was_chosen_is_let_hear(self):
        choices = Announcements(shared_state())
        for name, value, expected in (
            ("pawn", "false", ["e-4"]),
            ("pawn", "true", ["pawn-e-4"]),
            ("captures", "brief", ["queen-takes-rook+f-3"]),
            ("captures", "natural", ["queen-takes-the-rook+on-f-3"]),
            ("origin", "true", ["knight-from-g-1+to-f-3"]),
            ("castling_name", "small", ["castlekingside_small"]),
            ("castling", "roschade", ["castlekingside_small_roschade"]),
            ("moves", "both", []),
        ):
            choices.set(name, value)
            talker = self.talker(choices, "en:al", "de:thorsten")
            with self.subTest(name=name, value=value), patch.object(talker, "pico3_sound_player") as player:
                await talker.say_example(name)
                await asyncio.sleep(0.05)
                said = ["+".join(Path(file).stem for file in call.args) for call in player.call_args_list]
                self.assertEqual(expected, said)
            await talker.exit_or_reboot_cleanups()

    async def test_which_speaker_offers_a_choice(self):
        choices = Announcements(shared_state())
        wording = ["pawn", "captures", "origin"]
        for user, computer, expected in (
            ("de:thorsten", None, [*wording, "castling_name", "castling"]),
            ("en:al", "de:thorsten", [*wording, "castling_name", "castling"]),
            ("en:al", "de:christina", []),
            (None, None, [*wording, "castling_name"]),  # the voice of the browser
        ):
            talker = self.talker(choices, user, computer)
            self.assertEqual(expected, talker.offered_choices(), (user, computer))
            await talker.exit_or_reboot_cleanups()

    async def test_the_square_on_which_the_king_resigns(self):
        message = Message.RESIGN_SQUARE(square="c6")
        talker = self.talker(Announcements(shared_state()))
        self.assertEqual(["resign-king+on-c-6"], await self.said(talker, message))
        self.assertEqual([], await self.said(self.talker(Announcements(shared_state()), "en:al", "en:al"), message))

    async def test_a_sentence_goes_to_the_pages_as_one_clip(self):
        talker = self.talker(Announcements(shared_state()))
        talker.web_audio_emitter = Mock()
        files = [f"talker/voices/de/thorsten/{name}.ogg" for name in ("queen-takes-the-rook", "on-f-3")]
        with patch("picotalker.subprocess.run") as run:
            run.return_value.stdout = b"OggS both"
            await talker._emit_web_audio(*files)
        self.assertEqual(["sox", *files, "-t", "ogg", "-"], run.call_args.args[0])
        (sent,) = [call.args[0] for call in talker.web_audio_emitter.call_args_list]
        self.assertEqual((b"OggS both", "audio/ogg"), (base64.b64decode(sent["base64"]), sent["mime_type"]))
        talker.web_audio_emitter.reset_mock()
        with patch("picotalker.subprocess.run", side_effect=OSError("no sox")):
            await talker._emit_web_audio(*files)
        self.assertEqual(2, talker.web_audio_emitter.call_count)  # one after the other then
        await talker.exit_or_reboot_cleanups()

    async def test_native_playback_goes_on_with_sox_when_it_fails(self):
        talker = self.talker(Announcements(shared_state()))
        talker.use_native_audio = True
        native = Mock(side_effect=[True, False])
        with patch.object(talker, "native_sound_player", native), patch.object(talker, "pico3_sound_player") as sox:
            await talker.common_queue.put(("a.ogg", "b.ogg", "c.ogg"))
            await asyncio.sleep(0.1)
        sox.assert_called_once_with("b.ogg", "c.ogg")
        await talker.exit_or_reboot_cleanups()


class ServerTest(tornado.testing.AsyncHTTPTestCase):
    def get_app(self):
        self.shared = shared_state()
        self.choices = self.shared["announcements"] = Announcements(self.shared)
        return tornado.web.Application(
            [
                (r"/channel", server.ChannelHandler, {"shared": self.shared}),
                (r"/settings/save", server.SettingsSaveHandler, {"shared": self.shared}),
            ]
        )

    def post(self, body, path="/channel"):
        with patch("server._require_auth_if_remote", return_value=True):
            return self.fetch(path, method="POST", body=body)

    def test_the_menu(self):
        with patch.object(server, "write_picochess_ini") as write:
            self.assertEqual(200, self.post("action=announcements&name=moves&value=none").code)
            self.assertEqual(200, self.post("action=announcements&name=castling&value=nonsense").code)
        write.assert_called_once_with("announce-moves", "none")
        self.assertEqual("none", self.choices.chosen["moves"])

    def test_the_tones_count_at_once(self):
        """The sound comes first, so that the example is heard in it. Nothing is fired when the tones stay on."""
        translate = self.shared["dgttranslate"] = Mock(beep=Beep.OFF)
        translate.set_beep.side_effect = lambda beep: setattr(translate, "beep", beep)
        translate.beep_to_config.side_effect = lambda beep: beep.name.lower()
        fired = []

        async def fire(event):
            fired.append((event, self.choices.chosen["tones"]))

        with (
            patch.object(server, "write_picochess_ini") as write,
            patch.object(server, "_get_picochess_config", return_value={"speed-voice": "4"}),
            patch.object(server.Observable, "fire", fire),
        ):
            for body in ("sample&tones=marimba", "sample&tones=bell", "some", "off", "sample&tones=nonsense"):
                self.assertEqual(200, self.post("action=beep&val=" + body).code)
        self.assertEqual(["marimba", "bell", "bell"], [sound for _, sound in fired])
        self.assertEqual(["beeper", "mute", "beeper"], [event.speaker for event, _ in fired])
        for event, _ in fired:
            self.assertIsInstance(event, Event.SET_VOICE)
            self.assertEqual((Voice.BEEPER, "en", 4), (event.type, event.lang, event.speed))
        sounds = [call.args[1] for call in write.call_args_list if call.args[0] == "beep-sound"]
        self.assertEqual(["marimba", "bell"], sounds)

    def test_the_page_with_the_settings_file(self):
        with tempfile.TemporaryDirectory() as folder:
            ini = Path(folder, "picochess.ini")
            ini.write_text("announce-moves = opponent\n#castling-voice = roschade\n", encoding="utf-8")
            with patch.object(server, "_load_ini_entries", return_value=(str(ini), ini.read_text().splitlines(True), [], [])):
                for enabled in (True, False):
                    entries = [
                        {"key": "announce-moves", "value": "none", "enabled": enabled},
                        {"key": "castling-voice", "value": "roschade", "enabled": enabled},
                    ]
                    self.assertEqual(200, self.post(json.dumps({"entries": entries}), "/settings/save").code)
                    chosen = (self.choices.chosen["moves"], self.choices.chosen["castling"])
                    self.assertEqual(("none", "roschade") if enabled else ("opponent", "rochade"), chosen)
                for entries, expected in (
                    ([("announce-own-moves", "True")], "both"),
                    ([("announce-own-moves", "False")], "opponent"),
                    ([("announce-own-moves", "True"), ("announce-moves", "none")], "none"),
                ):
                    body = {"entries": [{"key": key, "value": value, "enabled": True} for key, value in entries]}
                    self.assertEqual(200, self.post(json.dumps(body), "/settings/save").code)
                    self.assertEqual(expected, self.choices.chosen["moves"])


class HooksTest(unittest.TestCase):
    def test_the_choice_needs_an_administrator_on_other_devices(self):
        self.assertIn("announcements", server.CHANNEL_REMOTE_AUTH_ACTIONS)

    def test_the_page(self):
        page = (ROOT / "web/picoweb/templates/clock.html").read_text(encoding="utf-8")
        hooks = ["value:'announce-group'", "'announce-group': {", "action=announcements&name="]
        for hook in hooks + [f"choice:'{name}'" for name in CHOICES if name != "tones"]:
            self.assertIn(hook, page)
        offered = re.findall(r"'beep&val=sample&tones=(\w+)'", page)
        self.assertEqual(CHOICES["tones"][1], tuple(offered))
        app = (ROOT / "web/picoweb/static/js/app.js").read_text(encoding="utf-8")
        self.assertIn("saymove(lastmove, tmp_board, true)", app)
        self.assertIn("saymove(tmp_move, tmp_board);", app)
        self.assertIn("window.PicoGameNotice.needed(data)", app)

    def test_the_program(self):
        """Both are easily lost in a merge, and nothing else would notice."""
        self.assertIn("await DisplayMsg.show(Message.ILLEGAL_MOVE())", (ROOT / "mainloop.py").read_text(encoding="utf-8"))
        self.assertIn('{"event": "Needed", **news}', (ROOT / "picochess.py").read_text(encoding="utf-8"))

    def test_the_settings_files(self):
        for path in ROOT.glob("picochess.ini.example*"):
            parser = configparser.ConfigParser(strict=False, interpolation=None)
            parser.read_string("[all]\n" + path.read_text(encoding="utf-8"))
            for line, values in CHOICES.values():
                written = parser["all"].get(line, values[0]).lower()  # some are only shown, as a comment
                self.assertEqual(values[0], written, (path.name, line))
                self.assertTrue(line + " = " in path.read_text(encoding="utf-8"), (path.name, line))


if __name__ == "__main__":
    unittest.main()
