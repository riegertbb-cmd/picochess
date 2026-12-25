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

"""The test program with the virtual board: what people type, and what it answers.

A fake helper stands in for Bluetooth. With the real one the program is tested in
test_appboard_radio.py.
"""

import contextlib
import io
import unittest
from unittest.mock import patch

import chess

from appboard.moves import changed_squares
from appboard.session import AppBoard
from appboard.tryout import Tryout, read_move
from tests.appboard_table import names_of
from tests.test_appboard import FakeHelper, until

START = chess.STARTING_BOARD_FEN


class TestTypedMoves(unittest.TestCase):
    """The moves may be written in many ways."""

    def check(self, fen: str, *moves: tuple[str, str]) -> None:
        """Compare what is read with the moves that are meant, "" for none."""
        board = chess.Board(fen)
        for text, uci in moves:
            with self.subTest(text=text, fen=fen):
                move = read_move(board, text)
                self.assertEqual(move.uci() if move else "", uci)

    def test_english_and_german(self):
        self.check(
            "r3k2r/pPp2ppp/2n2n2/3qp3/1bB5/2N2N2/PPPP1PPP/R1BQK2R w KQkq - 0 1",
            ("O-O", "e1g1"),
            ("0-0", "e1g1"),
            ("o-o", "e1g1"),
            ("00", "e1g1"),
            ("Nxd5", "c3d5"),
            ("Sxd5", "c3d5"),
            ("Lxd5", "c4d5"),
            ("Bxd5", "c4d5"),
            ("bxa8=Q", "b7a8q"),
            ("bxa8=D", "b7a8q"),
            ("bxa8d", "b7a8q"),
            ("bxa8", "b7a8q"),
            ("b8=S+", "b7b8n"),
            ("b7b8t", "b7b8r"),
            ("d2-d4", "d2d4"),
            ("D2D4", "d2d4"),
            ("d2 d4", "d2d4"),
            ("D4", "d2d4"),
            ("d4", "d2d4"),
            ("b7a8", "b7a8q"),
            ("De2", "d1e2"),
            ("Tg1", "h1g1"),
        )
        self.check(
            "r3k2r/pPp2ppp/2n2n2/3qp3/1bB5/2N2N2/PPPP1PPP/R1BQK2R w KQkq - 0 1",
            *((text, "") for text in ("", "x", "e9", "Ke5", "0-0-0", "-", "=", "hello", "+", "ä")),
        )

    def test_small_letters(self):
        """That is quicker to type. What can be a pawn is a pawn."""
        self.check(START + " b KQkq - 0 1", ("sf6", "g8f6"), ("nf6", "g8f6"), ("sb8-c6", "b8c6"), ("Sb8-c6", "b8c6"))
        self.check("4k3/8/8/3p4/2B1P3/8/8/4K3 w - - 0 1", ("lxd5", "c4d5"), ("bxd5", "c4d5"), ("lb3", "c4b3"))
        self.check("4k3/8/8/2pB4/1P6/8/8/4K3 w - - 0 1", ("bxc5", "b4c5"), ("bc4", "d5c4"), ("kd2", "e1d2"))


class ConversationCase(unittest.IsolatedAsyncioTestCase):
    """The program, somebody who types, and an app that lights all differences to its own game."""

    async def asyncSetUp(self):
        self.helper = FakeHelper()
        await self.helper.start()
        self.output = io.StringIO()
        for patcher in (contextlib.redirect_stdout(self.output), patch("appboard.session.HAND_PAUSE", 0.01)):
            patcher.__enter__()
            self.addCleanup(patcher.__exit__, None, None, None)
        self.program = Tryout(german=True)
        self.app_board = self.program.app_board = AppBoard(self.program, self.helper.path)
        await self.app_board.start("chessnut", START)
        await until(lambda: self.helper.requests)
        self.game = chess.Board()  # what the app has

    async def asyncTearDown(self):
        await self.app_board.stop()
        await self.helper.stop()

    async def shows(self, *texts: str) -> None:
        """Wait until these texts stand on the terminal one after the other, and clear it."""
        *before, last = texts
        await until(lambda: last in self.output.getvalue())
        rest = self.output.getvalue()
        for text in texts:
            self.assertIn(text, rest)
            rest = rest.split(text, 1)[1]
        self.output.seek(0)
        self.output.truncate()

    async def app_plays(self, *moves: str) -> None:
        """Moves are made in the app."""
        for uci in moves:
            self.game.push_uci(uci)
            await self.app_looks()

    async def app_looks(self) -> None:
        """The app compares the pieces with its game and sets its lamps."""
        differ = tuple(chess.scan_forward(changed_squares(self.game, self.app_board.reader.pieces)))
        self.helper.light(names_of(differ))
        await until(lambda: self.app_board.lit == differ)


class TestConversation(ConversationCase):
    """What the program answers."""

    async def test_enter_makes_up_for_several_moves(self):
        await self.app_plays("e2e4", "e7e5", "g1f3")
        await self.program.do("")
        await self.program.do("")
        await self.app_looks()
        await self.program.do("")
        await self.shows(
            "Die App zeigt ihren Zug: e2-e4 (e4). Mit Enter wird er auf dem Brett ausgeführt.",
            "Auf dem Brett: e2-e4 (e4)",
            "Die App zeigt ihren Zug: e7-e5 (e5).",
            "Auf dem Brett: e7-e5 (e5)",
            "Die App zeigt ihren Zug: g1-f3 (Sf3).",
            "Auf dem Brett: g1-f3 (Sf3)",
        )
        self.assertEqual(self.app_board.reader.board.fen(), self.game.fen())
        await self.app_looks()
        await self.program.do("")
        await self.shows("Die App hat keinen Zug gezeigt.")

    async def test_enter_waits_for_the_next_move(self):
        """The app is known to be ahead, but it has not shown yet that it still wants the next move."""
        await self.app_plays("e2e4", "e7e5")
        self.helper.light("")
        await until(lambda: not self.app_board.lit)
        await self.program.do("")
        self.assertIsNone(self.app_board.reader.announced)
        with patch("appboard.tryout.NEXT_MOVE_TIME", 0.05):
            await self.program.do("")
        await self.shows("Die App hat keinen Zug gezeigt.")
        typing = self.program.do("")
        await self.app_looks()
        await typing
        self.assertEqual(self.app_board.reader.board.fen(), self.game.fen())

    async def test_an_own_move_while_the_app_waits_for_its_move(self):
        await self.program.do("e4")
        await self.app_plays("e2e4", "b8c6")
        await self.shows("Die App zeigt ihren Zug: b8-c6 (Sc6).")
        for line in ("Sf6", "d4", "d5"):  # another move of Black, one of White, and both say so only once
            await self.program.do(line)
            await self.shows("Die App wartet noch auf ihren Zug b8-c6 (Sc6), Enter führt ihn aus.")
        await self.program.do("d4")
        await self.shows("Die App wartet noch")
        await self.program.do("d4")
        await self.shows("d4 ist hier kein Zug, Schwarz ist dran.")
        self.assertEqual(len(self.app_board.reader.board.move_stack), 1)
        await self.program.do("Sf6")
        await self.program.do("Sf6")
        await self.shows(
            "Die App wartet noch",
            "Auf dem Brett: g8-f6 (Sf6)",
            "Die App wartet aber auf b8-c6 (Sc6). z nimmt den anderen Zug zurück.",
        )
        await self.program.do("z")
        await self.shows("a b c d e f g h", "Die App zeigt ihren Zug: b8-c6 (Sc6).")
        await self.program.do("sb8-c6")  # typing it does the same as Enter
        await self.shows("Auf dem Brett: b8-c6 (Sc6)")
        self.assertEqual(self.app_board.reader.board.fen(), self.game.fen())

    async def take_back(self, line: str) -> None:
        """Two moves are taken back in the app. The program names them, and this line takes them back on the board."""
        for move, uci in (("e4", "e2e4"), ("e5", "e7e5"), ("Sf3", "g1f3"), ("Sc6", "b8c6")):
            await self.program.do(move)
            self.game.push_uci(uci)
        self.game.pop()
        self.game.pop()
        with patch("appboard.moves.SQUARES_AFTER", 0.1):
            await self.app_looks()
            await self.shows(
                "Auf dem Brett stehen Züge, die die App nicht hat: g1-f3 (Sf3), b8-c6 (Sc6). Enter nimmt sie zurück."
            )
        await self.program.do(line)
        await self.shows("a b c d e f g h")
        self.assertEqual(self.app_board.reader.board.fen(), self.game.fen())
        await self.app_plays("d2d4")
        await self.shows("Die App zeigt ihren Zug: d2-d4 (d4).")

    async def test_enter_takes_back_what_the_app_does_not_have(self):
        await self.take_back("")

    async def test_z_takes_back_what_the_app_does_not_have(self):
        await self.take_back("z")

    async def test_enter_tells_what_is_lit(self):
        """If the app has not shown a move. Perhaps it does not have the last one."""
        await self.program.do("e4")
        self.helper.light("e2 e4")
        await until(lambda: self.app_board.lit)
        await self.program.do("")
        await self.shows("Die App hat keinen Zug gezeigt.", "Sie lässt den letzten Zug auf dem Brett leuchten.")
        await self.program.do("z")
        await self.shows("a b c d e f g h")
        self.assertEqual(self.app_board.reader.board, chess.Board())
        self.helper.light("a3 h6")
        await until(lambda: len(self.app_board.lit) == 2 and chess.A3 in self.app_board.lit)
        await self.program.do("")
        await self.shows("Die App hat keinen Zug gezeigt.", "Die App lässt leuchten: a3 h6")

    async def test_an_app_with_another_game(self):
        with patch("appboard.moves.SQUARES_AFTER", 0.1):
            for uci in "e2e4 e7e5 g1f3 b8c6 f1b5 a7a6".split():
                self.game.push_uci(uci)
            await self.app_looks()
            await self.shows("Die App hat eine andere Stellung als das Brett, sie lässt 12 Felder leuchten.")
            self.helper.light("a3 h6")
            await self.shows("Die App lässt leuchten: a3 h6")


if __name__ == "__main__":
    unittest.main()
