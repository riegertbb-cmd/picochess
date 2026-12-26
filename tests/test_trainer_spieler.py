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

"""Tests of the players and their progress (``trainer/spieler.py``, ``trainer/lernstand.py``)."""

import json
import logging
import os
import stat
import tempfile
import threading
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

from trainer import lektion, lernstand, spieler
from trainer.lernstand import Bild, Spielstand, StandFehler
from trainer.spieler import GAST, SpielerFehler, Spielerverzeichnis

HEUTE = date(2026, 12, 30)


class Basis(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.wurzel = Path(temp.name) / "trainer"
        logging.disable(logging.WARNING)  # tests that expect a warning ask for it
        self.addCleanup(logging.disable, logging.NOTSET)

    def oeffne(self, grenze=spieler.GRENZE, heute=HEUTE):
        verzeichnis = Spielerverzeichnis(self.wurzel, grenze)
        verzeichnis.oeffne(heute)
        return verzeichnis

    def datei(self, kennung, endung=".json"):
        return self.wurzel / "spieler" / (kennung + endung)

    def lies_json(self, kennung, endung=".json"):
        return json.loads(self.datei(kennung, endung).read_text(encoding="utf-8"))

    def fehler(self, art, funktion, *argumente, **namen):
        with self.assertRaises(SpielerFehler) as gefangen:
            funktion(*argumente, **namen)
        self.assertEqual(art, gefangen.exception.art, str(gefangen.exception))

    def mia(self, verzeichnis, **namen):
        werte = dict(bild=Bild(1, 2), altersstufe="kinder", heute=HEUTE)
        werte.update(namen)
        return verzeichnis.anlegen("Mia", **werte).kennung


class AnlegenTest(Basis):
    def test_a_new_player(self):
        verzeichnis = self.oeffne()
        eintrag = verzeichnis.anlegen("  Mia ", Bild(1, 2), "kinder", HEUTE)
        self.assertEqual(("Mia", Bild(1, 2, 0), "kinder", "2026-12-30", None), (eintrag.name, eintrag.bild, eintrag.altersstufe, eintrag.zuletzt_am, eintrag.hinweis))
        self.assertRegex(eintrag.kennung, r"\A[0-9a-f]{8}\Z")
        self.assertEqual([eintrag], verzeichnis.liste())
        daten = self.lies_json(eintrag.kennung)
        # only what the trainer needs
        self.assertEqual(
            {"format", "version", "kennung", "name", "bild", "altersstufe", "angelegt", "zuletzt_am", "pin", "einstellungen", "zuletzt", "aufgaben"},
            set(daten),
        )
        self.assertEqual([eintrag], self.oeffne().liste())

    def test_nobody_else_can_read(self):
        maske = os.umask(0)
        self.addCleanup(os.umask, maske)
        verzeichnis = self.oeffne()
        kennung = self.mia(verzeichnis)
        verzeichnis.verbuche(kennung, "P.1", "P1-01", "richtig", heute=HEUTE)
        for ordner in (self.wurzel, self.wurzel / "spieler", self.wurzel / "geloescht"):
            self.assertEqual(0o700, stat.S_IMODE(ordner.stat().st_mode), ordner)
        for endung in (".json", ".json.bak"):
            self.assertEqual(0o600, stat.S_IMODE(self.datei(kennung, endung).stat().st_mode), endung)

    def test_wrong_values(self):
        verzeichnis = self.oeffne()
        for name in ("", "   ", "a" * 21, "a\nb", "a\x00b", "a\u202eb", "a\ud800", 7, None):
            self.fehler("name", verzeichnis.anlegen, name)
        self.fehler("wert", verzeichnis.anlegen, "Mia", altersstufe="baby")
        for bild in (Bild(32, 0), Bild(0, 8), Bild(0, 0, 4), Bild(-1, 0), Bild(True, 0), (1, 1)):
            self.fehler("wert", verzeichnis.anlegen, "Mia", bild)
        self.assertEqual([], verzeichnis.liste())
        self.assertEqual([], os.listdir(self.wurzel / "spieler"))
        verzeichnis.anlegen("a" * 20)
        verzeichnis.anlegen("Ännchen ☺")

    def test_names_may_repeat_pictures_may_not(self):
        verzeichnis = self.oeffne()
        self.mia(verzeichnis)
        self.fehler("bild", verzeichnis.anlegen, "Mia", Bild(1, 2))
        verzeichnis.anlegen("Mia", Bild(1, 2, 1))
        zweite = verzeichnis.anlegen("Mia")
        self.assertEqual(0, zweite.bild.rahmen)
        self.assertEqual(3, len({eintrag.bild for eintrag in verzeichnis.liste()}))

    def test_the_limit(self):
        verzeichnis = self.oeffne()
        for nummer in range(spieler.GRENZE):
            verzeichnis.anlegen(f"S{nummer}", heute=HEUTE)
        self.assertEqual(256, len(verzeichnis.liste()))
        # up to 256 everybody has the plain frame and a picture of their own
        self.assertEqual({0}, {eintrag.bild.rahmen for eintrag in verzeichnis.liste()})
        self.assertEqual(256, len({eintrag.bild for eintrag in verzeichnis.liste()}))
        self.fehler("voll", verzeichnis.anlegen, "Zuviel")
        self.assertEqual(256, len(os.listdir(self.wurzel / "spieler")))
        # a lower limit leaves everybody in place, but nobody new comes
        kleiner = self.oeffne(10)
        self.assertEqual(256, len(kleiner.liste()))
        self.assertTrue(kleiner.verbuche(kleiner.liste()[0].kennung, "P.1", "P1-01", "richtig"))
        self.fehler("voll", kleiner.anlegen, "Zuviel")

    def test_1024_players(self):
        with mock.patch.object(lernstand.os, "fsync"), mock.patch.object(lernstand, "ordner_sichern"):  # the time of the disk is not the point here
            verzeichnis = self.oeffne(spieler.MAX_GRENZE)
            for nummer in range(1024):
                verzeichnis.anlegen(f"S{nummer}", heute=HEUTE)
        self.fehler("voll", verzeichnis.anlegen, "Zuviel")
        alle = self.oeffne(1024).liste()
        self.assertEqual(1024, len(alle))
        self.assertEqual(1024, len({eintrag.bild for eintrag in alle}))
        self.assertEqual(1024, len({eintrag.kennung for eintrag in alle}))
        self.assertEqual([256] * 4, [sum(1 for eintrag in alle if eintrag.bild.rahmen == rahmen) for rahmen in range(4)])
        self.assertEqual([], verzeichnis.freie_bilder())

    def test_the_limit_itself(self):
        for grenze in (0, 1025, -1):
            with self.assertRaises(ValueError):
                Spielerverzeichnis(self.wurzel, grenze)
        self.assertEqual(1024, lernstand.SYMBOLE * lernstand.FARBEN * lernstand.RAHMEN)

    def test_change(self):
        verzeichnis = self.oeffne()
        kennung = self.mia(verzeichnis)
        verzeichnis.verbuche(kennung, "P.1", "P1-01", "richtig", heute=HEUTE)
        andere = verzeichnis.anlegen("Ole", Bild(5, 5)).kennung
        self.fehler("bild", verzeichnis.aendern, kennung, bild=Bild(5, 5))
        self.fehler("name", verzeichnis.aendern, kennung, name="")
        self.fehler("unbekannt", verzeichnis.aendern, "00000000", name="x")
        self.fehler("unbekannt", verzeichnis.aendern, GAST, name="x")
        verzeichnis.aendern(kennung, bild=Bild(1, 2))  # one's own picture is no other's
        verzeichnis.aendern(kennung, "Mira", Bild(7, 7), "jugendliche")
        neu = self.oeffne()
        stand = neu.lies(kennung)
        self.assertEqual(("Mira", Bild(7, 7), "jugendliche", ["P1-01"]), (stand.name, stand.bild, stand.altersstufe, list(stand.aufgaben)))
        self.assertEqual("Ole", neu.lies(andere).name)


class LernstandTest(Basis):
    def test_progress_is_kept(self):
        verzeichnis = self.oeffne()
        kennung = self.mia(verzeichnis)
        self.assertTrue(verzeichnis.verbuche(kennung, "P.4", "P4-03", "falsch", 1, 2, HEUTE))
        self.assertTrue(verzeichnis.verbuche(kennung, "P.4", "P4-03", "umweg", heute=HEUTE + timedelta(1)))
        stand = self.oeffne().lies(kennung)
        aufgabe = stand.aufgaben["P4-03"]
        self.assertEqual((True, 2), (aufgabe.geloest, aufgabe.versuche))
        self.assertEqual([("2026-12-30", "falsch", 1, 2), ("2026-12-31", "umweg", 0, 0)], [(v.am, v.ergebnis, v.tippstufe, v.fehler) for v in aufgabe.verlauf])
        self.assertEqual(lernstand.Stelle("P.4", "P4-03"), stand.zuletzt)
        self.assertEqual("2026-12-31", stand.zuletzt_am)
        self.assertEqual("2026-12-31", self.oeffne().liste()[0].zuletzt_am)

    def test_what_counts_as_solved(self):
        stand = Spielstand("aaaaaaaa", "x", Bild(0, 0))
        for nummer, (ergebnis, geloest) in enumerate((("richtig", True), ("umweg", True), ("falsch", False), ("gezeigt", False))):
            stand.verbuche("P.1", f"P1-0{nummer}", ergebnis, 0, 0, HEUTE)
            self.assertEqual(geloest, stand.aufgaben[f"P1-0{nummer}"].geloest, ergebnis)
        stand.verbuche("P.1", "P1-00", "falsch", 0, 0, HEUTE)
        self.assertTrue(stand.aufgaben["P1-00"].geloest, "what was solved once stays solved")

    def test_only_the_last_attempts_are_kept(self):
        stand = Spielstand("aaaaaaaa", "x", Bild(0, 0))
        for nummer in range(15):
            stand.verbuche("P.1", "P1-01", "falsch", 0, nummer, HEUTE)
        aufgabe = stand.aufgaben["P1-01"]
        self.assertEqual((15, 10, 5, 14), (aufgabe.versuche, len(aufgabe.verlauf), aufgabe.verlauf[0].fehler, aufgabe.verlauf[-1].fehler))

    def test_wrong_values_change_nothing(self):
        verzeichnis = self.oeffne()
        kennung = self.mia(verzeichnis)
        vorher = self.datei(kennung).read_bytes()
        for werte in (("", "a"), ("P.1", "a b"), ("P.1", "x" * 33), ("P.1", "a", "toll"), ("P.1", "a", "richtig", 5), ("P.1", "a", "richtig", 0, -1), ("P.1", "a", "richtig", True)):
            werte = werte + ("richtig",) if len(werte) == 2 else werte
            self.fehler("wert", verzeichnis.verbuche, kennung, *werte)
        self.assertEqual({}, verzeichnis.lies(kennung).aufgaben)
        self.assertEqual(vorher, self.datei(kennung).read_bytes())

    def test_more_tasks_than_fit(self):
        stand = Spielstand("aaaaaaaa", "x", Bild(0, 0))
        with mock.patch.object(lernstand, "MAX_AUFGABEN", 2):
            stand.verbuche("P.1", "a", "richtig", 0, 0, HEUTE)
            stand.verbuche("P.1", "b", "richtig", 0, 0, HEUTE)
            stand.verbuche("P.1", "a", "richtig", 0, 0, HEUTE)
            with self.assertRaises(StandFehler):
                stand.verbuche("P.1", "c", "richtig", 0, 0, HEUTE)
        self.assertEqual(["a", "b"], list(stand.aufgaben))

    def test_the_fullest_file_can_be_read_again(self):
        stand = Spielstand("aaaaaaaa", "x" * 20, Bild(0, 0), angelegt="2026-12-30", zuletzt_am="2026-12-30")
        voll = lernstand.Aufgabenstand(True, lernstand.MAX_ZAEHLER, (lernstand.Versuch("2026-12-30", "gezeigt", 4, lernstand.MAX_ZAEHLER),) * lernstand.MAX_VERLAUF)
        # as many tasks as there may be, with ids as long as they may be, and every setting full
        stand.aufgaben = {f"{nummer:032d}": voll for nummer in range(lernstand.MAX_AUFGABEN)}
        stand.einstellungen = {f"{nummer:040d}": "☺" * 200 for nummer in range(100)}
        stand.pin = "☺" * 200
        roh = lernstand.als_bytes(stand)
        self.assertLess(len(roh), lernstand.MAX_BYTES)
        self.assertEqual(stand, lernstand.aus_bytes(roh, "aaaaaaaa"))
        with mock.patch.object(lernstand, "MAX_BYTES", len(roh) - 1):
            with self.assertRaises(StandFehler):
                lernstand.als_bytes(stand)
            with self.assertRaises(StandFehler):
                lernstand.aus_bytes(roh, "aaaaaaaa")

    def test_a_copy_is_the_callers(self):
        verzeichnis = self.oeffne()
        kennung = self.mia(verzeichnis)
        stand = verzeichnis.lies(kennung)
        stand.name = "anders"
        stand.aufgaben["x"] = lernstand.Aufgabenstand()
        stand.einstellungen["x"] = 1
        frisch = verzeichnis.lies(kennung)
        self.assertEqual(("Mia", {}, {}), (frisch.name, frisch.aufgaben, frisch.einstellungen))

    def test_every_task_of_the_lessons_can_be_noted(self):
        lektionen, fehler = lektion.lade_ordner()
        self.assertEqual([], fehler)
        stand = Spielstand("aaaaaaaa", "x", Bild(0, 0))
        for eine in lektionen:
            for aufgabe in eine.aufgaben:
                stand.verbuche(eine.id, aufgabe.id, "richtig", 0, 0, HEUTE)
        self.assertEqual(59, len(stand.aufgaben))
        self.assertEqual(lektion.ALTERSSTUFEN, lernstand.ALTERSSTUFEN)

    def test_the_guest_is_never_written(self):
        verzeichnis = self.oeffne()
        self.assertTrue(verzeichnis.verbuche(GAST, "P.1", "P1-01", "richtig"))
        self.assertEqual(["P1-01"], list(verzeichnis.lies(GAST).aufgaben))
        self.assertEqual([], verzeichnis.liste())
        self.assertEqual([], os.listdir(self.wurzel / "spieler"))
        self.assertTrue(verzeichnis.schliesse(GAST))
        self.assertEqual({}, verzeichnis.lies(GAST).aufgaben, "the next guest starts anew")
        self.fehler("unbekannt", verzeichnis.loeschen, GAST)

    def test_two_players_at_once(self):
        verzeichnis = self.oeffne()
        erste = self.mia(verzeichnis)
        zweite = verzeichnis.anlegen("Ole").kennung

        def uebe(kennung, praefix):
            for nummer in range(30):
                verzeichnis.verbuche(kennung, "P.1", f"{praefix}{nummer}", "richtig")

        with mock.patch.object(lernstand.os, "fsync"):
            faeden = [threading.Thread(target=uebe, args=werte) for werte in ((erste, "a"), (zweite, "b"), (erste, "c"))]
            for faden in faeden:
                faden.start()
            for faden in faeden:
                faden.join()
        neu = self.oeffne()
        self.assertEqual(60, len(neu.lies(erste).aufgaben))
        self.assertEqual({f"b{nummer}" for nummer in range(30)}, set(neu.lies(zweite).aufgaben))


class SchadenTest(Basis):
    """Cut off files, a full card, later versions, and what is not a file at all."""

    def setUp(self):
        super().setUp()
        self.verzeichnis = self.oeffne()
        self.kennung = self.mia(self.verzeichnis)
        self.verzeichnis.verbuche(self.kennung, "P.1", "eins", "richtig", heute=HEUTE)
        self.verzeichnis.verbuche(self.kennung, "P.1", "zwei", "richtig", heute=HEUTE)
        self.andere = self.verzeichnis.anlegen("Ole").kennung

    def test_a_cut_off_file_is_set_aside_and_the_one_before_is_used(self):
        ganz = self.datei(self.kennung).read_bytes()
        for schaden in (ganz[:20], b"", b"\xff", b"[]", b"[" * 100000, ganz.replace(b'"richtig"', b'"toll"'), ganz.replace(self.kennung.encode(), b"00000000")):
            self.datei(self.kennung).write_bytes(schaden)
            neu = self.oeffne()
            self.assertEqual(["eins"], list(neu.lies(self.kennung).aufgaben), schaden[:40])
            self.assertEqual(["Mia", "Ole"], [eintrag.name for eintrag in neu.liste()])
            beiseite = [pfad for pfad in (self.wurzel / "spieler").iterdir() if ".defekt-2026-12-30" in pfad.name]
            self.assertEqual(schaden, beiseite[0].read_bytes())
            beiseite[0].unlink()
            self.datei(self.kennung).write_bytes(ganz)

    def test_the_backup_survives_the_next_save(self):
        self.datei(self.kennung).write_bytes(b"{")
        neu = self.oeffne()
        self.assertTrue(neu.verbuche(self.kennung, "P.1", "drei", "richtig"))
        self.assertEqual(["eins"], list(self.lies_json(self.kennung, ".json.bak")["aufgaben"]))
        self.assertEqual(["eins", "drei"], list(self.lies_json(self.kennung)["aufgaben"]))

    def test_both_files_damaged(self):
        for endung in (".json", ".json.bak"):
            self.datei(self.kennung, endung).write_bytes(b"{")
        for _ in range(2):  # and after the next start
            neu = self.oeffne()
            self.assertEqual(["Ole"], [eintrag.name for eintrag in neu.liste()])
            self.assertEqual([self.kennung], neu.defekte())
            self.fehler("unbekannt", neu.lies, self.kennung)
            self.assertTrue(neu.verbuche(self.andere, "P.1", "eins", "richtig"))
        self.assertEqual(2, len([name for name in os.listdir(self.wurzel / "spieler") if ".defekt-" in name]))
        neu.loeschen(self.kennung, sofort=True)
        self.assertEqual([], neu.defekte())
        self.assertEqual([], [name for name in os.listdir(self.wurzel / "spieler") if name.startswith(self.kennung)])

    def test_a_power_cut_between_the_two_names(self):
        os.replace(self.datei(self.kennung), self.datei(self.kennung, ".json.bak"))
        self.datei(self.kennung, ".json.neu").write_bytes(b"{")
        neu = self.oeffne()
        self.assertEqual(["eins", "zwei"], list(neu.lies(self.kennung).aufgaben))
        self.assertFalse(self.datei(self.kennung, ".json.neu").exists())

    def test_a_full_card(self):
        vorher = self.datei(self.kennung).read_bytes()
        with mock.patch.object(lernstand.os, "fsync", side_effect=OSError(28, "No space left")):
            self.assertFalse(self.verzeichnis.verbuche(self.kennung, "P.1", "drei", "richtig"))
            self.assertFalse(self.verzeichnis.schliesse(self.kennung), "it is kept for another try")
            self.fehler("speichern", self.verzeichnis.anlegen, "Neu")
            self.fehler("speichern", self.verzeichnis.aendern, self.andere, name="Neu")
        self.assertEqual(vorher, self.datei(self.kennung).read_bytes())
        self.assertEqual([], [name for name in os.listdir(self.wurzel / "spieler") if name.endswith(".neu")])
        self.assertEqual(["Mia", "Ole"], [eintrag.name for eintrag in self.verzeichnis.liste()])
        self.assertEqual(["eins", "zwei", "drei"], list(self.verzeichnis.lies(self.kennung).aufgaben))
        self.assertTrue(self.verzeichnis.sichere(self.kennung))
        self.assertEqual(["eins", "zwei", "drei"], list(self.lies_json(self.kennung)["aufgaben"]))

    def test_the_second_rename_fails(self):
        echt = os.replace

        def nur_beiseite(von, nach):
            if str(von).endswith(".neu"):
                raise OSError(5, "I/O error")
            echt(von, nach)

        with mock.patch.object(lernstand.os, "replace", nur_beiseite):
            self.assertFalse(self.verzeichnis.verbuche(self.kennung, "P.1", "drei", "richtig"))
        self.assertEqual(["eins", "zwei"], list(self.oeffne().lies(self.kennung).aufgaben))

    def test_a_later_version_is_never_written_over(self):
        daten = self.lies_json(self.kennung)
        daten.update(version=2, neues_feld=[1], aufgaben="anders")
        self.datei(self.kennung).write_text(json.dumps(daten), encoding="utf-8")
        vorher = {endung: self.datei(self.kennung, endung).read_bytes() for endung in (".json", ".json.bak")}
        neu = self.oeffne()
        eintrag = next(eintrag for eintrag in neu.liste() if eintrag.kennung == self.kennung)
        self.assertEqual(("Mia", Bild(1, 2), "kinder", spieler.HINWEIS_NEUER), (eintrag.name, eintrag.bild, eintrag.altersstufe, eintrag.hinweis))
        self.assertEqual({}, neu.lies(self.kennung).aufgaben, "not those of the older file")
        self.assertFalse(neu.verbuche(self.kennung, "P.1", "drei", "richtig"))
        self.assertEqual(["drei"], list(neu.lies(self.kennung).aufgaben), "practising goes on")
        self.fehler("gesperrt", neu.aendern, self.kennung, name="x")
        self.fehler("bild", neu.anlegen, "x", Bild(1, 2))
        self.assertFalse(neu.schliesse(self.kennung))
        self.assertEqual({}, neu.lies(self.kennung).aufgaben)
        self.assertEqual(vorher, {endung: self.datei(self.kennung, endung).read_bytes() for endung in vorher})
        # not even the name is where it was
        daten = {"format": lernstand.FORMAT, "version": 9}
        self.datei(self.kennung).write_text(json.dumps(daten), encoding="utf-8")
        neu = self.oeffne()
        self.assertEqual([self.kennung], neu.defekte())
        self.assertEqual(daten, self.lies_json(self.kennung))

    def test_a_file_larger_than_this_version_writes_is_left_alone(self):
        gross = self.datei(self.kennung).read_bytes() + b" " * lernstand.MAX_BYTES
        self.datei(self.kennung).write_bytes(gross)
        neu = self.oeffne()
        self.assertEqual([self.kennung], neu.defekte())
        self.assertEqual(gross, self.datei(self.kennung).read_bytes())

    def test_a_setting_that_is_no_number(self):
        ganz = self.datei(self.kennung).read_bytes()
        for wert in (b"NaN", b"Infinity", b"1e999", b"[1]", b'"' + b"x" * 201 + b'"'):
            self.datei(self.kennung).write_bytes(ganz.replace(b'"einstellungen":{}', b'"einstellungen":{"a":' + wert + b"}"))
            self.assertEqual(["eins"], list(self.oeffne().lies(self.kennung).aufgaben), wert[:20])
            self.datei(self.kennung).write_bytes(ganz)

    def test_a_file_that_cannot_be_read(self):
        echt = lernstand.lies_datei
        ganz = self.datei(self.kennung).read_bytes()

        def krank(pfad):
            if pfad.name == f"{self.kennung}.json":
                raise OSError(5, "I/O error")
            return echt(pfad)

        with mock.patch.object(lernstand, "lies_datei", krank):
            neu = self.oeffne()
            self.assertEqual(spieler.HINWEIS_UNLESBAR, next(e for e in neu.liste() if e.kennung == self.kennung).hinweis)
            self.assertEqual(["eins"], list(neu.lies(self.kennung).aufgaben))
            self.assertFalse(neu.verbuche(self.kennung, "P.1", "drei", "richtig"))
        self.assertEqual(ganz, self.datei(self.kennung).read_bytes())
        neu.schliesse(self.kennung)
        self.assertEqual(["eins", "zwei"], list(neu.lies(self.kennung).aufgaben), "read again once it can be")
        self.assertTrue(neu.verbuche(self.kennung, "P.1", "drei", "richtig"))

    @unittest.skipUnless(hasattr(os, "mkfifo"), "needs pipes")
    def test_a_pipe_or_a_link_is_not_read(self):
        ziel = self.wurzel / "fremd.json"
        ziel.write_bytes(self.datei(self.kennung).read_bytes())
        self.datei(self.kennung).unlink()
        self.datei(self.kennung, ".json.bak").unlink()
        os.symlink(ziel, self.datei(self.kennung))
        os.mkfifo(self.datei(self.andere, ".json.bak"))
        self.datei(self.andere).unlink()
        neu = self.oeffne()  # returns: nothing waits for the pipe
        self.assertEqual([], neu.liste())
        self.assertEqual(sorted([self.kennung, self.andere]), neu.defekte())
        self.assertTrue(ziel.exists())

    def test_other_files_in_the_folder_are_left_alone(self):
        for name in ("notiz.txt", "ABCDEF12.json", "1234567.json", "12345678.json.alt", ".json"):
            (self.wurzel / "spieler" / name).write_bytes(b"{")
        neu = self.oeffne()
        self.assertEqual(2, len(neu.liste()))
        self.assertEqual([], neu.defekte())
        self.assertTrue((self.wurzel / "spieler" / "notiz.txt").exists())

    def test_a_folder_that_cannot_be_made(self):
        (self.wurzel.parent / "datei").write_bytes(b"")
        with self.assertRaises(SpielerFehler) as gefangen:
            Spielerverzeichnis(self.wurzel.parent / "datei" / "x").oeffne()
        self.assertEqual("speichern", gefangen.exception.art)

    def test_a_warning_names_no_player(self):
        logging.disable(logging.NOTSET)
        self.datei(self.kennung).write_bytes(b"{")
        with self.assertLogs("trainer.spieler", logging.WARNING) as protokoll:
            self.oeffne()
        self.assertNotIn("Mia", "\n".join(protokoll.output))


class LoeschenTest(Basis):
    def setUp(self):
        super().setUp()
        self.verzeichnis = self.oeffne()
        self.kennung = self.mia(self.verzeichnis)
        self.verzeichnis.verbuche(self.kennung, "P.1", "eins", "richtig", heute=HEUTE)

    def alles(self):
        return sorted(str(pfad.relative_to(self.wurzel)) for pfad in self.wurzel.rglob("*") if pfad.is_file())

    def test_for_seven_days_it_can_be_undone(self):
        self.verzeichnis.loeschen(self.kennung, heute=HEUTE)
        self.assertEqual([], self.verzeichnis.liste())
        self.fehler("unbekannt", self.verzeichnis.lies, self.kennung)
        self.fehler("unbekannt", self.verzeichnis.verbuche, self.kennung, "P.1", "eins", "richtig")
        neu = self.oeffne(heute=HEUTE + timedelta(6))
        self.assertEqual([("Mia", "2026-12-30")], [(eintrag.name, am) for eintrag, am in neu.papierkorb()])
        self.assertEqual("Mia", neu.wiederherstellen(self.kennung).name)
        self.assertEqual(["eins"], list(neu.lies(self.kennung).aufgaben))
        self.assertEqual([], neu.papierkorb())
        self.assertEqual([], os.listdir(self.wurzel / "geloescht"))

    def test_after_seven_days_nothing_is_left(self):
        self.verzeichnis.loeschen(self.kennung, heute=HEUTE)
        self.assertEqual([], self.verzeichnis.raeume_papierkorb(HEUTE))
        self.assertEqual([], self.verzeichnis.raeume_papierkorb(HEUTE + timedelta(6)))
        neu = self.oeffne(heute=HEUTE + timedelta(30))
        self.assertEqual(1, len(neu.papierkorb()), "opening removes nobody")
        self.assertEqual([self.kennung], neu.raeume_papierkorb(HEUTE + timedelta(7)))
        self.assertEqual([], self.alles())

    def test_at_once(self):
        self.verzeichnis.loeschen(self.kennung, sofort=True)
        self.assertEqual([], self.alles())
        self.assertEqual([], self.verzeichnis.papierkorb())
        self.fehler("unbekannt", self.verzeichnis.loeschen, self.kennung)
        self.fehler("unbekannt", self.verzeichnis.wiederherstellen, self.kennung)

    def test_paths_are_never_made_from_what_is_asked_for(self):
        for kennung in ("../spieler", "..", "", "/etc"):
            for funktion in (self.verzeichnis.lies, self.verzeichnis.loeschen, self.verzeichnis.wiederherstellen, self.verzeichnis.aendern):
                self.fehler("unbekannt", funktion, kennung)

    def test_the_bin_does_not_count_but_coming_back_needs_room(self):
        verzeichnis = self.oeffne(1)
        verzeichnis.loeschen(self.kennung, heute=HEUTE)
        verzeichnis.anlegen("Ole", heute=HEUTE)
        self.fehler("voll", verzeichnis.wiederherstellen, self.kennung)

    def test_the_picture_was_taken_meanwhile(self):
        self.verzeichnis.loeschen(self.kennung, heute=HEUTE)
        self.verzeichnis.anlegen("Ole", Bild(1, 2), heute=HEUTE)
        zurueck = self.verzeichnis.wiederherstellen(self.kennung)
        self.assertNotEqual(Bild(1, 2), zurueck.bild)
        self.assertEqual(zurueck.bild, self.oeffne().lies(self.kennung).bild)

    def test_coming_back_when_the_new_picture_cannot_be_saved(self):
        self.verzeichnis.loeschen(self.kennung, heute=HEUTE)
        self.verzeichnis.anlegen("Ole", Bild(1, 2), heute=HEUTE)
        with mock.patch.object(lernstand.os, "fsync", side_effect=OSError(28, "No space left")):
            self.assertEqual("Mia", self.verzeichnis.wiederherstellen(self.kennung).name)
        self.assertEqual(2, len(self.oeffne().liste()))

    def test_a_move_that_fails_leaves_the_player(self):
        vorher = self.alles()
        echt = os.replace
        aufrufe = []

        def zweiter_scheitert(von, nach):
            aufrufe.append(von)
            if len(aufrufe) == 2:
                raise OSError(5, "I/O error")
            echt(von, nach)

        with mock.patch.object(spieler.os, "replace", zweiter_scheitert):
            self.fehler("speichern", self.verzeichnis.loeschen, self.kennung)
        self.assertEqual(vorher, self.alles())
        self.assertEqual(1, len(self.verzeichnis.liste()))


class NachlesenTest(Basis):
    """What changes between two looks at the folder, and checks of single values of a file."""

    def setUp(self):
        super().setUp()
        self.verzeichnis = self.oeffne()
        self.kennung = self.mia(self.verzeichnis)
        self.verzeichnis.verbuche(self.kennung, "P.1", "eins", "richtig", heute=HEUTE)

    def schade(self, endung=".json", inhalt=b"{"):
        self.datei(self.kennung, endung).write_bytes(inhalt)

    def test_opening_again_forgets_what_was_there(self):
        with mock.patch.object(lernstand.os, "fsync", side_effect=OSError(28, "No space left")):
            self.verzeichnis.verbuche(self.kennung, "P.1", "ungesichert", "richtig")
        self.verzeichnis.oeffne(HEUTE)
        self.assertEqual(["eins"], list(self.verzeichnis.lies(self.kennung).aufgaben), "read from the file")
        self.assertTrue(self.verzeichnis.sichere(self.kennung))
        for pfad in (self.wurzel / "spieler").iterdir():
            pfad.unlink()
        self.verzeichnis.oeffne(HEUTE)
        self.assertEqual([], self.verzeichnis.liste())
        self.verzeichnis = self.oeffne()
        self.kennung = self.mia(self.verzeichnis)
        self.schade()
        self.schade(".json.bak")
        self.verzeichnis.oeffne(HEUTE)
        self.assertEqual(([], [self.kennung]), (self.verzeichnis.liste(), self.verzeichnis.defekte()))
        for pfad in (self.wurzel / "spieler").iterdir():
            pfad.unlink()
        self.verzeichnis.oeffne(HEUTE)
        self.assertEqual(([], []), (self.verzeichnis.liste(), self.verzeichnis.defekte()))

    def test_damaged_while_the_program_runs(self):
        self.verzeichnis.schliesse(self.kennung)  # so that the next look reads the file
        self.schade()
        self.schade(".json.bak")
        self.fehler("unbekannt", self.verzeichnis.lies, self.kennung)
        self.assertEqual(([], [self.kennung]), (self.verzeichnis.liste(), self.verzeichnis.defekte()))

    def test_damaged_player_brought_in_order_again(self):
        ganz = self.datei(self.kennung).read_bytes()
        self.schade()
        self.datei(self.kennung, ".json.bak").unlink()
        self.verzeichnis.oeffne(HEUTE)
        self.assertEqual([self.kennung], self.verzeichnis.defekte())
        self.schade(inhalt=ganz)
        self.assertIsNotNone(self.verzeichnis._lade(self.kennung))
        self.assertEqual(([], 1), (self.verzeichnis.defekte(), len(self.verzeichnis.liste())))

    def test_an_old_folder_is_closed_to_others(self):
        os.chmod(self.wurzel / "spieler", 0o777)
        self.oeffne()
        self.assertEqual(0o700, stat.S_IMODE((self.wurzel / "spieler").stat().st_mode))

    def test_what_was_not_saved_and_then_given_up(self):
        daten = self.lies_json(self.kennung)
        daten["version"] = 2
        self.schade(inhalt=json.dumps(daten).encode())
        neu = self.oeffne()
        neu.verbuche(self.kennung, "P.1", "zwei", "richtig")
        neu.schliesse(self.kennung)
        self.assertTrue(neu.sichere(self.kennung))

    def test_deleting_saves_first(self):
        with mock.patch.object(lernstand.os, "fsync", side_effect=OSError(28, "No space left")):
            self.verzeichnis.verbuche(self.kennung, "P.1", "zwei", "richtig")
        self.verzeichnis.loeschen(self.kennung, heute=HEUTE)
        self.verzeichnis.wiederherstellen(self.kennung)
        self.assertEqual(["eins", "zwei"], list(self.verzeichnis.lies(self.kennung).aufgaben))

    def test_deleting_with_a_full_card(self):
        with mock.patch.object(lernstand.os, "fsync", side_effect=OSError(28, "No space left")):
            self.verzeichnis.verbuche(self.kennung, "P.1", "zwei", "richtig")
            self.verzeichnis.loeschen(self.kennung, heute=HEUTE)
        self.verzeichnis.wiederherstellen(self.kennung)
        self.assertTrue(self.verzeichnis.sichere(self.kennung), "nothing of the deleted one waits to be written")
        self.assertEqual(["eins"], list(self.verzeichnis.lies(self.kennung).aufgaben))
        self.assertTrue(self.verzeichnis.schliesse(self.kennung), "what could not be saved went with the player")

    def test_the_file_itself_goes_last_and_comes_back_first(self):
        # so that a power cut leaves either the player or nothing of them
        wege = []
        echt = os.replace

        def merke(von, nach):
            wege.append(Path(von).name)
            echt(von, nach)

        with mock.patch.object(spieler.os, "replace", merke):
            self.verzeichnis.loeschen(self.kennung, heute=HEUTE)
            self.assertEqual(f"{self.kennung}.json", wege[-1])
            del wege[:]
            self.verzeichnis.wiederherstellen(self.kennung)
        self.assertEqual(f"{self.kennung}.json", wege[0])

    def test_left_over_in_the_bin(self):
        korb = self.wurzel / "geloescht"
        (korb / f"{self.kennung}.2026-12-30").mkdir()  # of somebody who is here
        (korb / f"{self.kennung}.2026-12-30" / f"{self.kennung}.json").write_bytes(self.datei(self.kennung).read_bytes())
        (korb / "0123abcd.2026-13-99").mkdir()
        (korb / "0123abcd.2026-01-01").mkdir()  # nothing in it to bring back
        (korb / "fremd").mkdir()
        self.assertEqual([], self.verzeichnis.papierkorb())
        self.verzeichnis.raeume_papierkorb(HEUTE)
        self.assertEqual([], self.verzeichnis.papierkorb())
        self.assertEqual(["0123abcd"], self.verzeichnis.raeume_papierkorb(HEUTE + timedelta(7))[:1])
        self.assertEqual(["fremd"], sorted(os.listdir(korb)))
        self.assertEqual(1, len(self.verzeichnis.liste()))

    def test_bringing_back_fails(self):
        self.verzeichnis.loeschen(self.kennung, heute=HEUTE)
        with mock.patch.object(spieler.os, "replace", side_effect=OSError(5, "I/O error")):
            self.fehler("speichern", self.verzeichnis.wiederherstellen, self.kennung)
        self.assertEqual(1, len(self.verzeichnis.papierkorb()))

    def test_single_values_of_a_file(self):
        ganz = self.datei(self.kennung).read_bytes()
        gut = self.lies_json(self.kennung)

        def mit(**werte):
            return json.dumps(dict(gut, **werte)).encode()

        aufgabe = gut["aufgaben"]["eins"]
        versuch = aufgabe["verlauf"][0]
        falsch = [
            mit(version="1"),
            mit(version=True),
            mit(version=0),
            mit(pin="x" * 201),
            mit(pin=1234),
            mit(angelegt="2026-13-01"),
            mit(angelegt="20261230"),
            mit(angelegt=20261230),
            mit(aufgaben=[]),
            mit(aufgaben={"a b": aufgabe}),
            mit(aufgaben={"eins": dict(aufgabe, geloest=1)}),
            mit(aufgaben={"eins": dict(aufgabe, verlauf=5)}),
            mit(aufgaben={"eins": dict(aufgabe, verlauf=[dict(versuch, am="gestern")])}),
            mit(einstellungen=[]),
            mit(einstellungen={str(nummer): 1 for nummer in range(101)}),
            mit(einstellungen={"x" * 41: 1}),
            mit(zuletzt={"lektion": "P.1"}),
            mit(format="anderes"),
        ]
        for inhalt in falsch:
            with self.assertRaises(StandFehler, msg=inhalt[-200:]) as gefangen:
                lernstand.aus_bytes(inhalt, self.kennung)
            self.assertNotIsInstance(gefangen.exception, lernstand.NeuereVersion)
        with mock.patch.object(lernstand, "MAX_AUFGABEN", 0), self.assertRaises(StandFehler):
            lernstand.aus_bytes(ganz, self.kennung)
        lernstand.aus_bytes(mit(pin="x" * 200, einstellungen={"x" * 40: "y" * 200, "a": None, "b": True, "c": 1.5}), self.kennung)

    def test_values_nested_deep(self):
        # whatever depth the reading of JSON still accepts must not break the message about it
        ganz = self.datei(self.kennung).read_bytes()
        for tiefe in (50, 500, 900, 990, 1100, 5000, 50000):
            tief = b"[" * tiefe + b"]" * tiefe
            for alt, neu in ((b'"versuche":1', b'"versuche":' + tief), (b'"name":"Mia"', b'"name":' + tief), (b'"symbol":1', b'"symbol":' + tief)):
                self.assertIn(alt, ganz)
                with self.assertRaises(StandFehler, msg=(tiefe, alt)):
                    lernstand.aus_bytes(ganz.replace(alt, neu), self.kennung)

    def test_what_cannot_be_written(self):
        stand = self.verzeichnis.lies(self.kennung)
        for wert in (float("nan"), {1}, "\ud800"):
            stand.einstellungen = {"a": wert if wert != "\ud800" else chr(0xD800)}
            with self.assertRaises(StandFehler):
                lernstand.als_bytes(stand)


class NachDerPruefungTest(Basis):
    """What the final review of this package found."""

    def setUp(self):
        super().setUp()
        self.verzeichnis = self.oeffne()
        self.kennung = self.mia(self.verzeichnis)
        self.verzeichnis.verbuche(self.kennung, "P.1", "eins", "richtig", heute=HEUTE)
        self.korb = self.wurzel / "geloescht"

    def reste(self):
        return [pfad.name for pfad in self.wurzel.rglob("*") if pfad.name.startswith(self.kennung)]

    def scheitert_beim(self, nummer):
        echt = os.replace
        aufrufe = []

        def replace(von, nach):
            aufrufe.append(von)
            if len(aufrufe) == nummer:
                raise OSError(5, "I/O error")
            echt(von, nach)

        return mock.patch.object(spieler.os, "replace", replace)

    def test_at_once_leaves_nothing_after_an_interrupted_deletion(self):
        ziel = self.korb / f"{self.kennung}.2026-12-30"
        ziel.mkdir()
        os.replace(self.datei(self.kennung, ".json.bak"), ziel / f"{self.kennung}.json.bak")  # the power went here
        neu = self.oeffne()
        neu.loeschen(self.kennung, sofort=True)
        self.assertEqual([], self.reste())
        self.assertEqual([], neu.papierkorb())

    def test_at_once_also_from_the_bin(self):
        self.verzeichnis.loeschen(self.kennung, heute=HEUTE)
        self.fehler("unbekannt", self.verzeichnis.loeschen, self.kennung)
        self.verzeichnis.loeschen(self.kennung, sofort=True)
        self.assertEqual([], self.reste())

    def test_the_bin_can_be_emptied(self):
        self.verzeichnis.loeschen(self.kennung, heute=HEUTE)
        self.assertEqual([self.kennung], self.verzeichnis.leere_papierkorb())
        self.assertEqual([], self.reste())

    def test_a_wrong_clock_removes_nobody_early(self):
        # deleted while the computer believed it was years ago, and years ahead
        for damals in (date(1970, 1, 1), date(2040, 1, 1)):
            kennung = self.verzeichnis.anlegen("x", heute=HEUTE).kennung
            self.verzeichnis.loeschen(kennung, heute=damals)
            self.assertEqual([], self.verzeichnis.raeume_papierkorb(HEUTE))
            self.assertEqual([], self.verzeichnis.raeume_papierkorb(HEUTE + timedelta(6)))
            self.assertEqual([kennung], self.verzeichnis.raeume_papierkorb(HEUTE + timedelta(7)))

    def test_a_first_run_with_a_clock_ahead_starts_over(self):
        self.verzeichnis.loeschen(self.kennung, heute=HEUTE)
        self.verzeichnis.raeume_papierkorb(date(2040, 1, 1))
        self.assertEqual([], self.verzeichnis.raeume_papierkorb(HEUTE))
        self.assertEqual([self.kennung], self.verzeichnis.raeume_papierkorb(HEUTE + timedelta(7)))

    def test_bringing_back_that_fails_halfway_is_taken_back(self):
        self.verzeichnis.loeschen(self.kennung, heute=HEUTE)
        vorher = sorted(self.reste())
        with self.scheitert_beim(2):
            self.fehler("speichern", self.verzeichnis.wiederherstellen, self.kennung)
        self.assertEqual(vorher, sorted(self.reste()))
        self.assertEqual([], os.listdir(self.wurzel / "spieler"))
        self.assertEqual("Mia", self.verzeichnis.wiederherstellen(self.kennung).name)

    def test_two_folders_of_one_player_in_the_bin(self):
        self.verzeichnis.loeschen(self.kennung, heute=HEUTE)
        alt = self.korb / f"{self.kennung}.2027-01-01"
        alt.mkdir()
        ordner = self.korb / f"{self.kennung}.2026-12-30"
        (alt / f"{self.kennung}.json.bak").write_bytes((ordner / f"{self.kennung}.json.bak").read_bytes())
        self.assertEqual(["2026-12-30"], [am for _, am in self.verzeichnis.papierkorb()], "the one with the file itself")
        self.verzeichnis.wiederherstellen(self.kennung)
        self.assertEqual(["eins"], list(self.verzeichnis.lies(self.kennung).aufgaben))
        self.assertEqual([], os.listdir(self.korb))

    def test_one_bad_read_is_tried_again(self):
        echt = lernstand.lies_datei
        aufrufe = []

        def einmal(pfad):
            aufrufe.append(pfad)
            if len(aufrufe) == 1:
                raise OSError(5, "I/O error")
            return echt(pfad)

        with mock.patch.object(lernstand, "lies_datei", einmal):
            self.verzeichnis.schliesse(self.kennung)
            self.assertEqual(["eins"], list(self.verzeichnis.lies(self.kennung).aufgaben))
        self.assertIsNone(self.verzeichnis.liste()[0].hinweis)

    def test_a_new_player_that_cannot_be_read_keeps_name_and_picture(self):
        neu = self.verzeichnis.anlegen("Ole", Bild(3, 3)).kennung  # no .bak yet
        with mock.patch.object(lernstand, "lies_datei", side_effect=OSError(5, "I/O error")):
            self.fehler("gesperrt", self.verzeichnis.lies, neu)
        self.assertEqual(spieler.HINWEIS_UNLESBAR, next(e for e in self.verzeichnis.liste() if e.kennung == neu).hinweis)
        self.fehler("bild", self.verzeichnis.anlegen, "x", Bild(3, 3))
        self.assertEqual("Ole", self.verzeichnis.lies(neu).name)
        self.assertTrue(self.verzeichnis.verbuche(neu, "P.1", "eins", "richtig"))

    def test_a_damaged_file_that_cannot_be_set_aside_is_not_written_over(self):
        gut = self.datei(self.kennung, ".json.bak").read_bytes()
        self.datei(self.kennung).write_bytes(b"{")
        with mock.patch.object(spieler.os, "replace", side_effect=OSError(30, "Read-only")):
            neu = self.oeffne()
            self.assertFalse(neu.verbuche(self.kennung, "P.1", "zwei", "richtig"))
        self.assertEqual((b"{", gut), (self.datei(self.kennung).read_bytes(), self.datei(self.kennung, ".json.bak").read_bytes()))

    def test_a_moment_is_kept_as_its_day(self):
        jetzt = datetime(2026, 12, 30, 23, 59, 59)
        kennung = self.verzeichnis.anlegen("Ole", heute=jetzt).kennung
        self.assertTrue(self.verzeichnis.verbuche(kennung, "P.1", "eins", "richtig", heute=jetzt))
        self.verzeichnis.loeschen(kennung, heute=jetzt)
        self.verzeichnis.raeume_papierkorb(jetzt)
        self.verzeichnis.wiederherstellen(kennung)
        self.assertNotIn(b"23:59", self.datei(kennung).read_bytes())
        self.assertEqual("2026-12-30", self.oeffne().lies(kennung).zuletzt_am)

    def test_half_a_character_is_not_read(self):
        ganz = self.datei(self.kennung).read_bytes()
        for alt, neu in ((b'"pin":null', b'"pin":"\\ud800"'), (b'"einstellungen":{}', b'"einstellungen":{"a":"\\udfff"}'), (b'"einstellungen":{}', b'"einstellungen":{"\\ud800":1}')):
            with self.assertRaises(StandFehler):
                lernstand.aus_bytes(ganz.replace(alt, neu), self.kennung)

    def test_names(self):
        for name in ("\u3164", "a\u2800", "a\u200d", "\U000e0001", "\U0003fffd"):
            self.fehler("name", self.verzeichnis.anlegen, name)
        # a name written by a program that knows more characters is read
        ganz = self.datei(self.kennung).read_text(encoding="utf-8")
        self.datei(self.kennung).write_text(ganz.replace('"Mia"', '"Mia\U0003fffd"'), encoding="utf-8")
        self.assertEqual("Mia\U0003fffd", self.oeffne().liste()[0].name)


class OrtTest(unittest.TestCase):
    def test_outside_the_program(self):
        with mock.patch.dict(os.environ, {"XDG_DATA_HOME": "/daten"}):
            self.assertEqual(Path("/daten/picochess-trainer"), spieler.standard_ordner())
        for wert in ("", "relativ"):
            with mock.patch.dict(os.environ, {"XDG_DATA_HOME": wert}):
                self.assertEqual(Path.home() / ".local" / "share" / "picochess-trainer", spieler.standard_ordner())
        programm = Path(spieler.__file__).resolve().parent.parent
        self.assertNotIn(programm, Spielerverzeichnis().ordner.parents)


if __name__ == "__main__":
    unittest.main()
