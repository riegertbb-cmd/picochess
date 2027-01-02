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

"""One attempt at one task (trainer/ablauf.py)."""

import functools
import json
import unittest
from pathlib import Path
from unittest import mock

import chess

from trainer import lektion, regeln, texte
from trainer.ablauf import ANTWORTEN, AUFSTELLEN, BRETT, DISPLAY, GELOEST, GEZEIGT, ZIEHEN, ZURUECK, Abgelehnt, Aufgabenlauf

ORDNER = Path(__file__).resolve().parent.parent / "lektionen"


@functools.lru_cache(maxsize=None)
def lektionen():
    gelesen, fehler = lektion.lade_ordner()
    assert not fehler, fehler
    return tuple(gelesen)


def alle_aufgaben():
    return [aufgabe for eine in lektionen() for aufgabe in eine.aufgaben]


def aufgabe(kennung):
    return next(eine for eine in alle_aufgaben() if eine.id == kennung)


def eigene(*aufgaben):
    """Return a lesson with tasks of the test's own. The reader checks them like any other."""
    daten = json.loads((ORDNER / "p1-turm.json").read_text(encoding="utf-8"))
    daten["id"] = "T.1"
    daten["aufgaben"] = []
    for nummer, eine in enumerate(aufgaben, start=1):
        voll = {"id": f"T1-{nummer:02d}", "titel": "Probe", "aufgabe": "Zieh.", "erklaerung": "So.", "quelle": {"herkunft": "eigen"}}
        voll.update(eine)
        daten["aufgaben"].append(voll)
    return lektion.lies_lektion(daten)


UMWANDLUNG = {"art": "zug", "fen": "8/P7/8/8/8/8/8/8 w - - 0 1", "bedingung": "frei", "loesung": ["a7a8q"]}
MATT = {"art": "zug", "fen": "6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1", "bedingung": "matt", "loesung": ["a1a8"], "letzter_zug": "h8g8"}


def zug(text):
    return chess.Move.from_uci(text)


def loese(lauf):
    """Give the answer of the lesson file."""
    eine = lauf.aufgabe
    if eine.art == "felder":
        lauf.waehle(eine.felder)
    elif eine.art == "frage":
        lauf.antworte(eine.antwort)
    elif eine.art == "zug" and not eine.alle:
        lauf.ziehe(eine.zuege[0])
    else:
        for einer in eine.zuege:
            lauf.ziehe(einer)


def verbotener_zug(board):
    """Return a move of a piece of the side to move that no rule allows."""
    for von, stein in sorted(board.piece_map().items()):
        if stein.color != board.turn:
            continue
        for nach in chess.SQUARES:
            einer = chess.Move(von, nach)
            urteil = regeln.pruefe_zug(board, einer)
            if not urteil.erlaubt and urteil.hinweis is None and nach != von:
                return einer
    raise AssertionError("every move is allowed")


class JedeAufgabeTest(unittest.TestCase):
    def test_there_are_all_of_them(self):
        self.assertEqual(len(alle_aufgaben()), 59)
        self.assertEqual({eine.art for eine in alle_aufgaben()}, {"felder", "weg", "sammeln", "zug", "frage", "folge"})

    def test_the_solution_of_the_file_solves_it(self):
        for eine in alle_aufgaben():
            with self.subTest(eine.id):
                lauf = Aufgabenlauf(eine)
                self.assertEqual(lauf.ort, DISPLAY)
                self.assertEqual(lauf.zustand, ANTWORTEN if eine.art in ("felder", "frage") else ZIEHEN)
                self.assertFalse(lauf.zu_ende)
                loese(lauf)
                self.assertEqual((lauf.zustand, lauf.ergebnis, lauf.fehler, lauf.tippstufe), (GELOEST, "richtig", 0, 0))
                self.assertTrue(lauf.zu_ende)
                self.assertEqual(lauf.ansagen[-1], "geloest")
                self.assertIsNone(lauf.tipp)
                for nochmal in (lambda: loese(lauf), lauf.zeige_loesung, lauf.gib_tipp):
                    with self.assertRaises(Abgelehnt):
                        nochmal()
                self.assertEqual(lauf.ergebnis, "richtig")

    def test_a_move_that_no_rule_allows_is_a_mistake_and_changes_nothing(self):
        for eine in alle_aufgaben():
            if eine.art in ("felder", "frage"):
                continue
            with self.subTest(eine.id):
                lauf = Aufgabenlauf(eine)
                vorher = lauf.stand.fen(en_passant="fen")
                falsch = verbotener_zug(lauf.stand)
                urteil = regeln.pruefe_zug(lauf.stand, falsch)
                lauf.ziehe(falsch)
                self.assertEqual((lauf.fehler, lauf.zustand), (1, ZIEHEN))
                self.assertEqual(lauf.meldung.art, "verboten")
                self.assertEqual(lauf.meldung.text, texte.satz(urteil))
                self.assertEqual(lauf.meldung.zug, falsch)
                self.assertEqual(lauf.stand.fen(en_passant="fen"), vorher)
                self.assertEqual(lauf.ansagen, ["verboten"])
                loese(lauf)
                self.assertEqual((lauf.ergebnis, lauf.fehler), ("richtig", 1))

    def test_an_allowed_move_that_is_not_asked_for_is_no_mistake(self):
        gesehen = 0
        for eine in alle_aufgaben():
            if eine.art not in ("zug", "folge"):
                continue
            lauf = Aufgabenlauf(eine)
            gesucht = eine.zuege[:1] if eine.art == "folge" else eine.zuege
            andere = [einer for einer in regeln.erlaubte_zuege(lauf.stand) if einer not in gesucht]
            for anderer in andere:
                with self.subTest(eine.id, zug=anderer.uci()):
                    vorher = lauf.stand.fen(en_passant="fen")
                    lauf.ziehe(anderer)
                    self.assertEqual(lauf.meldung.art, "nicht_gefragt")
                    self.assertEqual((lauf.fehler, lauf.zustand, lauf.gezogen, lauf.gefunden), (0, ZIEHEN, [], []))
                    self.assertEqual(lauf.stand.fen(en_passant="fen"), vorher)
                    gesehen += 1
        self.assertGreater(gesehen, 50)

    def test_the_solution_can_be_shown_at_any_time(self):
        for eine in alle_aufgaben():
            with self.subTest(eine.id):
                lauf = Aufgabenlauf(eine)
                lauf.zeige_loesung()
                self.assertEqual((lauf.zustand, lauf.ergebnis, lauf.tippstufe), (GEZEIGT, "gezeigt", 4))
                self.assertEqual(lauf.ansagen, [])  # nothing to cheer about
                with self.assertRaises(Abgelehnt):
                    loese(lauf)

    def test_help_comes_in_steps_and_is_counted(self):
        for eine in alle_aufgaben():
            with self.subTest(eine.id):
                lauf = Aufgabenlauf(eine)
                stufen = []
                while lauf.hat_tipp():
                    lauf.gib_tipp()
                    stufen.append(lauf.tipp.stufe)
                    self.assertTrue(lauf.tipp.text)
                    self.assertEqual(lauf.tippstufe, ("idee", "figur", "feld").index(lauf.tipp.stufe) + 1)
                with self.assertRaises(Abgelehnt):
                    lauf.gib_tipp()
                self.assertEqual(stufen[0], "idee")  # every task of the lessons has one
                self.assertEqual(stufen, sorted(stufen, key=("idee", "figur", "feld").index))
                if eine.art in ("felder", "frage"):
                    self.assertEqual(stufen, ["idee"])  # piece and square would be the answer
                elif eine.art in ("weg", "sammeln"):
                    self.assertEqual(stufen, ["idee", "feld"])  # the task has named the piece
                else:
                    self.assertEqual(stufen, ["idee", "figur", "feld"])
                self.assertFalse(lauf.zu_ende)
                loese(lauf)
                self.assertEqual((lauf.ergebnis, lauf.tippstufe), ("richtig", len(("idee", "figur", "feld")[: ("idee", "figur", "feld").index(stufen[-1]) + 1])))

    def test_the_square_of_the_help_leads_along_a_shortest_way(self):
        for eine in alle_aufgaben():
            if eine.art not in ("weg", "sammeln"):
                continue
            for umweg in (False, True):
                with self.subTest(eine.id, umweg=umweg):
                    lauf = Aufgabenlauf(eine)
                    if umweg:  # a first move of the player's own; from there the help knows a way as well
                        erster = next(einer for einer in lauf._lage.zuege() if einer != eine.zuege[0])
                        lauf.ziehe(erster)
                    for _ in range(12):
                        if lauf.zu_ende:
                            break
                        lauf.gib_tipp()
                        if lauf.tipp.stufe == "idee":
                            lauf.gib_tipp()
                        self.assertEqual(lauf.tipp.stufe, "feld")
                        (feld,) = lauf.tipp.felder
                        lauf.ziehe(chess.Move(lauf._lage.figur, feld))
                    self.assertEqual(lauf.zustand, GELOEST)
                    if not umweg:
                        self.assertEqual((lauf.ergebnis, len(lauf.gezogen)), ("richtig", eine.zuege_min))

    def test_asking_whether_there_is_help_never_calculates(self):
        """A page asks with every picture; the search for a way may take a moment and is done once, on request."""
        eine = aufgabe("P1-10")
        lauf = Aufgabenlauf(eine)
        erster = next(einer for einer in lauf._lage.zuege() if einer != eine.zuege[0])
        with mock.patch("trainer.ablauf._suche_schritt", side_effect=AssertionError("searched")):
            self.assertIsNone(lauf.rechne_vor())  # on the way of the lesson nothing has to be found
            lauf.ziehe(erster)
            lauf.gib_tipp()  # the idea
            for _ in range(3):
                self.assertTrue(lauf.hat_tipp())
        suche = lauf.rechne_vor()
        self.assertIsNotNone(suche)
        gezogen = list(lauf.gezogen)
        suche()  # as in another thread: the attempt itself is not touched
        self.assertEqual((lauf.gezogen, lauf.tipp.stufe), (gezogen, "idee"))
        self.assertIsNone(lauf.rechne_vor())
        with mock.patch("trainer.ablauf._suche_schritt", side_effect=AssertionError("searched again")):
            lauf.gib_tipp()
            self.assertEqual(lauf.tipp.stufe, "feld")
            self.assertFalse(lauf.hat_tipp())
        lauf.zeige_loesung()
        self.assertIsNone(lauf.rechne_vor())

    def test_a_search_that_finds_nothing_gives_no_help(self):
        eine = aufgabe("P1-10")
        lauf = Aufgabenlauf(eine)
        lauf.ziehe(next(einer for einer in lauf._lage.zuege() if einer != eine.zuege[0]))
        lauf.gib_tipp()
        with mock.patch("trainer.ablauf.TIPP_BUDGET", 3):
            self.assertTrue(lauf.hat_tipp())  # nobody knows yet
            with self.assertRaises(Abgelehnt):
                lauf.gib_tipp()
            self.assertFalse(lauf.hat_tipp())
        self.assertEqual((lauf.tipp.stufe, lauf.tippstufe), ("idee", 1))

    def test_the_help_for_a_move_names_piece_and_square_of_a_move_not_found_yet(self):
        lauf = Aufgabenlauf(aufgabe("P3-01"))  # all four moves of the king
        lauf.ziehe(zug("e1d1"))
        lauf.gib_tipp(), lauf.gib_tipp()
        self.assertEqual((lauf.tipp.stufe, lauf.tipp.text), ("figur", "Zieh mit dem König."))
        lauf.gib_tipp()
        self.assertEqual((lauf.tipp.stufe, lauf.tipp.felder), ("feld", (chess.E1,)))
        lauf = Aufgabenlauf(aufgabe("P5-01"))  # white pawn, then the black one
        lauf.ziehe(zug("e2e4"))
        lauf.gib_tipp(), lauf.gib_tipp(), lauf.gib_tipp()
        self.assertEqual(lauf.tipp.felder, (chess.D4,))


class ZuegeTest(unittest.TestCase):
    def test_a_longer_way_is_a_detour(self):
        lauf = Aufgabenlauf(aufgabe("P1-04"))
        for einer in ("a1a2", "a2a8", "a8h8"):
            self.assertFalse(lauf.zu_ende)
            lauf.ziehe(zug(einer))
        self.assertEqual((lauf.zustand, lauf.ergebnis), (GELOEST, "umweg"))
        self.assertEqual(lauf.meldung.text, "Geschafft in 3 Zügen. Es geht aber in 2 Zügen.")
        self.assertEqual(lauf.ansagen, ["weiter", "weiter", "umweg"])

    def test_another_shortest_way_is_as_good(self):
        lauf = Aufgabenlauf(aufgabe("P1-04"))
        lauf.ziehe(zug("a1h1"))
        self.assertEqual(lauf.meldung.art, "weiter")
        lauf.ziehe(zug("h1h8"))
        self.assertEqual(lauf.ergebnis, "richtig")
        self.assertEqual(lauf.meldung.text, "Geschafft in 2 Zügen. Kürzer geht es nicht!")

    def test_collecting_counts_what_is_captured(self):
        lauf = Aufgabenlauf(aufgabe("P1-06"))
        self.assertEqual(lauf.geschlagen(), 0)
        lauf.ziehe(zug("d1d6"))
        self.assertEqual(lauf.geschlagen(), 1)
        lauf.ziehe(zug("d6g6"))
        self.assertEqual((lauf.geschlagen(), lauf.ergebnis), (2, "richtig"))

    def test_another_piece_than_the_one_of_the_task(self):
        lauf = Aufgabenlauf(aufgabe("P1-06"))
        lauf.ziehe(zug("d6d5"))  # a pawn of the other side, which does not move here
        self.assertEqual((lauf.meldung.art, lauf.fehler), ("verboten", 1))
        zwei = {"art": "weg", "fen": "8/8/8/8/8/8/8/R6N w - - 0 1", "figur": "a1", "ziel": "a8", "zuege_min": 1, "loesung": ["a1a8"]}
        lauf = Aufgabenlauf(eigene(zwei).aufgaben[0])
        lauf.ziehe(zug("h1g3"))  # allowed in chess, but the task is about the rook
        self.assertEqual((lauf.meldung.art, lauf.meldung.text, lauf.fehler), ("nicht_gefragt", texte.HINWEIS_SAETZE["falsche_figur"], 0))
        self.assertEqual(lauf.stand.piece_at(chess.H1), chess.Piece(chess.KNIGHT, chess.WHITE))

    def test_all_moves_are_found_one_by_one(self):
        lauf = Aufgabenlauf(aufgabe("P3-01"))
        lauf.ziehe(zug("e1d1"))
        self.assertEqual((lauf.meldung.art, lauf.meldung.text), ("richtig", "Richtig! Such noch 3 weitere Züge."))
        self.assertEqual(lauf.stand.fen(), aufgabe("P3-01").brett().fen())  # the king is back for the next one
        lauf.ziehe(zug("e1d1"))
        self.assertEqual((lauf.meldung.art, lauf.gefunden), ("schon", [zug("e1d1")]))
        lauf.ziehe(zug("e1f1"))
        lauf.ziehe(zug("e1d2"))
        self.assertEqual(lauf.meldung.text, "Richtig! Such noch 1 weiteren Zug.")
        lauf.ziehe(zug("e1e2"))  # stays in check
        self.assertEqual((lauf.meldung.art, lauf.fehler), ("verboten", 1))
        lauf.ziehe(zug("e1f2"))
        self.assertEqual((lauf.zustand, lauf.ergebnis, lauf.fehler), (GELOEST, "richtig", 1))

    def test_a_sequence_wants_its_moves_in_order(self):
        lauf = Aufgabenlauf(aufgabe("P5-01"))
        lauf.ziehe(zug("e2e3"))
        self.assertEqual(lauf.meldung.text, texte.NICHT_GEFRAGT["folge"])
        lauf.ziehe(zug("e2e4"))
        self.assertEqual((lauf.meldung.art, lauf.meldung.text), ("weiter", "Richtig! Jetzt zieht Schwarz."))
        self.assertEqual(lauf.ansagen, ["nicht_gefragt", "richtig"])
        lauf.ziehe(zug("d4d3"))
        self.assertEqual(lauf.meldung.art, "nicht_gefragt")
        lauf.ziehe(zug("d4e3"))
        self.assertEqual(lauf.ergebnis, "richtig")
        self.assertIsNone(lauf.stand.piece_at(chess.E4))  # the pawn was taken in passing

    def test_castling_begins_with_the_king(self):
        lauf = Aufgabenlauf(aufgabe("P4-01"))
        lauf.ziehe(zug("h1f1"))
        self.assertEqual((lauf.meldung.art, lauf.meldung.text, lauf.fehler), ("nicht_gefragt", "Bei der Rochade zieht zuerst der König.", 0))
        lauf.ziehe(zug("h1g1"))
        self.assertEqual(lauf.meldung.text, texte.NICHT_GEFRAGT["rochade"])
        lauf.ziehe(zug("e1g1"))
        self.assertEqual(lauf.ergebnis, "richtig")

    def test_a_pawn_on_the_last_row_is_asked_what_it_becomes(self):
        lauf = Aufgabenlauf(eigene(UMWANDLUNG).aufgaben[0])
        lauf.ziehe(zug("a7a8"))
        self.assertEqual((lauf.umwandlung, lauf.meldung.art, lauf.fehler), ((chess.A7, chess.A8), "umwandlung", 0))
        self.assertEqual(lauf.zustand, ZIEHEN)
        lauf.ziehe(zug("a7a8n"))  # allowed, but the lesson wants a queen
        self.assertEqual((lauf.umwandlung, lauf.meldung.art), (None, "nicht_gefragt"))
        lauf.ziehe(zug("a7a8q"))
        self.assertEqual(lauf.ergebnis, "richtig")

    def test_a_move_that_does_not_mate_is_a_mistake(self):
        lauf = Aufgabenlauf(eigene(MATT).aufgaben[0])
        lauf.ziehe(zug("a1a7"))
        self.assertEqual((lauf.meldung.art, lauf.meldung.text, lauf.fehler), ("nicht_gefragt", texte.NICHT_GEFRAGT["matt"], 1))
        lauf.ziehe(zug("a1a8"))
        self.assertEqual((lauf.ergebnis, lauf.fehler), ("richtig", 1))

    def test_what_is_no_move_is_refused(self):
        lauf = Aufgabenlauf(aufgabe("P1-04"))
        for unsinn in (chess.Move.null(), chess.Move(chess.A1, chess.A1), chess.Move(chess.B5, chess.B5), chess.Move(chess.A1, chess.A8, chess.KING)):
            with self.assertRaises(Abgelehnt) as gefangen:
                lauf.ziehe(unsinn)
            self.assertEqual(gefangen.exception.grund, "kein_zug")
        self.assertEqual((lauf.fehler, lauf.gezogen), (0, []))
        with self.assertRaises(Abgelehnt):
            lauf.waehle([chess.A1])
        with self.assertRaises(Abgelehnt):
            lauf.antworte(True)


class AntwortenTest(unittest.TestCase):
    def test_squares_are_judged_together(self):
        eine = aufgabe("P1-01")
        lauf = Aufgabenlauf(eine)
        with self.assertRaises(Abgelehnt):
            lauf.ziehe(zug("e4e5"))
        lauf.waehle(eine.felder[:3])
        self.assertEqual((lauf.meldung.art, lauf.meldung.text, lauf.fehler), ("fehlen", "Bis hierher stimmt alles. Es fehlen noch 11 Felder.", 0))
        lauf.waehle(list(eine.felder[:13]))
        self.assertEqual(lauf.meldung.text, "Bis hierher stimmt alles. Es fehlt noch 1 Feld.")
        lauf.waehle(list(eine.felder) + [chess.F5])
        self.assertEqual((lauf.meldung.art, lauf.meldung.felder, lauf.fehler), ("falsch", (chess.F5,), 1))
        self.assertIn(texte.GRUND_SAETZE["gangart"], lauf.meldung.text)
        lauf.waehle(list(eine.felder) + [chess.F5, chess.A1])
        self.assertEqual((lauf.meldung.text, lauf.fehler), ("Die markierten Felder stimmen nicht.", 2))
        self.assertEqual(lauf.ansagen, ["falsch", "falsch"])
        lauf.waehle(reversed(eine.felder + eine.felder))  # order and doubles do not matter
        self.assertEqual((lauf.ergebnis, lauf.fehler), ("richtig", 2))

    def test_squares_that_are_none(self):
        lauf = Aufgabenlauf(aufgabe("P1-01"))
        with self.assertRaises(Abgelehnt):
            lauf.waehle([64])
        with self.assertRaises(Abgelehnt):
            lauf.waehle([-1])

    def test_a_wrong_yes_or_no_ends_the_task(self):
        eine = aufgabe("P3-04")
        lauf = Aufgabenlauf(eine)
        lauf.antworte(not eine.antwort)
        self.assertEqual((lauf.zustand, lauf.ergebnis, lauf.fehler, lauf.gegeben), (GEZEIGT, "falsch", 1, not eine.antwort))
        self.assertEqual(lauf.ansagen, ["falsch"])
        with self.assertRaises(Abgelehnt):
            lauf.antworte(eine.antwort)


class AmBrettTest(unittest.TestCase):
    def test_only_tasks_for_the_board_go_there(self):
        for eine in alle_aufgaben():
            lauf = Aufgabenlauf(eine, am_brett=True)
            self.assertEqual(lauf.ort == BRETT, eine.am_brett(), eine.id)
            if eine.am_brett():
                self.assertEqual(lauf.zustand, AUFSTELLEN)
                with self.assertRaises(Abgelehnt):
                    lauf.ziehe(eine.zuege[0])  # not before the pieces stand
            else:
                self.assertIn(lauf.zustand, (ZIEHEN, ANTWORTEN))
        self.assertEqual(sum(eine.am_brett() for eine in alle_aufgaben()), 32)

    def test_a_move_that_does_not_stay_has_to_go_back_by_hand(self):
        lauf = Aufgabenlauf(aufgabe("P1-04"), am_brett=True)
        lauf.steht()
        self.assertEqual((lauf.zustand, lauf.meldung.art, lauf.ansagen), (ZIEHEN, "steht", ["steht"]))
        lauf.ziehe(zug("a1b2"))
        self.assertEqual((lauf.zustand, lauf.ansagen[1:]), (ZURUECK, ["verboten", "zurueck"]))
        with self.assertRaises(Abgelehnt):
            lauf.ziehe(zug("a1a8"))
        lauf.steht()
        self.assertEqual((lauf.zustand, lauf.meldung.art), (ZIEHEN, "verboten"))  # what was wrong stays to be read
        lauf.ziehe(zug("a1a8"))
        self.assertEqual(lauf.zustand, ZIEHEN)  # a move that counts stays on the board

    def test_each_of_several_moves_goes_back_before_the_next(self):
        lauf = Aufgabenlauf(aufgabe("P3-01"), am_brett=True)
        lauf.steht()
        lauf.ziehe(zug("e1d1"))
        self.assertEqual((lauf.zustand, lauf.ansagen[1:]), (ZURUECK, ["richtig", "zurueck"]))
        lauf.steht()
        lauf.ziehe(zug("e1d1"))
        self.assertEqual((lauf.zustand, lauf.meldung.art), (ZURUECK, "schon"))

    def test_the_display_can_take_over(self):
        lauf = Aufgabenlauf(aufgabe("P1-04"), am_brett=True)
        lauf.am_display()
        self.assertEqual((lauf.ort, lauf.zustand), (DISPLAY, ZIEHEN))
        with self.assertRaises(Abgelehnt):
            lauf.am_display()
        lauf.ziehe(zug("a1b2"))
        self.assertEqual(lauf.zustand, ZIEHEN)  # nothing to put back


if __name__ == "__main__":
    unittest.main()
