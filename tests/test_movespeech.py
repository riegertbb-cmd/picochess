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


"""How moves are worded: movespeech.py, the clips it names, and the words that other speakers say."""

import asyncio
import importlib.util
import os
import unittest
from itertools import product
from pathlib import Path

import chess
import chess.variant

from movespeech import EXAMPLES, SAMPLES, Style, clips
from picotalker import PicoTalker, PicoTalkerDisplay

ROOT = Path(__file__).resolve().parents[1]
VOICE = ROOT / "talker/voices/de/thorsten"
STYLES = [Style(*choice) for choice in product((True, False), repeat=3)]

_spec = importlib.util.spec_from_file_location("make_voice", ROOT / "build" / "make_voice.py")
assert _spec and _spec.loader
make_voice = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(make_voice)


def move(fen: str, san: str) -> tuple[chess.Board, chess.Move]:
    board = chess.Board(fen)
    return board, board.parse_san(san)


class WordingTest(unittest.TestCase):
    def test_every_style(self):
        two_knights = "4k3/8/8/8/3p4/5n2/8/1N1NK1N1 w - - 0 1"
        two_pawns = "4k3/8/8/5n2/4P1P1/8/8/4K3 w - - 0 1"
        quiet, brief, origin = Style(), Style(brief=True), Style(origin=True)
        for fen, san, style, expected in (
            (chess.STARTING_FEN, "e4", quiet, "pawn-e-4"),
            (chess.STARTING_FEN, "e4", Style(pawn=False), "e-4"),
            (chess.STARTING_FEN, "e4", origin, "pawn-from-e-2 to-e-4"),
            (chess.STARTING_FEN, "Nf3", quiet, "knight-f-3"),
            (chess.STARTING_FEN, "Nf3", origin, "knight-from-g-1 to-f-3"),
            # two knights can go there: the whole square is said, although the notation names only the file
            ("4k3/8/8/8/8/8/3N4/4K1N1 w - - 0 1", "Ngf3", quiet, "knight-at-g-1 to-f-3"),
            ("4k3/8/8/8/8/8/3N4/4K1N1 w - - 0 1", "Ngf3", origin, "knight-from-g-1 to-f-3"),
            ("4k3/8/8/8/8/2b5/8/RN2K3 w - - 0 1", "Nxc3", quiet, "knight-takes-the-bishop on-c-3"),
            ("4k3/8/8/8/8/2b5/8/RN2K3 w - - 0 1", "Nxc3", brief, "knight-takes-bishop c-3"),
            ("4k3/8/8/8/8/2b5/4N3/1N2K3 w - - 0 1", "Nbxc3", quiet, "knight-at-b-1 takes-the-bishop on-c-3"),
            ("4k3/8/8/8/8/2b5/4N3/1N2K3 w - - 0 1", "Nbxc3", brief, "knight-at-b-1 takes-bishop c-3"),
            (two_knights, "Nxf3+", origin, "knight-from-g-1 takes-the-knight on-f-3"),
            (two_pawns, "exf5", quiet, "e-pawn-takes-the-knight on-f-5"),
            (two_pawns, "gxf5", brief, "g-pawn-takes-knight f-5"),
            (two_pawns, "gxf5", origin, "pawn-from-g-4 takes-the-knight on-f-5"),
            ("4k3/8/8/5n2/4P3/8/8/4K3 w - - 0 1", "exf5", Style(pawn=False), "pawn-takes-the-knight on-f-5"),
            ("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1", "exd6", quiet, "pawn-takes-the-pawn on-d-6"),
            ("3rk3/4P3/8/8/8/8/8/4K3 w - - 0 1", "exd8=Q+", quiet, "pawn-takes-the-rook on-d-8"),
        ):
            with self.subTest(san=san, style=style):
                self.assertEqual(expected, " ".join(clips(*move(fen, san), style)))

    def test_a_pinned_pawn_is_no_second_one(self):
        board, taking = move("4k3/8/8/K3nP1r/3P4/8/8/8 w - - 0 1", "dxe5")
        self.assertEqual(["pawn-takes-the-knight", "on-e-5"], clips(board, taking, Style()))

    def test_every_move_has_its_clips(self):
        """Every piece from everywhere to everywhere, taking everything, in every style."""
        there = {path.stem for path in VOICE.glob("*-*.ogg")}
        self.assertLessEqual(set(SAMPLES), there)
        named = set()
        for piece, square, colour in product(chess.PIECE_TYPES, chess.SQUARES, chess.COLORS):
            if piece == chess.PAWN and chess.square_rank(square) in (0, 7):
                continue
            for taken in (None, chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
                board = chess.Board(None)
                board.turn = colour
                board.set_piece_at(square, chess.Piece(piece, colour))
                for target in chess.SQUARES if taken else ():
                    if target != square:
                        board.set_piece_at(target, chess.Piece(taken or chess.PAWN, not colour))
                for one in board.pseudo_legal_moves:
                    if not taken or board.is_capture(one):
                        for style in STYLES:
                            named.update(clips(board, one, style))
        self.assertEqual(set(), named - there)
        self.assertGreater(len(named), 1000)

    def test_the_king_in_another_variant_is_said_in_words(self):
        board = chess.variant.AntichessBoard("8/8/8/8/8/5k2/4P3/8 w - - 0 1")
        taking = chess.Move.from_uci("e2f3")
        self.assertIn("pawn-takes-the-king", clips(board, taking, Style()))
        self.assertFalse((VOICE / "pawn-takes-the-king.ogg").exists())


class SpokenTest(unittest.TestCase):
    """The words of the original program stay; a speaker with the clips says them as a sentence."""

    def setUp(self):
        cwd = os.getcwd()
        os.chdir(ROOT)  # voice paths are relative to the program folder
        self.addCleanup(os.chdir, cwd)
        self.addCleanup(setattr, PicoTalker, "style", PicoTalker.style)
        PicoTalker.style = Style()

    def spoken(self, voice, words) -> list[str]:
        talker = PicoTalker(voice, 1.0, asyncio.Queue())
        asyncio.run(talker.talk(words))
        said = []
        while not talker.sound_queue.empty():
            item = talker.sound_queue.get_nowait()
            files = item if isinstance(item, tuple) else (item,)
            self.assertTrue(all(Path(file).is_file() for file in files), files)
            said.append("+".join(Path(file).stem for file in files))
        return said

    def after(self, fen: str, san: str) -> chess.Board:
        board = chess.Board(fen)
        board.push_san(san)
        return board

    def test_the_words_are_the_same_as_ever(self):
        game = self.after("3rk3/4P3/8/8/8/8/8/4K3 w - - 0 1", "exd8=Q+")
        words = ["e.ogg", "takes.ogg", "d.ogg", "8.ogg", "promote.ogg", "queen.ogg", "check.ogg"]
        self.assertEqual(words, PicoTalkerDisplay.say_last_move(game))
        words = ["e", "takes", "d-8", "promote", "queen", "check"]
        self.assertEqual([*words[:2], "d", "8", *words[3:]], self.spoken("de:christina", PicoTalkerDisplay.say_last_move(game)))

    def test_promotion_and_check_come_after_the_move(self):
        game = self.after("3rk3/4P3/8/8/8/8/8/4K3 w - - 0 1", "exd8=Q+")
        expected = ["pawn-takes-the-rook+on-d-8", "promote-queen", "check"]
        self.assertEqual(expected, self.spoken("de:thorsten", PicoTalkerDisplay.say_last_move(game)))
        self.assertEqual(expected[:2] + ["t_check"], self.spoken("de:thorsten", PicoTalkerDisplay.say_tutor_move(game)))

    def test_en_passant_comes_before_check(self):
        game = self.after("8/4k3/8/3pP3/8/8/8/4K3 w - d6 0 1", "exd6+")
        expected = ["pawn-takes-the-pawn+on-d-6", "enpassant", "check"]
        self.assertEqual(expected, self.spoken("de:thorsten", PicoTalkerDisplay.say_last_move(game)))

    def test_a_hint_is_said_in_the_same_way(self):
        PicoTalker.style = Style(brief=True)
        fen, uci = EXAMPLES["captures"]
        game = chess.Board(fen)
        game.push_uci(uci)
        words = ["picotutor_hintmove.ogg", *PicoTalkerDisplay.say_tutor_move(game)]
        self.assertEqual(["picotutor_hintmove", "queen-takes-rook+f-3"], self.spoken("de:thorsten", words))

    def test_a_square_alone(self):
        words = ["white.ogg", "t_king.ogg", "on.ogg", "t_f.ogg", "t_3.ogg"]
        self.assertEqual(["white", "t_king", "on-f-3"], self.spoken("de:thorsten", words))


class CutTest(unittest.TestCase):
    """build/make_voice.py cuts a part out of a sentence between two sounds."""

    class Voice:
        class config:
            phoneme_id_map = {sound: [number] for number, sound in enumerate("_^$ ,.ˈːabcdeɡvonʰ")}

        def phonemize(self, text):
            stressed = text.replace("g", "ɡ")  # the first word is stressed only when it stands alone
            return [list(stressed if " " in text.strip() else "ˈ" + stressed)]

    def test_the_kept_part(self):
        ids, lengths, kept = make_voice.sound_lengths(self.Voice(), "<von {ge*2}> ab.", 3.0)
        known = self.Voice.config.phoneme_id_map
        sounds = [name for one in ids for name, (number,) in known.items() if number == one]
        self.assertEqual("^_v_o_n_ _ɡ_e_ _a_b_._$", "".join(sounds))
        self.assertEqual((0, sounds.index("e") + 2), kept)
        self.assertEqual([2.0, 2.0], lengths[sounds.index("e"): sounds.index("e") + 2])
        self.assertEqual([1.0, 1.0], lengths[sounds.index("ɡ"): sounds.index("ɡ") + 2])  # the closed mouth is not held
        _, _, kept = make_voice.sound_lengths(self.Voice(), "von {ge} <ab.>", 3.0)
        self.assertEqual((sounds.index("e") + 2, len(ids)), kept)

    def test_no_breath_after_a_plain_g(self):
        """What follows the "g" stays short, or "von G eins" is heard as "von W eins"."""
        ids, lengths, _ = make_voice.sound_lengths(self.Voice(), "von {gˈe*2}", 3.0)
        mark, vowel = (ids.index(self.Voice.config.phoneme_id_map[sound][0]) for sound in "ˈe")
        self.assertEqual([1.0, 1.0, 2.0, 2.0], lengths[mark: mark + 2] + lengths[vowel: vowel + 2])

    def test_the_silence_at_a_cut(self):
        self.assertEqual((0.03, 0.03), make_voice.edges_of("Bauer, {E} vier."))
        self.assertEqual((0.03, 0.015), make_voice.edges_of("<Dame schlägt den Turm> auf {E} vier."))
        self.assertEqual((0.03, 0.1), make_voice.edges_of("<Dame schlägt Turm,> {E} vier."))
        self.assertEqual((0.015, 0.03), make_voice.edges_of("Dame <auf {E} vier.>"))


if __name__ == "__main__":
    unittest.main()
