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

"""Tests of the tool that makes lesson files from the list of positions (``trainer/umwandeln.py``)."""

import contextlib
import dataclasses
import io
import json
import tempfile
import unittest
from unittest import mock
from pathlib import Path

import chess

from trainer import lektion, umwandeln

ROOT = Path(__file__).resolve().parent.parent
LISTE = ROOT / "lektionen" / "entwurf" / "stellungsliste-7a.json"


def liste():
    return json.loads(LISTE.read_text(encoding="utf-8"))


def eintrag(daten, kennung):
    return next(stellung for stellung in daten["stellungen"] if stellung["id"] == kennung)


class UmwandelnTest(unittest.TestCase):
    def test_the_list_becomes_five_lessons(self):
        dateien = umwandeln.umwandle(liste())
        self.assertEqual(
            ["p1-turm.json", "p2-springer.json", "p3-schach-abwehren.json", "p4-rochade.json", "p5-en-passant.json"],
            list(dateien),
        )
        self.assertEqual(56, sum(len(daten["aufgaben"]) for daten in dateien.values()))
        for nummer, (name, daten) in enumerate(dateien.items(), 1):
            gelesen = lektion.lies_lektion(daten, name)
            self.assertEqual((f"P.{nummer}", nummer, "CC-BY-SA-4.0"), (gelesen.id, gelesen.reihenfolge, gelesen.lizenz))
            self.assertEqual("Andreas Rieger und Claude (KI von Anthropic)", gelesen.urheber)
        self.assertEqual("Rochade", dateien["p4-rochade.json"]["titel"])

    def test_nothing_of_the_list_is_lost_and_the_order_stays(self):
        dateien = umwandeln.umwandle(liste())
        aufgaben = [aufgabe for daten in dateien.values() for aufgabe in daten["aufgaben"]]
        for stellung, aufgabe in zip(liste()["stellungen"], aufgaben):
            with self.subTest(aufgabe=stellung["id"]):
                for feld in ("id", "titel", "fen", "aufgabe", "erklaerung", "art", "loesung"):
                    self.assertEqual(stellung[feld], aufgabe[feld])
                for feld in ("figur", "ziel", "zuege_min", "bedingung", "zug"):
                    self.assertEqual(stellung.get(feld), aufgabe.get(feld))
                self.assertEqual(stellung["hinweis"] or None, aufgabe.get("notiz"))
                self.assertEqual(stellung["reserve"], aufgabe.get("reserve", False))
                self.assertEqual(stellung["herkunft"], aufgabe["quelle"]["herkunft"])
                fundstelle = stellung["fundstelle"]
                self.assertEqual(fundstelle["seite"] if fundstelle else None, aufgabe["quelle"].get("seite"))
                self.assertEqual("dufresne-1887" if fundstelle else None, aufgabe["quelle"].get("werk"))
                self.assertEqual(stellung["art"] == "zug" and len(stellung["loesung"]) > 1, aufgabe.get("alle", False))
                self.assertEqual(stellung["art"] == "frage" and stellung["loesung"] is False, "grund" in aufgabe)
                self.assertLessEqual(set(aufgabe), set(umwandeln.REIHENFOLGE))
                self.assertEqual([feld for feld in umwandeln.REIHENFOLGE if feld in aufgabe], list(aufgabe))

    def test_the_book_is_named_once_in_the_head(self):
        dateien = umwandeln.umwandle(liste())
        werk = {"werk": "Jean Dufresne, Kleines Lehrbuch des Schachspiels", "auflage": "5. vermehrte Auflage", "jahr": 1887}
        for daten in dateien.values():
            self.assertEqual({"dufresne-1887": werk}, daten["quellen"])
        ohne = liste()
        ohne["stellungen"] = [stellung for stellung in ohne["stellungen"] if stellung["lektion"] == "P.1" and not stellung["fundstelle"]]
        self.assertEqual({}, umwandeln.umwandle(ohne)["p1-turm.json"]["quellen"])

    def test_the_lessons_of_the_program_came_from_the_list(self):
        for name, daten in umwandeln.umwandle(liste()).items():
            vorhanden = {aufgabe.id: aufgabe for aufgabe in lektion.lade_datei(ROOT / "lektionen" / name).aufgaben}
            for aufgabe in daten["aufgaben"]:
                self.assertIn(aufgabe["id"], vorhanden, "the id of a task stays for ever")

    def falsch(self, aendere):
        daten = liste()
        aendere(daten)
        with self.assertRaises(umwandeln.UmwandelFehler) as gefangen:
            umwandeln.umwandle(daten)
        return str(gefangen.exception)

    def test_what_the_lesson_format_has_no_place_for(self):
        self.assertIn("P1-04: unbekannte Felder tipp", self.falsch(lambda d: eintrag(d, "P1-04").update(tipp="x")))
        self.assertIn("P1-01: unbekanntes Werk", self.falsch(lambda d: eintrag(d, "P1-01")["fundstelle"].update(werk="Anderes Buch")))
        self.assertIn("P1-01: fundstelle braucht genau", self.falsch(lambda d: eintrag(d, "P1-01")["fundstelle"].pop("seite")))
        self.assertIn("P1-01: fundstelle braucht genau", self.falsch(lambda d: eintrag(d, "P1-01")["fundstelle"].update(band=2)))
        self.assertIn("P1-01: fundstelle braucht genau", self.falsch(lambda d: eintrag(d, "P1-01").update(fundstelle=["werk", "auflage", "jahr", "seite"])))
        self.assertIn("P1-02: Auflage oder Jahr", self.falsch(lambda d: eintrag(d, "P1-02")["fundstelle"].update(jahr=1890)))
        self.assertIn("unbekannte Lektion 'P.6'", self.falsch(lambda d: eintrag(d, "P1-04").update(lektion="P.6")))
        self.assertIn("P1-04: es fehlen fen", self.falsch(lambda d: eintrag(d, "P1-04").pop("fen")))
        self.assertIn("kein Objekt", self.falsch(lambda d: d["stellungen"].append("P1-11")))
        self.assertIn('"stellungen"', self.falsch(lambda d: d.pop("stellungen")))
        with self.assertRaises(umwandeln.UmwandelFehler):
            umwandeln.umwandle([])

    def test_an_id_twice_in_the_list(self):
        # found in the review of this package: in two lessons nobody noticed, and the folder lost one of them
        self.assertEqual("P1-04: Die Kennung steht zweimal in der Liste.", self.falsch(lambda d: eintrag(d, "P2-03").update(id="P1-04")))
        self.assertEqual("P1-04: Die Kennung steht zweimal in der Liste.", self.falsch(lambda d: eintrag(d, "P1-05").update(id="P1-04")))
        self.assertEqual("P1-04: Die Kennung steht zweimal in der Liste.", self.falsch(lambda d: d["stellungen"].append(dict(eintrag(d, "P1-04")))))

    def test_a_list_with_a_mistake_makes_no_lesson(self):
        self.assertIn("p1-turm.json: P1-04: Die Lösung hat 2 Züge, zuege_min nennt 3.", self.falsch(lambda d: eintrag(d, "P1-04").update(zuege_min=3)))
        self.assertIn("p1-turm.json: aufgaben/3/zuege_min", self.falsch(lambda d: eintrag(d, "P1-04").update(zuege_min="zwei")))
        self.assertIn("P4-14: Die Antwort ist Nein, aber der Zug e1g1 ist nicht verboten.", self.falsch(lambda d: eintrag(d, "P4-14").update(loesung=False)))
        self.assertIn("P4-07: Die Antwort stimmt nicht", self.falsch(lambda d: eintrag(d, "P4-07").update(loesung=True)))
        self.assertIn("P4-07: Stellung oder Zug lassen sich nicht lesen", self.falsch(lambda d: eintrag(d, "P4-07").update(zug="e1")))
        self.assertIn("P4-07: Stellung oder Zug lassen sich nicht lesen", self.falsch(lambda d: eintrag(d, "P4-07").update(fen="x")))
        self.assertIn("P4-07: Stellung oder Zug lassen sich nicht lesen", self.falsch(lambda d: eintrag(d, "P4-07").pop("zug")))
        self.assertIn("P4-07: Stellung oder Zug lassen sich nicht lesen", self.falsch(lambda d: eintrag(d, "P4-07").update(zug="e1g1q")))

    def test_files_are_written_once_and_never_again(self):
        dateien = umwandeln.umwandle(liste())
        with tempfile.TemporaryDirectory() as temp:
            ordner = Path(temp)
            (ordner / "p4-rochade.json").write_text("von Hand", encoding="utf-8")
            geschrieben, gelassen = umwandeln.schreibe(dateien, ordner)
            self.assertEqual((4, ["p4-rochade.json"]), (len(geschrieben), gelassen))
            self.assertEqual("von Hand", (ordner / "p4-rochade.json").read_text(encoding="utf-8"))
            self.assertEqual(([], list(dateien)), umwandeln.schreibe(dateien, ordner))
            roh = (ordner / "p1-turm.json").read_bytes()
            self.assertEqual(dateien["p1-turm.json"], json.loads(roh))
            self.assertIn("möglichst".encode("utf-8"), roh)
            self.assertTrue(roh.endswith(b"}\n") and b"\r" not in roh)
            (ordner / "p4-rochade.json").unlink()
            lektionen, fehler = lektion.lade_ordner(ordner)
            self.assertEqual((4, []), (len(lektionen), fehler))

    def test_half_a_file_does_not_stay(self):
        dateien = umwandeln.umwandle(liste())
        echt = open

        class Voll:
            """A file on a card that is full after the first hundred characters."""

            def __init__(self, datei):
                self.datei = datei

            def __enter__(self):
                return self

            def __exit__(self, *grund):
                self.datei.close()

            def write(self, text):
                self.datei.write(text[:100])
                self.datei.flush()
                raise OSError(28, "No space left on device")

        def oeffne(pfad, *mehr, **noch_mehr):
            datei = echt(pfad, *mehr, **noch_mehr)
            return Voll(datei) if Path(pfad).name == "p3-schach-abwehren.json" else datei

        with tempfile.TemporaryDirectory() as temp:
            ordner = Path(temp)
            (ordner / "p2-springer.json").write_text("von Hand", encoding="utf-8")
            with mock.patch("builtins.open", oeffne), self.assertRaises(OSError):
                umwandeln.schreibe(dateien, ordner)
            self.assertEqual(["p1-turm.json", "p2-springer.json"], sorted(pfad.name for pfad in ordner.iterdir()))
            self.assertEqual("von Hand", (ordner / "p2-springer.json").read_text(encoding="utf-8"), "what was there stays")
            self.assertEqual("P.1", lektion.lade_datei(ordner / "p1-turm.json").id, "what was written before is whole")
            # the next run writes what is missing
            geschrieben, gelassen = umwandeln.schreibe(dateien, ordner)
            self.assertEqual((3, ["p1-turm.json", "p2-springer.json"]), (len(geschrieben), gelassen))
            ausgabe = io.StringIO()
            (ordner / "p3-schach-abwehren.json").unlink()
            with mock.patch("builtins.open", oeffne), contextlib.redirect_stdout(ausgabe), contextlib.redirect_stderr(ausgabe):
                self.assertEqual(1, umwandeln.main([str(ROOT / "lektionen" / "entwurf" / "stellungsliste-7a.json"), str(ordner)]))
            self.assertIn("No space left on device", ausgabe.getvalue())
            self.assertFalse((ordner / "p3-schach-abwehren.json").exists())

    def test_the_lessons_of_the_program_are_written_the_same_way(self):
        for name in umwandeln.umwandle(liste()):
            text = (ROOT / "lektionen" / name).read_text(encoding="utf-8")
            self.assertEqual(text, umwandeln.als_text(json.loads(text)), name)

    def test_the_command(self):
        with tempfile.TemporaryDirectory() as temp:
            ordner = Path(temp)
            ausgabe = io.StringIO()
            with contextlib.redirect_stdout(ausgabe):
                self.assertEqual(0, umwandeln.main([str(LISTE), str(ordner)]))
            self.assertIn("p4-rochade.json (15 Aufgaben)", ausgabe.getvalue())
            self.assertIn("p4-rochade.json: am Brett 2 von 15 Aufgaben", ausgabe.getvalue())
            self.assertIn("P4-01 3, P4-02 3", ausgabe.getvalue())
            self.assertEqual(5, len(list(ordner.glob("*.json"))))
            ausgabe = io.StringIO()
            with contextlib.redirect_stdout(ausgabe):
                self.assertEqual(0, umwandeln.main([str(LISTE), str(ordner)]))
            self.assertEqual(5, ausgabe.getvalue().count("nicht überschrieben, weil schon da"))

            falsch = liste()
            eintrag(falsch, "P2-10")["zuege_min"] = 3
            (ordner / "liste").write_text(json.dumps(falsch), encoding="utf-8")
            leer = ordner / "leer"
            leer.mkdir()
            for argumente in ([str(ordner / "liste"), str(leer)], [str(ordner / "fehlt"), str(leer)], [str(LISTE), str(ordner / "fehlt")], [str(ordner / "p1-turm.json"), str(leer)]):
                ausgabe = io.StringIO()
                with contextlib.redirect_stdout(ausgabe):
                    self.assertEqual(1, umwandeln.main(argumente))
                self.assertTrue(ausgabe.getvalue().startswith("FEHLER: "))
                self.assertEqual([], list(leer.iterdir()))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(2, umwandeln.main([]))
                self.assertEqual(2, umwandeln.main(["--help", "x"]))


class HandgriffeTest(unittest.TestCase):
    def brett(self, fen):
        return chess.BaseBoard(fen)

    def test_pieces_taken_moved_and_put_down(self):
        leer = chess.BaseBoard.empty()
        turm = self.brett("8/8/8/8/8/8/8/R7")
        self.assertEqual(0, umwandeln.handgriffe(turm, turm))
        self.assertEqual(1, umwandeln.handgriffe(leer, turm))
        self.assertEqual(1, umwandeln.handgriffe(turm, leer))
        self.assertEqual(1, umwandeln.handgriffe(turm, self.brett("7R/8/8/8/8/8/8/8")))
        self.assertEqual(2, umwandeln.handgriffe(turm, self.brett("7r/8/8/8/8/8/8/8")))
        self.assertEqual(2, umwandeln.handgriffe(turm, self.brett("7N/8/8/8/8/8/8/8")))
        self.assertEqual(1, umwandeln.handgriffe(self.brett("8/8/8/8/8/8/PP6/8"), self.brett("8/8/8/8/8/8/1PP5/8")))
        self.assertEqual(3, umwandeln.handgriffe(self.brett("8/8/8/8/8/8/PPP5/8"), self.brett("8/8/8/8/8/5PPP/8/8")))
        self.assertEqual(32, umwandeln.handgriffe(leer, chess.BaseBoard()))

    def test_from_task_to_task(self):
        gelesen = lektion.lade_datei(ROOT / "lektionen" / "p1-turm.json")
        zeilen = umwandeln.umbauten(gelesen)
        self.assertEqual(["P1-04", "P1-05", "P1-06", "P1-07", "P1-08", "P1-09", "P1-10"], [zeile[0] for zeile in zeilen])
        # P1-04: one rook on an empty board; P1-05 after the rook stands on h8: move it, three more pieces
        self.assertEqual([("P1-04", 1, 1), ("P1-05", 4, 4)], zeilen[:2])
        # P1-06 after the rook has captured on d7 and the pawn f4 and the bishop h4 are left
        self.assertEqual(("P1-06", 3, 5), zeilen[2])
        # P1-07 after the rook has captured both pawns and stands on g6: move it, one pawn more
        self.assertEqual(("P1-07", 2, 2), zeilen[3])
        vorbei = umwandeln.umbauten(lektion.lade_datei(ROOT / "lektionen" / "p5-en-passant.json"))
        # P5-02 follows P5-01, where the pawns e2 and e4 are gone and one stands on e3
        self.assertEqual(("P5-02", 4, 2), vorbei[1])
        # P5-03 follows P5-02, which ends with pawns on d4, e2 and f6
        self.assertEqual(("P5-03", 2, 3), vorbei[2])
        reserve = umwandeln.umbauten(lektion.lade_datei(ROOT / "lektionen" / "p3-schach-abwehren.json"))
        self.assertNotIn("P3-11", [zeile[0] for zeile in reserve])

    def test_a_task_in_reserve_is_not_set_up(self):
        gelesen = lektion.lade_datei(ROOT / "lektionen" / "p1-turm.json")
        aufgaben = tuple(dataclasses.replace(aufgabe, reserve=aufgabe.id == "P1-05") for aufgabe in gelesen.aufgaben)
        zeilen = umwandeln.umbauten(dataclasses.replace(gelesen, aufgaben=aufgaben))
        # P1-06 now follows P1-04: the rook comes from h8, two pawns are put down
        self.assertEqual([("P1-04", 1, 1), ("P1-06", 3, 3)], zeilen[:2])


if __name__ == "__main__":
    unittest.main()
