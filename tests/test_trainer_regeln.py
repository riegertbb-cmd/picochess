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

"""Tests of the rules of the trainer (``trainer/regeln.py``)."""

import ast
import random
import sys
import unittest
from pathlib import Path

import chess

from tests.trainer_referenz import Stellung
from trainer import regeln
from trainer.regeln import Alleingang, Urteil, pruefe_zug

ROOT = Path(__file__).resolve().parent.parent


def brett(fen):
    return chess.Board(fen)


def zug(wort):
    return chess.Move.from_uci(wort)


def referenz(board):
    """Return the position for the second implementation."""
    return Stellung.aus_fen(board.fen(en_passant="fen"))


def felder(*namen):
    return tuple(chess.parse_square(name) for name in namen)


def zufallsstellung(rng):
    """Return a position with few pieces, often without one king or both."""
    board = chess.Board(None)
    plaetze = rng.sample(range(64), rng.randint(1, 9))
    steine = []
    if rng.random() < 0.6:
        steine.append(chess.Piece(chess.KING, chess.WHITE))
    if rng.random() < 0.6:
        steine.append(chess.Piece(chess.KING, chess.BLACK))
    while len(steine) < len(plaetze):
        steine.append(chess.Piece(rng.choice([1, 1, 2, 3, 4, 4, 5]), rng.random() < 0.5))
    rng.shuffle(steine)
    for platz, stein in zip(plaetze, steine):
        board.set_piece_at(platz, stein)
    board.turn = rng.random() < 0.5
    if rng.random() < 0.3:
        for farbe, heimat, ecken in ((chess.WHITE, chess.E1, (chess.H1, chess.A1)), (chess.BLACK, chess.E8, (chess.H8, chess.A8))):
            koenig = board.king(farbe)
            if koenig is not None and rng.random() < 0.7:
                board.remove_piece_at(koenig)
                board.set_piece_at(heimat, chess.Piece(chess.KING, farbe))
                for ecke in ecken:
                    if rng.random() < 0.7:
                        board.set_piece_at(ecke, chess.Piece(chess.ROOK, farbe))
                        if rng.random() < 0.8:
                            board.castling_rights |= chess.BB_SQUARES[ecke]
    if rng.random() < 0.3:
        reihe = 4 if board.turn else 3
        bauern = [feld for feld in chess.SQUARES if chess.square_rank(feld) == reihe and board.piece_at(feld) == chess.Piece(chess.PAWN, not board.turn)]
        if bauern:
            board.ep_square = rng.choice(bauern) + (8 if board.turn else -8)
    return board


def kandidaten(board, rng, anzahl):
    """Return moves to be judged: mostly of own pieces, with and without the piece a pawn becomes."""
    eigene = [feld for feld in chess.SQUARES if board.color_at(feld) == board.turn]
    for _ in range(anzahl):
        von = rng.choice(eigene) if eigene and rng.random() < 0.85 else rng.randrange(64)
        nach = rng.randrange(64)
        if von == nach:
            continue
        figur = None
        if regeln.braucht_umwandlung(board, von, nach):
            figur = rng.choice([chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, None])
        yield chess.Move(von, nach, figur)


class VergleichTest(unittest.TestCase):
    """The trainer and the second implementation agree on what is allowed, and every reason given is true."""

    def setUp(self):
        self.gruende = set()

    def vergleiche(self, board, rng, anzahl):
        stellung = referenz(board)
        erlaubt = stellung.zuege()
        self.assertEqual(erlaubt, {z.uci() for z in regeln.erlaubte_zuege(board)}, board.fen(en_passant="fen"))
        for kandidat in kandidaten(board, rng, anzahl):
            wo = f"{kandidat.uci()} in {board.fen(en_passant='fen')}"
            urteil = pruefe_zug(board, kandidat)
            self.assertEqual(kandidat.uci() in erlaubt, urteil.erlaubt, wo)
            if urteil.erlaubt:
                self.assertEqual(Urteil(True), urteil, wo)
            elif urteil.hinweis is not None:
                self.assertEqual("umwandlung_fehlt", urteil.hinweis, wo)
                self.assertIsNone(urteil.grund, wo)
                self.assertIn(kandidat.uci() + "q", erlaubt, wo)
            else:
                self.assertIn(urteil.grund, regeln.GRUENDE, wo)
                self.assertTrue(stellung.grund_stimmt(kandidat.uci(), urteil.grund), f"{urteil.grund}: {wo}")
                self.gruende.add(urteil.grund)

    def test_games_from_the_starting_position(self):
        rng = random.Random(20261225)
        for _ in range(8):
            board = chess.Board()
            for _ in range(70):
                zuege = regeln.erlaubte_zuege(board)
                if not zuege:
                    break
                self.vergleiche(board, rng, 60)
                board.push(rng.choice(zuege))
        for grund in ("rochade_recht_weg", "rochade_versperrt", "weg_versperrt", "bauer_blockiert", "koenig_im_schach", "gefesselt"):
            self.assertIn(grund, self.gruende)

    def test_positions_with_few_pieces_and_without_kings(self):
        rng = random.Random(7)
        ohne_koenig = 0
        geprueft = 0
        while geprueft < 500:
            board = zufallsstellung(rng)
            if regeln.pruefe_stellung(board):
                continue
            geprueft += 1
            ohne_koenig += board.king(board.turn) is None
            self.vergleiche(board, rng, 40)
        self.assertGreater(ohne_koenig, 100)
        for grund in ("kein_stein", "falsche_farbe", "zielfeld_eigen", "gangart", "koenig_ins_schach", "bauer_nichts_zu_schlagen"):
            self.assertIn(grund, self.gruende)

    def test_one_piece_alone_and_kings_that_could_be_captured(self):
        rng = random.Random(11)
        gaenge = 0
        while gaenge < 150:
            board = zufallsstellung(rng)
            eigene = [feld for feld in chess.SQUARES if board.color_at(feld) == board.turn]
            if regeln.pruefe_stellung(board) or not eigene:
                continue
            gaenge += 1
            lage = Alleingang(board, rng.choice(eigene))
            for gezogen in range(6):
                self.assertEqual(lage.farbe, lage.board.turn)
                if gezogen:
                    self.assertIsNone(lage.board.ep_square)
                self.vergleiche(lage.board, rng, 25)
                stellung = referenz(lage.board)
                eigene_zuege = {z for z in stellung.zuege() if z[:2] == chess.square_name(lage.figur)}
                self.assertEqual(eigene_zuege, {z.uci() for z in lage.zuege()})
                if not eigene_zuege:
                    break
                lage.ziehe(zug(rng.choice(sorted(eigene_zuege))))
                koenig = lage.board.king(lage.farbe)
                self.assertFalse(koenig is not None and lage.board.is_attacked_by(not lage.farbe, koenig))
        self.assertIn("koenig_schlagen", self.gruende)

    def test_en_passant_beside_the_king(self):
        rng = random.Random(3)
        gefunden = 0
        for _ in range(4000):
            board = chess.Board(None)
            weiss = rng.random() < 0.5
            reihe = 4 if weiss else 3
            linie = rng.randrange(7)
            links_schlaegt = rng.random() < 0.5
            eigener, fremder = (linie, linie + 1) if links_schlaegt else (linie + 1, linie)
            board.set_piece_at(chess.square(eigener, reihe), chess.Piece(chess.PAWN, weiss))
            board.set_piece_at(chess.square(fremder, reihe), chess.Piece(chess.PAWN, not weiss))
            frei = [feld for feld in chess.SQUARES if board.piece_at(feld) is None]
            koenig, angreifer, dritter = rng.sample(frei, 3)
            board.set_piece_at(koenig, chess.Piece(chess.KING, weiss))
            board.set_piece_at(angreifer, chess.Piece(rng.choice([chess.ROOK, chess.BISHOP, chess.QUEEN]), not weiss))
            if rng.random() < 0.5:
                board.set_piece_at(dritter, chess.Piece(rng.choice([chess.ROOK, chess.KNIGHT, chess.BISHOP]), not weiss))
            board.turn = weiss
            board.ep_square = chess.square(fremder, reihe + (1 if weiss else -1))
            if regeln.pruefe_stellung(board):
                continue
            schlag = chess.Move(chess.square(eigener, reihe), board.ep_square)
            urteil = pruefe_zug(board, schlag)
            stellung = referenz(board)
            self.assertEqual(schlag.uci() in stellung.zuege(), urteil.erlaubt, board.fen(en_passant="fen"))
            if not urteil.erlaubt:
                self.assertTrue(stellung.grund_stimmt(schlag.uci(), urteil.grund), f"{urteil.grund}: {board.fen(en_passant='fen')}")
                self.gruende.add(urteil.grund)
                gefunden += urteil.grund == "enpassant_deckt_koenig_auf"
        self.assertGreater(gefunden, 20)
        self.assertLessEqual({"enpassant_deckt_koenig_auf", "koenig_im_schach"}, self.gruende)


#: position, move, reason, marked square, squares of the pieces that cause it
FAELLE = (
    ("8/8/8/8/4R3/8/8/8 w - - 0 1", "a1a2", "kein_stein", "a1", ()),
    ("8/8/8/8/4R3/8/4p3/8 w - - 0 1", "e2e1q", "falsche_farbe", "e2", ()),
    # castling: each reason, and their order
    ("4k3/8/8/8/8/8/8/4K2R w - - 0 1", "e1g1", "rochade_recht_weg", None, ()),
    # two squares to the side without an own rook in that corner are no castling at all
    ("4k3/8/8/8/8/8/8/4K3 w - - 0 1", "e1c1", "gangart", None, ()),
    ("4k3/8/8/8/8/8/8/4K3 w - - 0 1", "e1g1", "gangart", None, ()),
    ("4k3/8/8/8/8/8/8/R3K2r w Q - 0 1", "e1g1", "gangart", None, ()),
    ("4k3/8/8/8/8/8/8/4K1R1 w - - 0 1", "e1g1", "gangart", None, ()),
    ("4k3/8/8/8/8/8/8/R3K3 b - - 0 1", "e8c8", "gangart", None, ()),
    ("r3k3/8/8/8/8/8/8/4K3 b - - 0 1", "e8c8", "rochade_recht_weg", None, ()),
    ("4k3/8/8/8/8/8/8/R3K2R w K - 0 1", "e1c1", "rochade_recht_weg", None, ()),
    ("r1n1k2r/1p3ppp/p1p5/8/8/B3n2P/P5P1/R3K2R b KQkq - 0 1", "e8c8", "rochade_versperrt", "c8", ("c8",)),
    ("4k3/8/8/8/8/8/8/RN1qK3 w Q - 0 1", "e1c1", "rochade_versperrt", "d1", ("b1", "d1")),
    ("4k3/8/8/8/8/8/8/R2rK3 w Q - 0 1", "e1c1", "rochade_versperrt", "d1", ("d1",)),
    ("k3r3/8/8/8/8/8/8/4K2R w K - 0 1", "e1g1", "rochade_im_schach", "e1", ("e8",)),
    ("r1N1k2r/1p3ppp/p1p5/8/8/B3n2P/P5P1/R3K2R w KQkq - 0 1", "e1g1", "rochade_durch_schach", "f1", ("e3",)),
    ("r1N1k2r/1p3ppp/p1p5/8/8/B3n2P/P5P1/R3K2R w KQkq - 0 1", "e1c1", "rochade_durch_schach", "d1", ("e3",)),
    ("r1N1k2r/1p3ppp/p1p5/8/8/B3n2P/P5P1/R3K2R b KQkq - 0 1", "e8g8", "rochade_durch_schach", "f8", ("a3",)),
    ("4k3/8/1b6/8/8/8/8/4K2R w K - 0 1", "e1g1", "rochade_ins_schach", "g1", ("b6",)),
    ("4k3/8/8/8/8/5b2/8/R3K3 w Q - 0 1", "e1c1", "rochade_durch_schach", "d1", ("f3",)),
    ("2r1k3/8/8/8/8/8/8/R3K3 w Q - 0 1", "e1c1", "rochade_ins_schach", "c1", ("c8",)),
    # an own piece on the target square; a king that goes one square is no castling
    ("8/8/8/8/4R3/8/4P3/8 w - - 0 1", "e4e2", "zielfeld_eigen", "e2", ()),
    ("4k3/8/8/8/8/8/8/4K2R w K - 0 1", "e1h1", "zielfeld_eigen", "h1", ()),
    ("8/8/8/8/8/4N3/4P3/8 w - - 0 1", "e2e3", "zielfeld_eigen", "e3", ()),
    # pawns
    ("8/8/8/3pP3/8/8/8/8 w - - 0 1", "e5d6", "enpassant_nicht_sofort", "d5", ()),
    ("8/8/8/8/2Pp4/8/8/8 b - - 0 1", "d4c3", "enpassant_nicht_sofort", "c4", ()),
    ("8/8/8/3pPp2/8/8/8/8 w - f6 0 1", "e5d6", "enpassant_nicht_sofort", "d5", ()),
    ("4k3/8/8/K2pP2r/8/8/8/8 w - d6 0 1", "e5d6", "enpassant_deckt_koenig_auf", "a5", ("h5",)),
    ("8/8/8/8/1k1pP2R/8/8/4K3 b - e3 0 1", "d4e3", "enpassant_deckt_koenig_auf", "b4", ("h4",)),
    ("8/8/8/8/8/4p3/4P3/8 w - - 0 1", "e2e3", "bauer_schlaegt_schraeg", "e3", ()),
    ("8/8/8/8/4p3/8/4P3/8 w - - 0 1", "e2e4", "bauer_schlaegt_schraeg", "e4", ()),
    ("8/4P3/8/8/8/8/8/8 w - - 0 1", "e7f8q", "bauer_nichts_zu_schlagen", "f8", ()),
    ("8/8/8/8/3p4/8/4P3/8 w - - 0 1", "e2d3", "bauer_nichts_zu_schlagen", "d3", ()),
    ("8/8/8/2pP4/8/8/8/8 w - - 0 1", "d5e6", "bauer_nichts_zu_schlagen", "e6", ()),
    ("8/8/8/8/8/4n3/4P3/8 w - - 0 1", "e2e4", "bauer_blockiert", "e3", ()),
    ("8/4p3/4P3/8/8/8/8/8 b - - 0 1", "e7e5", "bauer_blockiert", "e6", ()),
    ("8/8/8/8/8/4P3/8/8 w - - 0 1", "e3e5", "gangart", None, ()),
    ("8/8/8/8/8/4P3/8/8 w - - 0 1", "e3e2", "gangart", None, ()),
    ("8/8/8/8/8/4P3/8/8 w - - 0 1", "e3f3", "gangart", None, ()),
    # the other pieces
    ("8/8/8/8/4R3/8/8/8 w - - 0 1", "e4f5", "gangart", None, ()),
    ("8/8/8/8/4N3/8/8/8 w - - 0 1", "e4e6", "gangart", None, ()),
    ("8/8/8/8/4B3/8/8/8 w - - 0 1", "e4e5", "gangart", None, ()),
    ("8/8/8/8/4Q3/8/8/8 w - - 0 1", "e4f6", "gangart", None, ()),
    ("8/8/8/8/4K3/8/8/8 w - - 0 1", "e4g4", "gangart", None, ()),
    ("4k3/8/8/8/8/8/8/3K3R w - - 0 1", "d1f1", "gangart", None, ()),
    ("8/3n4/8/8/3R1P1b/8/8/8 w - - 0 1", "d4h4", "weg_versperrt", "f4", ()),
    ("8/8/8/8/3R1p1b/8/8/8 w - - 0 1", "d4h4", "weg_versperrt", "f4", ()),
    ("8/8/6p1/5P2/8/3B4/8/8 w - - 0 1", "d3h7", "weg_versperrt", "f5", ()),
    ("8/8/8/8/Q1pP3r/8/8/8 w - - 0 1", "a4h4", "weg_versperrt", "c4", ()),
    # kings
    ("8/8/8/8/4R2k/8/8/8 w - - 0 1", "e4h4", "koenig_schlagen", "h4", ()),
    ("7k/8/8/8/8/8/8/R3K3 w - - 0 1", "a1a8", None, None, ()),
    ("k7/8/8/8/2b5/8/4r3/4K3 w - - 0 1", "e1e2", "koenig_ins_schach", "e2", ("c4",)),
    ("k3r3/8/8/8/8/8/8/4K3 w - - 0 1", "e1e2", "koenig_ins_schach", "e2", ("e8",)),
    ("8/8/8/8/8/2k5/8/K7 w - - 0 1", "a1b2", "koenig_ins_schach", "b2", ("c3",)),
    ("8/8/5K2/2B5/2R1kp2/n7/8/1Q6 b - - 1 1", "a3b1", "doppelschach", "e4", ("b1", "c4")),
    ("4r2k/8/8/8/8/8/R7/4K3 w - - 0 1", "a2a8", "koenig_im_schach", "e1", ("e8",)),
    ("4r2k/8/8/8/8/8/3P4/4K3 w - - 0 1", "d2d4", "koenig_im_schach", "e1", ("e8",)),
    ("4r2k/8/8/8/8/8/4R3/4K3 w - - 0 1", "e2a2", "gefesselt", "e1", ("e8",)),
    ("7k/8/8/8/1b6/8/3N4/4K3 w - - 0 1", "d2f3", "gefesselt", "e1", ("b4",)),
    # in check by the knight; the rook that could capture it is pinned by the bishop
    ("7k/8/8/8/1b6/5n2/3R4/4K3 w - - 0 1", "d2d3", "koenig_im_schach", "e1", ("f3",)),
    ("7k/8/8/8/8/3n4/3R4/4K3 w - - 0 1", "d2d3", None, None, ()),
    ("7k/8/8/8/1b6/3n4/3R4/4K3 w - - 0 1", "d2d3", "gefesselt", "e1", ("b4",)),
)


class GruendeTest(unittest.TestCase):
    """Each reason, shown in positions where it is the one to give."""

    def test_reasons_and_their_squares(self):
        for fen, wort, grund, feld, ursachen in FAELLE:
            with self.subTest(fen=fen, zug=wort):
                board = brett(fen)
                self.assertEqual([], regeln.pruefe_stellung(board) if grund != "koenig_schlagen" else [])
                urteil = pruefe_zug(board, zug(wort))
                if grund is None:
                    self.assertEqual(Urteil(True), urteil)
                    continue
                erwartet = Urteil(False, grund, None, None if feld is None else chess.parse_square(feld), felder(*ursachen))
                self.assertEqual(erwartet, urteil)
                self.assertTrue(referenz(board).grund_stimmt(wort, grund))

    def test_every_reason_has_a_position(self):
        self.assertEqual(set(regeln.GRUENDE), {fall[2] for fall in FAELLE if fall[2]})
        self.assertEqual(20, len(set(regeln.GRUENDE)))

    def test_a_judgement_does_not_change_the_board(self):
        for fen, wort, _grund, _feld, _ursachen in FAELLE:
            board = brett(fen)
            vorher = (board.fen(en_passant="fen"), len(board.move_stack))
            pruefe_zug(board, zug(wort))
            self.assertEqual(vorher, (board.fen(en_passant="fen"), len(board.move_stack)))

    def test_a_pawn_on_its_way_to_the_last_row(self):
        board = brett("3n4/4P3/8/8/8/8/8/8 w - - 0 1")
        for wort in ("e7e8", "e7d8"):
            self.assertEqual(Urteil(False, hinweis="umwandlung_fehlt", feld=chess.parse_square(wort[2:])), pruefe_zug(board, zug(wort)))
            self.assertTrue(regeln.braucht_umwandlung(board, *felder(wort[:2], wort[2:])))
            for figur in "qrbn":
                self.assertTrue(pruefe_zug(board, zug(wort + figur)).erlaubt)
        # a move that is forbidden anyway gets its reason, with or without the piece
        self.assertEqual("bauer_nichts_zu_schlagen", pruefe_zug(board, zug("e7f8")).grund)
        self.assertEqual("bauer_nichts_zu_schlagen", pruefe_zug(board, zug("e7f8n")).grund)
        versperrt = brett("4n3/4P3/8/8/8/8/8/8 w - - 0 1")
        self.assertEqual("bauer_schlaegt_schraeg", pruefe_zug(versperrt, zug("e7e8")).grund)
        self.assertFalse(regeln.braucht_umwandlung(board, *felder("d8", "d1")))
        self.assertFalse(regeln.braucht_umwandlung(board, *felder("e7", "e6")))
        self.assertFalse(regeln.braucht_umwandlung(board, *felder("a1", "a8")))
        schwarz = brett("8/8/8/8/8/8/4p3/8 b - - 0 1")
        self.assertTrue(regeln.braucht_umwandlung(schwarz, *felder("e2", "e1")))
        self.assertEqual("umwandlung_fehlt", pruefe_zug(schwarz, zug("e2e1")).hinweis)
        nicht_am_zug = brett("8/8/8/8/8/8/4p3/8 w - - 0 1")
        self.assertFalse(regeln.braucht_umwandlung(nicht_am_zug, *felder("e2", "e1")))
        self.assertEqual(Urteil(False, "falsche_farbe", feld=chess.E2), pruefe_zug(nicht_am_zug, zug("e2e1")))

    def test_an_en_passant_square_on_the_wrong_row_gives_no_capture(self):
        for fen, wort in (("8/8/8/8/8/8/1P6/8 w - a3 0 1", "b2a3"), ("8/1p6/8/8/8/8/8/8 b - a6 0 1", "b7a6"), ("8/8/8/8/1P6/8/8/8 w - a5 0 1", "b4a5")):
            self.assertEqual(Urteil(False, "bauer_nichts_zu_schlagen", feld=chess.parse_square(wort[2:])), pruefe_zug(brett(fen), zug(wort)))

    def test_what_is_no_move_at_all(self):
        board = brett("3n4/4P3/8/8/8/8/R7/8 w - - 0 1")
        keine_zuege = (
            chess.Move(chess.A2, chess.A8, chess.QUEEN),
            chess.Move(chess.A2, chess.A3, chess.QUEEN),
            chess.Move(chess.E7, chess.E6, chess.QUEEN),
            chess.Move(chess.E7, chess.E8, chess.KING),
            chess.Move(chess.E7, chess.E8, chess.PAWN),
            chess.Move(chess.A2, chess.A3, drop=chess.QUEEN),
            chess.Move(chess.A2, 64),
            chess.Move(-1, chess.A2),
        )
        for nummer, kein_zug in enumerate(keine_zuege):
            with self.subTest(nummer=nummer):
                with self.assertRaises(ValueError):
                    pruefe_zug(board, kein_zug)
        self.assertEqual("gangart", pruefe_zug(board, chess.Move(chess.A2, chess.A2)).grund)
        self.assertEqual("kein_stein", pruefe_zug(board, chess.Move(chess.H1, chess.H1)).grund)

    def test_a_square_tapped_twice_is_a_move_like_any_other(self):
        # python-chess writes its null move as a1 to a1; for the trainer a1 is a square like the others
        self.assertEqual(chess.Move.null(), chess.Move(chess.A1, chess.A1))
        ecke = brett("r6k/8/8/8/8/8/8/R3K3 w Q - 0 1")
        self.assertEqual(Urteil(False, "gangart"), pruefe_zug(ecke, chess.Move(chess.A1, chess.A1)))
        self.assertEqual(Urteil(False, "gangart"), pruefe_zug(ecke, chess.Move(chess.E1, chess.E1)))
        self.assertEqual(Urteil(False, "falsche_farbe", feld=chess.A8), pruefe_zug(ecke, chess.Move(chess.A8, chess.A8)))
        self.assertEqual(Urteil(False, "kein_stein", feld=chess.A1), pruefe_zug(brett("8/8/8/8/8/8/8/1R6 w - - 0 1"), chess.Move.null()))
        lage = Alleingang(brett("8/8/8/8/8/8/8/RN6 w - - 0 1"), chess.B1)
        self.assertEqual(Urteil(False, hinweis="falsche_figur", feld=chess.A1), lage.pruefe(chess.Move.null()))
        with self.assertRaises(ValueError):
            pruefe_zug(ecke, chess.Move(chess.A1, chess.A1, chess.QUEEN))


class PythonChessTest(unittest.TestCase):
    """What the trainer relies on in python-chess, and what it corrects."""

    def test_without_kings_every_move_of_a_piece_is_legal(self):
        board = brett("8/8/3p2p1/8/8/8/8/3R4 w - - 0 1")
        self.assertEqual(list(board.pseudo_legal_moves), list(board.legal_moves))
        self.assertFalse(board.is_valid())
        self.assertEqual(chess.STATUS_NO_WHITE_KING | chess.STATUS_NO_BLACK_KING, board.status())
        self.assertFalse(board.is_check())
        self.assertEqual([], regeln.pruefe_stellung(board))

    def test_the_capture_of_a_king_is_legal_for_python_chess_only(self):
        board = brett("8/8/8/8/4R2k/8/8/8 w - - 0 1")
        schlag = zug("e4h4")
        self.assertIn(schlag, board.legal_moves)
        self.assertNotIn(schlag, regeln.erlaubte_zuege(board))
        self.assertEqual(13, len(regeln.erlaubte_zuege(board)))

    def test_king_takes_own_rook_is_castling_for_python_chess_only(self):
        board = brett("4k3/8/8/8/8/8/8/4K2R w K - 0 1")
        self.assertTrue(board.is_legal(zug("e1h1")))
        self.assertFalse(pruefe_zug(board, zug("e1h1")).erlaubt)
        self.assertTrue(pruefe_zug(board, zug("e1g1")).erlaubt)

    def test_a_fen_written_by_python_chess_loses_an_en_passant_square(self):
        board = brett("4k3/8/8/K2pP2r/8/8/8/8 w - d6 0 1")
        self.assertEqual(chess.D6, board.ep_square)
        self.assertEqual(chess.D6, board.copy(stack=False).ep_square)
        self.assertNotIn("d6", board.fen())
        self.assertEqual("enpassant_nicht_sofort", pruefe_zug(chess.Board(board.fen()), zug("e5d6")).grund)
        self.assertEqual("enpassant_deckt_koenig_auf", pruefe_zug(board, zug("e5d6")).grund)


class StellungTest(unittest.TestCase):
    def test_positions_that_can_be_used(self):
        for fen in (
            "8/8/8/8/4R3/8/8/8 w - - 0 1",
            "8/8/8/8/4R3/8/8/8 b - - 0 1",
            "k3r3/8/8/8/8/8/8/4K3 w - - 0 1",
            "8/8/5K2/2B5/4kp2/n7/4R3/1Q6 b - - 1 1",
            "8/8/8/3pP3/8/8/8/8 w - d6 0 1",
            "4k3/8/8/8/8/8/8/4K2R w K - 0 1",
            chess.STARTING_FEN,
        ):
            self.assertEqual([], regeln.pruefe_stellung(brett(fen)), fen)

    def test_positions_that_cannot(self):
        for fen, wort in (
            ("8/8/8/8/8/8/8/8 w - - 0 1", "leer"),
            ("8/8/8/8/8/8/8/K1K5 w - - 0 1", "mehr als einen König"),
            ("k1k5/8/8/8/8/8/8/K1K5 w - - 0 1", "mehr als einen König"),
            ("P7/8/8/8/8/8/8/8 w - - 0 1", "ersten oder letzten Reihe"),
            ("8/8/8/8/8/8/8/p7 w - - 0 1", "ersten oder letzten Reihe"),
            ("8/8/8/8/8/8/8/4K2R w Q - 0 1", "Rochaderecht"),
            ("8/8/8/8/8/8/8/7R w K - 0 1", "Rochaderecht"),
            ("8/8/8/4P3/8/8/8/8 w - d6 0 1", "En-passant-Feld"),
            ("8/8/8/3pP3/8/8/8/8 b - d6 0 1", "En-passant-Feld"),
            ("8/8/8/8/4R2k/8/8/8 w - - 0 1", "nicht am Zug"),
            ("8/8/8/8/8/8/PPPPPPPP/PPPPPPPP w - - 0 1", "8 Bauern"),
            ("8/8/8/1q6/4q3/8/8/1K5q w - - 0 1", "Mehr als zwei"),
            ("8/8/8/8/8/8/8/r3K2r w - - 0 1", "kann in keiner Partie entstehen"),
        ):
            meldungen = regeln.pruefe_stellung(brett(fen))
            self.assertTrue(meldungen and any(wort in meldung for meldung in meldungen), (fen, meldungen))


class BedingungTest(unittest.TestCase):
    def uci(self, fen, bedingung):
        return sorted(z.uci() for z in regeln.zuege_mit_bedingung(brett(fen), bedingung))

    def test_the_ways_out_of_a_check(self):
        fen = "k7/8/8/8/1b5R/8/2P5/4K3 w - - 0 1"
        self.assertEqual(["h4b4"], self.uci(fen, "schach_schlagen"))
        self.assertEqual(["c2c3"], self.uci(fen, "schach_dazwischen"))
        self.assertEqual(["e1d1", "e1e2", "e1f1", "e1f2"], self.uci(fen, "schach_wegziehen"))
        self.assertEqual(["c2c3", "e1d1", "e1e2", "e1f1", "e1f2", "h4b4"], self.uci(fen, "schach_abwehren"))

    def test_a_king_that_captures_the_piece_giving_check_captures(self):
        fen = "7k/8/8/8/8/8/4q3/4K3 w - - 0 1"
        self.assertEqual(["e1e2"], self.uci(fen, "schach_schlagen"))
        self.assertEqual([], self.uci(fen, "schach_wegziehen"))

    def test_a_king_that_captures_another_piece_moves_away(self):
        fen = "4r2k/8/8/8/8/8/8/3nK3 w - - 0 1"
        self.assertEqual([], self.uci(fen, "schach_schlagen"))
        self.assertEqual(["e1d1", "e1d2", "e1f1"], self.uci(fen, "schach_wegziehen"))

    def test_a_pawn_giving_check_is_captured_en_passant(self):
        fen = "8/8/8/2k5/3Pp3/8/8/4K3 b - d3 0 1"
        self.assertIn("e4d3", self.uci(fen, "schach_schlagen"))
        self.assertEqual(["e4d3"], self.uci(fen, "enpassant"))
        self.assertEqual(chess.D4, regeln.geschlagenes_feld(brett(fen), zug("e4d3")))

    def test_the_three_ways_share_the_allowed_moves(self):
        rng = random.Random(5)
        gezaehlt = 0
        for _ in range(20):
            board = chess.Board()
            for _ in range(80):
                zuege = regeln.erlaubte_zuege(board)
                if not zuege:
                    break
                if regeln.im_schach(board):
                    gezaehlt += 1
                    teile = [regeln.zuege_mit_bedingung(board, wort) for wort in ("schach_schlagen", "schach_wegziehen", "schach_dazwischen")]
                    self.assertEqual(len(zuege), sum(len(teil) for teil in teile))
                    self.assertEqual(set(zuege), set().union(*teile))
                    self.assertEqual(zuege, regeln.zuege_mit_bedingung(board, "schach_abwehren"))
                board.push(rng.choice(zuege))
        self.assertGreater(gezaehlt, 20)

    def test_castling_en_passant_and_mate(self):
        self.assertEqual(["e1c1", "e1g1"], self.uci("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", "rochade"))
        self.assertEqual(["b5c6", "d5c6"], self.uci("8/8/8/1PpP4/8/8/8/8 w - c6 0 1", "enpassant"))
        self.assertEqual([], self.uci("8/8/8/1PpP4/8/8/8/8 w - - 0 1", "enpassant"))
        self.assertEqual(["a1a8"], self.uci("6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1", "matt"))
        self.assertEqual(["e7e8q", "e7e8r"], self.uci("7k/4P1pp/8/8/8/8/8/6K1 w - - 0 1", "matt"))
        self.assertEqual([], self.uci("8/5ppp/8/8/8/8/8/R5K1 w - - 0 1", "matt"))
        self.assertEqual([], self.uci("6k1/5pp1/8/8/8/8/8/R5K1 w - - 0 1", "matt"), "a check that is no mate")

    def test_mate(self):
        self.assertTrue(regeln.ist_matt(brett("R5k1/5ppp/8/8/8/8/8/6K1 b - - 0 1")))
        self.assertFalse(regeln.ist_matt(brett("R5k1/5pp1/8/8/8/8/8/6K1 b - - 0 1")))
        self.assertFalse(regeln.ist_matt(brett("7k/8/6QK/8/8/8/8/8 b - - 0 1")))  # stalemate
        self.assertFalse(regeln.ist_matt(brett("8/8/8/8/8/8/8/R7 b - - 0 1")))

    def test_what_cannot_be_calculated(self):
        board = brett("8/8/8/8/4R3/8/8/8 w - - 0 1")
        for wort in ("frei", "unsinn", "schach_wegziehen", "schach_abwehren"):
            with self.assertRaises(ValueError):
                regeln.zuege_mit_bedingung(board, wort)
        im_schach = brett("k7/8/8/8/1b5R/8/2P5/4K3 w - - 0 1")
        for wort in ("frei", "unsinn"):
            with self.assertRaises(ValueError):
                regeln.zuege_mit_bedingung(im_schach, wort)

    def test_target_squares(self):
        board = brett("8/8/8/8/4R3/8/4p3/8 w - - 0 1")
        self.assertEqual(sorted(felder("e2", "e3", "e5", "e6", "e7", "e8", "a4", "b4", "c4", "d4", "f4", "g4", "h4")), regeln.zielfelder(board, chess.E4))
        self.assertEqual([], regeln.zielfelder(board, chess.E2))
        self.assertEqual(felder("d8", "e8"), tuple(regeln.zielfelder(brett("3n4/4P3/8/8/8/8/8/8 w - - 0 1"), chess.E7)))
        self.assertIn(chess.G1, regeln.zielfelder(brett("4k3/8/8/8/8/8/8/4K2R w K - 0 1"), chess.E1))


class AlleingangTest(unittest.TestCase):
    def test_the_same_side_moves_again_and_again(self):
        lage = Alleingang(brett("8/8/3p2p1/8/8/8/8/3R4 w - - 0 1"), chess.D1)
        self.assertEqual(2, lage.gegner())
        lage.ziehe(zug("d1d6"))
        self.assertEqual((chess.WHITE, chess.D6, 1), (lage.board.turn, lage.figur, lage.gegner()))
        lage.ziehe(zug("d6g6"))
        self.assertTrue(regeln.alles_geschlagen(lage))

    def test_only_the_piece_of_the_task_moves(self):
        lage = Alleingang(brett("8/8/8/8/P7/8/8/R7 w - - 0 1"), chess.A1)
        self.assertEqual(Urteil(False, hinweis="falsche_figur", feld=chess.A4), lage.pruefe(zug("a4a5")))
        self.assertEqual("falsche_figur", lage.pruefe(zug("a4a6")).hinweis)
        self.assertEqual("kein_stein", lage.pruefe(zug("h8h7")).grund)
        self.assertEqual("weg_versperrt", lage.pruefe(zug("a1a8")).grund)
        self.assertEqual("zielfeld_eigen", lage.pruefe(zug("a1a4")).grund)
        with self.assertRaises(ValueError):
            lage.ziehe(zug("a4a5"))
        with self.assertRaises(ValueError):
            lage.ziehe(zug("a1a8"))
        self.assertEqual(chess.A1, lage.figur)
        schwarz = Alleingang(brett("8/8/8/8/P7/8/8/r7 b - - 0 1"), chess.A1)
        self.assertEqual("falsche_farbe", schwarz.pruefe(zug("a4a5")).grund)
        for kein_eigener in (chess.A4, chess.H8):
            with self.assertRaises(ValueError):
                Alleingang(brett("8/8/8/8/P7/8/8/r7 b - - 0 1"), kein_eigener)

    def test_a_pawn_that_was_passed_cannot_be_captured_later(self):
        lage = Alleingang(brett("8/8/8/3pP3/8/8/8/R7 w - d6 0 1"), chess.A1)
        lage.ziehe(zug("a1a2"))
        self.assertIsNone(lage.board.ep_square)
        erster = Alleingang(brett("8/8/8/3pP3/8/8/8/8 w - d6 0 1"), chess.E5)
        erster.ziehe(zug("e5d6"))
        self.assertEqual(0, erster.gegner())

    def test_a_double_step_of_the_piece_leaves_no_en_passant_square(self):
        lage = Alleingang(brett("8/8/8/8/3p4/8/4P3/8 w - - 0 1"), chess.E2)
        lage.ziehe(zug("e2e4"))
        self.assertIsNone(lage.board.ep_square)
        self.assertEqual([], regeln.pruefe_stellung(lage.board))
        self.assertEqual(["e4e5"], [z.uci() for z in lage.zuege()])

    def test_the_own_king_is_never_left_in_check_and_no_king_is_captured(self):
        lage = Alleingang(brett("4r3/8/8/8/8/8/4R3/4K3 w - - 0 1"), chess.E2)
        self.assertEqual("gefesselt", lage.pruefe(zug("e2a2")).grund)
        lage.ziehe(zug("e2e8"))
        frei = Alleingang(brett("8/8/8/8/8/8/R7/7k w - - 0 1"), chess.A2)
        frei.ziehe(zug("a2a1"))
        self.assertEqual("koenig_schlagen", frei.pruefe(zug("a1h1")).grund)
        self.assertNotIn(zug("a1h1"), frei.zuege())

    def test_a_pawn_goes_on_as_the_piece_it_became(self):
        lage = Alleingang(brett("7n/P7/8/8/8/8/8/8 w - - 0 1"), chess.A7)
        self.assertEqual(2, regeln.kuerzeste_zugzahl(lage, regeln.alles_geschlagen))
        lage.ziehe(zug("a7a8r"))
        lage.ziehe(zug("a8h8"))
        self.assertEqual(0, lage.gegner())

    def test_copies_go_their_own_way(self):
        lage = Alleingang(brett("8/8/8/8/8/8/8/N7 w - - 0 1"), chess.A1)
        kopie = lage.kopie()
        kopie.ziehe(zug("a1b3"))
        self.assertEqual((chess.A1, chess.B3), (lage.figur, kopie.figur))
        self.assertNotEqual(lage.schluessel(), kopie.schluessel())
        self.assertEqual(lage.schluessel(), lage.kopie().schluessel())

    def test_smallest_number_of_moves(self):
        ecke = Alleingang(brett("8/8/8/8/8/8/8/N7 w - - 0 1"), chess.A1)
        self.assertEqual(4, regeln.kuerzeste_zugzahl(ecke, regeln.am_feld(chess.B2)))
        self.assertEqual(0, regeln.kuerzeste_zugzahl(ecke, regeln.am_feld(chess.A1)))
        self.assertEqual(6, regeln.kuerzeste_zugzahl(ecke, regeln.am_feld(chess.H8)))
        laeufer = Alleingang(brett("8/8/8/8/8/8/8/B7 w - - 0 1"), chess.A1)
        self.assertIsNone(regeln.kuerzeste_zugzahl(laeufer, regeln.am_feld(chess.A2)))
        eingesperrt = Alleingang(brett("8/8/8/8/8/8/PP6/RN6 w - - 0 1"), chess.A1)
        self.assertIsNone(regeln.kuerzeste_zugzahl(eingesperrt, regeln.am_feld(chess.A8)))
        with self.assertRaises(regeln.SucheZuGross):
            regeln.kuerzeste_zugzahl(ecke, regeln.am_feld(chess.H8), grenze=10)

    def test_a_search_that_tries_only_so_many_moves_in_a_row(self):
        ecke = Alleingang(brett("8/8/8/8/8/8/8/N7 w - - 0 1"), chess.A1)
        self.assertEqual(4, regeln.kuerzeste_zugzahl(ecke, regeln.am_feld(chess.B2), hoechstens=4))
        self.assertIsNone(regeln.kuerzeste_zugzahl(ecke, regeln.am_feld(chess.B2), hoechstens=3))
        self.assertIsNone(regeln.kuerzeste_zugzahl(ecke, regeln.am_feld(chess.B2), hoechstens=0))
        self.assertEqual(0, regeln.kuerzeste_zugzahl(ecke, regeln.am_feld(chess.A1), hoechstens=0))
        # what would be too large as a whole is small when only two moves are tried
        with self.assertRaises(regeln.SucheZuGross):
            regeln.kuerzeste_zugzahl(ecke, regeln.am_feld(chess.H8), grenze=15)
        self.assertIsNone(regeln.kuerzeste_zugzahl(ecke, regeln.am_feld(chess.H8), grenze=15, hoechstens=2))

    def test_searches_share_a_budget_of_moves(self):
        ecke = Alleingang(brett("8/8/8/8/8/8/8/N7 w - - 0 1"), chess.A1)
        budget = regeln.Rechenbudget(1000)
        self.assertEqual(1, regeln.kuerzeste_zugzahl(ecke, regeln.am_feld(chess.B3), budget=budget))
        self.assertEqual(998, budget.rest)  # the two moves of the knight in the corner
        self.assertEqual(2, regeln.kuerzeste_zugzahl(ecke, regeln.am_feld(chess.D2), budget=budget))
        self.assertEqual(998 - 2 - 6, budget.rest)  # and the six from b3
        self.assertIsNone(regeln.kuerzeste_zugzahl(ecke, regeln.am_feld(chess.H8), hoechstens=0, budget=budget))
        self.assertEqual(990, budget.rest)
        klein = regeln.Rechenbudget(30)
        with self.assertRaises(regeln.BudgetAufgebraucht):
            regeln.kuerzeste_zugzahl(ecke, regeln.am_feld(chess.H8), budget=klein)
        self.assertEqual(0, klein.rest)
        with self.assertRaises(regeln.BudgetAufgebraucht):
            regeln.kuerzeste_zugzahl(ecke, regeln.am_feld(chess.B3), budget=klein)
        self.assertTrue(issubclass(regeln.BudgetAufgebraucht, regeln.SucheZuGross))
        genau = regeln.Rechenbudget(2)
        self.assertEqual(1, regeln.kuerzeste_zugzahl(ecke, regeln.am_feld(chess.B3), budget=genau))
        self.assertEqual(0, genau.rest)

    def test_smallest_numbers_agree_with_the_second_implementation(self):
        rng = random.Random(23)
        gezaehlt = 0
        while gezaehlt < 60:
            board = chess.Board(None)
            plaetze = rng.sample(range(8, 56), rng.randint(2, 5))
            figur = plaetze[0]
            board.set_piece_at(figur, chess.Piece(rng.choice([chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN, chess.KING, chess.PAWN]), chess.WHITE))
            for platz in plaetze[1:]:
                board.set_piece_at(platz, chess.Piece(rng.choice([chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK]), rng.random() < 0.3))
            if regeln.pruefe_stellung(board):
                continue
            gezaehlt += 1
            stellung = referenz(board)
            start = Alleingang(board, figur)
            ziel = rng.randrange(64)
            name = chess.square_name(ziel)
            self.assertEqual(
                stellung.allein(chess.square_name(figur), lambda lage, feld: feld == name),
                regeln.kuerzeste_zugzahl(start, regeln.am_feld(ziel)),
                (board.fen(), name),
            )
            self.assertEqual(
                stellung.allein(chess.square_name(figur), lambda lage, feld: not any(stein.islower() for stein in lage.steine.values())),
                regeln.kuerzeste_zugzahl(start, regeln.alles_geschlagen),
                board.fen(),
            )


class LetzterZugTest(unittest.TestCase):
    def geht(self, fen, wort):
        return regeln.kann_letzter_zug_sein(brett(fen), zug(wort))

    def test_the_double_step_before_an_en_passant_capture(self):
        fen = "8/8/8/3pP3/8/8/8/8 w - d6 0 1"
        self.assertTrue(self.geht(fen, "d7d5"))
        for wort in ("h8d5", "d6d5", "c6d5", "e7e5", "d8d5"):
            self.assertFalse(self.geht(fen, wort), wort)
        self.assertTrue(self.geht("8/8/8/8/2Pp4/8/8/8 b - c3 0 1", "c2c4"))
        self.assertFalse(self.geht("8/8/8/8/2Pp4/8/8/8 b - c3 0 1", "c3c4"))
        self.assertFalse(self.geht("8/8/8/3pP3/8/8/8/3n4 w - d6 0 1", "b2d1"), "the knight did not make the double step")
        self.assertFalse(self.geht("8/8/8/2ppP3/8/8/8/8 w - d6 0 1", "d7c5"), "from the right square, but to another")
        self.assertFalse(self.geht("8/8/8/3nP3/8/8/8/8 w - d6 0 1", "d7d5"), "a knight makes no double step")

    def test_pawns(self):
        fen = "8/8/8/3p4/8/8/8/8 w - - 0 1"
        for wort in ("d6d5", "d7d5", "c6d5", "e6d5"):
            self.assertTrue(self.geht(fen, wort), wort)
        for wort in ("d4d5", "d8d5", "b7d5", "c7d5", "h8d5", "c5d5"):
            self.assertFalse(self.geht(fen, wort), wort)
        self.assertFalse(regeln.kann_letzter_zug_sein(brett(fen), chess.Move(chess.D5, chess.D5)))
        self.assertFalse(self.geht("8/8/3n4/3p4/8/8/8/8 w - - 0 1", "d7d5"), "over a piece")
        self.assertFalse(self.geht("8/8/8/8/3p4/8/8/8 w - - 0 1", "d6d4"), "two steps from the wrong row")
        self.assertFalse(self.geht("8/3p4/8/8/8/8/8/8 w - - 0 1", "d8d7"), "a pawn was never on the last row")
        self.assertFalse(self.geht("8/3p4/8/8/8/8/8/8 w - - 0 1", "c8d7"))
        self.assertTrue(self.geht("8/8/8/8/8/3P4/8/8 b - - 0 1", "d2d3"))
        self.assertTrue(self.geht("8/8/8/8/3P4/8/8/8 b - - 0 1", "d2d4"))
        self.assertFalse(self.geht("8/8/8/8/8/3P4/8/8 b - - 0 1", "d4d3"))
        self.assertFalse(self.geht("8/8/8/8/8/8/3P4/8 b - - 0 1", "d1d2"))
        self.assertFalse(self.geht("8/8/8/8/8/7P/8/8 b - - 0 1", "a2h3"), "one row on, but across the board")
        self.assertFalse(self.geht("8/8/8/8/8/7P/8/8 b - - 0 1", "f2h3"))

    def test_a_pawn_that_became_a_piece(self):
        fen = "3Q4/8/8/8/8/8/8/8 b - - 0 1"
        for wort in ("d7d8q", "c7d8q", "e7d8q"):
            self.assertTrue(self.geht(fen, wort), wort)
        for wort in ("d7d8r", "d6d8q", "b7d8q", "d7d8k", "d7d8p"):
            self.assertFalse(self.geht(fen, wort), wort)
        self.assertTrue(self.geht("8/8/8/8/8/8/8/3n4 w - - 0 1", "e2d1n"))
        self.assertFalse(self.geht("8/8/8/8/8/8/8/3n4 w - - 0 1", "e7d1n"))
        self.assertFalse(self.geht("8/8/8/8/8/8/3q4/8 w - - 0 1", "d3d2q"), "not on the last row")
        self.assertFalse(self.geht("8/8/8/Q7/8/8/8/8 b - - 0 1", "a7a5q"), "from the row before the last, but not to the last")
        self.assertFalse(self.geht("8/8/8/8/3q4/8/8/8 w - - 0 1", "d2d4q"))

    def test_pieces(self):
        fen = "4k3/8/8/8/8/2n5/8/R3K2R w KQ - 0 1"
        self.assertTrue(self.geht(fen, "b1c3"))
        self.assertFalse(self.geht("4k3/8/8/8/8/2n5/8/RN2K2R w KQ - 0 1", "b1c3"), "the square it came from is taken")
        self.assertTrue(self.geht(fen, "e4c3"))
        self.assertTrue(self.geht(fen, "d8e8"))
        for wort in ("c4c3", "b3c3", "e3c3", "e6e8", "c8e8", "g8e8"):
            self.assertFalse(self.geht(fen, wort), wort)
        self.assertFalse(self.geht(fen, "a1b1"), "a piece of the side to move")
        self.assertFalse(self.geht(fen, "h3h1"))
        self.assertTrue(self.geht("8/8/8/8/8/8/8/r6R w - - 0 1", "a8a1"))
        self.assertTrue(self.geht("8/8/8/8/8/8/8/r6R w - - 0 1", "g1a1"))
        self.assertFalse(self.geht("8/8/8/r7/8/N7/8/r6R w - - 0 1", "a4a1"), "over the knight")
        self.assertFalse(self.geht("8/8/8/8/8/8/8/r6R w - - 0 1", "h1a1"), "the square it came from is taken")
        self.assertFalse(self.geht("8/8/8/8/8/8/8/r6R w - - 0 1", "b2a1"))
        self.assertTrue(self.geht("8/8/8/8/8/8/8/b6R w - - 0 1", "h8a1"))

    def test_castling(self):
        self.assertTrue(self.geht("5rk1/8/8/8/8/8/8/4K3 w - - 0 1", "e8g8"))
        self.assertTrue(self.geht("2kr4/8/8/8/8/8/8/4K3 w - - 0 1", "e8c8"))
        self.assertTrue(self.geht("4k3/8/8/8/8/8/8/5RK1 b - - 0 1", "e1g1"))
        self.assertFalse(self.geht("6k1/8/8/8/8/8/8/4K3 w - - 0 1", "e8g8"), "no rook beside the king")
        self.assertFalse(self.geht("5rkr/8/8/8/8/8/8/4K3 w - - 0 1", "e8g8"), "the corner is not empty")
        self.assertFalse(self.geht("r1k5/8/8/8/8/8/8/4K3 w - - 0 1", "e8c8"))
        self.assertFalse(self.geht("5rk1/8/8/8/8/8/8/4K3 w - - 0 1", "d8g8"))

    def test_the_last_moves_of_the_lessons_would_pass(self):
        # every allowed move of random games is a possible last move of the position it leads to
        rng = random.Random(3)
        for _ in range(15):
            board = chess.Board()
            for _ in range(70):
                zuege = regeln.erlaubte_zuege(board)
                if not zuege:
                    break
                gezogen = rng.choice(zuege)
                board.push(gezogen)
                self.assertTrue(regeln.kann_letzter_zug_sein(board, gezogen), f"{gezogen.uci()} vor {board.fen(en_passant='fen')}")


class BauteilTest(unittest.TestCase):
    #: These two connect the trainer to PicoChess; nothing else of the package knows it.
    VERBINDER = {"host.py", "web.py"}

    def test_the_rules_know_nothing_but_chess(self):
        erlaubt = set(sys.stdlib_module_names) | {"chess", "trainer"}
        dateien = sorted((ROOT / "trainer").glob("*.py"))
        self.assertGreaterEqual(len(dateien), 6)
        self.assertLessEqual(self.VERBINDER, {datei.name for datei in dateien})
        for datei in dateien:
            baum = ast.parse(datei.read_text(encoding="utf-8"))
            for knoten in ast.walk(baum):
                namen = []
                if isinstance(knoten, ast.Import):
                    namen = [alias.name for alias in knoten.names]
                elif isinstance(knoten, ast.ImportFrom):
                    namen = [knoten.module or ""]
                    if knoten.module == "trainer":
                        namen += ["trainer." + alias.name for alias in knoten.names]
                for name in namen:
                    if datei.name not in self.VERBINDER:
                        self.assertIn(name.split(".")[0], erlaubt, f"{datei.name} importiert {name}")
                    # and nobody loads PicoChess by way of the two
                    self.assertNotIn(name, ("trainer.host", "trainer.web"), f"{datei.name} importiert {name}")

    def test_nothing_asks_python_chess_what_is_legal(self):
        verboten = {"is_legal", "is_valid", "is_game_over", "is_checkmate", "is_stalemate", "outcome", "pseudo_legal_moves"}
        dateien = sorted((ROOT / "trainer").glob("*.py"))
        self.assertIn(ROOT / "trainer" / "regeln.py", dateien)
        for datei in dateien:
            benutzt = {knoten.attr for knoten in ast.walk(ast.parse(datei.read_text(encoding="utf-8"))) if isinstance(knoten, ast.Attribute)}
            self.assertEqual(set(), benutzt & verboten, datei.name)
            self.assertEqual(datei.name == "regeln.py", "legal_moves" in benutzt, datei.name)


if __name__ == "__main__":
    unittest.main()
