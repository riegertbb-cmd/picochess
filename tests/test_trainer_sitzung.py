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

"""A player goes through a lesson, on the board or on a display (trainer/sitzung.py)."""

import json
import unittest

import chess

from tests.test_trainer_ablauf import MATT, UMWANDLUNG, alle_aufgaben, eigene, lektionen
from tests.trainer_tisch import GRIFF, Tisch, handgriffe
from trainer import brett, texte
from trainer.ablauf import AUFSTELLEN, BRETT, DISPLAY, GELOEST, GEZEIGT, ZIEHEN, ZURUECK, Abgelehnt
from trainer.sitzung import AKTIONEN, FERTIG, RUHE, Sitzung


def lektion(kennung):
    return next(eine for eine in lektionen() if eine.id == kennung)


def lektion_von(aufgabe_id):
    return next(eine for eine in lektionen() if any(aufgabe.id == aufgabe_id for aufgabe in eine.aufgaben))


def zug(text):
    return chess.Move.from_uci(text)


def am_tisch(aufgabe_id, eigen=None, steine=chess.STARTING_BOARD_FEN):
    """Return a session at this task with a board, and the table with the pieces."""
    quelle = eigen if eigen is not None else lektion_von(aufgabe_id)
    sitzung = Sitzung(quelle, mit_brett=True, aufgabe=aufgabe_id, jetzt=100.0)
    tisch = Tisch(sitzung.stellung, sitzung.tick, steine)
    tisch.melde()
    return sitzung, tisch


def ansagen(sitzung):
    return [wirkung[1] for wirkung in sitzung.nimm_wirkungen() if wirkung[0] == "ansage"]


class AmBrettTest(unittest.TestCase):
    def test_every_task_for_the_board_is_set_up_and_solved_there(self):
        """From the pieces of a game to the task, the solution of the file by hand in every order, then the next."""
        for weg in range(4):
            tisch = None
            for eine in alle_aufgaben():
                if not eine.am_brett() or eine.reserve:
                    continue
                with self.subTest(eine.id, weg=weg):
                    sitzung = Sitzung(lektion_von(eine.id), mit_brett=True, aufgabe=eine.id, jetzt=100.0)
                    if tisch is None:
                        tisch = Tisch(sitzung.stellung, sitzung.tick)
                    else:  # the pieces of the task before are still there
                        tisch = Tisch(sitzung.stellung, sitzung.tick, tisch.steine.board_fen())
                    tisch.melde()
                    lauf = sitzung.lauf
                    self.assertEqual((lauf.ort, lauf.zustand), (BRETT, AUFSTELLEN))
                    self.assertEqual(sitzung.soll().board_fen(), eine.brett().board_fen())
                    tisch.baue(eine.brett())
                    self.assertEqual(lauf.zustand, ZIEHEN)
                    self.assertEqual(ansagen(sitzung), ["aufbauen", "steht"])
                    zuege = eine.zuege if eine.alle or eine.art != "zug" else eine.zuege[:1]
                    for stelle, einer in enumerate(zuege):
                        self.assertEqual(lauf.zustand, ZIEHEN, einer.uci())
                        vorher = lauf.stand.copy()
                        tisch.ziehe(vorher, einer, weg)
                        if eine.alle and stelle + 1 < len(zuege):
                            self.assertEqual(lauf.zustand, ZURUECK)
                            tisch.baue(vorher)  # each of several moves goes back before the next
                    self.assertEqual((lauf.zustand, lauf.ergebnis, lauf.fehler), (GELOEST, "richtig", 0), sitzung.status()["meldung"])
                    buchungen = [wirkung for wirkung in sitzung.nimm_wirkungen() if wirkung[0] == "verbuche"]
                    self.assertEqual(buchungen, [("verbuche", sitzung.lektion.id, eine.id, "richtig", 0, 0)])
                    self.assertIsNone(sitzung.soll())  # the board is not looked at any more

    def test_a_rook_that_stops_on_its_way_has_not_moved_there(self):
        sitzung, tisch = am_tisch("P1-04")
        tisch.baue(sitzung.lauf.aufgabe.brett())
        turm = tisch.nimm(chess.A1)
        for feld in (chess.A2, chess.A3, chess.A4, chess.A5, chess.A6, chess.A7):  # pushed over the squares
            tisch.steine.set_piece_at(feld, turm)
            tisch.melde()
            tisch.warte(RUHE - 0.15)
            self.assertIsNotNone(sitzung.faellig())  # it would count if it stayed
            tisch.steine.remove_piece_at(feld)
            tisch.melde()
            self.assertIsNone(sitzung.faellig())
        tisch.setze(chess.A8, turm)
        self.assertEqual(sitzung.lauf.gezogen, [])
        tisch.warte(RUHE)
        self.assertEqual(sitzung.lauf.gezogen, [zug("a1a8")])
        self.assertEqual(sitzung.lauf.fehler, 0)

    def test_a_move_counts_when_it_has_rested(self):
        sitzung, tisch = am_tisch("P1-04")
        tisch.baue(sitzung.lauf.aufgabe.brett())
        tisch.nimm(chess.A1)
        tisch.steine.set_piece_at(chess.A8, chess.Piece(chess.ROOK, chess.WHITE))
        tisch.melde()
        self.assertAlmostEqual(sitzung.faellig(), tisch.jetzt + RUHE)
        tisch.warte(RUHE - 0.1)
        self.assertEqual(sitzung.lauf.gezogen, [])
        tisch.warte(0.1)
        self.assertEqual(sitzung.lauf.gezogen, [zug("a1a8")])
        self.assertIsNone(sitzung.faellig())
        tisch.warte(5)
        self.assertEqual(sitzung.lauf.gezogen, [zug("a1a8")])  # and only once

    def test_a_board_that_reports_late_needs_no_tick(self):
        sitzung, tisch = am_tisch("P1-04")
        tisch.baue(sitzung.lauf.aufgabe.brett())
        tisch.steine = chess.BaseBoard("R7/8/8/8/8/8/8/8")
        tisch.melde()
        tisch.jetzt += RUHE + 0.01
        tisch.melde()  # the same pieces again, later
        self.assertEqual(sitzung.lauf.gezogen, [zug("a1a8")])

    def test_a_wrong_move_is_explained_and_goes_back(self):
        sitzung, tisch = am_tisch("P1-04")
        tisch.baue(sitzung.lauf.aufgabe.brett())
        ansagen(sitzung)
        tisch.versetze(chess.A1, chess.B2)
        tisch.warte(1)
        lauf = sitzung.lauf
        self.assertEqual((lauf.zustand, lauf.fehler, lauf.meldung.art), (ZURUECK, 1, "verboten"))
        self.assertEqual(ansagen(sitzung), ["verboten", "zurueck"])
        self.assertEqual(sitzung.soll().board_fen(), "8/8/8/8/8/8/8/R7")
        self.assertEqual(sitzung.befund, brett.UNKLAR)
        tisch.warte(10)
        self.assertEqual(lauf.fehler, 1)  # the same pieces are not judged again
        tisch.nimm(chess.B2)
        self.assertEqual((lauf.zustand, sitzung.befund), (ZURUECK, brett.UNTERWEGS))
        tisch.setze(chess.A1, chess.Piece(chess.ROOK, chess.WHITE))
        self.assertEqual((lauf.zustand, sitzung.befund), (ZIEHEN, brett.GLEICH))
        self.assertEqual(lauf.meldung.art, "verboten")  # the reason stays to be read
        self.assertEqual(ansagen(sitzung), [])
        tisch.ziehe(lauf.stand, zug("a1a8"))
        tisch.ziehe(lauf.stand, zug("a8h8"))
        self.assertEqual((lauf.ergebnis, lauf.fehler), ("richtig", 1))

    def test_the_same_wrong_move_again_counts_again(self):
        sitzung, tisch = am_tisch("P1-04")
        tisch.baue(sitzung.lauf.aufgabe.brett())
        for mal in (1, 2):
            tisch.versetze(chess.A1, chess.B2)
            tisch.warte(1)
            self.assertEqual(sitzung.lauf.fehler, mal)
            tisch.versetze(chess.B2, chess.A1)
            self.assertEqual(sitzung.lauf.zustand, ZIEHEN)

    def test_from_a_wrong_move_straight_to_a_right_one(self):
        sitzung, tisch = am_tisch("P1-04")
        tisch.baue(sitzung.lauf.aufgabe.brett())
        tisch.versetze(chess.A1, chess.B2)
        tisch.warte(1)
        tisch.versetze(chess.B2, chess.A8)  # no stop at a1
        tisch.warte(1)
        lauf = sitzung.lauf
        self.assertEqual((lauf.zustand, lauf.gezogen, lauf.fehler), (ZIEHEN, [zug("a1a8")], 1))
        self.assertEqual(lauf.meldung.art, "weiter")

    def test_from_a_wrong_move_to_another_wrong_one(self):
        sitzung, tisch = am_tisch("P1-04")
        tisch.baue(sitzung.lauf.aufgabe.brett())
        tisch.versetze(chess.A1, chess.B2)
        tisch.warte(1)
        tisch.versetze(chess.B2, chess.C3)
        tisch.warte(1)
        self.assertEqual((sitzung.lauf.zustand, sitzung.lauf.fehler), (ZURUECK, 2))
        self.assertEqual(sitzung.lauf.meldung.zug, zug("a1c3"))

    def test_pieces_all_over_the_place_are_no_move(self):
        sitzung, tisch = am_tisch("P1-06")
        tisch.baue(sitzung.lauf.aufgabe.brett())
        ansagen(sitzung)
        tisch.versetze(chess.D6, chess.D5)
        tisch.versetze(chess.G6, chess.G5)
        tisch.warte(3)
        lauf = sitzung.lauf
        self.assertEqual((lauf.zustand, lauf.fehler, sitzung.befund), (ZIEHEN, 0, brett.UNKLAR))
        self.assertEqual(ansagen(sitzung), [])
        self.assertEqual(sitzung.soll().board_fen(), lauf.aufgabe.brett().board_fen())
        tisch.baue(lauf.aufgabe.brett())
        self.assertEqual(sitzung.befund, brett.GLEICH)

    def test_what_a_step_still_lacks_is_said(self):
        rochade, tisch = am_tisch("P4-01")
        tisch.baue(rochade.lauf.aufgabe.brett())
        tisch.versetze(chess.E1, chess.G1)
        tisch.warte(3)
        self.assertEqual((rochade.lauf.zwischen, rochade.befund), ("Jetzt noch der Turm.", brett.UNTERWEGS))
        self.assertEqual(rochade.status()["zwischen"], "Jetzt noch der Turm.")
        self.assertEqual(rochade.lauf.fehler, 0)
        tisch.versetze(chess.H1, chess.F1)
        tisch.warte(1)
        self.assertEqual((rochade.lauf.ergebnis, rochade.lauf.zwischen), ("richtig", None))

        vorbei, tisch = am_tisch("P5-03")
        tisch.baue(vorbei.lauf.aufgabe.brett())
        tisch.versetze(chess.E5, chess.D6)
        tisch.warte(3)
        self.assertEqual(vorbei.lauf.zwischen, "Nimm den geschlagenen Bauern vom Brett.")
        tisch.nimm(chess.D5)
        tisch.warte(1)
        self.assertEqual(vorbei.lauf.ergebnis, "richtig")

    def test_the_rook_first_is_told_how_castling_goes(self):
        sitzung, tisch = am_tisch("P4-01")
        tisch.baue(sitzung.lauf.aufgabe.brett())
        tisch.versetze(chess.H1, chess.F1)
        tisch.warte(1)
        lauf = sitzung.lauf
        self.assertEqual((lauf.zustand, lauf.meldung.text, lauf.fehler), (ZURUECK, "Bei der Rochade zieht zuerst der König.", 0))
        tisch.versetze(chess.E1, chess.G1)  # the king follows all the same: now it is the whole castling
        tisch.warte(1)
        self.assertEqual(lauf.ergebnis, "richtig")

    def test_a_pawn_becomes_a_piece_on_the_board(self):
        eigen = eigene(UMWANDLUNG)
        sitzung, tisch = am_tisch("T1-01", eigen)
        tisch.baue(sitzung.lauf.aufgabe.brett())
        tisch.versetze(chess.A7, chess.A8)
        tisch.warte(3)
        self.assertEqual(sitzung.lauf.zwischen, "Tausche den Bauern gegen eine neue Figur.")
        self.assertIsNone(sitzung.lauf.umwandlung)  # the question is for the display
        tisch.nimm(chess.A8)
        tisch.setze(chess.A8, chess.Piece(chess.QUEEN, chess.WHITE))
        tisch.warte(1)
        self.assertEqual(sitzung.lauf.ergebnis, "richtig")

    def test_a_mate_is_solved_like_any_move(self):
        sitzung, tisch = am_tisch("T1-01", eigene(MATT))
        tisch.baue(sitzung.lauf.aufgabe.brett())
        tisch.ziehe(sitzung.lauf.stand, zug("a1a8"))
        self.assertEqual(sitzung.lauf.ergebnis, "richtig")

    def test_lifting_a_piece_and_putting_it_back_is_nothing(self):
        sitzung, tisch = am_tisch("P3-02")
        tisch.baue(sitzung.lauf.aufgabe.brett())
        schritt = sitzung.schritt
        for feld, stein in sorted(sitzung.lauf.stand.piece_map().items()):
            tisch.nimm(feld)
            tisch.warte(2)
            self.assertEqual(sitzung.befund, brett.UNTERWEGS)
            tisch.setze(feld, stein)
            tisch.warte(2)
        self.assertEqual((sitzung.lauf.fehler, sitzung.lauf.gezogen, sitzung.schritt), (0, [], schritt))

    def test_nothing_is_read_from_the_board_while_the_task_is_set_up(self):
        sitzung, tisch = am_tisch("P1-04", steine="8/8/8/8/8/8/8/1R6")
        tisch.versetze(chess.B1, chess.B8)  # looks like a move, but there is no position yet
        tisch.warte(2)
        self.assertEqual((sitzung.lauf.zustand, sitzung.lauf.fehler, sitzung.lauf.gezogen), (AUFSTELLEN, 0, []))
        tisch.versetze(chess.B8, chess.A1)
        self.assertEqual(sitzung.lauf.zustand, ZIEHEN)

    def test_pieces_that_already_stand_begin_the_task_at_once(self):
        sitzung, tisch = am_tisch("P1-04", steine="8/8/8/8/8/8/8/R7")
        self.assertEqual(sitzung.lauf.zustand, ZIEHEN)
        self.assertEqual(ansagen(sitzung), ["aufbauen", "steht"])

    def test_the_next_task_begins_with_setting_up_again(self):
        sitzung, tisch = am_tisch("P1-04")
        tisch.baue(sitzung.lauf.aufgabe.brett())
        tisch.ziehe(sitzung.lauf.stand, zug("a1a8"))
        tisch.ziehe(sitzung.lauf.stand, zug("a8h8"))
        ansagen(sitzung)
        sitzung.aktion("weiter", {}, tisch.jetzt)
        self.assertEqual((sitzung.lauf.aufgabe.id, sitzung.lauf.zustand), ("P1-05", AUFSTELLEN))
        self.assertEqual(ansagen(sitzung), ["aufbauen"])
        tisch.baue(sitzung.lauf.aufgabe.brett())
        self.assertEqual(sitzung.lauf.zustand, ZIEHEN)


class GedrehtTest(unittest.TestCase):
    def test_a_player_on_the_other_side_is_asked_once(self):
        sitzung, tisch = am_tisch("P1-04", steine="8/8/8/8/8/8/8/8")
        self.assertFalse(sitzung.fragt_gedreht)
        tisch.setze(chess.H8, chess.Piece(chess.ROOK, chess.WHITE))  # a1 as seen from the other side
        self.assertTrue(sitzung.fragt_gedreht)
        self.assertEqual(sitzung.lauf.zustand, AUFSTELLEN)
        status = sitzung.status()
        self.assertEqual(status["frage"], {"art": "gedreht", "text": "Sitzt du auf der anderen Seite des Bretts?"})
        self.assertIn("gedreht", status["kann"])
        sitzung.aktion("gedreht", {"wert": True}, tisch.jetzt)
        self.assertEqual((sitzung.gedreht, sitzung.fragt_gedreht, sitzung.lauf.zustand), (True, False, ZIEHEN))
        self.assertEqual(sitzung.sicht().board_fen(), "8/8/8/8/8/8/8/R7")
        self.assertEqual(sitzung.status()["brett"]["gedreht"], True)
        tisch.versetze(chess.H8, chess.H1)  # a1 to a8 for the player
        tisch.warte(1)
        self.assertEqual(sitzung.lauf.gezogen, [zug("a1a8")])
        tisch.versetze(chess.H1, chess.A1)
        tisch.warte(1)
        self.assertEqual(sitzung.lauf.ergebnis, "richtig")
        sitzung.aktion("weiter", {}, tisch.jetzt)  # and it stays so for the next task
        self.assertTrue(sitzung.gedreht)

    def test_no_means_no(self):
        sitzung, tisch = am_tisch("P1-04", steine="8/8/8/8/8/8/8/8")
        tisch.setze(chess.H8, chess.Piece(chess.ROOK, chess.WHITE))
        sitzung.aktion("gedreht", {"wert": False}, tisch.jetzt)
        self.assertEqual((sitzung.gedreht, sitzung.fragt_gedreht, sitzung.lauf.zustand), (False, False, AUFSTELLEN))
        tisch.nimm(chess.H8)
        tisch.setze(chess.H8, chess.Piece(chess.ROOK, chess.WHITE))
        self.assertFalse(sitzung.fragt_gedreht)  # not asked again
        with self.assertRaises(Abgelehnt):
            sitzung.aktion("gedreht", {"wert": True}, tisch.jetzt)

    def test_a_wrong_yes_can_be_taken_back(self):
        """A tap by mistake must not last for the lesson: set up the right way round, the question comes again."""
        sitzung, tisch = am_tisch("P1-04", steine="8/8/8/8/8/8/8/8")
        tisch.setze(chess.H8, chess.Piece(chess.ROOK, chess.WHITE))
        sitzung.aktion("gedreht", {"wert": True}, tisch.jetzt)
        self.assertEqual((sitzung.gedreht, sitzung.lauf.zustand), (True, ZIEHEN))
        tisch.versetze(chess.H8, chess.A1)  # the player sits where White sits after all, and sets it up again
        tisch.warte(1)
        sitzung.aktion("nochmal", {}, tisch.jetzt)
        self.assertEqual((sitzung.fragt_gedreht, sitzung.lauf.zustand), (True, AUFSTELLEN))
        self.assertEqual(sitzung.status()["frage"], {"art": "gedreht", "text": "Sitzt du jetzt auf der Seite von Weiß?"})
        sitzung.aktion("gedreht", {"wert": True}, tisch.jetzt)
        self.assertEqual((sitzung.gedreht, sitzung.fragt_gedreht, sitzung.lauf.zustand), (False, False, ZIEHEN))
        self.assertEqual(sitzung.sicht().board_fen(), "8/8/8/8/8/8/8/R7")

    def test_no_is_for_the_pieces_as_they_stand(self):
        sitzung, tisch = am_tisch("P1-04", steine="8/8/8/8/8/8/8/8")
        tisch.setze(chess.H8, chess.Piece(chess.ROOK, chess.WHITE))
        sitzung.aktion("gedreht", {"wert": True}, tisch.jetzt)
        tisch.versetze(chess.H8, chess.A1)
        tisch.warte(1)
        sitzung.aktion("nochmal", {}, tisch.jetzt)
        self.assertTrue(sitzung.fragt_gedreht)
        sitzung.aktion("gedreht", {"wert": False}, tisch.jetzt)  # no: still on the other side
        self.assertEqual((sitzung.gedreht, sitzung.fragt_gedreht, sitzung.lauf.zustand), (True, False, AUFSTELLEN))
        tisch.versetze(chess.A1, chess.B1)
        self.assertFalse(sitzung.fragt_gedreht)
        tisch.versetze(chess.B1, chess.A1)
        self.assertFalse(sitzung.fragt_gedreht)  # the same pieces, the same answer
        tisch.versetze(chess.A1, chess.H8)
        self.assertEqual((sitzung.fragt_gedreht, sitzung.lauf.zustand), (False, ZIEHEN))

    def test_a_no_is_forgotten_when_the_side_changes(self):
        """Two tasks that look like each other from the two sides: the answer to one is none to the other."""
        unten = {"art": "weg", "fen": "8/8/8/8/8/8/8/R7 w - - 0 1", "figur": "a1", "ziel": "a7", "zuege_min": 1, "loesung": ["a1a7"]}
        oben = {"art": "weg", "fen": "7R/8/8/8/8/8/8/8 w - - 0 1", "figur": "h8", "ziel": "h2", "zuege_min": 1, "loesung": ["h8h2"]}
        daneben = {"art": "weg", "fen": "8/8/8/8/8/8/8/1R6 w - - 0 1", "figur": "b1", "ziel": "b7", "zuege_min": 1, "loesung": ["b1b7"]}
        sitzung, tisch = am_tisch("T1-01", eigene(unten, oben, daneben), steine="8/8/8/8/8/8/8/8")
        tisch.setze(chess.H8, chess.Piece(chess.ROOK, chess.WHITE))
        sitzung.aktion("gedreht", {"wert": False}, tisch.jetzt)  # no, the rook just stands wrong
        sitzung.aktion("aufgabe", {"id": "T1-03"}, tisch.jetzt)
        tisch.versetze(chess.H8, chess.G8)
        self.assertTrue(sitzung.fragt_gedreht)
        sitzung.aktion("gedreht", {"wert": True}, tisch.jetzt)  # a tap by mistake
        self.assertEqual((sitzung.gedreht, sitzung.lauf.zustand), (True, ZIEHEN))
        sitzung.aktion("aufgabe", {"id": "T1-02"}, tisch.jetzt)
        tisch.versetze(chess.G8, chess.H8)  # the pieces of the first answer, but another question
        self.assertEqual((sitzung.fragt_gedreht, sitzung.lauf.zustand), (True, AUFSTELLEN))
        sitzung.aktion("gedreht", {"wert": True}, tisch.jetzt)
        self.assertEqual((sitzung.gedreht, sitzung.lauf.zustand), (False, ZIEHEN))

    def test_a_position_that_looks_the_same_from_both_sides_asks_nothing(self):
        gleich = {"art": "weg", "fen": "7R/8/8/8/8/8/8/R7 w - - 0 1", "figur": "a1", "ziel": "a7", "zuege_min": 1, "loesung": ["a1a7"]}
        sitzung, tisch = am_tisch("T1-01", eigene(gleich), steine="8/8/8/8/8/8/8/8")
        tisch.setze(chess.A1, chess.Piece(chess.ROOK, chess.WHITE))
        tisch.setze(chess.H8, chess.Piece(chess.ROOK, chess.WHITE))
        self.assertEqual((sitzung.fragt_gedreht, sitzung.lauf.zustand), (False, ZIEHEN))


class OhneBrettTest(unittest.TestCase):
    def test_a_whole_lesson_on_the_display(self):
        for eine in lektionen():
            sitzung = Sitzung(eine, jetzt=0.0)
            self.assertEqual(sitzung.status()["lektion"]["anzahl"], len(eine.ablauf()))
            for stelle, aufgabe in enumerate(eine.ablauf(), start=1):
                with self.subTest(aufgabe.id):
                    status = sitzung.status()
                    self.assertEqual((status["aufgabe"]["id"], status["aufgabe"]["ort"], status["lektion"]["stelle"]), (aufgabe.id, DISPLAY, stelle))
                    self.assertNotIn("weiter", status["kann"])
                    if aufgabe.art == "felder":
                        sitzung.aktion("felder", {"felder": [chess.square_name(feld) for feld in aufgabe.felder]}, 1.0)
                    elif aufgabe.art == "frage":
                        sitzung.aktion("antwort", {"wert": aufgabe.antwort}, 1.0)
                    else:
                        for einer in aufgabe.zuege if aufgabe.alle or aufgabe.art != "zug" else aufgabe.zuege[:1]:
                            sitzung.aktion("zug", {"zug": einer.uci()}, 1.0)
                    status = sitzung.status()
                    self.assertEqual((status["zustand"], status["ergebnis"]), (GELOEST, "richtig"))
                    self.assertEqual(status["kann"], ["aufgabe", "nochmal", "weiter"])
                    sitzung.aktion("weiter", {}, 2.0)
            self.assertTrue(sitzung.fertig)
            self.assertEqual(sitzung.status()["zustand"], FERTIG)
            self.assertEqual(sitzung.status()["kann"], ["aufgabe", "nochmal"])
            self.assertEqual(set(sitzung.ergebnisse.values()), {"richtig"})
            wirkungen = sitzung.nimm_wirkungen()
            self.assertEqual(wirkungen[-1], ("ansage", "fertig"))
            self.assertEqual(len([wirkung for wirkung in wirkungen if wirkung[0] == "verbuche"]), len(eine.ablauf()))
            self.assertEqual(sitzung.nimm_wirkungen(), [])
            with self.assertRaises(Abgelehnt):
                sitzung.aktion("weiter", {}, 3.0)

    def test_tasks_kept_in_reserve_are_not_given(self):
        sitzung = Sitzung(lektion("P.3"))
        self.assertNotIn("P3-11", [eine["id"] for eine in sitzung.status()["lektion"]["aufgaben"]])
        with self.assertRaises(Abgelehnt) as gefangen:
            sitzung.aktion("aufgabe", {"id": "P3-11"}, 0.0)
        self.assertEqual(gefangen.exception.grund, "keine_aufgabe")
        with self.assertRaises(Abgelehnt):
            Sitzung(lektion("P.3"), aufgabe="P3-11")

    def test_the_state_tells_no_solution_before_the_end(self):
        for eine in alle_aufgaben():
            if eine.reserve:
                continue
            with self.subTest(eine.id):
                sitzung = Sitzung(lektion_von(eine.id), aufgabe=eine.id)
                status = sitzung.status()
                text = json.dumps(status, ensure_ascii=False)
                self.assertIsNone(status["loesung"])
                self.assertIsNone(status["erklaerung"])
                self.assertNotIn("zuege_min", status["zaehler"])
                self.assertNotIn(eine.erklaerung.standard, text)
                if eine.art != "frage":  # there the move is the question
                    for einer in eine.zuege:
                        self.assertNotIn(einer.uci(), text)
                sitzung.aktion("loesung", {}, 1.0)
                status = sitzung.status()
                self.assertEqual((status["zustand"], status["ergebnis"], status["tippstufe"]), (GEZEIGT, "gezeigt", 4))
                self.assertEqual(status["erklaerung"], eine.erklaerung.standard)
                self.assertEqual(status["loesung"]["zuege"], [einer.uci() for einer in eine.zuege])
                self.assertEqual(status["loesung"]["felder"], [chess.square_name(feld) for feld in eine.felder])
                self.assertEqual(status["loesung"]["antwort"], eine.antwort)
                json.dumps(status)

    def test_a_forbidden_move_in_a_question_is_marked_at_the_end(self):
        sitzung = Sitzung(lektion("P.3"), aufgabe="P3-04")
        sitzung.aktion("antwort", {"wert": True}, 1.0)
        status = sitzung.status()
        self.assertEqual((status["zustand"], status["ergebnis"]), (GEZEIGT, "falsch"))
        self.assertEqual(status["loesung"]["grund"], texte.GRUND_SAETZE["koenig_ins_schach"])
        self.assertIn("c4", status["loesung"]["markiert"])  # the bishop that guards the rook

    def test_the_wording_follows_the_age(self):
        kinder = Sitzung(lektion("P.1"), altersstufe="kinder").status()
        gross = Sitzung(lektion("P.1"), altersstufe="erwachsene").status()
        self.assertTrue(kinder["lektion"]["einleitung"].startswith("Der Turm fährt"))
        self.assertTrue(gross["lektion"]["einleitung"].startswith("Der Turm zieht"))

    def test_what_a_page_sends_is_checked(self):
        sitzung = Sitzung(lektion("P.1"), aufgabe="P1-04")
        for name, daten, grund in (
            ("zug", {}, "kein_zug"),
            ("zug", {"zug": "a1"}, "kein_zug"),
            ("zug", {"zug": 7}, "kein_zug"),
            ("zug", {"zug": "a1a1"}, "kein_zug"),
            ("zug", {"zug": "0000"}, "kein_zug"),
            ("felder", {"felder": ["a1"]}, "jetzt_nicht"),
            ("antwort", {"wert": True}, "jetzt_nicht"),
            ("antwort", {"wert": "ja"}, "kein_zug"),
            ("weiter", {}, "jetzt_nicht"),
            ("am_display", {}, "jetzt_nicht"),
            ("gedreht", {"wert": True}, "jetzt_nicht"),
            ("aufgabe", {"id": "nix"}, "keine_aufgabe"),
            ("aufgabe", {}, "keine_aufgabe"),
            ("start", {}, "unbekannt"),
            ("", {}, "unbekannt"),
        ):
            with self.subTest(name, daten=daten):
                vorher = json.dumps(sitzung.status())
                with self.assertRaises(Abgelehnt) as gefangen:
                    sitzung.aktion(name, daten, 1.0)
                self.assertEqual(gefangen.exception.grund, grund)
                self.assertEqual(json.dumps(sitzung.status()), vorher)
                self.assertEqual(sitzung.nimm_wirkungen(), [])
        felder = Sitzung(lektion("P.1"), aufgabe="P1-01")
        for daten in ({"felder": "e5"}, {"felder": ["e9"]}, {"felder": [3]}, {"felder": ["e5"] * 65}, {}):
            with self.assertRaises(Abgelehnt):
                felder.aktion("felder", daten, 1.0)
        self.assertEqual(felder.lauf.fehler, 0)

    def test_every_action_a_page_may_send_is_known(self):
        sitzung = Sitzung(lektion("P.1"))
        for name in AKTIONEN:
            try:
                sitzung.aktion(name, {}, 0.0)
            except Abgelehnt as absage:
                self.assertNotEqual(absage.grund, "unbekannt", name)

    def test_the_same_task_again_and_another_one(self):
        sitzung = Sitzung(lektion("P.1"), aufgabe="P1-04")
        sitzung.aktion("zug", {"zug": "a1b2"}, 1.0)
        self.assertEqual(sitzung.lauf.fehler, 1)
        sitzung.aktion("nochmal", {}, 2.0)
        self.assertEqual((sitzung.lauf.aufgabe.id, sitzung.lauf.fehler, sitzung.lauf.meldung), ("P1-04", 0, None))
        sitzung.aktion("aufgabe", {"id": "P1-07"}, 3.0)
        self.assertEqual((sitzung.lauf.aufgabe.id, sitzung.status()["lektion"]["stelle"]), ("P1-07", 7))
        self.assertEqual(sitzung.ergebnisse, {})  # nothing was finished

    def test_a_task_is_booked_once_and_again_after_a_new_attempt(self):
        sitzung = Sitzung(lektion("P.1"), aufgabe="P1-04")
        sitzung.aktion("tipp", {}, 1.0)
        sitzung.aktion("zug", {"zug": "a1b2"}, 1.0)
        for einer in ("a1a2", "a2a8", "a8h8"):
            sitzung.aktion("zug", {"zug": einer}, 1.0)
        self.assertEqual([w for w in sitzung.nimm_wirkungen() if w[0] == "verbuche"], [("verbuche", "P.1", "P1-04", "umweg", 1, 1)])
        self.assertEqual(sitzung.status()["zaehler"]["zuege_min"], 2)
        sitzung.aktion("nochmal", {}, 2.0)
        self.assertEqual(sitzung.nimm_wirkungen(), [])
        sitzung.aktion("loesung", {}, 3.0)
        self.assertEqual(sitzung.nimm_wirkungen(), [("verbuche", "P.1", "P1-04", "gezeigt", 4, 0)])
        self.assertEqual(sitzung.ergebnisse, {"P1-04": "gezeigt"})

    def test_the_step_goes_up_when_a_tap_would_mean_something_else(self):
        sitzung = Sitzung(lektion("P.1"), aufgabe="P1-04")
        erster = sitzung.schritt
        self.assertEqual(sitzung.status()["schritt"], erster)
        sitzung.aktion("zug", {"zug": "a1a8"}, 1.0)
        zweiter = sitzung.schritt
        self.assertGreater(zweiter, erster)
        with self.assertRaises(Abgelehnt):
            sitzung.aktion("weiter", {}, 1.0)
        self.assertEqual(sitzung.schritt, zweiter)  # a refusal changes nothing
        sitzung.aktion("tipp", {}, 1.0)
        self.assertGreater(sitzung.schritt, zweiter)
        vorher = sitzung.schritt
        sitzung.aktion("zug", {"zug": "a8h8"}, 1.0)
        sitzung.aktion("weiter", {}, 1.0)
        self.assertGreaterEqual(sitzung.schritt, vorher + 2)

    def test_the_question_for_the_piece_of_a_pawn(self):
        sitzung = Sitzung(eigene(UMWANDLUNG))
        sitzung.aktion("zug", {"zug": "a7a8"}, 1.0)
        status = sitzung.status()
        self.assertEqual(status["frage"], {"art": "umwandlung", "text": "In welche Figur soll sich der Bauer verwandeln?", "von": "a7", "nach": "a8"})
        self.assertEqual(status["zaehler"]["fehler"], 0)
        sitzung.aktion("zug", {"zug": "a7a8q"}, 1.0)
        self.assertEqual(sitzung.status()["ergebnis"], "richtig")
        self.assertIsNone(sitzung.status()["frage"])


class BrettUndDisplayTest(unittest.TestCase):
    def test_on_the_display_the_board_is_not_looked_at(self):
        sitzung, tisch = am_tisch("P1-01")
        self.assertEqual(sitzung.lauf.ort, DISPLAY)
        self.assertEqual(ansagen(sitzung), ["display"])
        self.assertIsNone(sitzung.soll())
        tisch.versetze(chess.E2, chess.E4)
        tisch.warte(2)
        self.assertIsNone(sitzung.befund)
        self.assertEqual(sitzung.lauf.fehler, 0)
        self.assertEqual(sitzung.status()["brett"]["steine"], tisch.steine.board_fen())

    def test_a_move_for_a_task_on_the_board_is_made_there(self):
        sitzung, tisch = am_tisch("P1-04")
        for zustand in (AUFSTELLEN, ZIEHEN):
            self.assertEqual(sitzung.lauf.zustand, zustand)
            with self.assertRaises(Abgelehnt) as gefangen:
                sitzung.aktion("zug", {"zug": "a1a8"}, tisch.jetzt)
            self.assertEqual(gefangen.exception.grund, "am_brett")
            self.assertNotIn("zug", sitzung.kann())
            tisch.baue(sitzung.lauf.aufgabe.brett())

    def test_a_task_can_be_taken_to_the_display(self):
        sitzung, tisch = am_tisch("P1-04")
        self.assertIn("am_display", sitzung.kann())
        sitzung.aktion("am_display", {}, tisch.jetzt)
        self.assertEqual((sitzung.lauf.ort, sitzung.lauf.zustand, sitzung.soll()), (DISPLAY, ZIEHEN, None))
        sitzung.aktion("zug", {"zug": "a1a8"}, tisch.jetzt)
        sitzung.aktion("zug", {"zug": "a8h8"}, tisch.jetzt)
        self.assertEqual(sitzung.lauf.ergebnis, "richtig")
        sitzung.aktion("weiter", {}, tisch.jetzt)
        self.assertEqual(sitzung.lauf.ort, BRETT)  # the next one is for the board again

    def test_help_and_solution_work_while_the_pieces_are_set_up(self):
        sitzung, tisch = am_tisch("P1-04")
        sitzung.aktion("tipp", {}, tisch.jetzt)
        self.assertEqual(sitzung.status()["tipp"]["stufe"], "idee")
        sitzung.aktion("loesung", {}, tisch.jetzt)
        self.assertEqual(sitzung.lauf.zustand, GEZEIGT)
        tisch.baue(sitzung.lauf.aufgabe.brett())  # nobody looks any more
        self.assertEqual(sitzung.lauf.zustand, GEZEIGT)

    def test_without_the_board_tasks_begin_on_the_display(self):
        sitzung = Sitzung(lektion("P.1"), mit_brett=True, aufgabe="P1-04", verbunden=False)
        self.assertEqual((sitzung.lauf.ort, sitzung.status()["brett"]["verbunden"]), (DISPLAY, False))
        sitzung.verbunden(True, 1.0)
        sitzung.aktion("nochmal", {}, 2.0)
        self.assertEqual(sitzung.lauf.ort, BRETT)

    def test_a_board_that_goes_away_in_the_middle(self):
        sitzung, tisch = am_tisch("P1-04")
        tisch.baue(sitzung.lauf.aufgabe.brett())
        tisch.nimm(chess.A1)
        tisch.steine.set_piece_at(chess.A8, chess.Piece(chess.ROOK, chess.WHITE))
        tisch.melde()
        sitzung.verbunden(False, tisch.jetzt)
        self.assertIsNone(sitzung.faellig())
        tisch.warte(3)
        self.assertEqual(sitzung.lauf.gezogen, [])  # what a lost board showed last is not trusted
        self.assertIn("am_display", sitzung.kann())
        sitzung.verbunden(True, tisch.jetzt)
        tisch.melde()
        tisch.warte(1)
        self.assertEqual(sitzung.lauf.gezogen, [zug("a1a8")])

    def test_pieces_nobody_knows(self):
        sitzung, tisch = am_tisch("P1-04")
        sitzung.stellung(None, tisch.jetzt)
        self.assertIsNone(sitzung.sicht())
        self.assertIsNone(sitzung.status()["brett"]["steine"])
        self.assertEqual(sitzung.lauf.zustand, AUFSTELLEN)

    def test_the_ways_of_a_hand_are_really_different(self):
        self.assertEqual(GRIFF, 0.2)
        board = chess.Board("4k3/8/8/8/8/8/8/4K2R w K - 0 1")
        self.assertEqual(len(handgriffe(board, zug("e1g1"))), 3)


if __name__ == "__main__":
    unittest.main()
