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

"""What the pieces on the board show of a move (trainer/brett.py)."""

import itertools
import random
import unittest

import chess

from trainer import brett, lektion, regeln
from trainer.brett import GLEICH, UNKLAR, UNTERWEGS, VERBOTEN, ZUG, Befund, erkenne

from tests.trainer_tisch import bilder, handgriffe


def steine(fen):
    return chess.BaseBoard(fen.split(" ")[0])


def zug(text):
    return chess.Move.from_uci(text)


class ErkenneTest(unittest.TestCase):
    def test_nothing_has_changed(self):
        board = chess.Board("8/8/8/8/8/8/8/R7 w - - 0 1")
        self.assertEqual(erkenne(board, steine("8/8/8/8/8/8/8/R7")), Befund(GLEICH))

    def test_a_move(self):
        board = chess.Board("8/8/8/8/8/8/8/R7 w - - 0 1")
        self.assertEqual(erkenne(board, steine("R7/8/8/8/8/8/8/8")), Befund(ZUG, zug("a1a8")))

    def test_a_lifted_piece_is_on_its_way(self):
        board = chess.Board("8/8/8/8/8/8/8/R7 w - - 0 1")
        self.assertEqual(erkenne(board, steine("8/8/8/8/8/8/8/8")), Befund(UNTERWEGS))

    def test_a_piece_of_the_other_side_may_be_lifted_too(self):
        board = chess.Board("4k3/8/8/8/8/8/8/R3K3 w - - 0 1")
        self.assertEqual(erkenne(board, steine("8/8/8/8/8/8/8/R3K3")), Befund(UNTERWEGS))

    def test_a_move_that_no_rule_allows(self):
        board = chess.Board("8/8/8/8/8/8/8/R7 w - - 0 1")
        self.assertEqual(erkenne(board, steine("8/8/8/8/8/8/1R6/8")), Befund(VERBOTEN, zug("a1b2")))
        board = chess.Board("8/8/8/8/8/8/P7/8 w - - 0 1")
        self.assertEqual(erkenne(board, steine("8/8/8/P7/8/8/8/8")), Befund(VERBOTEN, zug("a2a5")))

    def test_a_piece_on_the_square_of_one_of_its_own(self):
        board = chess.Board("8/8/8/8/8/8/8/RN6 w - - 0 1")
        self.assertEqual(erkenne(board, steine("8/8/8/8/8/8/8/1R6")), Befund(VERBOTEN, zug("a1b1")))

    def test_a_piece_of_the_side_that_is_not_to_move(self):
        board = chess.Board("r7/8/8/8/8/8/8/R7 w - - 0 1")
        befund = erkenne(board, steine("8/r7/8/8/8/8/8/R7"))
        self.assertEqual(befund, Befund(VERBOTEN, zug("a8a7")))
        self.assertEqual(regeln.pruefe_zug(board, befund.zug).grund, "falsche_farbe")

    def test_castling_waits_for_the_rook(self):
        board = chess.Board("4k3/8/8/8/8/8/8/4K2R w K - 0 1")
        self.assertEqual(erkenne(board, steine("4k3/8/8/8/8/8/8/6KR")), Befund(UNTERWEGS, hinweis="turm_fehlt"))
        self.assertEqual(erkenne(board, steine("4k3/8/8/8/8/8/8/6K1")), Befund(UNTERWEGS))  # the rook is in the hand
        self.assertEqual(erkenne(board, steine("4k3/8/8/8/8/8/8/5RK1")), Befund(ZUG, zug("e1g1")))

    def test_the_rook_alone_is_a_rook_move(self):
        board = chess.Board("4k3/8/8/8/8/8/8/4K2R w K - 0 1")
        self.assertEqual(erkenne(board, steine("4k3/8/8/8/8/8/8/4KR2")), Befund(ZUG, zug("h1f1")))

    def test_a_king_that_may_not_castle_has_made_a_wrong_move(self):
        board = chess.Board("4k3/8/8/8/8/8/8/4K2R w - - 0 1")
        self.assertEqual(erkenne(board, steine("4k3/8/8/8/8/8/8/6KR")), Befund(VERBOTEN, zug("e1g1")))

    def test_en_passant_waits_for_the_captured_pawn(self):
        board = chess.Board("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1")
        self.assertEqual(erkenne(board, steine("4k3/8/3P4/3p4/8/8/8/4K3")), Befund(UNTERWEGS, hinweis="bauer_wegnehmen"))
        self.assertEqual(erkenne(board, steine("4k3/8/3P4/8/8/8/8/4K3")), Befund(ZUG, zug("e5d6")))

    def test_without_the_right_it_is_a_wrong_move(self):
        board = chess.Board("4k3/8/8/3pP3/8/8/8/4K3 w - - 0 1")
        self.assertEqual(erkenne(board, steine("4k3/8/3P4/3p4/8/8/8/4K3")), Befund(VERBOTEN, zug("e5d6")))

    def test_a_pawn_on_the_last_row_waits_for_its_piece(self):
        board = chess.Board("8/P7/8/8/8/8/8/8 w - - 0 1")
        self.assertEqual(erkenne(board, steine("P7/8/8/8/8/8/8/8")), Befund(UNTERWEGS, hinweis="umwandeln"))
        self.assertEqual(erkenne(board, steine("N7/8/8/8/8/8/8/8")), Befund(ZUG, zug("a7a8n")))
        self.assertEqual(erkenne(board, steine("Q7/8/8/8/8/8/8/8")), Befund(ZUG, zug("a7a8q")))

    def test_a_pawn_cannot_become_a_king_or_a_piece_of_the_other_side(self):
        board = chess.Board("8/P7/8/8/8/8/8/8 w - - 0 1")
        self.assertEqual(erkenne(board, steine("K7/8/8/8/8/8/8/8")).art, UNKLAR)
        self.assertEqual(erkenne(board, steine("q7/8/8/8/8/8/8/8")).art, UNKLAR)

    def test_a_piece_that_took_two_steps_at_once_is_judged_as_one_move(self):
        board = chess.Board("8/8/8/8/8/8/8/N7 w - - 0 1")
        self.assertEqual(erkenne(board, steine("8/8/8/3N4/8/8/8/8")), Befund(VERBOTEN, zug("a1d5")))

    def test_too_much_has_changed(self):
        board = chess.Board("4k3/8/8/8/8/8/8/R3K2R w - - 0 1")
        for anders in (
            "8/8/8/8/8/8/8/8",  # everything is gone
            "4k3/8/8/8/8/8/8/1R2K1R1",  # two pieces stand elsewhere
            "4k3/8/8/8/8/8/Q7/R3K2R",  # a piece too many
            "4k3/8/8/8/8/8/8/N3K2R",  # another piece on the square
        ):
            self.assertEqual(erkenne(board, steine(anders)), Befund(UNKLAR), anders)

    def test_a_capture_in_every_order(self):
        board = chess.Board("4k3/8/8/8/8/8/p7/R3K3 w - - 0 1")
        for weg in handgriffe(board, zug("a1a2")):
            gesehen = [erkenne(board, bild) for bild in bilder(board, weg)]
            self.assertEqual(gesehen[-1], Befund(ZUG, zug("a1a2")))
            self.assertEqual({befund.art for befund in gesehen[:-1]}, {UNTERWEGS})

    def test_turned_round(self):
        gesehen = brett.gedreht(steine("8/8/8/8/8/8/8/R6k"))
        self.assertEqual(gesehen.board_fen(), "k6R/8/8/8/8/8/8/8")
        self.assertTrue(brett.gleich(brett.gedreht(gesehen), steine("8/8/8/8/8/8/8/R6k")))
        self.assertFalse(brett.gleich(gesehen, steine("8/8/8/8/8/8/8/R6k")))


class JederZugTest(unittest.TestCase):
    """Whatever way the hand takes to an allowed move: on the way nothing is called wrong, at the end it is the move."""

    def pruefe(self, board):
        erlaubt = regeln.erlaubte_zuege(board)
        ziele = {}
        for move in erlaubt:
            danach = board.copy(stack=False)
            danach.push(move)
            ziele[danach.board_fen()] = move
        for move in erlaubt:
            for weg in handgriffe(board, move):
                gesehen = list(bilder(board, weg))
                for bild in gesehen[:-1]:
                    befund = erkenne(board, bild)
                    if bild.board_fen() in ziele:  # the way leads over another whole move: a rook that stops, a pawn's first step
                        self.assertEqual(befund, Befund(ZUG, ziele[bild.board_fen()]))
                    else:
                        self.assertEqual(befund.art, UNTERWEGS, f"{board.fen()} {move.uci()} {bild.board_fen()}")
                self.assertEqual(erkenne(board, gesehen[-1]), Befund(ZUG, move), f"{board.fen()} {move.uci()}")

    def test_in_the_positions_of_the_lessons(self):
        lektionen, fehler = lektion.lade_ordner()
        self.assertEqual(fehler, [])
        anzahl = 0
        for eine in lektionen:
            for aufgabe in eine.aufgaben:
                self.pruefe(aufgabe.brett())
                anzahl += 1
        self.assertGreaterEqual(anzahl, 59)

    def test_in_positions_with_all_kinds_of_moves(self):
        for fen in (
            "r3k2r/pppq1ppp/2n2n2/3pp3/3PP3/2N2N2/PPPQ1PPP/R3K2R w KQkq - 0 1",
            "r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1",
            "4k3/1P4P1/8/2pP4/8/8/1p6/R3K1N1 w Q c6 0 1",
            "n1n1k3/1P6/8/8/8/8/6p1/4K2R b - - 0 1",
            "8/8/8/8/8/8/8/R7 w - - 0 1",  # lessons know positions without kings
            "8/2p5/8/8/8/5N2/8/8 w - - 0 1",
        ):
            self.pruefe(chess.Board(fen))

    def test_in_random_games(self):
        rng = random.Random(7)
        for _ in range(12):
            board = chess.Board()
            for _ in range(60):
                zuege = regeln.erlaubte_zuege(board)
                if not zuege:
                    break
                if rng.random() < 0.15:
                    self.pruefe(board)
                board.push(rng.choice(zuege))

    def test_the_way_back_is_a_way_too(self):
        """A move that did not count is taken back: seen from the position before, the pieces are on their way."""
        board = chess.Board("4k3/8/8/8/8/8/p7/R3K3 w - - 0 1")
        nachher = chess.BaseBoard("4k3/8/8/8/8/8/R7/4K3")
        nachher.remove_piece_at(chess.A2)  # the rook is lifted again
        self.assertEqual(erkenne(board, nachher).art, UNTERWEGS)
        nachher.set_piece_at(chess.A1, chess.Piece(chess.ROOK, chess.WHITE))  # and stands at home; the pawn is still missing
        self.assertEqual(erkenne(board, nachher).art, UNTERWEGS)
        nachher.set_piece_at(chess.A2, chess.Piece(chess.PAWN, chess.BLACK))
        self.assertEqual(erkenne(board, nachher).art, GLEICH)


class OrdnungTest(unittest.TestCase):
    def test_the_ways_of_the_test_are_all_different_orders(self):
        board = chess.Board("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1")
        wege = handgriffe(board, zug("e5d6"))
        self.assertEqual(len(wege), 3)  # the captured pawn leaves first, in between or last
        self.assertEqual(len({tuple(weg) for weg in wege}), 3)
        board = chess.Board("1n2k3/P7/8/8/8/8/8/4K3 w - - 0 1")
        self.assertEqual(len(handgriffe(board, zug("a7b8q"))), 4)
        self.assertEqual(len(list(itertools.chain(*handgriffe(chess.Board("4k3/8/8/8/8/8/8/4K2R w K - 0 1"), zug("e1g1"))))), 12)


if __name__ == "__main__":
    unittest.main()
