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

"""Tests of the lesson files and of the program that reads them (``trainer/lektion.py``, ``trainer/schema.py``)."""

import collections
import contextlib
import copy
import io
import json
import logging
import os
import random
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any, Tuple
from unittest import mock

import chess

from tests.trainer_referenz import Stellung
from trainer import lektion, regeln, schema, texte

try:
    import jsonschema

    HAT_JSONSCHEMA = True
except ImportError:  # the test that needs it says so
    HAT_JSONSCHEMA = False

ROOT = Path(__file__).resolve().parent.parent
ORDNER = ROOT / "lektionen"
DATEIEN = ("p1-turm.json", "p2-springer.json", "p3-schach-abwehren.json", "p4-rochade.json", "p5-en-passant.json")


def daten(name):
    """Return what is in a lesson file, to be changed at will."""
    return json.loads((ORDNER / name).read_text(encoding="utf-8"))


def aufgabe(lektionsdaten, kennung):
    return next(eintrag for eintrag in lektionsdaten["aufgaben"] if eintrag["id"] == kennung)


def referenz(board):
    return Stellung.aus_fen(board.fen(en_passant="fen"))


def reich():
    """Return a lesson that uses every field the format has."""
    lektionsdaten = daten("p4-rochade.json")
    lektionsdaten["einleitung"] = {"standard": "a", "kinder": "b", "jugendliche": "c", "erwachsene": "d"}
    lektionsdaten["quellen"]["lichess"] = {"werk": "x", "lizenz": "CC0-1.0", "adresse": "https://example.org/"}
    erste = lektionsdaten["aufgaben"][0]
    erste.update(
        hinweise=[{"stufe": "idee", "text": "a"}, {"stufe": "feld", "text": {"standard": "b", "kinder": "c"}}],
        ort="display",
        themen=["rochade", "koenig"],
        schwierigkeit=2,
        reserve=False,
        aufgabe={"standard": "a", "erwachsene": "b"},
    )
    lektionsdaten["aufgaben"].append(
        {
            "id": "M1-00sHx",
            "art": "zug",
            "titel": "Matt",
            "fen": "6k1/5ppp/8/8/8/8/8/R5K1 w - - 0 1",
            "aufgabe": "x",
            "erklaerung": "y",
            "bedingung": "matt",
            "loesung": ["a1a8"],
            "letzter_zug": "h8g8",
            "quelle": {"herkunft": "lichess", "werk": "lichess", "lichess_id": "00sHx", "wertung": 900},
        }
    )
    return lektionsdaten


class FormTest(unittest.TestCase):
    """The small checker of this program and the schema file say the same."""

    def test_the_lessons_fit_the_schema(self):
        for name in DATEIEN:
            self.assertEqual([], schema.pruefe(daten(name), lektion.lies_schema()), name)
        self.assertEqual([], schema.pruefe(reich(), lektion.lies_schema()))
        self.assertEqual(reich()["aufgaben"][-1]["id"], lektion.lies_lektion(reich()).aufgaben[-1].id)

    def test_the_schema_names_what_the_program_knows(self):
        gelesen = lektion.lies_schema()
        felder = gelesen["$defs"]["aufgabe"]["properties"]
        self.assertEqual(list(lektion.ARTEN), felder["art"]["enum"])
        self.assertEqual(list(regeln.BEDINGUNGEN), felder["bedingung"]["enum"])
        self.assertEqual(set(regeln.GRUENDE), set(felder["grund"]["enum"]))
        self.assertEqual(set(regeln.GRUENDE), set(texte.GRUND_SAETZE))
        self.assertEqual(set(regeln.HINWEISE), set(texte.HINWEIS_SAETZE))
        self.assertEqual(list(lektion.TIPPSTUFEN), gelesen["$defs"]["hinweis"]["properties"]["stufe"]["enum"])
        self.assertEqual({"standard", *lektion.ALTERSSTUFEN}, set(gelesen["$defs"]["text"]["oneOf"][1]["properties"]))
        self.assertEqual(lektion.FORMAT, gelesen["properties"]["format"]["const"])
        self.assertEqual(lektion.VERSION, gelesen["properties"]["version"]["const"])
        self.assertEqual(f"lektion-v{lektion.VERSION}.schema.json", lektion.SCHEMADATEI.name)

    def test_sentences(self):
        self.assertEqual("So zieht diese Figur nicht.", texte.satz(regeln.Urteil(False, grund="gangart")))
        self.assertIn("neue Figur", texte.satz(regeln.Urteil(False, hinweis="umwandlung_fehlt")))
        with self.assertRaises(ValueError):
            texte.satz(regeln.Urteil(True))

    @staticmethod
    def stellen(wert, pfad=()):
        """Return the path of every value in the data."""
        yield pfad
        if isinstance(wert, dict):
            for name, teil in wert.items():
                yield from FormTest.stellen(teil, pfad + (name,))
        elif isinstance(wert, list):
            for nummer, teil in enumerate(wert):
                yield from FormTest.stellen(teil, pfad + (nummer,))

    ERSATZ: Tuple[Any, ...] = (
        None, True, False, 0, 1, 2, -1, 1.0, 1.5, 61, "", "x", "e4", "e9", "e2e4", "e2e4q", "e2e4x", "P.4", "P4-01", "p4",
        "zug", "frage", "felder", "weg", "sammeln", "folge", "frei", "matt", "gefesselt", "idee", "auto", "buch", "eigen", "lichess",
        "x" * 60, "x" * 61, [], {}, ["e4"], ["e2e4"], ["e2e4", "e2e4"], ["e4", "e4"], [1], {"standard": "x"}, {"standard": ""},
        {"standard": "x", "alt": "y"}, {"herkunft": "eigen"}, {"herkunft": "buch", "werk": "w", "seite": 1},
        {"stufe": "idee", "text": "x"}, "8/8/8/8/8/8/8/8 w - - 0 1", "8/8/8/8/8/8/8/8 w - -", "9/8/8/8/8/8/8/8 w - - 0 1",
    )
    NAMEN = (
        "neu", "figur", "ziel", "zuege_min", "bedingung", "alle", "zug", "grund", "letzter_zug", "hinweise", "ort", "themen",
        "schwierigkeit", "notiz", "reserve", "werk", "seite", "lichess_id", "wertung", "einleitung", "kinder",
    )

    def veraendert(self, rng, grundlagen):
        """Return a lesson with one or two things changed at random."""
        lektionsdaten = copy.deepcopy(rng.choice(grundlagen))
        for _ in range(rng.choice((1, 1, 2))):
            pfad = rng.choice(list(self.stellen(lektionsdaten)))
            if not pfad:
                continue
            ort = lektionsdaten
            for schritt in pfad[:-1]:
                ort = ort[schritt]
            art = rng.random()
            if art < 0.25:
                del ort[pfad[-1]]
            elif art < 0.45 and isinstance(ort, dict):
                ort[rng.choice(self.NAMEN)] = copy.deepcopy(rng.choice(self.ERSATZ))
            elif art < 0.55 and isinstance(ort, list):
                ort.append(copy.deepcopy(rng.choice(ort)))
            else:
                ort[pfad[-1]] = copy.deepcopy(rng.choice(self.ERSATZ))
        return lektionsdaten

    @unittest.skipUnless(HAT_JSONSCHEMA, "the library jsonschema is not installed (see test-requirements.txt)")
    def test_agrees_with_the_library_jsonschema(self):
        gelesen = lektion.lies_schema()
        jsonschema.Draft202012Validator.check_schema(gelesen)
        bibliothek = jsonschema.Draft202012Validator(gelesen)
        # small lessons, so that a change hits every kind of task often: one task of each kind a file has
        grundlagen = []
        for lektionsdaten in [daten(name) for name in DATEIEN] + [reich()]:
            je_art = {eintrag["art"]: eintrag for eintrag in reversed(lektionsdaten["aufgaben"])}
            grundlagen.append(dict(lektionsdaten, aufgaben=list(je_art.values())))
        self.assertEqual(set(lektion.ARTEN), {eintrag["art"] for lektionsdaten in grundlagen for eintrag in lektionsdaten["aufgaben"]})
        rng = random.Random(1887)
        urteile = collections.Counter()
        for _ in range(3000):
            lektionsdaten = self.veraendert(rng, grundlagen)
            hier = schema.pruefe(lektionsdaten, gelesen)
            dort = [fehler.message for fehler in bibliothek.iter_errors(lektionsdaten)]
            self.assertEqual(bool(dort), bool(hier), f"{json.dumps(lektionsdaten)[:3000]}\n{hier}\n{dort}")
            urteile[bool(hier)] += 1
        self.assertGreater(urteile[False], 300, urteile)
        self.assertGreater(urteile[True], 1500, urteile)

    def test_what_the_form_refuses(self):
        def abgelehnt(aendere, grundlage=reich):
            lektionsdaten = grundlage()
            aendere(lektionsdaten)
            return bool(schema.pruefe(lektionsdaten, lektion.lies_schema()))

        erste = lambda lektionsdaten: lektionsdaten["aufgaben"][0]  # noqa: E731
        self.assertFalse(abgelehnt(lambda d: None))
        self.assertTrue(abgelehnt(lambda d: erste(d).update(neu=1)))
        self.assertTrue(abgelehnt(lambda d: d.update(neu=1)))
        self.assertTrue(abgelehnt(lambda d: d.update(version=2)))
        self.assertTrue(abgelehnt(lambda d: d.update(version=True)))
        self.assertFalse(abgelehnt(lambda d: d.update(version=1.0)))
        self.assertTrue(abgelehnt(lambda d: d.update(lizenz="GPL-3.0-or-later")))
        self.assertTrue(abgelehnt(lambda d: d.update(aufgaben=[])))
        self.assertTrue(abgelehnt(lambda d: d.update(id="p.4")))
        self.assertTrue(abgelehnt(lambda d: erste(d).pop("art")))
        self.assertTrue(abgelehnt(lambda d: erste(d).pop("bedingung")))
        self.assertTrue(abgelehnt(lambda d: erste(d).update(titel="x" * 61)))
        self.assertTrue(abgelehnt(lambda d: erste(d).update(figur="e1")))
        self.assertTrue(abgelehnt(lambda d: erste(d).update(loesung=[])))
        self.assertTrue(abgelehnt(lambda d: erste(d).update(loesung=["e1g1", "e1g1"])))
        self.assertTrue(abgelehnt(lambda d: erste(d).update(loesung=True)))
        self.assertTrue(abgelehnt(lambda d: erste(d).update(loesung=["e1g1k"])))
        self.assertTrue(abgelehnt(lambda d: erste(d).update(fen="8/8/8/8/8/8/8/8 w - -")))
        self.assertTrue(abgelehnt(lambda d: erste(d).update(fen="9/8/8/8/8/8/8/8 w - - 0 1")))
        self.assertTrue(abgelehnt(lambda d: erste(d)["quelle"].update(werk="x")))
        self.assertTrue(abgelehnt(lambda d: erste(d)["hinweise"][0].update(stufe="trick")))
        self.assertTrue(abgelehnt(lambda d: erste(d).update(schwierigkeit=6)))
        self.assertTrue(abgelehnt(lambda d: erste(d).update(themen=["a", "a"])))
        self.assertTrue(abgelehnt(lambda d: d["quellen"].update({"Großes Buch": {"werk": "x"}})))
        self.assertTrue(abgelehnt(lambda d: aufgabe(d, "P4-03")["quelle"].pop("seite")))
        self.assertTrue(abgelehnt(lambda d: aufgabe(d, "P4-05").update(loesung=["e1g1"])))
        self.assertTrue(abgelehnt(lambda d: aufgabe(d, "P4-07").update(loesung=["e1g1"])))
        self.assertTrue(abgelehnt(lambda d: aufgabe(d, "P4-14").update(grund="gefesselt")))
        self.assertTrue(abgelehnt(lambda d: aufgabe(d, "M1-00sHx")["quelle"].pop("lichess_id")))
        self.assertTrue(abgelehnt(lambda d: aufgabe(d, "P1-04").pop("ziel"), lambda: daten("p1-turm.json")))
        self.assertTrue(abgelehnt(lambda d: aufgabe(d, "P1-04").update(zuege_min=0), lambda: daten("p1-turm.json")))
        self.assertTrue(abgelehnt(lambda d: aufgabe(d, "P1-06").update(ziel="g6"), lambda: daten("p1-turm.json")))
        self.assertTrue(abgelehnt(lambda d: aufgabe(d, "P1-01").update(loesung=["e9"]), lambda: daten("p1-turm.json")))

    def test_the_end_of_a_word_is_its_end(self):
        gelesen = lektion.lies_schema()
        for stelle, wert in (("zug", "e1g1\n"), ("fen", "4k3/8/8/8/8/8/8/4K2R w K - 0 1\n"), ("id", "P4-07\n")):
            lektionsdaten = daten("p4-rochade.json")
            aufgabe(lektionsdaten, "P4-07")[stelle] = wert
            self.assertTrue(schema.pruefe(lektionsdaten, gelesen), stelle)

    def test_numbers_and_truth_values_are_told_apart(self):
        self.assertEqual([], schema.pruefe(1.0, {"type": "integer", "const": 1}))
        self.assertTrue(schema.pruefe(True, {"const": 1}))
        self.assertTrue(schema.pruefe(True, {"type": "integer"}))
        self.assertTrue(schema.pruefe(1, {"type": "boolean"}))
        self.assertTrue(schema.pruefe(1.5, {"type": "integer"}))
        self.assertEqual([], schema.pruefe(3, {"type": "number", "minimum": 3, "maximum": 3}))
        self.assertTrue(schema.pruefe([1, 1.0], {"uniqueItems": True}))
        self.assertEqual([], schema.pruefe([1, True, "1", [1], {"a": 1}], {"uniqueItems": True}))
        self.assertEqual([], schema.pruefe(None, {"type": ["null", "string"], "enum": [None]}))

    def test_a_check_that_stops_when_enough_is_said(self):
        zahlen = {"type": "array", "items": {"type": "object", "properties": {"a": {"type": "string"}}, "additionalProperties": False}}
        falsch = [{"a": 1, "b": 2, "c": 3}] * 1000
        self.assertEqual(3000, len(schema.pruefe(falsch, zahlen)))
        for genug in (1, 2, 5, 20):
            gekuerzt = schema.pruefe(falsch, zahlen, genug=genug)
            self.assertTrue(genug <= len(gekuerzt) <= genug + 2, (genug, len(gekuerzt)))
            self.assertEqual(schema.pruefe(falsch, zahlen)[: len(gekuerzt)], gekuerzt)
        self.assertEqual([], schema.pruefe([{"a": "x"}] * 1000, zahlen, genug=1))
        viele = {f"feld{nummer}": 1 for nummer in range(1000)}
        zu = {"type": "object", "additionalProperties": False}
        self.assertEqual(1000, len(schema.pruefe(viele, zu)))
        self.assertEqual(["feld0: dieses Feld gibt es nicht", "feld1: dieses Feld gibt es nicht"], schema.pruefe(viele, zu, genug=2))
        # the reader of the lessons asks for no more than it will tell
        with mock.patch.object(schema, "pruefe", wraps=schema.pruefe) as gefragt, self.assertRaises(lektion.LektionsFehler):
            lektion.pruefe_form({"format": 1})
        self.assertEqual(lektion.MAX_MELDUNGEN + 1, gefragt.call_args_list[0].kwargs["genug"])
        for nichts in (0, -1):
            with self.assertRaises(ValueError):
                schema.pruefe(falsch, zahlen, genug=nichts)
        self.assertEqual(1, len(schema.pruefe([{"a": "x"}] * 999 + [{"a": 1}], zahlen, genug=1)))
        # whether one of several forms fits does not depend on it
        formen = {"oneOf": [zahlen, {"type": "array", "maxItems": 3}]}
        self.assertEqual(["(Datei): passt zu keiner der erlaubten Formen"], schema.pruefe(falsch, formen, genug=1))
        self.assertEqual([], schema.pruefe([{"a": "x"}] * 4, formen, genug=1))

    def test_a_list_that_is_too_long_is_not_looked_into(self):
        gesehen = []

        class Zaehlt(dict):
            def items(self):
                gesehen.append(1)
                return super().items()

        kurz = {"type": "array", "maxItems": 2, "uniqueItems": True, "items": {"type": "object", "required": ["a"]}}
        self.assertEqual(["(Datei): zu viele Einträge, höchstens 2"], schema.pruefe([Zaehlt(), Zaehlt(), Zaehlt()], kurz))
        self.assertEqual([], gesehen)
        self.assertEqual(["0: 'a' fehlt", "1: 'a' fehlt"], schema.pruefe([Zaehlt(), Zaehlt(b=1)], kurz))
        lektionsdaten = reich()
        lektionsdaten["aufgaben"] = [dict(lektionsdaten["aufgaben"][0], id=f"P9-{nummer}") for nummer in range(201)]
        self.assertEqual(["aufgaben: zu viele Einträge, höchstens 200"], schema.pruefe(lektionsdaten, lektion.lies_schema()))
        lektionsdaten["aufgaben"].pop()
        self.assertEqual([], schema.pruefe(lektionsdaten, lektion.lies_schema()))

    def test_exactly_one_of_several_forms(self):
        formen = {"oneOf": [{"type": "integer"}, {"minimum": 0}]}
        self.assertEqual([], schema.pruefe(-1, formen))
        self.assertEqual([], schema.pruefe(0.5, formen))
        self.assertEqual(["(Datei): passt zu mehr als einer der erlaubten Formen"], schema.pruefe(1, formen))
        self.assertEqual(["a/0: passt zu keiner der erlaubten Formen"], schema.pruefe({"a": [-0.5]}, {"properties": {"a": {"items": formen}}}))

    def test_a_schema_with_an_unknown_word_is_refused(self):
        for kaputt in (
            {"minProperties": 1},
            {"properties": {"a": {"format": "date"}}},
            {"$ref": "#/$defs/fehlt"},
            {"$ref": "https://example.org/schema"},
            {"type": "text"},
            {"pattern": "("},
            {"then": {}},
            {"items": 5},
            {"allOf": [{"not": {}}]},
            {"$defs": {"a": {"patternProperties": {}}}},
        ):
            with self.assertRaises(schema.SchemaFehler, msg=kaputt):
                schema.pruefe_schema(kaputt)
        schema.pruefe_schema(True)
        schema.pruefe_schema({"if": {"type": "string"}, "then": False, "else": True})
        self.assertEqual([], schema.pruefe(1, {"if": {"type": "string"}, "then": False, "else": True}))
        self.assertTrue(schema.pruefe("a", {"if": {"type": "string"}, "then": False, "else": True}))

    def test_a_broken_schema_file_is_a_defect_of_the_program(self):
        with tempfile.TemporaryDirectory() as ordner:
            kaputt = Path(ordner) / "lektion-v1.schema.json"
            kaputt.write_text('{"minProperties": 1}', encoding="utf-8")
            with mock.patch.object(lektion, "SCHEMADATEI", kaputt), mock.patch.object(lektion, "_schema_gelesen", None):
                with self.assertRaises(lektion.LektionsFehler) as gefangen:
                    lektion.lies_lektion(daten("p1-turm.json"))
                self.assertEqual("programm", gefangen.exception.art)
                with self.assertLogs("trainer.lektion", logging.WARNING):
                    lektionen, fehler = lektion.lade_ordner(ORDNER)
                self.assertEqual(([], 5, {"programm"}), (lektionen, len(fehler), {eintrag.art for eintrag in fehler}))
            with mock.patch.object(lektion, "SCHEMADATEI", Path(ordner) / "fehlt.json"), mock.patch.object(lektion, "_schema_gelesen", None):
                with self.assertRaises(lektion.LektionsFehler):
                    lektion.lies_schema()
        self.assertEqual(5, len(lektion.lade_ordner(ORDNER)[0]))


class LektionenTest(unittest.TestCase):
    """The lessons that come with the program."""

    @classmethod
    def setUpClass(cls):
        cls.lektionen, cls.fehler = lektion.lade_ordner(ORDNER)
        cls.aufgaben = [eintrag for gelesen in cls.lektionen for eintrag in gelesen.aufgaben]

    def test_all_of_them_are_read(self):
        self.assertEqual([], self.fehler)
        self.assertEqual(["P.1", "P.2", "P.3", "P.4", "P.5"], [gelesen.id for gelesen in self.lektionen])
        self.assertEqual(list(DATEIEN), [gelesen.datei for gelesen in self.lektionen])
        self.assertEqual([10, 10, 11, 18, 10], [len(gelesen.aufgaben) for gelesen in self.lektionen])
        arten = collections.Counter(eintrag.art for eintrag in self.aufgaben)
        self.assertEqual({"felder": 6, "weg": 6, "sammeln": 6, "zug": 22, "frage": 15, "folge": 4}, dict(arten))

    def test_the_ids_of_the_first_lessons_stay(self):
        erwartet = [f"P{lektion_nr}-{nr:02d}" for lektion_nr, anzahl in ((1, 10), (2, 10), (3, 11), (4, 18), (5, 10)) for nr in range(1, anzahl + 1)]
        vorhanden = {eintrag.id for eintrag in self.aufgaben}
        self.assertEqual([], [kennung for kennung in erwartet if kennung not in vorhanden])

    def test_licence_and_authors(self):
        for gelesen in self.lektionen:
            self.assertEqual("CC-BY-SA-4.0", gelesen.lizenz)
            self.assertEqual("Andreas Rieger und Claude (KI von Anthropic)", gelesen.urheber)
        self.assertIn("Attribution-ShareAlike 4.0 International", (ORDNER / "LICENSE").read_text(encoding="utf-8"))
        self.assertIn("CC BY-SA 4.0", (ORDNER / "README.md").read_text(encoding="utf-8"))
        herkunft = collections.Counter(eintrag.quelle.herkunft for eintrag in self.aufgaben)
        for eintrag in self.aufgaben:
            self.assertEqual(eintrag.quelle.herkunft != "eigen", eintrag.quelle.werk == "dufresne-1887", eintrag.id)
        liesmich = (ORDNER / "README.md").read_text(encoding="utf-8")
        self.assertIn(f"Von den {len(self.aufgaben)} Aufgaben gehen {herkunft['buch']} auf Stellungen und {herkunft['abgewandelt']} auf abgewandelte", liesmich)
        self.assertIn(f"Die übrigen {herkunft['eigen']} Aufgaben", liesmich)

    def test_introductions_and_first_hints(self):
        for gelesen in self.lektionen:
            self.assertIsNotNone(gelesen.einleitung, gelesen.id)
        for eintrag in self.aufgaben:
            with self.subTest(aufgabe=eintrag.id):
                self.assertEqual(["idee"], [hinweis.stufe for hinweis in eintrag.hinweise])
                # the first hint names no square to move to that the task has not named
                text = eintrag.hinweise[0].text.standard
                ziele = {chess.square_name(zug.to_square) for zug in eintrag.zuege}
                ziele |= {chess.square_name(feld) for feld in eintrag.felder}
                for feld in ziele:
                    if feld in text:
                        self.assertIn(feld, eintrag.aufgabe.standard)

    def test_no_long_run_of_questions_with_the_answer_no(self):
        for gelesen in self.lektionen:
            nein = 0
            for eintrag in gelesen.ablauf():
                nein = nein + 1 if eintrag.art == "frage" and not eintrag.antwort else 0
                self.assertLessEqual(nein, 4, eintrag.id)

    def test_on_the_board_and_on_the_display(self):
        am_brett = [eintrag.id for eintrag in self.aufgaben if eintrag.am_brett()]
        self.assertEqual(32, len(am_brett))
        self.assertEqual(["P4-01", "P4-02", "P4-16", "P4-18", "P4-17"], [kennung for kennung in am_brett if kennung.startswith("P4")])
        self.assertIn("P3-08", am_brett)  # seven pieces
        self.assertNotIn("P2-04", am_brett)  # nine pieces
        self.assertNotIn("P1-01", am_brett)  # squares are named on the display
        self.assertEqual(30, sum(1 for eintrag in self.aufgaben if eintrag.am_brett(grenze=6)))
        sieben = next(eintrag for eintrag in self.aufgaben if eintrag.id == "P3-08")
        self.assertEqual((7, True, False), (sieben.steine(), sieben.am_brett(grenze=7), sieben.am_brett(grenze=6)))
        self.assertEqual(["P3-11"], [eintrag.id for eintrag in self.aufgaben if eintrag.reserve])
        self.assertEqual(10, len(self.lektionen[2].ablauf()))

    def test_every_solution_is_right_for_the_second_implementation_too(self):
        for eintrag in self.aufgaben:
            with self.subTest(aufgabe=eintrag.id):
                board = eintrag.brett()
                stellung = referenz(board)
                erlaubt = stellung.zuege()
                if eintrag.art == "felder":
                    figur = chess.square_name(eintrag.figur)
                    self.assertEqual({z[2:4] for z in erlaubt if z[:2] == figur}, {chess.square_name(feld) for feld in eintrag.felder})
                elif eintrag.art == "weg":
                    ziel = chess.square_name(eintrag.ziel)
                    self.assertEqual(eintrag.zuege_min, stellung.allein(chess.square_name(eintrag.figur), lambda lage, feld: feld == ziel))
                elif eintrag.art == "sammeln":
                    gegner = str.islower if board.turn else str.isupper
                    geschafft = lambda lage, feld: not any(gegner(stein) for stein in lage.steine.values())  # noqa: E731
                    self.assertEqual(eintrag.zuege_min, stellung.allein(chess.square_name(eintrag.figur), geschafft))
                elif eintrag.art == "zug":
                    genannt = {z.uci() for z in eintrag.zuege}
                    self.assertLessEqual(genannt, erlaubt)
                    self.assertEqual(eintrag.alle, len(genannt) > 1)
                    koenig = stellung.koenig(stellung.am_zug)
                    geber = stellung.angreifer(koenig, "b" if board.turn else "w") if koenig else []
                    koenigszuege = {z for z in erlaubt if z[:2] == koenig}
                    schlaege = {z for z in erlaubt if z[2:4] in geber}
                    if eintrag.bedingung == "schach_abwehren":
                        self.assertTrue(geber)
                        self.assertEqual(erlaubt, genannt)
                    elif eintrag.bedingung == "schach_wegziehen":
                        self.assertTrue(geber)
                        self.assertEqual(koenigszuege - schlaege, genannt)
                    elif eintrag.bedingung == "schach_schlagen":
                        self.assertEqual(schlaege, genannt)
                    elif eintrag.bedingung == "schach_dazwischen":
                        self.assertEqual(erlaubt - koenigszuege - schlaege, genannt)
                    elif eintrag.bedingung == "rochade":
                        self.assertEqual({z for z in erlaubt if z in ("e1g1", "e1c1", "e8g8", "e8c8") and z[:2] == koenig}, genannt)
                    elif eintrag.bedingung == "enpassant":
                        self.assertEqual({z for z in erlaubt if stellung.ist_ep(z)}, genannt)
                    else:
                        self.assertEqual("frei", eintrag.bedingung)
                elif eintrag.art == "frage":
                    self.assertEqual(eintrag.zug.uci() in erlaubt, eintrag.antwort)
                    self.assertEqual(eintrag.antwort, eintrag.grund is None)
                    if eintrag.grund:
                        self.assertTrue(stellung.grund_stimmt(eintrag.zug.uci(), eintrag.grund))
                else:
                    for gezogen in eintrag.zuege:
                        self.assertIn(gezogen.uci(), stellung.zuege())
                        stellung = stellung.nach(gezogen.uci())

    def test_model_solutions_of_one_piece_alone(self):
        for eintrag in self.aufgaben:
            if eintrag.art not in ("weg", "sammeln"):
                continue
            with self.subTest(aufgabe=eintrag.id):
                lage = regeln.Alleingang(eintrag.brett(), eintrag.figur)
                stellung = referenz(lage.board)
                feld = chess.square_name(eintrag.figur)
                for gezogen in eintrag.zuege:
                    self.assertIn(gezogen.uci(), {z for z in stellung.zuege() if z[:2] == feld})
                    stellung = stellung.nach(gezogen.uci())
                    stellung.am_zug, stellung.ep, feld = ("w" if lage.farbe else "b"), None, gezogen.uci()[2:4]
                    lage.ziehe(gezogen)
                self.assertEqual(eintrag.zuege_min, len(eintrag.zuege))
                if eintrag.art == "weg":
                    self.assertEqual(eintrag.ziel, lage.figur)
                else:
                    self.assertEqual(0, lage.gegner())

    def test_every_move_in_every_position_gets_a_true_judgement(self):
        gruende = set()
        for eintrag in self.aufgaben:
            board = eintrag.brett()
            stellung = referenz(board)
            erlaubt = stellung.zuege()
            self.assertEqual(erlaubt, {z.uci() for z in regeln.erlaubte_zuege(board)}, eintrag.id)
            for von in chess.SQUARES:
                for nach in chess.SQUARES:
                    if von == nach:
                        continue
                    for figur in (chess.QUEEN, chess.KNIGHT) if regeln.braucht_umwandlung(board, von, nach) else (None,):
                        kandidat = chess.Move(von, nach, figur)
                        urteil = regeln.pruefe_zug(board, kandidat)
                        if urteil.erlaubt != (kandidat.uci() in erlaubt) or not (urteil.erlaubt or stellung.grund_stimmt(kandidat.uci(), urteil.grund)):
                            self.fail(f"{eintrag.id}: {kandidat.uci()} {urteil}")
                        gruende.add(urteil.grund)
        self.assertGreaterEqual(len(gruende), 18)

    def test_the_stated_reasons(self):
        gruende = {eintrag.id: eintrag.grund for eintrag in self.aufgaben if eintrag.art == "frage"}
        self.assertEqual(
            {
                "P3-04": "koenig_ins_schach", "P3-10": "doppelschach", "P3-11": "koenig_ins_schach",
                "P4-07": "rochade_im_schach", "P4-08": "rochade_recht_weg", "P4-09": "rochade_recht_weg",
                "P4-10": "rochade_ins_schach", "P4-11": "rochade_durch_schach", "P4-12": "rochade_durch_schach",
                "P4-13": "rochade_versperrt", "P4-14": None, "P4-15": None,
                "P5-05": "enpassant_nicht_sofort", "P5-06": "enpassant_nicht_sofort", "P5-10": "enpassant_deckt_koenig_auf",
            },
            gruende,
        )
        self.assertTrue(regeln.ist_matt(self.lektionen[2].aufgabe("P3-11").brett()))

    def test_sources(self):
        turm = self.lektionen[0]
        werk = lektion.Werk("dufresne-1887", "Jean Dufresne, Kleines Lehrbuch des Schachspiels", "5. vermehrte Auflage", 1887)
        self.assertEqual((werk,), turm.quellen)
        self.assertEqual(lektion.Quelle("buch", "dufresne-1887", 8), turm.aufgabe("P1-01").quelle)
        self.assertEqual(lektion.Quelle("eigen"), turm.aufgabe("P1-04").quelle)
        with self.assertRaises(KeyError):
            turm.aufgabe("P1-99")

    def test_whole_numbers_written_with_a_point_are_whole_numbers(self):
        lektionsdaten = daten("p1-turm.json")
        lektionsdaten.update(reihenfolge=1.0, version=1.0)
        lektionsdaten["quellen"]["dufresne-1887"]["jahr"] = 1887.0
        aufgabe(lektionsdaten, "P1-04")["zuege_min"] = 2.0
        aufgabe(lektionsdaten, "P1-01")["quelle"]["seite"] = 8.0
        gelesen = lektion.lies_lektion(lektionsdaten)
        zahlen = (gelesen.reihenfolge, gelesen.quellen[0].jahr, gelesen.aufgabe("P1-04").zuege_min, gelesen.aufgabe("P1-01").quelle.seite)
        self.assertEqual((1, 1887, 2, 8), zahlen)
        self.assertEqual([int] * 4, [type(zahl) for zahl in zahlen])

    def test_a_board_of_ones_own(self):
        eintrag = self.lektionen[4].aufgabe("P5-10")
        board = eintrag.brett()
        self.assertEqual(chess.D6, board.ep_square)
        board.push(chess.Move.from_uci("a5a4"))
        self.assertEqual(eintrag.fen.split()[0], eintrag.brett().board_fen())
        self.assertEqual(5, eintrag.steine())
        with self.assertRaises(KeyError):
            self.lektionen[4].aufgabe("P5-99")

    def test_texts_for_age_groups(self):
        text = lektion.Text.aus({"standard": "a", "kinder": "b"})
        self.assertEqual(("a", "b", "a", "a"), (text.fuer(), text.fuer("kinder"), text.fuer("erwachsene"), text.fuer("unbekannt")))
        self.assertEqual("x", lektion.Text.aus("x").fuer("kinder"))
        gelesen = lektion.lies_lektion(reich())
        self.assertEqual("b", gelesen.einleitung.fuer("kinder"))
        erste = gelesen.aufgaben[0]
        self.assertEqual(("display", ("rochade", "koenig"), 2, False), (erste.ort, erste.themen, erste.schwierigkeit, erste.am_brett()))
        self.assertEqual(["idee", "feld"], [hinweis.stufe for hinweis in erste.hinweise])
        self.assertEqual("c", erste.hinweise[1].text.fuer("kinder"))
        self.assertEqual(chess.Move.from_uci("h8g8"), gelesen.aufgabe("M1-00sHx").letzter_zug)
        self.assertEqual({"dufresne-1887", "lichess"}, {werk.schluessel for werk in gelesen.quellen})


class InhaltTest(unittest.TestCase):
    """Mistakes in a lesson that only calculating finds."""

    def fehler(self, name, kennung, **neu):
        """Change fields of one task (None takes a field away) and return what the reading says."""
        lektionsdaten = daten(name)
        eintrag = aufgabe(lektionsdaten, kennung)
        for feld, wert in neu.items():
            if wert is None:
                eintrag.pop(feld, None)
            else:
                eintrag[feld] = wert
        with self.assertRaises(lektion.LektionsFehler, msg=f"{kennung} {neu}") as gefangen:
            lektion.lies_lektion(lektionsdaten, name)
        self.assertEqual("inhalt", gefangen.exception.art, gefangen.exception.meldungen)
        self.assertTrue(all(meldung.startswith(kennung + ": ") for meldung in gefangen.exception.meldungen), gefangen.exception.meldungen)
        return " | ".join(gefangen.exception.meldungen)

    def test_positions(self):
        turm = "p1-turm.json"
        self.assertIn("mehr als einen König", self.fehler(turm, "P1-04", fen="8/8/8/8/8/8/8/RK1K4 w - - 0 1"))
        self.assertIn("letzten Reihe", self.fehler(turm, "P1-04", fen="7P/8/8/8/8/8/8/R7 w - - 0 1"))
        self.assertIn("nicht am Zug", self.fehler(turm, "P1-04", fen="8/8/8/8/8/8/8/R6k w - - 0 1"))
        self.assertIn("Rochaderecht", self.fehler(turm, "P1-04", fen="8/8/8/8/8/8/8/R7 w Q - 0 1"))
        self.assertIn("En-passant-Feld", self.fehler(turm, "P1-04", fen="8/8/8/8/8/8/8/R7 w - e6 0 1"))
        self.assertIn("nicht lesen", self.fehler(turm, "P1-04", fen="8/8/8/8/8/8/7/R7 w - - 0 1"))
        self.assertIn("keine Figur der Seite am Zug", self.fehler(turm, "P1-04", figur="a2"))
        self.assertIn("keine Figur der Seite am Zug", self.fehler(turm, "P1-04", fen="8/8/8/8/8/8/8/R7 b - - 0 1"))

    def test_squares(self):
        turm = "p1-turm.json"
        alle = aufgabe(daten(turm), "P1-01")["loesung"]
        self.assertIn("es fehlen e1", self.fehler(turm, "P1-01", loesung=[feld for feld in alle if feld != "e1"]))
        self.assertIn("zu viel sind f5", self.fehler(turm, "P1-01", loesung=alle + ["f5"]))
        self.assertIn("zu viel sind e1, e2", self.fehler(turm, "P1-02", loesung=aufgabe(daten(turm), "P1-01")["loesung"]))

    def test_ways(self):
        turm, springer = "p1-turm.json", "p2-springer.json"
        self.assertIn("es geht aber in 2 Zügen", self.fehler(turm, "P1-04", zuege_min=3, loesung=["a1a2", "a2a8", "a8h8"]))
        self.assertEqual("P1-04: Die Lösung hat 2 Züge, zuege_min nennt 1.", self.fehler(turm, "P1-04", zuege_min=1))
        self.assertEqual("P1-04: Die Lösung hat 2 Züge, zuege_min nennt 3.", self.fehler(turm, "P1-04", zuege_min=3))
        self.assertIn("erreicht das Feld h8 nicht", self.fehler(turm, "P1-04", loesung=["a1a8", "a8g8"]))
        self.assertIn("schon nach 1 Zügen am Ziel", self.fehler(turm, "P1-04", ziel="a8"))
        self.assertIn("schon am Anfang gelöst", self.fehler(turm, "P1-04", ziel="a1"))
        self.assertIn("a1a8, ist nicht erlaubt (weg_versperrt)", self.fehler(turm, "P1-07", loesung=["a1a8"], zuege_min=1))
        self.assertIn("a4a5, ist nicht erlaubt (falsche_figur)", self.fehler(turm, "P1-07", loesung=["a4a5", "a1a4", "a4a8"]))
        self.assertIn("Zug 1 der Lösung, a1a8r, ist kein Zug", self.fehler(turm, "P1-04", loesung=["a1a8r", "a8h8"]))
        self.assertEqual("P1-07: Zug 1 der Lösung, a1b1, ist nicht erlaubt (zielfeld_eigen).", self.fehler(turm, "P1-07", fen="8/8/8/8/8/8/PP6/RN6 w - - 0 1"))
        self.assertIn("es geht aber in 3 Zügen", self.fehler(springer, "P2-09", zuege_min=5, loesung=["e4c5", "c5e4", "e4c5", "c5d7", "d7e5"]))
        self.assertEqual("P2-10: Die Lösung hat 4 Züge, zuege_min nennt 3.", self.fehler(springer, "P2-10", zuege_min=3))
        with mock.patch.object(regeln, "SUCHGRENZE", 15), self.assertRaises(lektion.LektionsFehler) as gefangen:
            lektion.lies_lektion(daten(springer))
        self.assertIn("P2-10: zuege_min lässt sich nicht nachrechnen: Die Suche wird zu groß.", gefangen.exception.meldungen)

    def test_a_wrong_solution_costs_no_search(self):
        turm = "p1-turm.json"
        gesucht = []
        echt = regeln.kuerzeste_zugzahl

        def suche(*args, **mehr):
            gesucht.append(mehr)
            return echt(*args, **mehr)

        with mock.patch.object(regeln, "kuerzeste_zugzahl", suche):
            lektion.lies_lektion(daten(turm))
            richtig = len(gesucht)
            self.fehler(turm, "P1-04", loesung=["a1a8", "a8g8"])
            self.fehler(turm, "P1-04", zuege_min=1)
            self.fehler(turm, "P1-04", loesung=["a1a8", "a8a8"])
        # one search for each of the six tasks of the lesson in which a piece moves alone, and one less with a mistake
        self.assertEqual((6, 6 + 3 * 5), (richtig, len(gesucht)))
        # and never further than one move less than the solution has
        self.assertEqual([1, 1, 2, 2, 2, 3], [mehr["hoechstens"] for mehr in gesucht[:6]])
        self.assertTrue(all(isinstance(mehr["budget"], regeln.Rechenbudget) for mehr in gesucht))

    # A queen that cannot get out and a goal it never reaches: found in the review of this package,
    # where five such tasks held the reading up for 48 seconds on a Raspberry Pi 4.
    FALLE = "6N1/6PP/1p3p2/3p4/p5p1/2p1p3/7p/Q7 w - - 0 1"

    def teure_lektion(self, anzahl, **felder):
        lektionsdaten = daten("p1-turm.json")
        muster = aufgabe(lektionsdaten, "P1-04")
        muster.update(felder)
        for feld in [feld for feld, wert in muster.items() if wert is None]:
            del muster[feld]
        lektionsdaten["aufgaben"] = [dict(copy.deepcopy(muster), id=f"P1-T{nummer}") for nummer in range(anzahl)]
        return lektionsdaten

    def test_a_task_that_cannot_be_solved_costs_no_search(self):
        lektionsdaten = self.teure_lektion(200, fen=self.FALLE, ziel="h8", loesung=["a1a3", "a3h8"])
        beginn = time.perf_counter()
        with self.assertRaises(lektion.LektionsFehler) as gefangen:
            lektion.lies_lektion(lektionsdaten)
        self.assertLess(time.perf_counter() - beginn, 5)
        self.assertEqual("inhalt", gefangen.exception.art)
        self.assertEqual("P1-T0: Zug 2 der Lösung, a3h8, ist nicht erlaubt (gangart).", gefangen.exception.meldungen[0])
        self.assertEqual(lektion.MAX_MELDUNGEN + 1, len(gefangen.exception.meldungen))

    def test_a_file_has_a_budget_for_all_its_searches(self):
        # every task is right, and to see that five moves are not enough for six pawns takes a long search
        sechs = dict(art="sammeln", fen="8/p5p1/1p3p2/8/8/8/1p4p1/Q7 w - - 0 1", loesung=["a1a7", "a7g7", "g7g2", "g2b2", "b2b6", "b6f6"], zuege_min=6, ziel=None)
        self.assertEqual(1, len(lektion.lies_lektion(self.teure_lektion(1, **sechs)).aufgaben))
        beginn = time.perf_counter()
        with self.assertRaises(lektion.LektionsFehler) as gefangen:
            lektion.lies_lektion(self.teure_lektion(200, **sechs))
        self.assertLess(time.perf_counter() - beginn, 30)
        self.assertEqual("inhalt", gefangen.exception.art)
        self.assertEqual(1, len(gefangen.exception.meldungen), "the reading ends with the budget")
        self.assertRegex(gefangen.exception.meldungen[0], r"^P1-T\d+: Die Lektion ist zu aufwendig zu prüfen: mehr als 250000 Züge wären auszuprobieren\.$")

    def test_the_budget_counts_every_move_that_is_judged(self):
        lektionsdaten = daten("p5-en-passant.json")
        with mock.patch.object(lektion, "RECHENBUDGET", 10):
            self.assertEqual(5, len(lektion.lies_lektion(lektionsdaten).aufgaben[:5]))
        with mock.patch.object(lektion, "RECHENBUDGET", 9), self.assertRaises(lektion.LektionsFehler) as gefangen:
            lektion.lies_lektion(lektionsdaten)
        self.assertEqual(("P5-09: Die Lektion ist zu aufwendig zu prüfen: mehr als 9 Züge wären auszuprobieren.",), gefangen.exception.meldungen)
        budget = regeln.Rechenbudget(0)
        with self.assertRaises(regeln.BudgetAufgebraucht):
            lektion.pruefe_aufgabe(lektion.lies_lektion(lektionsdaten).aufgabe("P5-09"), budget)
        self.assertEqual([], lektion.pruefe_aufgabe(lektion.lies_lektion(lektionsdaten).aufgabe("P5-09")))
        # a rook on a1 that goes to h8 in two moves: the two moves of the solution, and the fourteen
        # moves that show that one is not enough
        turm = lektion.lies_lektion(daten("p1-turm.json")).aufgabe("P1-04")
        budget = regeln.Rechenbudget(16)
        self.assertEqual(([], 0), (lektion.pruefe_aufgabe(turm, budget), budget.rest))
        with self.assertRaises(regeln.BudgetAufgebraucht):
            lektion.pruefe_aufgabe(turm, regeln.Rechenbudget(15))
        for name in DATEIEN:
            budget = regeln.Rechenbudget(lektion.RECHENBUDGET)
            for eintrag in lektion.lade_datei(ORDNER / name).aufgaben:
                lektion.pruefe_aufgabe(eintrag, budget)
            self.assertGreater(budget.rest, lektion.RECHENBUDGET * 0.95, f"{name} uses much of the budget")

    def test_collecting(self):
        turm = "p1-turm.json"
        self.assertIn("erreicht ein leeres Brett der Gegenseite nicht", self.fehler(turm, "P1-06", loesung=["d1d6", "d6d7"]))
        self.assertIn("es geht aber in 2 Zügen", self.fehler(turm, "P1-06", zuege_min=3, loesung=["d1d2", "d2d6", "d6g6"]))
        self.assertIn("darf die Gegenseite keinen König haben", self.fehler(turm, "P1-06", fen="7k/8/3p2p1/8/8/8/8/3R4 w - - 0 1"))
        self.assertIn("schon am Anfang gelöst", self.fehler(turm, "P1-06", fen="8/8/8/8/8/8/8/3R4 w - - 0 1"))
        self.assertEqual("P1-06: Zug 1 der Lösung, d1d6, ist nicht erlaubt (weg_versperrt).", self.fehler(turm, "P1-06", fen="8/8/3p2p1/8/8/8/2PPP3/2NRN3 w - - 0 1"))

    def test_moves(self):
        schach, rochade, vorbei = "p3-schach-abwehren.json", "p4-rochade.json", "p5-en-passant.json"
        self.assertIn("es fehlen e1f2", self.fehler(schach, "P3-01", loesung=["e1d1", "e1f1", "e1d2"]))
        self.assertIn("Der Lösungszug e1e2 ist nicht erlaubt (koenig_ins_schach)", self.fehler(schach, "P3-01", loesung=["e1d1", "e1e2"]))
        self.assertIn("zu viel sind e3d4", self.fehler(schach, "P3-07", loesung=["c3e4", "e3d4"], alle=True))
        self.assertIn("alle verlangt mindestens zwei", self.fehler(schach, "P3-02", alle=True))
        self.assertIn("steht nicht im Schach", self.fehler(schach, "P3-02", fen="7k/8/8/8/8/8/6B1/6K1 w - - 0 1", loesung=["g2f3"]))
        self.assertIn("es fehlen e1c1", self.fehler(rochade, "P4-03", loesung=["e1g1"], alle=None))
        self.assertIn("zu viel sind e1g1", self.fehler(rochade, "P4-01", bedingung="matt"))
        self.assertIn("es fehlen d5c6", self.fehler(vorbei, "P5-07", loesung=["b5c6"], alle=None))
        self.assertIn("(umwandlung_fehlt)", self.fehler(schach, "P3-02", bedingung="frei", fen="7k/4P3/8/8/8/8/8/6K1 w - - 0 1", loesung=["e7e8"]))
        self.assertIn("ist kein Zug", self.fehler(schach, "P3-02", loesung=["a1a1"]))
        self.assertIn("Der Lösungszug e1d1q ist kein Zug: e1d1q nennt eine Umwandlung, die es nicht gibt.", self.fehler(schach, "P3-01", loesung=["e1d1q", "e1f1"]))
        # free tasks take any allowed move the author names, and one of several may be enough
        lektionsdaten = daten(schach)
        aufgabe(lektionsdaten, "P3-01").update(bedingung="frei", loesung=["e1d1"])
        aufgabe(lektionsdaten, "P3-01").pop("alle")
        self.assertFalse(lektion.lies_lektion(lektionsdaten).aufgabe("P3-01").alle)

    def test_questions(self):
        rochade, vorbei = "p4-rochade.json", "p5-en-passant.json"
        self.assertIn("e1g1 ist nicht erlaubt (rochade_im_schach)", self.fehler(rochade, "P4-07", loesung=True, grund=None))
        self.assertIn("e1g1 ist erlaubt", self.fehler(rochade, "P4-14", loesung=False))
        self.assertIn("genannt ist rochade_durch_schach, es ist rochade_im_schach", self.fehler(rochade, "P4-07", grund="rochade_durch_schach"))
        self.assertIn("genannt ist enpassant_nicht_sofort, es ist enpassant_deckt_koenig_auf", self.fehler(vorbei, "P5-10", grund="enpassant_nicht_sofort"))
        self.assertIn("muss die Figur nennen", self.fehler(rochade, "P4-07", fen="7k/4P3/8/8/8/8/8/6K1 w - - 0 1", zug="e7e8", loesung=True, grund=None))
        self.assertIn("ist kein Zug", self.fehler(rochade, "P4-07", zug="e1g1q"))
        lektionsdaten = daten(rochade)
        aufgabe(lektionsdaten, "P4-13").pop("grund")
        self.assertEqual("rochade_versperrt", lektion.lies_lektion(lektionsdaten).aufgabe("P4-13").grund)

    def test_sequences(self):
        vorbei = "p5-en-passant.json"
        self.assertIn("Zug 2 der Folge, d4c3, ist nicht erlaubt (bauer_nichts_zu_schlagen)", self.fehler(vorbei, "P5-01", loesung=["e2e4", "d4c3"]))
        self.assertIn("Zug 2 der Folge, g5g6, ist nicht erlaubt (falsche_farbe)", self.fehler(vorbei, "P5-01", loesung=["e2e4", "g5g6"]))
        self.assertIn("Zug 1 der Folge, e2e5, ist nicht erlaubt (gangart)", self.fehler(vorbei, "P5-01", loesung=["e2e5", "d4e3"]))
        self.assertIn("Zug 2 der Folge, d4e3n, ist kein Zug", self.fehler(vorbei, "P5-01", loesung=["e2e4", "d4e3n"]))
        self.assertNotIn("d4e3", self.fehler(vorbei, "P5-01", loesung=["e2e5", "d4e3"]), "nothing is said about what follows a wrong move")

    def test_the_rest(self):
        rochade, turm = "p4-rochade.json", "p1-turm.json"
        self.assertIn("steht nicht in quellen", self.fehler(rochade, "P4-03", quelle={"herkunft": "buch", "werk": "anderes", "seite": 1}))
        tipp = {"stufe": "idee", "text": "x"}
        self.assertIn("Tippstufe steht doppelt", self.fehler(rochade, "P4-01", hinweise=[tipp, tipp]))
        self.assertIn("nur die Tippstufen idee und loesung", self.fehler(rochade, "P4-07", hinweise=[{"stufe": "figur", "text": "x"}]))
        self.assertIn("nur die Tippstufen idee und loesung", self.fehler(turm, "P1-01", hinweise=[{"stufe": "feld", "text": "x"}]))
        for letzter in ("e1e2", "e8e7", "h1h2", "a3a4", "e1e8", "h1e8"):
            self.assertIn("kann nicht zu dieser Stellung geführt haben", self.fehler(rochade, "P4-01", letzter_zug=letzter))
        # found in the review of this package: the pawn that can be taken in passing has come two squares, from d7
        vorbei = "p5-en-passant.json"
        self.assertEqual("d5", chess.square_name(lektion.lies_lektion(daten(vorbei)).aufgabe("P5-03").brett().ep_square - 8))
        for letzter in ("h8d5", "d6d5", "c6d5", "d5d7", "e5d5"):
            self.assertEqual(f"P5-03: letzter_zug {letzter} kann nicht zu dieser Stellung geführt haben.", self.fehler(vorbei, "P5-03", letzter_zug=letzter))
        doppelschritt = daten(vorbei)
        aufgabe(doppelschritt, "P5-03")["letzter_zug"] = "d7d5"
        self.assertEqual(chess.Move.from_uci("d7d5"), lektion.lies_lektion(doppelschritt).aufgabe("P5-03").letzter_zug)
        lektionsdaten = daten(rochade)
        aufgabe(lektionsdaten, "P4-01")["letzter_zug"] = "e7e8"
        aufgabe(lektionsdaten, "P4-07")["hinweise"] = [tipp, {"stufe": "loesung", "text": "x"}]
        lektion.lies_lektion(lektionsdaten)

    def test_an_id_twice_in_a_file(self):
        lektionsdaten = daten("p1-turm.json")
        lektionsdaten["aufgaben"].append(copy.deepcopy(lektionsdaten["aufgaben"][0]))
        with self.assertRaises(lektion.LektionsFehler) as gefangen:
            lektion.lies_lektion(lektionsdaten)
        self.assertEqual(("inhalt", ("P1-01: Diese Kennung steht doppelt in der Datei.",)), (gefangen.exception.art, gefangen.exception.meldungen))

    def test_every_mistake_of_a_file_is_named(self):
        lektionsdaten = daten("p1-turm.json")
        aufgabe(lektionsdaten, "P1-01")["loesung"] = ["e5"]
        aufgabe(lektionsdaten, "P1-04")["zuege_min"] = 3
        aufgabe(lektionsdaten, "P1-05")["loesung"] = ["d4h4"]
        with self.assertRaises(lektion.LektionsFehler) as gefangen:
            lektion.lies_lektion(lektionsdaten)
        self.assertEqual({"P1-01", "P1-04", "P1-05"}, {meldung.split(":")[0] for meldung in gefangen.exception.meldungen})


class OrdnerTest(unittest.TestCase):
    """Files that cannot be read, and what happens to the others."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.ordner = Path(temp.name)

    def schreibe(self, name, inhalt):
        roh = inhalt if isinstance(inhalt, bytes) else json.dumps(inhalt, ensure_ascii=False).encode("utf-8")
        (self.ordner / name).write_bytes(roh)

    def lade(self, erwartet_fehler=True):
        if not erwartet_fehler:
            with self.assertNoLogs("trainer.lektion", logging.WARNING):
                return lektion.lade_ordner(self.ordner)
        with self.assertLogs("trainer.lektion", logging.WARNING) as protokoll:
            lektionen, fehler = lektion.lade_ordner(self.ordner)
        for eintrag in fehler:
            for meldung in eintrag.meldungen:
                self.assertTrue(any(eintrag.datei in zeile and meldung in zeile for zeile in protokoll.output), meldung)
        return lektionen, fehler

    def einziger(self, name, inhalt):
        """Put one bad file beside a good one; return the kind of trouble and what is said about it."""
        self.schreibe(name, inhalt)
        self.schreibe("gut.json", daten("p2-springer.json"))
        lektionen, fehler = self.lade()
        self.assertEqual(["gut.json"], [gelesen.datei for gelesen in lektionen])
        self.assertEqual([name], [eintrag.datei for eintrag in fehler])
        (self.ordner / name).unlink()
        return fehler[0].art, " | ".join(fehler[0].meldungen)

    def test_only_lesson_files_are_read(self):
        self.schreibe("p1-turm.json", daten("p1-turm.json"))
        self.schreibe("LICENSE", b"text")
        self.schreibe("README.md", b"text")
        self.schreibe("notiz.json.bak", b"{")
        (self.ordner / "entwurf").mkdir()
        (self.ordner / "entwurf" / "liste.json").write_bytes(b"{")
        (self.ordner / "ordner.json").mkdir()
        lektionen, fehler = self.lade(erwartet_fehler=False)
        self.assertEqual((["P.1"], []), ([gelesen.id for gelesen in lektionen], fehler))

    def test_files_that_are_no_lessons(self):
        gut = json.dumps(daten("p1-turm.json"), ensure_ascii=False).encode("utf-8")
        self.assertEqual(("datei", "Die Datei beginnt mit einer BOM; verlangt ist UTF-8 ohne BOM."), self.einziger("a.json", b"\xef\xbb\xbf" + gut))
        self.assertEqual("datei", self.einziger("a.json", gut.decode("utf-8").encode("latin-1"))[0])
        self.assertIn("kein UTF-8", self.einziger("a.json", gut.decode("utf-8").encode("latin-1"))[1])
        self.assertIn("kein JSON", self.einziger("a.json", gut[:-2])[1])
        self.assertIn("kein JSON", self.einziger("a.json", b"")[1])
        self.assertIn("steht doppelt in einem Objekt", self.einziger("a.json", gut.replace(b'"id": "P.1"', b'"id": "P.9", "id": "P.1"'))[1])
        self.assertIn("keine Zahl", self.einziger("a.json", gut.replace(b'"reihenfolge": 1', b'"reihenfolge": NaN'))[1])
        self.assertIn("zu groß", self.einziger("a.json", gut.replace(b'"reihenfolge": 1', b'"reihenfolge": 1e999'))[1])
        self.assertIn("zu tief verschachtelt", self.einziger("a.json", b"[" * 100000)[1])
        self.assertIn("größer als", self.einziger("a.json", gut + b" " * lektion.MAX_BYTES)[1])
        self.assertEqual("datei", self.einziger("Turm.json", gut)[0])
        self.assertIn("Dateiname", self.einziger("p1_turm.json", gut)[1])
        self.assertIn("Dateiname", self.einziger("p1 turm.json", gut)[1])
        for kein_objekt in (b"[]", b"1", b'"x"', b"null"):
            self.assertEqual("form", self.einziger("a.json", kein_objekt)[0])

    def test_one_entry_that_cannot_be_read_leaves_the_others(self):
        self.schreibe("gut.json", daten("p2-springer.json"))
        self.schreibe("zwei.json", daten("p1-turm.json"))
        # found in the review of this package: a link whose target has too long a name made the whole folder fail
        os.symlink("x" * 300, self.ordner / "lang.json")
        os.symlink("gibt-es-nicht", self.ordner / "weg.json")
        os.symlink(self.ordner / "kreis.json", self.ordner / "kreis.json")
        with self.assertLogs("trainer.lektion", logging.WARNING):
            lektionen, fehler = lektion.lade_ordner(self.ordner)
        self.assertEqual(["zwei.json", "gut.json"], [gelesen.datei for gelesen in lektionen])
        self.assertEqual([("lang.json", "datei")], [(eintrag.datei, eintrag.art) for eintrag in fehler])
        self.assertIn("Die Datei lässt sich nicht lesen", fehler[0].meldungen[0])

    def test_a_card_that_fails_for_one_file_leaves_the_others(self):
        for name in ("a.json", "b.json", "c.json"):
            self.schreibe(name, daten("p1-turm.json" if name == "c.json" else "p2-springer.json"))
        echt = Path.is_file

        def defekt(pfad, **mehr):
            if pfad.name == "a.json":
                raise PermissionError(13, "Permission denied")
            if pfad.name == "b.json":
                raise OSError(5, "Input/output error")
            return echt(pfad, **mehr)

        with mock.patch.object(Path, "is_file", defekt):
            lektionen, fehler = self.lade()
        self.assertEqual(["c.json"], [gelesen.datei for gelesen in lektionen])
        self.assertEqual([("a.json", "datei"), ("b.json", "datei")], [(eintrag.datei, eintrag.art) for eintrag in fehler])
        self.assertIn("Input/output error", fehler[1].meldungen[0])

    def test_a_broken_file_does_not_fill_the_log(self):
        # found in the review of this package: 300000 wrong entries gave 300000 lines in the log
        riesig = daten("p1-turm.json")
        riesig["aufgaben"] = [0] * 300000
        beginn = time.perf_counter()
        self.assertEqual(("form", "aufgaben: zu viele Einträge, höchstens 200"), self.einziger("a.json", riesig))
        self.assertLess(time.perf_counter() - beginn, 5)
        (self.ordner / "gut.json").unlink()
        viele = daten("p1-turm.json")
        viele["aufgaben"] = [0] * 200
        self.schreibe("a.json", viele)
        with self.assertLogs("trainer.lektion", logging.WARNING) as protokoll:
            lektionen, fehler = lektion.lade_ordner(self.ordner)
        self.assertEqual(([], 1), (lektionen, len(fehler)))
        self.assertEqual(lektion.MAX_MELDUNGEN + 1, len(fehler[0].meldungen))
        self.assertEqual(lektion.MAX_MELDUNGEN + 1, len(protokoll.output))
        self.assertEqual("aufgaben/0: falscher Typ integer, erwartet object", fehler[0].meldungen[0])
        self.assertEqual("Weitere Meldungen zu dieser Datei sind weggelassen.", fehler[0].meldungen[-1])
        # the same for mistakes that only calculating finds
        falsch = daten("p1-turm.json")
        muster = aufgabe(falsch, "P1-04")
        muster["zuege_min"] = 5
        falsch["aufgaben"] = [dict(muster, id=f"P1-F{nummer}") for nummer in range(200)]
        self.schreibe("a.json", falsch)
        gerechnet = []
        echt = lektion.pruefe_aufgabe

        def zaehle(eintrag, budget=None):
            gerechnet.append(eintrag.id)
            return echt(eintrag, budget)

        with mock.patch.object(lektion, "pruefe_aufgabe", zaehle), self.assertLogs("trainer.lektion", logging.WARNING) as protokoll:
            lektionen, fehler = lektion.lade_ordner(self.ordner)
        self.assertEqual(("inhalt", lektion.MAX_MELDUNGEN + 1), (fehler[0].art, len(fehler[0].meldungen)))
        self.assertEqual(lektion.MAX_MELDUNGEN + 1, len(protokoll.output))
        self.assertEqual(lektion.MAX_MELDUNGEN + 1, len(gerechnet), "the reading stops when enough is said")
        # twenty messages are all given
        zwanzig = lektion.LektionsFehler("form", [str(nummer) for nummer in range(lektion.MAX_MELDUNGEN)])
        self.assertEqual(lektion.MAX_MELDUNGEN, len(zwanzig.meldungen))

    def test_a_folder_has_a_budget_for_all_its_files(self):
        ohne = mock.patch.object(lektion, "MITGELIEFERT", ())  # these files stand for anybody's
        ohne.start()
        self.addCleanup(ohne.stop)
        for name in DATEIEN:
            self.schreibe(name, daten(name))
        gebraucht = {}
        echt = lektion.lade_datei

        def miss(pfad, budget=None):
            vorher = budget.rest
            try:
                return echt(pfad, budget)
            finally:
                gebraucht[pfad.name] = vorher - budget.rest

        with mock.patch.object(lektion, "lade_datei", miss):
            lektionen, fehler = self.lade(erwartet_fehler=False)
        self.assertEqual((5, []), (len(lektionen), fehler))
        self.assertLess(max(gebraucht.values()), lektion.RECHENBUDGET // 100, "the lessons of the program are far from the limit")
        self.assertLess(sum(gebraucht.values()), lektion.ORDNERBUDGET // 500)
        # a folder that may cost only what the first two lessons need: the third is not begun
        with mock.patch.object(lektion, "ORDNERBUDGET", gebraucht["p1-turm.json"] + 1):
            lektionen, fehler = self.lade()
        self.assertEqual(["p1-turm.json", "p2-springer.json"], [gelesen.datei for gelesen in lektionen])
        self.assertEqual([("p3-schach-abwehren.json", "aufwand"), ("p4-rochade.json", "aufwand"), ("p5-en-passant.json", "aufwand")], [(eintrag.datei, eintrag.art) for eintrag in fehler])
        self.assertEqual(("Die Dateien davor waren zu aufwendig zu prüfen, diese wurde nicht mehr gelesen.",), fehler[0].meldungen)
        with mock.patch.object(lektion, "ORDNERBUDGET", gebraucht["p1-turm.json"]):
            self.assertEqual(["p1-turm.json"], [gelesen.datei for gelesen in self.lade()[0]])
        # files that use up their own budget: after as many as the folder allows, nothing is calculated any more
        teuer = daten("p1-turm.json")
        muster = aufgabe(teuer, "P1-04")
        muster.update(art="sammeln", fen="8/p5p1/1p3p2/8/8/8/1p4p1/Q7 w - - 0 1", loesung=["a1a7", "a7g7", "g7g2", "g2b2", "b2b6", "b6f6"], zuege_min=6)
        del muster["ziel"]
        teuer["aufgaben"] = [muster]
        for nummer in range(6):
            self.schreibe(f"a{nummer}.json", teuer)
        gebraucht.clear()
        with mock.patch.object(lektion, "RECHENBUDGET", 3000), mock.patch.object(lektion, "ORDNERBUDGET", 9000), mock.patch.object(lektion, "lade_datei", miss):
            lektionen, fehler = self.lade()
        self.assertEqual([], lektionen)
        self.assertEqual(["inhalt"] * 3 + ["aufwand"] * 8, [eintrag.art for eintrag in fehler])
        self.assertEqual(("P1-04: Die Lektion ist zu aufwendig zu prüfen: mehr als 3000 Züge wären auszuprobieren.",), fehler[0].meldungen)
        self.assertEqual(["a0.json", "a1.json", "a2.json"], sorted(gebraucht))
        self.assertTrue(all(2900 < zuege <= 3000 for zuege in gebraucht.values()), gebraucht)

    def lektion_mit(self, name, kennung, nummer):
        """Write a copy of the lesson of the rook under a name and ids of its own."""
        kopie = daten("p1-turm.json")
        kopie["id"] = f"X.{nummer}"
        for stelle, eintrag in enumerate(kopie["aufgaben"]):
            eintrag["id"] = f"{kennung}-{stelle}"
        self.schreibe(name, kopie)

    def test_only_so_many_files_are_read(self):
        for nummer in range(5):
            self.lektion_mit(f"l{nummer}.json", f"X{nummer}", nummer)
        with mock.patch.object(lektion, "MAX_DATEIEN", 5):
            self.assertEqual(5, len(self.lade(erwartet_fehler=False)[0]))
        with mock.patch.object(lektion, "MAX_DATEIEN", 3):
            lektionen, fehler = self.lade()
        self.assertEqual(["l0.json", "l1.json", "l2.json"], [gelesen.datei for gelesen in lektionen])
        self.assertEqual(["aufwand"], [eintrag.art for eintrag in fehler])
        self.assertEqual(("Nur die ersten 3 Lektionsdateien werden gelesen, 2 weitere nicht.",), fehler[0].meldungen)

    def test_thousands_of_broken_files_give_few_messages(self):
        for nummer in range(lektion.MAX_DATEIEN + 500):
            self.schreibe(f"k{nummer:04}.json", b"{")
        lektionen, fehler = self.lade()
        self.assertEqual([], lektionen)
        self.assertEqual(lektion.MAX_DATEIEN + 1, len(fehler))

    def test_a_folder_with_too_many_entries_is_not_read(self):
        self.lektion_mit("a.json", "X0", 0)
        for nummer in range(1, 6):
            self.lektion_mit(f"b{nummer}.json", f"X{nummer}", nummer)
        with mock.patch.object(lektion, "MAX_EINTRAEGE", 6):
            self.assertEqual(6, len(self.lade(erwartet_fehler=False)[0]))
        with mock.patch.object(lektion, "MAX_EINTRAEGE", 3):
            lektionen, fehler = self.lade()
        self.assertEqual([], lektionen)
        self.assertEqual([("aufwand", ("Der Ordner hat mehr als 3 Einträge und wird nicht durchsucht.",))], [(eintrag.art, eintrag.meldungen) for eintrag in fehler])

    def test_only_so_many_bytes_are_read(self):
        for nummer in range(3):
            self.lektion_mit(f"l{nummer}.json", f"X{nummer}", nummer)
        groesse = (self.ordner / "l0.json").stat().st_size
        self.schreibe("l3.json", b"{}")  # a small file behind them is still read
        with mock.patch.object(lektion, "ORDNER_BYTES", 2 * groesse + 10), mock.patch.object(lektion, "lade_datei", wraps=lektion.lade_datei) as gelesen:
            lektionen, fehler = self.lade()
        self.assertEqual(["l0.json", "l1.json"], [eine.datei for eine in lektionen])
        self.assertEqual([("l2.json", "aufwand"), ("l3.json", "form")], [(eintrag.datei, eintrag.art) for eintrag in fehler])
        self.assertEqual(["l0.json", "l1.json", "l3.json"], [aufruf.args[0].name for aufruf in gelesen.call_args_list])
        # a file that is too large on its own is refused unread and costs nothing of the folder
        self.schreibe("a.json", b" " * (lektion.MAX_BYTES + 1))
        with mock.patch.object(lektion, "ORDNER_BYTES", 3 * groesse + 2):
            lektionen, fehler = self.lade()
        self.assertEqual(3, len(lektionen))
        self.assertEqual([("a.json", "datei"), ("l3.json", "form")], [(eintrag.datei, eintrag.art) for eintrag in fehler])

    def test_a_file_whose_size_cannot_be_asked(self):
        self.lektion_mit("a.json", "X0", 0)
        self.lektion_mit("b.json", "X1", 1)
        echt = Path.stat
        anfragen = []

        def stat(pfad, *argumente, **namen):
            if pfad.name == "a.json":
                anfragen.append(pfad)
                if len(anfragen) > 1:  # is_file has asked before
                    raise OSError(5, "I/O error")
            return echt(pfad, *argumente, **namen)

        with mock.patch.object(Path, "stat", stat), mock.patch.object(Path, "is_file", lambda pfad: bool(pfad.stat())):
            lektionen, fehler = self.lade()
        self.assertEqual(["b.json"], [gelesen.datei for gelesen in lektionen])
        self.assertEqual([("a.json", "datei")], [(eintrag.datei, eintrag.art) for eintrag in fehler])

    def test_reading_a_folder_ends_after_its_time(self):
        for nummer in range(4):
            self.lektion_mit(f"l{nummer}.json", f"X{nummer}", nummer)
        uhr = [1000.0]
        echt = lektion.pruefe_aufgabe

        def langsam(aufgabe_, budget=None):
            uhr[0] += 1.0  # every task takes a second
            return echt(aufgabe_, budget)

        je_datei = mock.patch.object(lektion, "DATEI_SEKUNDEN", 1000.0)
        with je_datei, mock.patch.object(lektion.time, "monotonic", lambda: uhr[0]), mock.patch.object(lektion, "pruefe_aufgabe", langsam):
            with mock.patch.object(lektion, "ORDNER_SEKUNDEN", 100.0):
                self.assertEqual(4, len(self.lade(erwartet_fehler=False)[0]))
            with mock.patch.object(lektion, "ORDNER_SEKUNDEN", 15.0), mock.patch.object(lektion, "lade_datei", wraps=lektion.lade_datei) as gelesen:
                vorher = uhr[0]
                lektionen, fehler = self.lade()
        self.assertEqual(["l0.json"], [eine.datei for eine in lektionen])
        self.assertEqual([("l1.json", "aufwand"), ("l2.json", "aufwand"), ("l3.json", "aufwand")], [(eintrag.datei, eintrag.art) for eintrag in fehler])
        self.assertEqual(("X1-4: Die Zeit zum Prüfen ist abgelaufen.",), fehler[0].meldungen)
        self.assertEqual(2, gelesen.call_count, "no file is begun after the time is over")
        self.assertEqual(15.0, uhr[0] - vorher, "no task is begun after the time is over")

    def echte(self):
        for name in DATEIEN:
            self.schreibe(name, daten(name))

    def test_the_lessons_of_the_program(self):
        self.assertEqual(sorted(lektion.MITGELIEFERT), sorted(pfad.name for pfad in ORDNER.glob("*.json")))

    def test_each_file_has_its_own_time(self):
        for nummer in range(3):
            self.lektion_mit(f"l{nummer}.json", f"X{nummer}", nummer)
        self.echte()
        uhr = [1000.0]
        echt = lektion.pruefe_aufgabe

        def langsam(aufgabe_, budget=None):
            if aufgabe_.id.startswith("X1-"):
                uhr[0] += 1.0
            return echt(aufgabe_, budget)

        with mock.patch.object(lektion.time, "monotonic", lambda: uhr[0]), mock.patch.object(lektion, "pruefe_aufgabe", langsam):
            lektionen, fehler = self.lade()
        self.assertEqual(["l1.json"], [eintrag.datei for eintrag in fehler])
        self.assertIn("Die Zeit zum Prüfen ist abgelaufen.", fehler[0].meldungen[0])
        self.assertEqual(7, len(lektionen))

    def test_no_file_pushes_the_lessons_of_the_program_out(self):
        self.echte()
        # names before them in the alphabet: costly, broken, hidden, badly named, and with an id of theirs
        for nummer in range(30):
            self.lektion_mit(f"a{nummer:02}.json", f"X{nummer}", nummer + 10)
        self.schreibe("aa.json", daten("p1-turm.json"))
        for nummer in range(250):
            self.schreibe(f"._x{nummer}.json", b"")
            self.schreibe(f"A {nummer}.json", b"{}")
        uhr = [1000.0]
        echt = lektion.pruefe_aufgabe

        def langsam(aufgabe_, budget=None):
            if aufgabe_.id.startswith("X"):
                uhr[0] += 2.0
            return echt(aufgabe_, budget)

        with mock.patch.object(lektion.time, "monotonic", lambda: uhr[0]), mock.patch.object(lektion, "pruefe_aufgabe", langsam):
            lektionen, fehler = self.lade()
        self.assertEqual(sorted(DATEIEN), sorted(gelesen.datei for gelesen in lektionen))
        self.assertLessEqual(uhr[0] - 1000.0, lektion.ORDNER_SEKUNDEN + 2.0)
        self.assertFalse([eintrag.datei for eintrag in fehler if eintrag.datei.startswith(".")])
        for name, wert in (("MAX_DATEIEN", 0), ("ORDNER_BYTES", 0), ("ORDNERBUDGET", 0), ("ORDNER_SEKUNDEN", 0.0), ("MAX_EINTRAEGE", 3)):
            with mock.patch.object(lektion, name, wert):
                self.assertEqual(sorted(DATEIEN), sorted(gelesen.datei for gelesen in self.lade()[0]), name)

    def test_badly_named_files_take_no_place(self):
        for nummer in range(3):
            self.schreibe(f"A{nummer}.json", b"{}")
        self.lektion_mit("z.json", "X0", 0)
        with mock.patch.object(lektion, "MAX_DATEIEN", 2):
            lektionen, fehler = self.lade()
        self.assertEqual(["z.json"], [gelesen.datei for gelesen in lektionen])
        self.assertEqual(["A0.json", "A1.json"], [eintrag.datei for eintrag in fehler])

    def test_a_long_solution_is_refused_and_the_time_is_seen_between_moves(self):
        lang = daten("p1-turm.json")
        muster = aufgabe(lang, "P1-04")
        muster["loesung"] = ["a1a2", "a2a1"] * 51
        self.assertEqual("form", self.einziger("a.json", lang)[0])
        # inside one task: the clock moves with every move that is judged
        kennung, eintrag = next((e["id"], e) for e in daten("p3-schach-abwehren.json")["aufgaben"] if e["art"] == "zug" and len(e["loesung"]) > 2)
        gebaut = lektion._baue_aufgabe(eintrag, [])
        uhr = [0.0]
        echt = regeln.pruefe_zug

        def langsam(brett, zug):
            uhr[0] += 1.0
            return echt(brett, zug)

        with mock.patch.object(lektion.time, "monotonic", lambda: uhr[0]), mock.patch.object(regeln, "pruefe_zug", langsam):
            with self.assertRaises(regeln.BudgetAufgebraucht):
                lektion.pruefe_aufgabe(gebaut, lektion._BudgetMitFrist(1000, 2.0))
        self.assertEqual(2.0, uhr[0], kennung)

    def test_the_time_also_ends_a_search(self):
        budget = lektion._BudgetMitFrist(100, 5.0)
        with mock.patch.object(lektion.time, "monotonic", lambda: 4.9):
            budget.nimm(3)
        with mock.patch.object(lektion.time, "monotonic", lambda: 5.0), self.assertRaises(regeln.BudgetAufgebraucht):
            budget.nimm(1)
        self.assertEqual(97, budget.rest)

    def test_a_file_name_that_is_no_text(self):
        self.schreibe("gut.json", daten("p2-springer.json"))
        for name in (b"\xff.json", b"a\x07b.json", b"zeile\n2026 ERROR falsch.json", "ü.json".encode("utf-8")):
            (self.ordner / os.fsdecode(name)).write_bytes(b"{}")
        with self.assertLogs("trainer.lektion", logging.WARNING) as protokoll:
            lektionen, fehler = lektion.lade_ordner(self.ordner)
        self.assertEqual(["gut.json"], [gelesen.datei for gelesen in lektionen])
        self.assertEqual(["?.json", "a?b.json", "zeile 2026 ERROR falsch.json", "ü.json"], sorted(eintrag.datei for eintrag in fehler))
        self.assertEqual({"datei"}, {eintrag.art for eintrag in fehler})
        for zeile in protokoll.output:
            self.assertNotIn("\n", zeile)
            zeile.encode("utf-8")
        ausgabe = io.StringIO()
        with contextlib.redirect_stdout(ausgabe), self.assertLogs("trainer.lektion", logging.WARNING):
            self.assertEqual(1, lektion.main([str(self.ordner)]))
        self.assertEqual(6, len(ausgabe.getvalue().encode("utf-8").splitlines()))

    def test_a_message_is_one_line_of_limited_length(self):
        # the messages quote the file, and a megabyte fits into one name
        lang = daten("p1-turm.json")
        aufgabe(lang, "P1-04")["quelle"] = {"herkunft": "buch", "werk": "w" * 100000, "seite": 1}
        art, meldung = self.einziger("a.json", lang)
        self.assertEqual("inhalt", art)
        self.assertTrue(meldung.startswith("P1-04: Das Werk 'wwww"), meldung[:40])
        self.assertEqual(len(meldung), lektion.MAX_ZEICHEN)
        self.assertTrue(meldung.endswith(" …"), meldung[-20:])
        zeilen = daten("p1-turm.json")
        zeilen["neues\nFeld"] = 1
        self.assertEqual(("form", "neues Feld: dieses Feld gibt es nicht"), self.einziger("a.json", zeilen))
        fehler = lektion.LektionsFehler("inhalt", ["a\nb", "c" * lektion.MAX_ZEICHEN, "d" * (lektion.MAX_ZEICHEN + 1), "e\x07\ud800"])
        self.assertEqual(("a b", "c" * lektion.MAX_ZEICHEN, "d" * (lektion.MAX_ZEICHEN - 2) + " …", "e??"), fehler.meldungen)
        self.assertNotIn("\n", str(fehler))
        # a folder that cannot be read
        with self.assertLogs("trainer.lektion", logging.WARNING):
            lektionen, fehler = lektion.lade_ordner(self.ordner / "gibt\nes\x07nicht" / ("x" * 1000))
        self.assertEqual([], lektionen)
        self.assertLessEqual(len(fehler[0].meldungen[0]), lektion.MAX_ZEICHEN)
        self.assertNotRegex(fehler[0].datei + fehler[0].meldungen[0], "[\n\x07]")

    def test_data_nested_deep(self):
        # found in the review of this package: 500 levels passed the reading of JSON and broke the check of the form
        tief = json.dumps(daten("p1-turm.json")).replace('"picochess-lektion"', "[" * 500 + "]" * 500).encode("utf-8")
        self.assertEqual(("datei", "Die Datei ist zu tief verschachtelt."), self.einziger("a.json", tief))
        self.schreibe("a.json", tief)
        with self.assertRaises(lektion.LektionsFehler) as gefangen:
            lektion.lade_datei(self.ordner / "a.json")
        self.assertEqual("datei", gefangen.exception.art)
        verschachtelt = daten("p1-turm.json")
        for _ in range(3000):
            verschachtelt = {"format": verschachtelt}
        with self.assertRaises(lektion.LektionsFehler) as gefangen:
            lektion.lies_lektion(verschachtelt)
        self.assertEqual(("datei", ("Die Datei ist zu tief verschachtelt.",)), (gefangen.exception.art, gefangen.exception.meldungen))
        genau = [[[[[[[[[[[[[[[[1]]]]]]]]]]]]]]]]
        self.assertEqual(genau, lektion.lies_json(json.dumps(genau).encode()))
        with self.assertRaises(lektion.LektionsFehler):
            lektion.lies_json(json.dumps([genau]).encode())
        self.assertLessEqual(5, lektion.MAX_TIEFE)

    def test_texts_that_are_none(self):
        # found in the review of this package: half a character in a title was read, and printing it broke off
        gut = json.dumps(daten("p1-turm.json"), ensure_ascii=False)
        satz = "Steuerzeichen oder ein unvollständiges Zeichen"
        self.assertEqual("datei", self.einziger("a.json", gut.replace("Der Turm", "Der \\ud800Turm").encode("utf-8"))[0])
        for boese in ("\\ud800", "\\udfff", "\\u0000", "\\u0007", "\\u001b[2J", "\\t", "\\r", "\\u007f", "\\u0085"):
            self.assertIn(satz, self.einziger("a.json", gut.replace("Der Turm", "Der " + boese + "Turm").encode("utf-8"))[1], boese)
        self.assertIn(satz, self.einziger("a.json", gut.replace('"quellen": {', '"quellen": {"a\\u0001": {"werk": "x"}, ').encode("utf-8"))[1])
        # a whole character written as two halves, a line break and other scripts are text
        (self.ordner / "gut.json").unlink()
        for harmlos in ("\\ud83d\\ude00", "\\n", "é", "象棋", "<b>"):
            self.schreibe("a.json", gut.replace("Der Turm", "Der " + harmlos + "Turm").encode("utf-8"))
            lektionen, fehler = self.lade(erwartet_fehler=False)
            self.assertEqual((1, []), (len(lektionen), fehler), harmlos)
        with self.assertRaises(lektion.LektionsFehler) as gefangen:
            lektion.lies_lektion(dict(daten("p1-turm.json"), titel="Der \ud800Turm"))
        self.assertEqual("datei", gefangen.exception.art)
        ausgabe = io.StringIO()
        self.schreibe("a.json", gut.replace("Der Turm", "Der \\ud800Turm").encode("utf-8"))
        with contextlib.redirect_stdout(ausgabe), self.assertLogs("trainer.lektion", logging.WARNING):
            self.assertEqual(1, lektion.main([str(self.ordner)]))
        ausgabe.getvalue().encode("utf-8")

    def test_a_lesson_for_a_later_program(self):
        spaeter = daten("p1-turm.json")
        spaeter["version"] = 2
        spaeter["aufgaben"] = [{"id": "P1-01", "art": "endspiel", "gegen": "engine"}]
        self.assertEqual(("version", lektion.SATZ_VERSION), self.einziger("a.json", spaeter))
        spaeter["version"] = 0
        self.assertEqual("form", self.einziger("a.json", spaeter)[0])
        spaeter["version"], spaeter["format"] = 2, "etwas-anderes"
        self.assertEqual("form", self.einziger("a.json", spaeter)[0])

    def test_form_and_content(self):
        kaputt = daten("p1-turm.json")
        kaputt["aufgaben"][0]["neu"] = 1
        art, meldung = self.einziger("a.json", kaputt)
        self.assertEqual(("form", "aufgaben/0/neu: dieses Feld gibt es nicht"), (art, meldung))
        kaputt = daten("p1-turm.json")
        aufgabe(kaputt, "P1-04")["zuege_min"] = 3
        art, meldung = self.einziger("a.json", kaputt)
        self.assertEqual("inhalt", art)
        self.assertTrue(meldung.startswith("P1-04: "))

    def test_an_id_that_is_taken_leaves_the_later_file_out(self):
        self.schreibe("a.json", daten("p1-turm.json"))
        self.schreibe("b.json", daten("p1-turm.json"))
        anders = daten("p2-springer.json")
        anders["aufgaben"][3]["id"] = "P1-04"
        self.schreibe("c.json", anders)
        self.schreibe("d.json", daten("p3-schach-abwehren.json"))
        lektionen, fehler = self.lade()
        self.assertEqual(["a.json", "d.json"], [gelesen.datei for gelesen in lektionen])
        self.assertEqual([("b.json", "doppelt"), ("c.json", "doppelt")], [(eintrag.datei, eintrag.art) for eintrag in fehler])
        self.assertIn("Die Kennung P.1 gibt es schon in a.json.", fehler[0].meldungen)
        self.assertEqual(11, len(fehler[0].meldungen))
        self.assertEqual(("Die Kennung P1-04 gibt es schon in a.json.",), fehler[1].meldungen)

    def test_lessons_come_in_their_order(self):
        for name, quelle, platz in (("a.json", "p3-schach-abwehren.json", 3), ("b.json", "p1-turm.json", 7), ("c.json", "p2-springer.json", 3)):
            lektionsdaten = daten(quelle)
            lektionsdaten["reihenfolge"] = platz
            self.schreibe(name, lektionsdaten)
        lektionen, _fehler = self.lade(erwartet_fehler=False)
        self.assertEqual(["a.json", "c.json", "b.json"], [gelesen.datei for gelesen in lektionen])

    def test_a_folder_that_is_not_there(self):
        with self.assertLogs("trainer.lektion", logging.WARNING):
            lektionen, fehler = lektion.lade_ordner(self.ordner / "fehlt")
        self.assertEqual(([], ["datei"]), (lektionen, [eintrag.art for eintrag in fehler]))
        self.assertEqual(([], []), lektion.lade_ordner(self.ordner))

    def test_a_defect_of_the_program_does_not_take_the_other_lessons_along(self):
        self.schreibe("a.json", daten("p1-turm.json"))
        self.schreibe("b.json", daten("p2-springer.json"))
        echt = lektion.pruefe_aufgabe

        def kaputt(eintrag, budget=None):
            if eintrag.id == "P1-05":
                raise RuntimeError("Kein Grund gegen ...")
            return echt(eintrag, budget)

        with mock.patch.object(lektion, "pruefe_aufgabe", kaputt):
            lektionen, fehler = self.lade()
        self.assertEqual(["b.json"], [gelesen.datei for gelesen in lektionen])
        self.assertEqual([("a.json", "programm")], [(eintrag.datei, eintrag.art) for eintrag in fehler])

    def test_the_command(self):
        ausgabe = io.StringIO()
        with contextlib.redirect_stdout(ausgabe):
            self.assertEqual(0, lektion.main([]))
        self.assertIn("p4-rochade.json: P.4 Rochade, 18 Aufgaben, davon 5 am Brett", ausgabe.getvalue())
        self.assertIn("5 Lektionen gelesen, 0 Dateien ausgelassen.", ausgabe.getvalue())
        kaputt = daten("p1-turm.json")
        aufgabe(kaputt, "P1-04")["zuege_min"] = 3
        self.schreibe("a.json", kaputt)
        ausgabe = io.StringIO()
        with contextlib.redirect_stdout(ausgabe), self.assertLogs("trainer.lektion", logging.WARNING):
            self.assertEqual(1, lektion.main([str(self.ordner)]))
        self.assertIn("FEHLER a.json (inhalt): P1-04: Die Lösung hat 2 Züge, zuege_min nennt 3.", ausgabe.getvalue())
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(2, lektion.main(["--help"]))
            self.assertEqual(2, lektion.main(["a", "b"]))


if __name__ == "__main__":
    unittest.main()
