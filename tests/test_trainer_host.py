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

"""The trainer inside PicoChess: it borrows the board and gives it back (trainer/host.py, gate.py, web.py)."""

import asyncio
import datetime
import inspect
import json
import os
import re
import tempfile
import threading
import time
import types
import unittest
import unittest.mock
from pathlib import Path

import chess
import tornado.testing
import tornado.web

from appboard.host import AppBoardHostMixin
from appliance.web import game_running, trainer_in_use
from boardview import hand_moves, plan
from boardview.host import BoardHelp
from dgt.api import Dgt, Event, Message
from dgt.util import EBoard, Mode, PlayMode, flip_board_fen
from lichess.host import LichessHostMixin
from board_position import compute_legal_fens
from configuration import _player_limit
from tests.test_trainer_ablauf import alle_aufgaben, lektionen
from tests.test_twoplayers import SECOND, Players
from tests.trainer_tisch import Tisch
from trainer import ablauf, gate, texte, umwandeln
from trainer.ablauf import AUFSTELLEN, GELOEST, ZIEHEN, ZURUECK, Abgelehnt
from trainer.gate import trainer_on, trainer_picture, trainer_take_event, trainer_take_message
from trainer.host import (
    AUS,
    DROPPED,
    FALSCH_NACH,
    LEKTION,
    PASSED_ON,
    RUECKBAU,
    VERLASSEN_NACH,
    TrainerHost,
    install,
    uhr_gestellt,
)
from trainer.lernstand import StandFehler
from trainer.spieler import SpielerFehler, Spielerverzeichnis
from trainer.web import handlers, holds
from twoplayers.host import TwoPlayersHost, two_players_take_message
from twoplayers.table import Stage
from uci.engine import FairPlayLock

ROOT = Path(__file__).resolve().parent.parent
START = chess.STARTING_BOARD_FEN
#: a game after 1. e4 e5 2. Nf3, as the pieces show it
PARTIE = "rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R"


class Uhr:
    """Time that only the test moves."""

    def __init__(self):
        self.jetzt = 1000.0

    def __call__(self):
        return self.jetzt


class Fall(unittest.IsolatedAsyncioTestCase):
    """A main loop of which only what the trainer touches is there."""

    board_type = EBoard.DGT

    def setUp(self):
        self.shown, self.fired, self.dispatched, self.called, self.said, self.tutor = [], [], [], [], [], []

        async def show(message):
            self.shown.append(message)

        async def fire(event):
            self.fired.append(event)

        async def dispatch(message):
            self.dispatched.append(message)

        self.uhr = Uhr()
        for target, new in (
            ("trainer.host.DisplayMsg.show", show),
            ("trainer.host.DispatchDgt.fire", dispatch),
            ("trainer.host.Observable.fire", fire),
            ("trainer.host.time", types.SimpleNamespace(monotonic=self.uhr)),  # not time.monotonic itself: asyncio uses it
        ):
            patcher = unittest.mock.patch(target, new)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup(FairPlayLock.set_active, False)
        self.addCleanup(gate.set_host, None)
        self.main = self._main()
        self.host = TrainerHost(self.main)
        self.host.lektionen = lektionen()
        self.host._stelle_wecker = lambda wann: None  # the test moves the time itself
        gate.set_host(self.host)
        self.main.shared["trainer"] = self.host
        self.display = types.SimpleNamespace(have_seen_a_fen=False, dgtmenu=self.main.state.dgtmenu)
        self.tisch = Tisch(self._melde, self._tick, self.main.state.dgtmenu.dgt_fen)
        self.tisch.jetzt = self.uhr.jetzt

    def _main(self):
        def note(name):
            async def call(*args, **kwargs):
                self.called.append(name)

            return call

        async def talk(clip):
            self.said.append(clip)

        async def tutor(wert):
            self.called.append("tutor")
            self.tutor.append(wert)

        menu = types.SimpleNamespace(
            dgt_fen=START,
            in_menu=False,
            flip=False,
            engine_restart=False,
            inside_main_menu=lambda: menu.in_menu,
            inside_updt_menu=lambda: False,
            exit_menu=lambda: setattr(menu, "in_menu", False),
            get_engine_restart=lambda: menu.engine_restart,
            get_dgt_fen=lambda: menu.dgt_fen,
            get_flip_board=lambda: menu.flip,
            set_dgt_fen=lambda fen: setattr(menu, "dgt_fen", fen),
        )
        translate = types.SimpleNamespace(language="de", bl=lambda level: False, capital_text=lambda text: text)
        state = types.SimpleNamespace(
            interaction_mode=Mode.NORMAL,
            game=chess.Board(),
            stop_fen_timer=lambda: self.called.append("fen timer"),
            clock_paused_by_board_loss=True,
            picotutor=types.SimpleNamespace(set_analysis_enabled=tutor),
            best_sent_depth=types.SimpleNamespace(reset=lambda: self.called.append("depth")),
            dgttranslate=translate,
            dgtmenu=menu,
            set_position_ack_pending=False,
            position_checkpoint_restore_pending=False,
            done_computer_fen=None,
            play_mode=PlayMode.USER_WHITE,
            legal_fens=[],
            time_control=types.SimpleNamespace(running=False, internal_running=lambda: state.time_control.running),
            is_user_turn=lambda: state.game.turn == (state.play_mode == PlayMode.USER_WHITE),
        )
        return types.SimpleNamespace(
            board_type=self.board_type,
            state=state,
            eng_plays=lambda: state.interaction_mode in (Mode.NORMAL, Mode.BRAIN, Mode.TRAINING, Mode.ENGINE_MATCH),
            shared={},
            engine=types.SimpleNamespace(is_thinking=lambda: False),
            dgtboard=None,
            appboard=None,
            lichess=None,
            non_main_tasks=set(),
            pico_talker=types.SimpleNamespace(talk_if_recorded=talk),
            _invalidate_engine_search_results=lambda: self.called.append("invalidate"),
            stop_search_and_clock=note("stop"),
            cancel_brain_hint_timer=lambda **kwargs: self.called.append("hint timer"),
            _start_or_stop_analysis_as_needed=note("analysis"),
            tutor_analysis_enabled_for_current_mode=lambda: True,
            _lichess_forget_choice=note("forget"),
        )

    # --- the board of the test

    def _melde(self, steine, jetzt):
        self.uhr.jetzt = jetzt
        taken = trainer_take_message(Message.DGT_FEN(fen=self._wie_gemeldet(steine.board_fen()), raw=True), self.display)
        self.assertEqual(taken, self.host.on)
        if not taken:
            self.main.state.dgtmenu.dgt_fen = steine.board_fen()

    def _wie_gemeldet(self, fen):
        return fen

    def _tick(self, jetzt):
        self.uhr.jetzt = jetzt
        sitzung = self.host.sitzung
        if sitzung is not None and sitzung.faellig() is not None and jetzt >= sitzung.faellig():
            self.host._tick()

    async def ruhe(self):
        """Let everything that was started come to its end."""
        for _ in range(50):
            await asyncio.sleep(0)
            if not (self.host._arbeit is not None and not self.host._arbeit.empty()):
                break
        for _ in range(5):
            await asyncio.sleep(0)

    async def starte(self, lektion="P.1", aufgabe=None, **mehr):
        daten = {"aktion": "start", "lektion": lektion, **mehr}
        if aufgabe is not None:
            daten["aufgabe"] = aufgabe
        await self.host.aktion(daten)
        await self.ruhe()

    def texte_der_uhr(self):
        return [message.web_text for message in self.dispatched if isinstance(message, Dgt.DISPLAY_TEXT)]

    async def asyncTearDown(self):
        for task in list(self.host._tasks):
            task.cancel()
        await asyncio.gather(*self.host._tasks, return_exceptions=True)


class StartTest(Fall):
    async def test_before_a_lesson_nothing_is_taken(self):
        self.assertFalse(trainer_on(self.main))
        self.assertFalse(trainer_take_message(Message.DGT_FEN(fen=START, raw=True), self.display))
        self.assertFalse(await trainer_take_event(self.main, Event.NEW_GAME(pos960=518)))
        self.assertIsNone(trainer_picture(self.main))
        self.assertEqual(self.host.status()["an"], False)
        self.assertEqual((self.called, self.fired, self.shown, self.dispatched), ([], [], [], []))

    async def test_another_main_loop_gets_no_for_an_answer(self):
        """Tests of other parts make main loops of their own; the trainer of this one is not theirs."""
        await self.starte(aufgabe="P1-04")
        other = self._main()
        self.assertTrue(trainer_on(self.main))
        self.assertIsNotNone(trainer_picture(self.main))
        self.assertFalse(trainer_on(other))
        self.assertIsNone(trainer_picture(other))
        self.assertFalse(await trainer_take_event(other, Event.NEW_GAME(pos960=518)))
        self.assertTrue(await trainer_take_event(self.main, Event.NEW_GAME(pos960=518)))

    async def test_without_a_trainer_every_answer_is_no(self):
        gate.set_host(None)
        self.assertFalse(trainer_on(self.main))
        self.assertFalse(trainer_take_message(Message.DGT_FEN(fen=START, raw=True), self.display))
        self.assertFalse(await trainer_take_event(self.main, Event.NEW_GAME(pos960=518)))
        self.assertIsNone(trainer_picture(self.main))

    async def test_the_game_rests_from_the_first_moment(self):
        await self.starte(aufgabe="P1-04")
        self.assertTrue(trainer_on(self.main))
        self.assertFalse(trainer_on(object()))  # another main loop
        self.assertTrue(FairPlayLock.active())
        self.assertEqual(self.called, ["invalidate", "stop", "fen timer", "hint timer", "tutor", "depth", "analysis"])
        self.assertFalse(self.main.state.clock_paused_by_board_loss)
        clears = [message.analysis for message in self.shown if isinstance(message, Message.WEB_ANALYSIS)]
        self.assertEqual(clears, [{"source": "engine", "clear": True}, {"source": "tutor", "clear": True}])
        self.assertTrue(any(isinstance(message, Dgt.LIGHT_CLEAR) for message in self.dispatched))
        self.assertEqual(self.fired, [])
        self.assertEqual((self.host.stufe, self.host.sitzung.lauf.aufgabe.id, self.host.sitzung.lauf.zustand), (LEKTION, "P1-04", AUFSTELLEN))
        self.assertTrue(self.host.mit_brett)

    async def test_the_lock_is_set_before_anything_waits(self):
        seen = []

        async def stop():
            seen.append((FairPlayLock.active(), trainer_on(self.main)))

        self.main.stop_search_and_clock = stop
        await self.starte()
        self.assertEqual(seen, [(True, True)])

    async def test_why_a_lesson_cannot_begin(self):
        state, main = self.main.state, self.main

        def lichess(an):
            main.lichess = types.SimpleNamespace(enabled=True) if an else None

        for grund, setze, loese in (
            ("lichess", lambda: lichess(True), lambda: lichess(False)),
            ("app", lambda: setattr(main, "appboard", object()), lambda: setattr(main, "appboard", None)),
            ("gesperrt", lambda: FairPlayLock.set_active(True), lambda: FairPlayLock.set_active(False)),
            ("spielart", lambda: setattr(state, "interaction_mode", Mode.REMOTE), lambda: setattr(state, "interaction_mode", Mode.NORMAL)),
            ("spielart", lambda: setattr(state, "interaction_mode", Mode.ENGINE_MATCH), lambda: setattr(state, "interaction_mode", Mode.NORMAL)),
            ("stellung_offen", lambda: setattr(state, "set_position_ack_pending", True), lambda: setattr(state, "set_position_ack_pending", False)),
            (
                "stellung_offen",
                lambda: setattr(state, "position_checkpoint_restore_pending", True),
                lambda: setattr(state, "position_checkpoint_restore_pending", False),
            ),
            ("engine_rechnet", lambda: setattr(main.engine, "is_thinking", lambda: True), lambda: setattr(main.engine, "is_thinking", lambda: False)),
            ("zug_offen", lambda: setattr(state, "done_computer_fen", PARTIE), lambda: setattr(state, "done_computer_fen", None)),
            ("liest", lambda: setattr(self.host, "lektionen", None), lambda: setattr(self.host, "lektionen", lektionen())),
        ):
            with self.subTest(grund):
                setze()
                war_gesperrt = FairPlayLock.active()
                self.assertEqual(self.host.warum_nicht(), grund)
                self.assertEqual(self.host.status()["sperre"], {"grund": grund, "text": texte.ABSAGEN[grund]})
                with self.assertRaises(Abgelehnt) as gefangen:
                    await self.host.aktion({"aktion": "start", "lektion": "P.1"})
                self.assertEqual(gefangen.exception.grund, grund)
                self.assertEqual((self.host.on, FairPlayLock.active(), self.called), (False, war_gesperrt, []))
                loese()
                self.assertIsNone(self.host.warum_nicht())
        self.assertIsNone(self.host.status()["sperre"])

    async def test_two_players_at_the_clock_keep_the_board(self):
        with unittest.mock.patch("trainer.host.two_players_hold", lambda main: main is self.main):
            self.assertEqual(self.host.warum_nicht(), "zu_zweit")

    async def test_what_is_asked_for_has_to_be_there(self):
        for daten, grund in (
            ({"lektion": "P.9"}, "keine_lektion"),
            ({}, "keine_lektion"),
            ({"lektion": ["P.1"]}, "keine_lektion"),
            ({"lektion": "P.1", "aufgabe": "P2-01"}, "keine_aufgabe"),
            ({"lektion": "P.3", "aufgabe": "P3-11"}, "keine_aufgabe"),  # kept in reserve
            ({"lektion": "P.1", "altersstufe": "greise"}, "altersstufe"),
            ({"lektion": "P.1", "spieler": 7}, "kein_spieler"),
        ):
            with self.subTest(daten=daten):
                with self.assertRaises(Abgelehnt) as gefangen:
                    await self.host.aktion({"aktion": "start", **daten})
                self.assertEqual(gefangen.exception.grund, grund)
                self.assertEqual((self.host.on, FairPlayLock.active(), self.called), (False, False, []))

    async def test_a_game_that_cannot_be_put_to_rest_is_given_back(self):
        async def kaputt():
            raise RuntimeError("no")

        self.main.stop_search_and_clock = kaputt
        with self.assertLogs("trainer.host", "ERROR"):
            with self.assertRaises(Abgelehnt) as gefangen:
                await self.host.aktion({"aktion": "start", "lektion": "P.1"})
        self.assertEqual(gefangen.exception.grund, "fehler")
        self.assertEqual((self.host.on, FairPlayLock.active(), self.fired), (False, False, []))

    async def test_another_lesson_while_one_runs_does_not_touch_the_game_again(self):
        await self.starte("P.1")
        self.called.clear()
        await self.starte("P.2", "P2-03")
        self.assertEqual(self.called, [])
        self.assertEqual(self.host.sitzung.lauf.aufgabe.id, "P2-03")
        self.assertTrue(FairPlayLock.active())

    async def test_the_age_of_a_guest_can_be_named(self):
        await self.starte("P.1", altersstufe="kinder")
        self.assertTrue(self.host.status()["lektion"]["einleitung"].startswith("Der Turm fährt"))
        self.assertEqual(self.host.status()["spieler"], {"kennung": "gast", "name": ""})


class BrettTest(Fall):
    async def test_a_task_from_the_pieces_of_a_game_to_its_solution(self):
        await self.starte(aufgabe="P1-04")
        aufgabe = self.host.sitzung.lauf.aufgabe
        status = self.host.status()
        erwartet = hand_moves(plan(chess.BaseBoard(START), aufgabe.brett()))
        self.assertEqual((erwartet, status["aufbau"]), (31, {"handgriffe": 31}))
        self.assertEqual(status["anweisung"], "Stell die Figuren so auf, wie das Bild es zeigt.")
        self.assertEqual(erwartet, umwandeln.handgriffe(chess.BaseBoard(START), aufgabe.brett()))
        self.assertEqual(status["ansicht"]["count"], erwartet)
        self.tisch.baue(aufgabe.brett())
        self.assertEqual(self.host.sitzung.lauf.zustand, ZIEHEN)
        self.assertEqual((self.host.status()["aufbau"], self.host.status()["anweisung"]), (None, None))
        self.tisch.ziehe(self.host.sitzung.lauf.stand, chess.Move.from_uci("a1a8"))
        self.tisch.ziehe(self.host.sitzung.lauf.stand, chess.Move.from_uci("a8h8"))
        await self.ruhe()
        self.assertEqual(self.host.sitzung.lauf.zustand, GELOEST)
        self.assertEqual(self.fired, [])  # PicoChess has heard of nothing
        self.assertEqual(self.main.state.dgtmenu.dgt_fen, "7R/8/8/8/8/8/8/8")  # but it knows where the pieces stand
        self.assertTrue(self.display.have_seen_a_fen)
        self.assertEqual(self.texte_der_uhr(), ["Schachtrainer", "Stellung aufbauen", "Du bist dran", "Gut, weiter", "Gelöst"])
        self.assertEqual(self.said, ["trainer_aufbauen.ogg", "trainer_steht.ogg", "trainer_weiter.ogg", "trainer_geloest.ogg"])

    async def test_every_task_for_the_board_through_picochess(self):
        await self.starte()
        for eine in alle_aufgaben():
            if not eine.am_brett() or eine.reserve:
                continue
            with self.subTest(eine.id):
                lektion = next(jede for jede in lektionen() if eine in jede.aufgaben)
                await self.starte(lektion.id, eine.id)
                self.tisch.baue(eine.brett())
                lauf = self.host.sitzung.lauf
                zuege = eine.zuege if eine.alle or eine.art != "zug" else eine.zuege[:1]
                for stelle, einer in enumerate(zuege):
                    vorher = lauf.stand.copy()
                    self.tisch.ziehe(vorher, einer, stelle)
                    if eine.alle and stelle + 1 < len(zuege):
                        self.tisch.baue(vorher)
                self.assertEqual((lauf.zustand, lauf.ergebnis), (GELOEST, "richtig"))
                json.dumps(self.host.status())
        await self.ruhe()
        self.assertEqual(self.fired, [])

    async def test_the_starting_position_is_no_new_game_and_two_queens_switch_nothing_off(self):
        self.main.state.game = chess.Board(PARTIE + " b KQkq - 1 2")
        self.main.state.dgtmenu.dgt_fen = PARTIE
        self.tisch.steine = chess.BaseBoard(PARTIE)
        await self.starte(aufgabe="P1-04")
        vorher = self.main.state.game.fen()
        for stellung in (START, "8/8/8/8/8/8/8/3QQ3", "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR", "8/8/8/3kK3/8/8/8/8", "8/8/8/8/8/8/8/8"):
            self.tisch.steine = chess.BaseBoard(stellung)
            self.tisch.melde()
            self.tisch.warte(2)
        await self.ruhe()
        self.assertEqual(self.fired, [])
        self.assertEqual(self.main.state.game.fen(), vorher)
        self.assertEqual(self.host.sitzung.lauf.zustand, AUFSTELLEN)
        self.assertEqual([m for m in self.shown if not isinstance(m, Message.WEB_ANALYSIS)], [])

    async def test_only_positions_of_the_board_are_taken(self):
        await self.starte(aufgabe="P1-04")
        for message in (Message.EXIT_MENU(), Message.DGT_CLOCK_VERSION(main=1, sub=1, dev="ser", text=None), Message.CLOCK_STOP(devs={"ser"})):
            self.assertFalse(trainer_take_message(message, self.display))
        vorher = self.host.steine
        self.assertTrue(trainer_take_message(Message.DGT_FEN(fen="8/8/8/8/8/8/8/R7", raw=False), self.display))
        self.assertEqual(self.host.steine, vorher)  # a move on the page of PicoChess: swallowed, and no piece has moved
        self.display.dgtmenu.inside_updt_menu = lambda: True
        self.assertFalse(trainer_take_message(Message.DGT_FEN(fen="8/8/8/8/8/8/8/R7", raw=True), self.display))

    async def test_something_that_is_no_position_changes_nothing(self):
        await self.starte(aufgabe="P1-04")
        with self.assertLogs("trainer.host", "WARNING"):
            self.assertTrue(trainer_take_message(Message.DGT_FEN(fen="what", raw=True), self.display))
        self.assertEqual(self.host.steine, START)

    async def test_a_board_that_picochess_reads_turned_round(self):
        self.main.state.dgtmenu.flip = True
        await self.starte(aufgabe="P1-04")
        self.assertTrue(trainer_take_message(Message.DGT_FEN(fen="7R/8/8/8/8/8/8/8", raw=True), self.display))
        self.assertEqual(self.host.steine, "8/8/8/8/8/8/8/R7")
        self.assertEqual(self.main.state.dgtmenu.dgt_fen, "8/8/8/8/8/8/8/R7")
        self.assertEqual(self.host.sitzung.lauf.zustand, ZIEHEN)

    async def test_the_timer_judges_a_move_without_any_help(self):
        del self.host._stelle_wecker  # the real one
        with unittest.mock.patch("trainer.host.time", time):
            await self.starte(aufgabe="P1-04")
            for stellung in ("8/8/8/8/8/8/8/R7", "8/8/8/8/8/8/8/8", "R7/8/8/8/8/8/8/8"):
                trainer_take_message(Message.DGT_FEN(fen=stellung, raw=True), self.display)
            self.assertEqual(self.host.sitzung.lauf.gezogen, [])
            nr = self.host.nr
            await asyncio.wait_for(self.host.warte(nr, 5), 3)
            self.assertEqual(self.host.sitzung.lauf.gezogen, [chess.Move.from_uci("a1a8")])
            self.assertIsNone(self.host._wecker)

    async def test_a_lost_board_is_noticed_and_the_event_goes_on(self):
        await self.starte(aufgabe="P1-04")
        self.assertFalse(await trainer_take_event(self.main, Event.BOARD_CONNECTION_LOST(last_board_message=0.0)))
        self.assertEqual((self.host.verbunden, self.host.status()["brett"]["verbunden"]), (False, False))
        self.assertIsNone(self.host.status()["ansicht"])
        self.assertFalse(await trainer_take_event(self.main, Event.BOARD_CONNECTION_RESTORED()))
        self.assertTrue(self.host.status()["brett"]["verbunden"])

    async def test_a_driver_that_only_knows_that_its_board_is_gone(self):
        """Chessnut, Millennium, Certabo and iChessOne fire no event for it; their value is read."""
        self.main.dgtboard = types.SimpleNamespace(is_connected=lambda: True, connected=True)
        with unittest.mock.patch("trainer.host.BRETT_TAKT", 0.01), unittest.mock.patch("trainer.host.time", time):
            await self.starte(aufgabe="P1-04")
            nr = self.host.nr
            await asyncio.sleep(0.05)
            self.assertEqual((self.host.verbunden, self.host.nr), (True, nr))  # nothing new, nobody is woken
            self.main.dgtboard.connected = False
            await asyncio.sleep(0.05)
            self.assertEqual((self.host.verbunden, self.host.status()["brett"]["verbunden"]), (False, False))
            self.assertEqual(self.host.status()["anweisung"], "Das Brett ist nicht verbunden.")
            self.main.dgtboard.connected = True
            await asyncio.sleep(0.05)
            self.assertTrue(self.host.status()["brett"]["verbunden"])
            for nichts in (None, 0, lambda: False):  # a driver that says nothing in a value changes nothing
                self.main.dgtboard.connected = nichts
                await asyncio.sleep(0.05)
                self.assertIs(self.host.verbunden, True)
            wache = self.host._brettwache
            await self.starte(aufgabe="P1-05")  # a second lesson starts no second watch
            self.assertIs(self.host._brettwache, wache)
            await self.host.aktion({"aktion": "beenden", "ziel": "sofort"})
            self.assertIsNone(self.host._brettwache)
            self.main.dgtboard.connected = False
            await asyncio.sleep(0.05)
            self.assertEqual((self.host.verbunden, self.host._brettwache), (True, None))  # nobody looks any more

    async def test_the_watch_goes_on_when_looking_fails(self):
        class Treiber:
            fragen = 0

            @property
            def connected(self):
                Treiber.fragen += 1
                raise OSError("gone")

        self.main.dgtboard = Treiber()
        with unittest.mock.patch("trainer.host.BRETT_TAKT", 0.01), self.assertLogs("trainer.host", "ERROR"):
            await self.starte(aufgabe="P1-04")
            await asyncio.sleep(0.08)
        self.assertGreater(Treiber.fragen, 2)
        await self.host.aktion({"aktion": "beenden", "ziel": "sofort"})

    async def test_a_board_that_is_not_connected_at_the_start(self):
        self.main.dgtboard = types.SimpleNamespace(connected=False)
        await self.starte(aufgabe="P1-04")
        self.assertEqual(self.host.sitzung.lauf.ort, "display")
        await self.host.aktion({"aktion": "beenden", "ziel": "sofort"})

        class InNot:  # a driver in trouble
            @property
            def connected(self):
                raise OSError("gone")

        self.main.dgtboard = InNot()
        await self.starte(aufgabe="P1-04")
        self.assertEqual(self.host.sitzung.lauf.ort, "brett")

    async def test_the_driver_is_never_asked_only_read(self):
        """``is_connected()`` of the DGT driver starts its search for a board; ``connected`` is a value."""
        gefragt = []
        for art in (EBoard.DGT, EBoard.CHESSNUT, EBoard.CHESSLINK, EBoard.ICHESSONE, EBoard.CERTABO, EBoard.CITRINE):
            self.main.board_type = art
            self.main.dgtboard = types.SimpleNamespace(is_connected=lambda: gefragt.append(art), connected=True)
            with unittest.mock.patch("trainer.host.BRETT_TAKT", 0.01), unittest.mock.patch("trainer.host.time", time):
                await self.starte(aufgabe="P1-04")
                await asyncio.sleep(0.05)  # the watch has looked several times
                self.assertTrue(self.host.verbunden, art)
                await self.host.aktion({"aktion": "beenden", "ziel": "sofort"})
        self.assertEqual(gefragt, [])

    async def test_a_driver_that_was_never_started_is_not_woken(self):
        """PicoChess puts the driver of the DGT board in the place of a Citrine or OSA driver that cannot be loaded.

        The real driver is used here: what wakes it is its own business, and a stand-in would only know
        what this test expects of it.
        """
        from dgt.board import DgtBoard

        treiber = DgtBoard("/dev/none-such", False, False, False, asyncio.get_running_loop())
        self.addCleanup(treiber.version_timer.stop)
        self.main.board_type, self.main.dgtboard = EBoard.CITRINE, treiber
        with unittest.mock.patch("trainer.host.BRETT_TAKT", 0.01), unittest.mock.patch("trainer.host.time", time):
            await self.starte(aufgabe="P1-04")
            await asyncio.sleep(0.05)
            self.assertEqual((treiber.version_timer.is_running(), treiber.handshake_pending), (False, False))
            self.assertEqual((self.host.verbunden, self.host.sitzung.lauf.ort), (False, "display"))
            await self.host.aktion({"aktion": "beenden", "ziel": "sofort"})
        self.assertEqual((treiber.version_timer.is_running(), treiber.handshake_pending), (False, False))


class OhneFigurenTest(Fall):
    board_type = EBoard.NOEBOARD

    async def test_without_a_board_the_driver_of_the_dgt_board_stays_asleep(self):
        """PicoChess keeps a driver of the DGT board also where no board is set, and never starts it there.

        Asked whether a board is connected, that driver takes its line for lost and looks for a board from
        then on, in Bluetooth as well: the page says "no DGT e-Board" in place of the time until PicoChess
        is started again. Found on the Raspberry Pi on 2026-12-27; the stand-ins of these tests had not
        shown it, so this one uses the real driver.
        """
        from dgt.board import DgtBoard

        treiber = DgtBoard("", False, False, False, asyncio.get_running_loop())
        self.addCleanup(treiber.version_timer.stop)
        self.main.dgtboard = treiber
        with unittest.mock.patch("trainer.host.BRETT_TAKT", 0.01), unittest.mock.patch("trainer.host.time", time):
            for _ in range(2):  # a second lesson as well
                await self.starte(aufgabe="P1-04")
                await asyncio.sleep(0.05)  # the watch has looked several times
                self.assertEqual((treiber.version_timer.is_running(), treiber.handshake_pending), (False, False))
                # No board is not a board that has gone.
                self.assertEqual((self.host.verbunden, self.host.status()["brett"]["verbunden"]), (True, True))
                self.assertTrue(self.host.sitzung.brett_verbunden)
                await self.host.aktion({"aktion": "beenden", "ziel": "sofort"})
        self.assertEqual((treiber.version_timer.is_running(), treiber.handshake_pending), (False, False))

    async def test_the_dgt_driver_still_wakes_when_it_is_asked(self):
        """The reason for the test above. If this fails, the driver has changed: look at what the trainer reads."""
        from dgt.board import DgtBoard

        treiber = DgtBoard("", False, False, False, asyncio.get_running_loop())
        self.assertIs(treiber.connected, False)
        with unittest.mock.patch.object(treiber.version_timer, "start") as start:
            self.assertFalse(treiber.is_connected())
        start.assert_called_once_with()
        self.assertTrue(treiber.handshake_pending)

    async def test_without_a_board_everything_is_solved_on_the_display(self):
        for art in (EBoard.NOEBOARD, EBoard.CITRINE, EBoard.OSA):
            self.main.board_type = art
            await self.starte(aufgabe="P1-04")
            sitzung = self.host.sitzung
            self.assertEqual((self.host.mit_brett, sitzung.lauf.ort, sitzung.lauf.zustand), (False, "display", ZIEHEN))
            self.assertIsNone(self.host.status()["ansicht"])
            self.assertEqual(self.host.status()["rueckweg"], {"partie": None, "neu": None})
            await self.host.aktion({"aktion": "zug", "zug": "a1a8"})
            await self.host.aktion({"aktion": "zug", "zug": "a8h8"})
            self.assertEqual(sitzung.lauf.ergebnis, "richtig")
            await self.host.aktion({"aktion": "beenden"})
            self.assertEqual((self.host.on, self.fired), (False, []))

    async def test_a_sentio_knows_occupied_squares_only(self):
        self.main.board_type = EBoard.CERTABO
        treiber = types.SimpleNamespace(piece_recognition=False, initial_position_received=True, sentio=object())
        self.main.dgtboard = types.SimpleNamespace(agent=types.SimpleNamespace(brd=treiber))
        self.assertFalse(self.host._hat_figuren())
        # a Certabo with chips; the driver keeps an object "sentio" for every board, which says nothing
        treiber.piece_recognition = True
        self.assertTrue(self.host._hat_figuren())
        treiber.initial_position_received = False  # it looks for unknown pieces in the starting position
        self.assertTrue(self.host._hat_figuren())
        treiber.piece_recognition = False  # nothing has come from the board yet
        self.assertTrue(self.host._hat_figuren())
        self.main.dgtboard = types.SimpleNamespace(agent=None)  # not connected yet
        self.assertTrue(self.host._hat_figuren())

    async def test_the_driver_of_the_certabo_still_says_it_that_way(self):
        """The trainer reads two values of the driver. They have to mean what it takes them for."""
        from eboard.certabo.protocol import Protocol

        self.assertIn("self.piece_recognition = False", inspect.getsource(Protocol.__init__))
        self.assertIn("self.piece_recognition = True", inspect.getsource(Protocol.has_piece_recognition))
        self.assertIn("self.initial_position_received = True", inspect.getsource(Protocol.occupied_squares))
        self.assertIn("self.brd = Protocol(", inspect.getsource(__import__("eboard.certabo.certabo_agent", fromlist=["x"])))
        self.assertIn("self.agent", inspect.getsource(__import__("eboard.certabo.board", fromlist=["x"])))

    async def test_every_other_board_tells_its_pieces(self):
        for art in (EBoard.DGT, EBoard.CHESSNUT, EBoard.CHESSLINK, EBoard.ICHESSONE, EBoard.CERTABO):
            self.main.board_type = art
            self.assertTrue(self.host._hat_figuren(), art)

    async def test_what_such_a_board_reports_meanwhile_is_kept_from_the_game(self):
        self.main.board_type = EBoard.CITRINE
        await self.starte(aufgabe="P1-04")
        self.assertTrue(trainer_take_message(Message.DGT_FEN(fen=PARTIE, raw=True), self.display))
        self.assertEqual(self.host.sitzung.lauf.zustand, ZIEHEN)
        self.assertIsNone(self.host.status()["brett"]["steine"])  # the lesson does not look at such a board
        for event in (Event.KEYBOARD_MOVE(move=chess.Move.from_uci("e2e4")), Event.TAKE_BACK(take_back="x"), Event.NEW_GAME(pos960=518)):
            self.assertTrue(await trainer_take_event(self.main, event))
        await self.host.aktion({"aktion": "beenden"})
        self.assertEqual([type(event) for event in self.fired], [Event.FEN])  # the pieces have changed: PicoChess looks once


class AnsageTest(Fall):
    async def test_the_first_text_comes_at_once_the_others_in_turn(self):
        await self.starte(aufgabe="P1-04")
        erste = [m for m in self.dispatched if isinstance(m, Dgt.DISPLAY_TEXT)]
        self.assertEqual([(m.web_text, m.wait) for m in erste], [("Schachtrainer", False), ("Stellung aufbauen", True)])
        self.assertEqual({m.maxtime for m in erste}, {2.0})
        self.assertEqual({frozenset(m.devs) for m in erste}, {frozenset({"ser", "i2c", "web"})})
        self.dispatched.clear()
        self.tisch.baue(self.host.sitzung.lauf.aufgabe.brett())
        self.tisch.versetze(chess.A1, chess.B2)
        self.tisch.warte(1)
        await self.ruhe()
        texte_ = [(m.web_text, m.medium_text, m.wait) for m in self.dispatched if isinstance(m, Dgt.DISPLAY_TEXT)]
        self.assertEqual(texte_, [("Du bist dran", "Dein Zug", False), ("Nicht erlaubt", "Verboten", False), ("Figuren zurückstellen", "Zurueck", True)])
        self.assertEqual(self.said[-2:], ["trainer_verboten.ogg", "trainer_zurueck.ogg"])

    async def test_english(self):
        self.main.state.dgttranslate.language = "en"
        await self.starte(aufgabe="P1-04")
        self.assertEqual(self.texte_der_uhr(), ["Chess trainer", "Set up the pieces"])

    async def test_the_other_languages(self):
        self.main.state.dgttranslate.language = "fr"
        await self.starte(aufgabe="P1-04")
        self.assertEqual(self.texte_der_uhr(), ["Entraîneur d'échecs", "Place les pièces"])

    async def test_an_open_menu_is_closed_for_the_lesson(self):
        """What is chosen there is noted before the main loop is asked, so nothing may be chosen."""
        self.main.state.dgtmenu.in_menu = True
        await self.starte(aufgabe="P1-04")
        self.assertFalse(self.main.state.dgtmenu.in_menu)
        self.assertEqual([type(m) for m in self.shown].count(Message.EXIT_MENU), 1)  # the clock showed the entry
        self.assertEqual(self.texte_der_uhr(), ["Schachtrainer", "Stellung aufbauen"])

    async def test_a_menu_that_was_not_open_is_not_left(self):
        await self.starte(aufgabe="P1-04")
        self.assertNotIn(Message.EXIT_MENU, [type(m) for m in self.shown])

    async def test_a_menu_that_is_open_all_the_same_is_not_covered(self):
        await self.starte(aufgabe="P1-04")
        self.dispatched.clear()
        self.said.clear()
        self.main.state.dgtmenu.in_menu = True
        await self.host._sage("aufbauen")
        self.assertEqual(self.texte_der_uhr(), [])
        self.assertEqual(self.said, ["trainer_aufbauen.ogg"])  # the voice hides nothing

    async def test_without_a_voice(self):
        self.main.pico_talker = None
        await self.starte(aufgabe="P1-04")
        self.assertEqual(self.texte_der_uhr(), ["Schachtrainer", "Stellung aufbauen"])

    async def test_a_step_that_fails_does_not_stop_the_next(self):
        async def kaputt(clip):
            raise RuntimeError("no sound")

        self.main.pico_talker.talk_if_recorded = kaputt
        with self.assertLogs("trainer.host", "ERROR"):
            await self.starte(aufgabe="P1-01")
        self.assertEqual(self.texte_der_uhr(), ["Schachtrainer", "Am Display lösen"])


class TorTest(Fall):
    async def test_every_event_is_passed_on_dropped_or_refused(self):
        await self.starte(aufgabe="P1-04")
        self.dispatched.clear()
        klassen = [wert for name, wert in vars(Event).items() if not name.startswith("_") and isinstance(wert, type)]
        self.assertGreater(len(klassen), 50)
        abgelehnt = 0
        for klasse in klassen:
            event = klasse.__new__(klasse)
            self.called.clear()
            self.shown.clear()
            taken = await trainer_take_event(self.main, event)
            if issubclass(klasse, PASSED_ON):
                self.assertFalse(taken, klasse.__name__)
            elif issubclass(klasse, DROPPED):
                self.assertTrue(taken, klasse.__name__)
                self.assertEqual((self.called, self.shown), ([], []))
            else:
                self.assertTrue(taken, klasse.__name__)
                # Only where the main loop itself knows what was there before. For the tutor and the time
                # it would put back what it noted when Lichess was last switched on.
                bekannt = issubclass(klasse, (Event.SET_INTERACTION_MODE, Event.NEW_ENGINE))
                self.assertEqual(self.called, ["forget"] if bekannt else [], klasse.__name__)
                self.assertEqual([type(m) for m in self.shown], [Message.EXIT_MENU])
                abgelehnt += 1
        self.assertEqual(self.texte_der_uhr(), ["Der Trainer hat das Brett"] * abgelehnt)
        self.assertEqual(self.fired, [])

    async def test_the_buttons_and_the_lever_of_the_clock_do_nothing_in_a_lesson(self):
        """The clock menu writes a choice to picochess.ini before it asks; it stays closed."""
        knoepfe = (0, 1, 2, 3, 4, 0x40, -0x40)

        def nimmt(knopf):
            return trainer_take_message(Message.DGT_BUTTON(button=knopf, dev="ser"), self.display)

        self.assertEqual([nimmt(knopf) for knopf in knoepfe], [False] * 7)  # no lesson: they are what they were
        await self.starte(aufgabe="P1-04")
        self.dispatched.clear()
        self.assertEqual([nimmt(knopf) for knopf in knoepfe], [True] * 7)
        await self.ruhe()
        self.assertEqual(self.texte_der_uhr(), ["Der Trainer hat das Brett"] * 7)
        self.assertEqual((self.fired, self.main.state.dgtmenu.in_menu), ([], False))
        self.dispatched.clear()
        self.assertEqual([nimmt(knopf) for knopf in (0x11, 0x20)], [False, False])  # restart and switching off
        self.assertFalse(nimmt("no button"))
        self.main.state.dgtmenu.engine_restart = True  # PicoChess is on its way out
        self.assertFalse(nimmt(4))
        self.main.state.dgtmenu.engine_restart = False
        self.main.state.dgtmenu.inside_updt_menu = lambda: True
        self.assertFalse(nimmt(4))
        self.main.state.dgtmenu.inside_updt_menu = lambda: False
        with unittest.mock.patch("trainer.host.pairing_ipc.is_active", lambda: True):
            self.assertFalse(nimmt(4))  # the buttons pair a board just now
        self.assertTrue(nimmt(4))
        await self.host.aktion({"aktion": "beenden", "ziel": "sofort"})
        await self.ruhe()
        self.assertFalse(nimmt(4))
        self.assertEqual(self.texte_der_uhr().count("Der Trainer hat das Brett"), 1)

    async def test_what_starts_or_changes_a_game_is_refused(self):
        await self.starte()
        for klasse in (
            Event.NEW_GAME,
            Event.NEW_ENGINE,
            Event.SETUP_POSITION,
            Event.KEYBOARD_MOVE,
            Event.REMOTE_MOVE,
            Event.TAKE_BACK,
            Event.PAUSE_RESUME,
            Event.SWITCH_SIDES,
            Event.SET_INTERACTION_MODE,
            Event.ALTERNATIVE_MOVE,
            Event.SET_TIME_CONTROL,
            Event.SAVE_GAME,
            Event.READ_GAME,
            Event.PICOWATCHER,
            Event.PICOCOACH,
        ):
            self.assertFalse(issubclass(klasse, PASSED_ON + DROPPED), klasse.__name__)
        for klasse in (Event.SHUTDOWN, Event.REBOOT, Event.EXIT, Event.UPDATE_PICO, Event.LICHESS, Event.APPBOARD):
            self.assertTrue(issubclass(klasse, PASSED_ON), klasse.__name__)

    async def test_a_refusal_is_shown_also_over_an_open_menu(self):
        await self.starte()
        self.dispatched.clear()
        self.main.state.dgtmenu.in_menu = True
        self.assertTrue(await trainer_take_event(self.main, Event.NEW_ENGINE.__new__(Event.NEW_ENGINE)))
        self.assertEqual(self.texte_der_uhr(), ["Der Trainer hat das Brett"])

    async def test_lichess_and_the_app_board_say_why_not(self):
        self.main.state.variant = "chess"
        self.main.lichess_online = lambda: False
        self.main._appboard_board_is_on_bluetooth = lambda: False
        await self.starte()
        self.assertEqual(await LichessHostMixin.lichess_enable(self.main), "the chess trainer uses the board")
        self.assertEqual(await AppBoardHostMixin.appboard_enable(self.main, "pegasus"), "the chess trainer uses the board")
        self.assertIsNone(self.main.appboard)

    async def test_the_pages_of_picochess_are_told(self):
        self.assertFalse(holds(self.main.shared))
        self.assertFalse(holds(None))
        await self.starte()
        self.assertTrue(holds(self.main.shared))


class EndeTest(Fall):
    def setUp(self):
        super().setUp()
        self.main.state.game = chess.Board(PARTIE + " b KQkq - 1 2")
        self.main.state.dgtmenu.dgt_fen = PARTIE
        self.tisch.steine = chess.BaseBoard(PARTIE)

    async def spiele(self):
        await self.starte(aufgabe="P1-04")
        self.tisch.baue(self.host.sitzung.lauf.aufgabe.brett())
        await self.ruhe()
        self.called.clear()
        self.dispatched.clear()

    async def beende(self, ziel=None):
        await self.host.aktion({"aktion": "beenden"} if ziel is None else {"aktion": "beenden", "ziel": ziel})
        await self.ruhe()

    async def test_no_piece_was_touched(self):
        await self.starte(aufgabe="P1-01")
        self.assertEqual(self.tutor, [False])  # the tutor rests with the game
        self.called.clear()
        self.main.tutor_analysis_enabled_for_current_mode = lambda: "as the mode wants it"
        await self.beende()
        self.assertEqual((self.host.stufe, FairPlayLock.active(), self.fired), (AUS, False, []))
        self.assertEqual(self.called, ["tutor", "analysis"])
        self.assertEqual(self.tutor, [False, "as the mode wants it"])
        self.assertEqual(self.texte_der_uhr()[-1], "Trainer aus")
        self.assertFalse(trainer_on(self.main))
        self.assertEqual(self.host.status()["an"], False)

    async def test_at_once_picochess_looks_at_the_pieces_as_they_stand(self):
        await self.spiele()
        await self.beende("sofort")
        self.assertEqual(self.host.stufe, AUS)
        self.assertEqual(len(self.fired), 1)
        self.assertIsInstance(self.fired[0], Event.FEN)
        self.assertEqual(self.fired[0].fen, "8/8/8/8/8/8/8/R7")
        self.assertFalse(FairPlayLock.active())

    async def test_what_the_board_tells_picochess_while_the_trainer_leaves(self):
        """The trainer is off at once, and what it still has to do waits. A newer position is PicoChess' own."""
        await self.spiele()
        tutor = self.main.state.picotutor.set_analysis_enabled

        async def spaeter(wert):
            await tutor(wert)
            if not self.host.on:  # the board reports, and the display hands it to PicoChess itself
                self.assertFalse(trainer_take_message(Message.DGT_FEN(fen="8/8/8/8/8/8/8/1R6", raw=True), self.display))
                self.main.state.dgtmenu.dgt_fen = "8/8/8/8/8/8/8/1R6"

        self.main.state.picotutor.set_analysis_enabled = spaeter
        await self.beende("sofort")
        self.assertEqual((self.host.stufe, self.fired), (AUS, []))

    async def test_a_new_lesson_that_begins_while_the_trainer_leaves(self):
        await self.spiele()
        tutor = self.main.state.picotutor.set_analysis_enabled

        async def spaeter(wert):
            await tutor(wert)
            if not self.host.on:
                self.host.stufe = LEKTION  # as a start would, which waits for nothing

        self.main.state.picotutor.set_analysis_enabled = spaeter
        await self.host._gib_frei()
        self.assertEqual(self.fired, [])

    async def test_back_to_the_game_nothing_is_a_move_on_the_way(self):
        await self.spiele()
        self.assertEqual(self.host.status()["rueckweg"], {"partie": 31, "neu": 31})  # the rook stays where it is
        await self.beende()
        self.assertEqual((self.host.stufe, self.host.ziel), (RUECKBAU, PARTIE))
        self.assertTrue(trainer_on(self.main))  # the game still rests
        self.assertTrue(FairPlayLock.active())
        status = self.host.status()
        self.assertEqual((status["stufe"], status["kann"]), ("rueckbau", ["start", "beenden"]))
        self.assertEqual(status["rueckbau"]["handgriffe"], 31)
        self.assertEqual(status["rueckbau"]["ziel"], PARTIE)
        self.assertEqual(status["rueckbau"]["text"], "Stell die Figuren wieder so auf, wie sie in der Partie standen.")
        self.assertEqual(status["ansicht"]["count"], 31)
        self.assertEqual(status["ansicht"]["wait"], 0)
        json.dumps(status)
        self.assertEqual(self.texte_der_uhr(), ["Partie aufbauen"])
        # On the way the pieces show the starting position, and the game before and after its last move.
        for stellung in (START, "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR", "rnbqkb1r/pppp1ppp/5n2/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R"):
            self.tisch.steine = chess.BaseBoard(stellung)
            self.tisch.melde()
            self.tisch.warte(2)
            await self.ruhe()
            self.assertEqual((self.host.stufe, self.fired), (RUECKBAU, []))
        self.tisch.baue(chess.BaseBoard(PARTIE))
        await self.ruhe()
        self.assertEqual((self.host.stufe, self.fired, FairPlayLock.active()), (AUS, [], False))
        self.assertEqual(self.called, ["tutor", "analysis"])
        self.assertEqual(self.main.state.game.fen(), PARTIE + " b KQkq - 1 2")
        self.assertEqual(self.texte_der_uhr()[-1], "Trainer aus")

    async def test_a_new_game_begins_when_the_pieces_stand(self):
        await self.spiele()
        await self.beende("neu")
        self.assertEqual((self.host.stufe, self.host.ziel), (RUECKBAU, START))
        self.tisch.baue(chess.BaseBoard())
        await self.ruhe()
        self.assertEqual(self.host.stufe, AUS)
        self.assertEqual([(type(event), event.pos960) for event in self.fired], [(Event.NEW_GAME, 518)])

    async def _zur_partie_die_noch_nicht_steht(self, partie, ziel):
        """The game of PicoChess is ``partie``, the pieces show another position, and a lesson comes in between."""
        self.main.state.game = partie
        await self.spiele()
        await self.beende(ziel)
        self.assertEqual((self.host.stufe, self.host.ziel), (RUECKBAU, partie.board_fen()))
        self.tisch.baue(chess.BaseBoard(partie.board_fen()))
        await self.ruhe()
        self.assertEqual((self.host.stufe, FairPlayLock.active()), (AUS, False))

    async def test_a_new_game_that_waited_for_the_pieces_hears_that_they_stand(self):
        """Asked for on the page, with the colour: PicoChess gives Black when the board reports the start."""
        await self._zur_partie_die_noch_nicht_steht(chess.Board(), None)
        self.assertEqual([(type(event), event.pos960) for event in self.fired], [(Event.NEW_GAME, 518)])

    async def test_a_new_game_that_waited_for_the_pieces_and_the_way_to_a_new_game(self):
        await self._zur_partie_die_noch_nicht_steht(chess.Board(), "neu")
        self.assertEqual([(type(event), event.pos960) for event in self.fired], [(Event.NEW_GAME, 518)])

    async def test_another_position_of_the_game_that_the_pieces_did_not_show_before(self):
        """A move taken back on the page: the game goes on where it was, and no clock starts by itself."""
        davor = "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR"
        await self._zur_partie_die_noch_nicht_steht(chess.Board(davor + " w KQkq - 0 2"), None)
        self.assertEqual(self.fired, [])

    async def test_a_new_game_whose_pieces_stood_before_the_lesson(self):
        """PicoChess has seen them there: nothing begins anew."""
        self.main.state.game = chess.Board()
        self.main.state.dgtmenu.dgt_fen = START
        self.tisch.steine = chess.BaseBoard()
        await self.spiele()
        await self.beende()
        self.assertEqual((self.host.stufe, self.host.ziel), (RUECKBAU, START))
        self.tisch.baue(chess.BaseBoard())
        await self.ruhe()
        self.assertEqual((self.host.stufe, self.fired), (AUS, []))

    async def test_pieces_that_differed_before_the_lesson_and_were_not_touched(self):
        """The board has said nothing since the trainer began: PicoChess knows all there is to know."""
        self.main.state.dgtmenu.dgt_fen = "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKB1R"  # the knight is in the hand
        await self.starte(aufgabe="P1-01")
        await self.beende("sofort")
        self.assertEqual((self.host.stufe, self.fired, self.shown_fens()), (AUS, [], []))

    async def test_what_the_board_said_in_an_earlier_lesson_does_not_count(self):
        await self.spiele()
        await self.beende("sofort")
        self.assertEqual(len(self.fired), 1)  # the pieces of the task: PicoChess has looked at them
        await self.starte(aufgabe="P1-01")
        await self.beende("sofort")
        self.assertEqual(len(self.fired), 1)  # and is not asked to look again at what it knows

    async def test_without_known_pieces_there_is_no_way_back_to_show(self):
        self.main.state.dgtmenu.dgt_fen = ""  # the board has never reported anything
        await self.starte(aufgabe="P1-04")
        self.assertIsNone(self.host.steine)
        await self.beende()
        self.assertEqual((self.host.stufe, self.fired), (AUS, []))

    async def test_the_game_is_not_set_up_from_the_other_side(self):
        """Only a new game may be set up from either side. A game under way has its side."""
        await self.spiele()
        await self.beende()
        self.tisch.baue(chess.BaseBoard(flip_board_fen(PARTIE)))
        await self.ruhe()
        self.assertEqual((self.host.stufe, self.fired), (RUECKBAU, []))
        self.tisch.baue(chess.BaseBoard(PARTIE))
        await self.ruhe()
        self.assertEqual((self.host.stufe, self.fired), (AUS, []))

    async def test_pieces_that_go_on_at_once_from_where_they_had_to_be(self):
        """The end waits for its turn. If the pieces have moved on by then, they are not back."""
        await self.spiele()
        await self.beende()
        self.tisch.baue(chess.BaseBoard(PARTIE))  # reached: the end is on its way
        self.assertEqual(self.host.stufe, RUECKBAU)
        self.tisch.nimm(chess.E4)  # and left again, before anything else could run
        await self.ruhe()
        self.assertEqual((self.host.stufe, self.fired), (RUECKBAU, []))
        self.tisch.setze(chess.E4, chess.Piece.from_symbol("P"))
        await self.ruhe()
        self.assertEqual((self.host.stufe, self.fired), (AUS, []))

    async def test_a_new_game_on_a_board_that_picochess_reads_turned_round(self):
        """PicoChess gets the report as the board has made it, not as the trainer has read it."""
        self.main.state.dgtmenu.flip = True
        self._wie_gemeldet = flip_board_fen
        await self.spiele()
        await self.beende("neu")
        self.tisch.baue(chess.BaseBoard(flip_board_fen(START)))  # as the trainer reads it; the board itself says START
        await self.ruhe()
        self.assertEqual((self.host.stufe, self.fired), (AUS, []))
        self.assertEqual(self.shown_fens(), [(START, True)])
        self.assertNotEqual(self.main.state.dgtmenu.get_dgt_fen(), START)  # or the display would skip it as known

    def shown_fens(self):
        return [(m.fen, m.raw) for m in self.shown if isinstance(m, Message.DGT_FEN)]

    async def test_a_new_game_set_up_from_the_other_side(self):
        await self.spiele()
        await self.beende("neu")
        gedreht = chess.BaseBoard(flip_board_fen(START))
        self.assertEqual(self.host.status()["rueckbau"]["text"], "Stell die Figuren für eine neue Partie auf.")
        self.tisch.baue(gedreht)
        await self.ruhe()
        self.assertEqual((self.host.stufe, self.fired), (AUS, []))
        # PicoChess gets the report of the board once more and turns the board itself
        erneut = [m for m in self.shown if isinstance(m, Message.DGT_FEN)]
        self.assertEqual([(m.fen, m.raw) for m in erneut], [(gedreht.board_fen(), True)])
        self.assertNotEqual(self.main.state.dgtmenu.get_dgt_fen(), START)  # or the display would skip it as known

    async def test_the_way_back_is_shown_from_the_side_the_player_sets_up(self):
        await self.spiele()
        await self.beende("neu")
        halb = "8/8/8/8/8/8/pppppppp/rnbkqbnr"  # Black's pieces where White's belong: the player sits on the other side
        self.tisch.steine = chess.BaseBoard(halb)
        self.tisch.melde()
        status = self.host.status()
        self.assertEqual((status["ansicht"]["count"], status["rueckbau"]["handgriffe"]), (16, 16))
        self.assertEqual((status["ansicht"]["board"], status["rueckbau"]["steine"]), (flip_board_fen(halb), flip_board_fen(halb)))
        self.assertEqual(status["rueckweg"]["neu"], 16)
        with unittest.mock.patch("trainer.host.plan", side_effect=AssertionError("calculated again")):
            for _ in range(3):  # the pages ask often: nothing is calculated twice for the same pieces
                self.assertIs(self.host.ansicht(), status["ansicht"])
                self.host.status()

    async def test_the_way_out_can_be_changed(self):
        await self.spiele()
        await self.beende()
        await self.beende("neu")
        self.assertEqual((self.host.stufe, self.host.ziel), (RUECKBAU, START))
        await self.beende("partie")
        self.assertEqual(self.host.ziel, PARTIE)
        await self.beende("sofort")
        self.assertEqual(self.host.stufe, AUS)
        self.assertEqual([type(event) for event in self.fired], [Event.FEN])

    async def test_another_lesson_instead_of_the_way_back(self):
        await self.spiele()
        await self.beende()
        await self.starte("P.2", "P2-03")
        self.assertEqual((self.host.stufe, self.called, self.fired), (LEKTION, [], []))
        await self.beende()
        self.assertEqual(self.host.ziel, PARTIE)  # the game is still the one from before the first lesson

    async def test_pieces_that_already_show_the_game(self):
        await self.starte(aufgabe="P1-04")
        await self.beende()
        self.assertEqual((self.host.stufe, self.fired), (AUS, []))

    async def test_wrong_ways_out(self):
        with self.assertRaises(Abgelehnt) as gefangen:
            await self.host.aktion({"aktion": "beenden"})
        self.assertEqual(gefangen.exception.grund, "aus")
        await self.spiele()
        with self.assertRaises(Abgelehnt) as gefangen:
            await self.host.aktion({"aktion": "beenden", "ziel": "weg"})
        self.assertEqual(gefangen.exception.grund, "ziel")
        self.assertEqual(self.host.stufe, LEKTION)

    async def test_a_lost_board_cannot_show_the_way_back(self):
        await self.spiele()
        await trainer_take_event(self.main, Event.BOARD_CONNECTION_LOST(last_board_message=0.0))
        await self.beende()
        self.assertEqual(self.host.stufe, AUS)

    async def test_actions_of_a_lesson_are_refused_on_the_way_back_and_afterwards(self):
        await self.spiele()
        await self.beende()
        for _ in range(2):
            with self.assertRaises(Abgelehnt) as gefangen:
                await self.host.aktion({"aktion": "tipp"})
            self.assertEqual(gefangen.exception.grund, "aus")
            await self.host.aktion({"aktion": "beenden", "ziel": "sofort"}) if self.host.on else None


class ZugKommtTest(Fall):
    """PicoChess needs most of a second to take a move, and its answer comes later still."""

    NACH_E4 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR"

    def setUp(self):
        super().setUp()
        self.main.state.legal_fens = compute_legal_fens(self.main.state.game)

    def gemeldet(self, steine, raw=True):
        """The board reports a position, the display notes it, and its event is on the way."""
        self.assertFalse(trainer_take_message(Message.DGT_FEN(fen=steine, raw=raw), self.display))
        self.main.state.dgtmenu.dgt_fen = steine

    async def abgelehnt(self):
        with self.assertRaises(Abgelehnt) as abgelehnt:
            await self.starte(aufgabe="P1-04")
        self.assertFalse(self.host.on)
        return abgelehnt.exception.grund

    async def test_no_lesson_begins_while_a_move_is_being_taken(self):
        self.gemeldet(self.NACH_E4)
        self.assertEqual(await self.abgelehnt(), "engine_rechnet")
        self.assertEqual(self.host.status()["sperre"]["text"], "Warte den Zug von PicoChess ab.")
        self.uhr.jetzt += 0.6  # the game has the move now, the answer is due
        self.main.state.game.push_san("e4")
        self.assertEqual(await self.abgelehnt(), "engine_rechnet")
        self.uhr.jetzt += 2.3
        self.assertEqual(await self.abgelehnt(), "engine_rechnet")
        # The engine never answered (it is paused, or it has failed): that is no reason for ever.
        self.uhr.jetzt += 0.2
        await self.starte(aufgabe="P1-04")
        self.assertTrue(self.host.on)

    async def test_the_same_position_again_is_no_new_move(self):
        self.gemeldet(self.NACH_E4)
        self.main.state.game.push_san("e4")
        self.uhr.jetzt += 2.9
        self.gemeldet(self.NACH_E4)  # some boards tell it again and again
        self.uhr.jetzt += 0.2
        await self.starte(aufgabe="P1-04")
        self.assertTrue(self.host.on)

    async def test_a_move_on_the_page_counts_as_well(self):
        self.main.state.game.push_san("e4")
        self.gemeldet(self.NACH_E4, raw=False)
        self.assertEqual(await self.abgelehnt(), "engine_rechnet")

    async def test_pieces_that_show_no_move_keep_nobody_out(self):
        self.gemeldet("8/8/8/8/8/8/8/R7")
        await self.starte(aufgabe="P1-04")
        self.assertTrue(self.host.on)

    async def test_the_player_is_to_move_and_the_pieces_show_the_game(self):
        self.main.state.game.push_san("e4")
        self.main.state.game.push_san("e5")
        self.gemeldet(self.main.state.game.board_fen())  # the move of PicoChess was just made on the board
        await self.starte(aufgabe="P1-04")
        self.assertTrue(self.host.on)

    async def test_nobody_answers_where_no_engine_plays(self):
        self.main.state.interaction_mode = Mode.ANALYSIS
        self.gemeldet(self.NACH_E4)
        await self.starte(aufgabe="P1-04")
        self.assertTrue(self.host.on)

    async def test_the_move_gets_into_the_game_after_the_lesson_has_begun(self):
        """The way back leads to the game as it rests, not as it was when somebody asked for the lesson."""
        self.main.state.interaction_mode = Mode.ANALYSIS  # nobody answers there, so nothing holds the lesson back
        self.gemeldet(self.NACH_E4)
        await self.starte(aufgabe="P1-04")
        self.assertEqual(self.host.status()["rueckweg"]["partie"], 1)
        self.main.state.game.push_san("e4")  # the main loop was still at it
        self.assertEqual(self.host.status()["rueckweg"]["partie"], 0)
        self.tisch.steine = chess.BaseBoard(self.NACH_E4)
        self.tisch.baue(self.host.sitzung.lauf.aufgabe.brett())
        await self.host.aktion({"aktion": "beenden"})
        await self.ruhe()
        self.assertEqual((self.host.stufe, self.host.ziel), (RUECKBAU, self.NACH_E4))
        self.assertEqual(self.host.status()["rueckbau"]["ziel"], self.NACH_E4)
        self.tisch.baue(chess.BaseBoard(START))  # where the game was before: not there yet
        await self.ruhe()
        self.assertEqual(self.host.stufe, RUECKBAU)
        self.tisch.baue(chess.BaseBoard(self.NACH_E4))
        await self.ruhe()
        # PicoChess has seen these pieces and made its move of them: there is nothing to tell it.
        self.assertEqual((self.host.stufe, self.fired), (AUS, []))

    async def test_a_clock_that_was_started_all_the_same_is_stopped(self):
        """That move starts the search for the answer, and with it the clock of the engine."""
        self.main.dgtboard = types.SimpleNamespace(is_connected=lambda: True, connected=True)
        gestoppt = []

        async def stop():
            gestoppt.append(self.main.state.time_control.running)
            await asyncio.sleep(0.03)  # the real one waits most of a second
            self.main.state.time_control.running = False

        self.main.stop_search_and_clock = stop
        with unittest.mock.patch("trainer.host.BRETT_TAKT", 0.01), unittest.mock.patch("trainer.host.time", time):
            await self.starte(aufgabe="P1-04")
            self.assertEqual(gestoppt, [False])  # when the lesson began
            await asyncio.sleep(0.05)
            self.assertEqual(gestoppt, [False])  # nothing runs, nothing is stopped
            self.main.state.time_control.running = True
            with self.assertLogs("trainer.host", "INFO"):
                await asyncio.sleep(0.08)
            self.assertEqual(gestoppt, [False, True])  # once, not at every look while it is being stopped
            laeuft = self.main.state.time_control.internal_running
            self.main.state.time_control.internal_running = lambda: 1 / 0
            with self.assertLogs("trainer.host", "ERROR"):
                await asyncio.sleep(0.03)
                self.main.state.time_control.internal_running = laeuft
            self.main.dgtboard.connected = False
            await asyncio.sleep(0.03)
            self.assertFalse(self.host.verbunden)  # the watch goes on
            await self.host.aktion({"aktion": "beenden", "ziel": "sofort"})


class AmBrettZuZweit(Players):
    """Two players whose board reports through the display, as the real one does."""

    def __init__(self, melde, **mehr):
        super().__init__(**mehr)
        self.melde = melde

    def show(self, placement):
        self.shown = placement
        self.feed.note(self.raw(placement))
        if self.settling is not None:
            self.settling.cancel()
        self.settling = self.loop.call_later(self.delay / SECOND, lambda: self.melde(self.raw(placement)))


class NachZweiSpielernTest(Fall):
    """A lesson after a game of two players beside the chess clock, whose pieces still stand."""

    gedreht = False

    def setUp(self):
        super().setUp()
        self.wohin = []
        self.zwei = AmBrettZuZweit(self.zeige, turned=self.gedreht)
        zweier = TwoPlayersHost(self.main, self.zwei.feed)
        zweier.table, self.zwei.table.host = self.zwei.table, zweier
        patcher = unittest.mock.patch("twoplayers.host._host", zweier)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.zweier = zweier

    def zeige(self, steine):
        """The first lines of ``DgtDisplay._process_message``: the two players, then the trainer, then PicoChess."""
        message = Message.DGT_FEN(fen=steine, raw=True)
        if two_players_take_message(message, self.display):
            self.wohin.append("zwei")
        elif trainer_take_message(message, self.display):
            self.wohin.append("trainer")
        else:
            self.wohin.append("picochess")
            self.main.state.dgtmenu.dgt_fen = steine

    def _melde(self, steine, jetzt):
        self.uhr.jetzt = jetzt
        self.zeige(self._wie_gemeldet(steine.board_fen()))

    def _wie_gemeldet(self, fen):
        return flip_board_fen(fen) if self.gedreht else fen

    async def partie_zu_zweit(self):
        self.zwei.begin()
        self.assertEqual(self.wohin, ["picochess"])  # the pieces set up, before their clock runs
        self.wohin.clear()
        self.zwei.play("e4", "e5", "Nf3")
        self.assertIs(self.zwei.table.stage, Stage.PLAYING)
        with self.assertRaises(Abgelehnt) as abgelehnt:
            await self.starte(aufgabe="P1-04")
        self.assertEqual(abgelehnt.exception.grund, "zu_zweit")
        self.zwei.table.set_result("1/2-1/2")
        while self.zweier._tasks:
            await asyncio.sleep(0)
        self.assertIs(self.zwei.table.stage, Stage.OVER)
        self.assertEqual(set(self.wohin), {"zwei"})  # PicoChess has seen none of it
        self.assertEqual(self.main.state.game.board_fen(), START)
        self.assertFalse(FairPlayLock.active())
        self.wohin.clear()
        self.uhr.jetzt += 60

    async def test_the_lesson_gets_the_pieces(self):
        await self.partie_zu_zweit()
        await self.starte(aufgabe="P1-04")
        self.assertIs(self.zwei.table.stage, Stage.OFF)
        self.assertEqual(self.host.steine, self._wie_gemeldet(PARTIE))  # as the board reports them from now on
        self.assertEqual(self.main.state.dgtmenu.dgt_fen, self.host.steine)
        self.tisch.steine = chess.BaseBoard(PARTIE)
        aufgabe = self.host.sitzung.lauf.aufgabe
        self.tisch.baue(aufgabe.brett())
        await self.ruhe()
        self.assertEqual(set(self.wohin), {"trainer"})
        if self.gedreht:  # the lesson does not know who sits where: it asks
            self.assertTrue(self.host.sitzung.fragt_gedreht)
            await self.host.aktion({"aktion": "gedreht", "wert": True})
        self.assertEqual(self.host.sitzung.lauf.zustand, ZIEHEN)
        self.assertEqual(self.fired, [])

    async def test_the_pieces_are_taken_the_way_round_that_picochess_reads_the_board(self):
        """What the trainer hears from now on is turned by the display's setting; what it takes over is too."""
        await self.partie_zu_zweit()
        self.main.state.dgtmenu.flip = True
        await self.starte(aufgabe="P1-04")
        self.assertEqual(self.host._roh, self._wie_gemeldet(PARTIE))
        self.assertEqual(self.host.steine, flip_board_fen(self._wie_gemeldet(PARTIE)))
        self.assertEqual(self.main.state.dgtmenu.dgt_fen, self.host.steine)

    async def test_picochess_looks_at_them_afterwards_though_nobody_touched_one(self):
        """The two players had kept them to themselves, and nobody else tells PicoChess now."""
        await self.partie_zu_zweit()
        await self.starte(aufgabe="P1-01")  # solved on the display
        self.assertEqual(self.host.status()["rueckweg"]["partie"], hand_moves(plan(chess.BaseBoard(self.host.steine), chess.BaseBoard())))
        await self.host.aktion({"aktion": "beenden", "ziel": "sofort"})
        await self.ruhe()
        self.assertEqual([(type(event), event.fen) for event in self.fired], [(Event.FEN, self._wie_gemeldet(PARTIE))])

    async def test_their_game_can_still_go_on(self):
        """They only paused; the lesson took nothing of their game away."""
        await self.partie_zu_zweit()
        gespielt = self.zwei.moves()
        await self.starte(aufgabe="P1-01")
        await self.host.aktion({"aktion": "beenden", "ziel": "sofort"})
        await self.ruhe()
        self.assertEqual((self.zwei.moves(), self.zwei.table.game.result), (gespielt, "1/2-1/2"))

    async def test_no_game_of_two_players_changes_nothing(self):
        await self.starte(aufgabe="P1-04")
        self.assertIs(self.zwei.table.stage, Stage.OFF)
        self.assertEqual((self.host.steine, self.host._roh), (START, None))


class NachZweiSpielernGedrehtTest(NachZweiSpielernTest):
    """The same with Black in front."""

    gedreht = True


class SeiteTest(Fall):
    async def test_the_state_of_a_lesson(self):
        status = self.host.status()
        self.assertEqual(status, {"nr": 0, "an": False, "stufe": "aus", "bereit": True, "ausgelassen": 0, "sperre": None})
        await self.starte(aufgabe="P1-04")
        status = self.host.status()
        self.assertEqual((status["an"], status["stufe"], status["zustand"]), (True, "lektion", "aufstellen"))
        self.assertEqual(status["aufgabe"]["id"], "P1-04")
        self.assertEqual(status["brett"], {"dabei": True, "verbunden": True, "gedreht": False, "steine": START, "soll": "8/8/8/8/8/8/8/R7"})
        self.assertIsNone(status["nicht_gespeichert"])
        self.assertEqual(status["rueckweg"], {"partie": 0, "neu": 0})
        self.assertLessEqual({"start", "beenden", "tipp", "loesung", "am_display"}, set(status["kann"]))
        self.assertIsNone(status["loesung"])
        self.assertNotIn("a1a8", json.dumps(status))
        self.assertGreater(status["nr"], 0)

    async def test_the_number_goes_up_with_every_change_and_wakes_who_waits(self):
        await self.starte(aufgabe="P1-04")
        nr = self.host.nr
        await asyncio.wait_for(self.host.warte(nr - 1), 1)  # old news: no waiting
        wartet = asyncio.ensure_future(self.host.warte(nr, 20))
        await asyncio.sleep(0.01)
        self.assertFalse(wartet.done())
        self.tisch.nimm(chess.A2)
        await asyncio.wait_for(wartet, 1)
        self.assertGreater(self.host.nr, nr)
        self.assertEqual(self.host._wartende, set())

    async def test_waiting_ends_by_itself(self):
        await asyncio.wait_for(self.host.warte(self.host.nr, 0.05), 1)
        self.assertEqual(self.host._wartende, set())

    async def test_only_so_many_pages_wait_at_a_time(self):
        with unittest.mock.patch("trainer.host.MAX_WARTENDE", 1):
            erste = asyncio.ensure_future(self.host.warte(self.host.nr, 20))
            await asyncio.sleep(0.01)
            began = time.monotonic()
            await asyncio.wait_for(self.host.warte(self.host.nr, 20), 3)  # no place: comes back, but not at once
            self.assertGreater(time.monotonic() - began, 0.5)
            self.assertEqual(len(self.host._wartende), 1)
            erste.cancel()
            await asyncio.gather(erste, return_exceptions=True)

    async def test_what_is_no_command_at_all(self):
        await self.starte()
        for name in (None, 5, ["zug"], {"zug": 1}, "", "weg"):
            with self.subTest(name), self.assertRaises(Abgelehnt) as gefangen:
                await self.host.aktion({"aktion": name})
            self.assertEqual(gefangen.exception.grund, "unbekannt")
        with self.assertRaises(Abgelehnt):
            await self.host.aktion({})

    async def test_who_gives_up_waiting_leaves_nothing_behind(self):
        wartet = asyncio.ensure_future(self.host.warte(self.host.nr, 20))
        await asyncio.sleep(0.01)
        self.assertEqual(len(self.host._wartende), 1)
        wartet.cancel()
        await asyncio.gather(wartet, return_exceptions=True)
        self.assertEqual(self.host._wartende, set())

    async def test_a_tap_meant_for_something_else_is_refused(self):
        await self.starte(aufgabe="P1-01")
        schritt = self.host.status()["schritt"]
        await self.host.aktion({"aktion": "tipp", "schritt": schritt})
        with self.assertRaises(Abgelehnt) as gefangen:
            await self.host.aktion({"aktion": "loesung", "schritt": schritt})
        self.assertEqual(gefangen.exception.grund, "veraltet")
        self.assertFalse(self.host.sitzung.lauf.zu_ende)
        await self.host.aktion({"aktion": "loesung", "schritt": self.host.status()["schritt"]})
        self.assertTrue(self.host.sitzung.lauf.zu_ende)
        await self.host.aktion({"aktion": "weiter"})  # without a step it counts as it comes
        self.assertEqual(self.host.sitzung.lauf.aufgabe.id, "P1-02")

    async def test_actions_without_a_lesson(self):
        for daten in ({"aktion": "tipp"}, {"aktion": "zug", "zug": "a1a8"}, {"aktion": None}, {}):
            with self.assertRaises(Abgelehnt) as gefangen:
                await self.host.aktion(daten)
            self.assertEqual(gefangen.exception.grund, "aus")
        await self.starte()
        for daten in ({"aktion": 7}, {"aktion": ["tipp"]}, {}):
            with self.assertRaises(Abgelehnt) as gefangen:
                await self.host.aktion(daten)
            self.assertEqual(gefangen.exception.grund, "unbekannt")

    async def test_the_search_for_help_runs_beside_the_loop(self):
        await self.starte(aufgabe="P1-10")
        await self.host.aktion({"aktion": "am_display"})
        aufgabe = self.host.sitzung.lauf.aufgabe
        erster = next(z for z in self.host.sitzung.lauf._lage.zuege() if z != aufgabe.zuege[0])
        await self.host.aktion({"aktion": "zug", "zug": erster.uci()})  # off the way of the lesson: only a search knows the next step
        gesucht = []
        real_thread, real_suche = asyncio.to_thread, ablauf._suche_schritt

        async def to_thread(job, *args):
            gesucht.append("thread")
            return await real_thread(job, *args)

        def suche(*args):
            gesucht.append(threading.current_thread() is threading.main_thread())
            return real_suche(*args)

        with unittest.mock.patch("trainer.host.asyncio.to_thread", to_thread), unittest.mock.patch("trainer.ablauf._suche_schritt", suche):
            self.host.status()  # asking what can be done never searches
            self.assertEqual(gesucht, [])
            await self.host.aktion({"aktion": "tipp"})
            await self.host.aktion({"aktion": "tipp"})
            self.host.status()
        self.assertEqual(gesucht, ["thread", False])  # one search, and not in the loop
        self.assertEqual(self.host.status()["tipp"]["stufe"], "feld")

    async def test_the_lessons_for_a_page(self):
        liste = self.host.uebersicht("kinder")
        self.assertEqual([eine["id"] for eine in liste], ["P.1", "P.2", "P.3", "P.4", "P.5"])
        self.assertEqual(sum(len(eine["aufgaben"]) for eine in liste), 58)  # one is kept in reserve
        self.assertEqual(sum(aufgabe["am_brett"] for eine in liste for aufgabe in eine["aufgaben"]), 32)
        self.assertTrue(liste[0]["einleitung"].startswith("Der Turm fährt"))
        self.host.lektionen = None
        self.assertEqual(self.host.uebersicht(), [])

    async def test_the_board_view_of_the_main_page(self):
        hilfe = BoardHelp(self.main)
        self.main.shared["board-hints"] = "off"
        await self.starte(aufgabe="P1-04")
        bild = hilfe._picture()
        self.assertIs(bild, trainer_picture(self.main))
        self.assertIs(bild, hilfe._picture())  # the same while nothing changes: the pages are told once
        self.assertEqual((bild["stay"], bild["wait"], bild["count"], bild["blink"]), (True, 0, 31, False))
        self.assertEqual(bild["board"], START)
        self.main.shared["board-hints"] = "blink"
        self.assertTrue(hilfe._picture()["blink"])
        self.tisch.baue(self.host.sitzung.lauf.aufgabe.brett())
        bild = hilfe._picture()
        self.assertEqual((bild["marks"], bild["stay"], bild["board"]), ([], True, "8/8/8/8/8/8/8/R7"))
        self.tisch.nimm(chess.A1)  # a piece in the hand is no mistake
        self.assertEqual(hilfe._picture()["marks"], [])
        self.tisch.setze(chess.B2, chess.Piece(chess.ROOK, chess.WHITE))
        self.assertEqual(hilfe._picture()["marks"], [])  # not judged yet
        self.tisch.warte(1)
        bild = hilfe._picture()
        self.assertEqual((self.host.sitzung.lauf.zustand, bild["wait"], bild["count"]), (ZURUECK, 0, 1))
        self.assertEqual(bild["arrows"], [["b2", "a1"]])
        self.tisch.versetze(chess.B2, chess.A1)
        self.tisch.setze(chess.H1, chess.Piece(chess.KNIGHT, chess.WHITE))  # something that is no move
        self.tisch.warte(1)
        bild = hilfe._picture()
        self.assertEqual((bild["wait"], bild["count"]), (FALSCH_NACH, 1))
        await self.host.aktion({"aktion": "am_display"})
        self.assertIsNone(hilfe._picture())
        await self.host.aktion({"aktion": "beenden", "ziel": "sofort"})
        self.assertIsNone(trainer_picture(self.main))

    async def test_an_update_waits_while_somebody_practises(self):
        self.assertFalse(trainer_in_use(self.main.shared))
        self.assertFalse(trainer_in_use(None))
        await self.starte()
        self.assertTrue(trainer_in_use(self.main.shared))
        self.main.lichess_online = lambda: False
        self.main.state.game_declared = True  # no game of PicoChess is running
        self.assertTrue(game_running(self.main))
        self.uhr.jetzt += VERLASSEN_NACH - 1
        self.assertTrue(self.host.in_use())
        self.uhr.jetzt += 2
        self.assertFalse(self.host.in_use())  # a lesson left behind
        self.assertFalse(game_running(self.main))
        await self.host.aktion({"aktion": "tipp"})
        self.assertTrue(self.host.in_use())
        self.uhr.jetzt += VERLASSEN_NACH + 1
        self.tisch.nimm(chess.A2)  # a piece counts too
        self.assertTrue(self.host.in_use())
        await self.host.aktion({"aktion": "beenden", "ziel": "sofort"})
        self.assertFalse(self.host.in_use())  # over is over, however short ago


class SpielerTest(Fall):
    def setUp(self):
        super().setUp()
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        self.ordner = Path(ordner.name) / "spieler"
        self.host.spieler_ordner = self.ordner

    def anlegen(self, name="Ada", altersstufe="kinder"):
        verzeichnis = Spielerverzeichnis(self.ordner)
        verzeichnis.oeffne()
        return verzeichnis.anlegen(name, altersstufe=altersstufe).kennung

    async def loese(self):
        await self.host.aktion({"aktion": "am_display"})
        await self.host.aktion({"aktion": "zug", "zug": "a1b2"})
        await self.host.aktion({"aktion": "zug", "zug": "a1a8"})
        await self.host.aktion({"aktion": "zug", "zug": "a8h8"})
        await self.ruhe()
        for _ in range(50):
            if self.host._arbeit.empty():
                break
            await asyncio.sleep(0.01)
        await asyncio.sleep(0.05)

    async def test_a_guest_leaves_no_trace(self):
        await self.starte(aufgabe="P1-04")
        await self.loese()
        self.assertFalse(self.ordner.exists())
        self.assertIsNone(self.host._verzeichnis)
        self.assertFalse(self.host.status()["nicht_gespeichert"])

    async def test_the_progress_of_a_player_is_written_at_once(self):
        kennung = self.anlegen()
        await self.starte(aufgabe="P1-04", spieler=kennung)
        status = self.host.status()
        self.assertEqual(status["spieler"], {"kennung": kennung, "name": "Ada"})
        self.assertTrue(status["lektion"]["einleitung"].startswith("Der Turm fährt"))  # the wording for a child
        await self.loese()
        frisch = Spielerverzeichnis(self.ordner)
        frisch.oeffne()
        stand = frisch.lies(kennung).aufgaben["P1-04"]
        self.assertEqual((stand.geloest, stand.versuche), (True, 1))
        self.assertEqual((stand.verlauf[0].ergebnis, stand.verlauf[0].tippstufe, stand.verlauf[0].fehler), ("richtig", 0, 1))
        self.assertEqual(frisch.lies(kennung).zuletzt.aufgabe, "P1-04")
        self.assertFalse(self.host.status()["nicht_gespeichert"])

    async def test_the_age_named_at_the_start_counts_more(self):
        kennung = self.anlegen()
        await self.starte(aufgabe="P1-04", spieler=kennung, altersstufe="erwachsene")
        self.assertTrue(self.host.status()["lektion"]["einleitung"].startswith("Der Turm zieht"))

    async def test_nobody_by_that_name(self):
        self.anlegen()
        for spieler in ("00000000", "../../etc", "", "x" * 300):
            with self.subTest(spieler):
                if spieler == "":
                    continue  # nobody named: the guest
                with self.assertRaises(Abgelehnt) as gefangen:
                    await self.host.aktion({"aktion": "start", "lektion": "P.1", "spieler": spieler})
                self.assertEqual(gefangen.exception.grund, "kein_spieler")
                self.assertFalse(self.host.on)

    async def test_a_folder_that_cannot_be_used(self):
        self.ordner.parent.joinpath("spieler").write_text("a file, no folder")
        with self.assertRaises(Abgelehnt) as gefangen:
            await self.host.aktion({"aktion": "start", "lektion": "P.1", "spieler": "0000abcd"})
        self.assertEqual(gefangen.exception.grund, "kein_spieler")

    async def test_the_player_is_told_when_nothing_is_saved(self):
        kennung = self.anlegen()
        await self.starte(aufgabe="P1-04", spieler=kennung)
        with unittest.mock.patch.object(Spielerverzeichnis, "_schreibe", return_value=False):
            await self.loese()
        self.assertEqual(self.host.status()["nicht_gespeichert"], "Dein Lernstand wird gerade nicht gespeichert.")
        await self.host.aktion({"aktion": "nochmal"})
        await self.loese()  # the next save writes both
        self.assertFalse(self.host.status()["nicht_gespeichert"])
        frisch = Spielerverzeichnis(self.ordner)
        frisch.oeffne()
        self.assertEqual(frisch.lies(kennung).aufgaben["P1-04"].versuche, 2)

    async def test_names_and_results_stay_out_of_the_log(self):
        kennung = self.anlegen("Grace")
        with self.assertLogs("trainer.host", "INFO") as log:
            await self.starte(aufgabe="P1-04", spieler=kennung)
            await self.loese()
            await self.host.aktion({"aktion": "beenden"})
        alles = "\n".join(log.output)
        for wort in ("Grace", kennung, "richtig", "P1-04"):
            self.assertNotIn(wort, alles)

    async def test_who_stops_is_closed(self):
        kennung = self.anlegen()
        await self.starte(aufgabe="P1-04", spieler=kennung)
        self.assertIn(kennung, self.host._verzeichnis._offen)
        await self.host.aktion({"aktion": "beenden"})
        await self.ruhe()
        await asyncio.sleep(0.05)
        self.assertNotIn(kennung, self.host._verzeichnis._offen)

    async def test_who_makes_room_for_another_player_is_closed(self):
        ada, bob = self.anlegen("Ada"), self.anlegen("Bob")
        await self.starte(aufgabe="P1-04", spieler=ada)
        await self.starte(aufgabe="P1-04", spieler=bob)
        await asyncio.sleep(0.05)
        self.assertEqual(set(self.host._verzeichnis._offen), {bob})
        self.assertEqual(self.host.status()["spieler"]["name"], "Bob")
        await self.starte(aufgabe="P1-05", spieler=bob)  # the same player goes on: nothing is closed
        await asyncio.sleep(0.05)
        self.assertEqual(set(self.host._verzeichnis._offen), {bob})

    async def test_a_result_of_the_player_before_says_nothing_about_this_one(self):
        ada = self.anlegen("Ada")
        await self.starte(aufgabe="P1-04", spieler=ada)
        await self.host._verbuche("somebody else", "P.1", "P1-04", "richtig", 0, 0)  # cannot be noted: nobody by that name
        self.assertFalse(self.host.nicht_gespeichert)
        await self.host._verbuche(ada, "P.1", "no task", "nothing", 0, 0)
        self.assertTrue(self.host.nicht_gespeichert)

    async def test_a_start_that_is_refused_keeps_nobody_open(self):
        kennung = self.anlegen()
        real = self.host.warum_nicht
        antworten = iter([None, "lichess"])
        self.host.warum_nicht = lambda: next(antworten)  # Lichess was switched on while the player was read
        with self.assertRaises(Abgelehnt):
            await self.host.aktion({"aktion": "start", "lektion": "P.1", "spieler": kennung})
        self.host.warum_nicht = real
        await self.ruhe()
        await asyncio.sleep(0.05)
        self.assertNotIn(kennung, self.host._verzeichnis._offen)


class SpielerSeiteTest(Fall):
    """What the page of the trainer asks about the players, and the bin that is emptied by itself."""

    def setUp(self):
        super().setUp()
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        self.ordner = Path(ordner.name) / "spieler"
        self.host.spieler_ordner = self.ordner
        self.clients = []
        patcher = unittest.mock.patch("server.EventHandler.write_to_clients", self.clients.append)
        patcher.start()
        self.addCleanup(patcher.stop)

    async def liste(self):
        await self.host.verzeichnis()
        return await self.host.spielerliste()

    async def anlegen(self, name="Ada", **mehr):
        await self.host.spieler_aktion({"aktion": "anlegen", "name": name, **mehr})
        return next(einer["kennung"] for einer in (await self.liste())["spieler"] if einer["name"] == name)

    async def test_the_players_are_read_in_the_background(self):
        self.assertEqual(await self.host.spielerliste(), {"bereit": False})
        for _ in range(200):
            liste = await self.host.spielerliste()
            if liste["bereit"]:
                break
            await asyncio.sleep(0.01)
        self.assertEqual((liste["spieler"], liste["papierkorb"], liste["grenze"]), ([], [], 256))
        self.assertTrue(liste["frei"])

    async def test_the_limit_of_the_settings_is_used(self):
        self.host.grenze = 1
        await self.anlegen()
        with self.assertRaises(SpielerFehler) as gefangen:
            await self.host.spieler_aktion({"aktion": "anlegen", "name": "Bob"})
        self.assertEqual(gefangen.exception.art, "voll")

    async def test_a_player_is_made_changed_deleted_and_brought_back(self):
        kennung = await self.anlegen(altersstufe="kinder")
        einer = (await self.liste())["spieler"][0]
        self.assertEqual((einer["name"], einer["altersstufe"]), ("Ada", "kinder"))
        bild = (await self.liste())["frei"][0]
        await self.host.spieler_aktion({"aktion": "aendern", "kennung": kennung, "name": "Eva", "bild": bild})
        einer = (await self.liste())["spieler"][0]
        self.assertEqual((einer["name"], einer["bild"], einer["altersstufe"]), ("Eva", bild, "kinder"))
        await self.host.spieler_aktion({"aktion": "loeschen", "kennung": kennung})
        liste = await self.liste()
        self.assertEqual((liste["spieler"], [weg["name"] for weg in liste["papierkorb"]]), ([], ["Eva"]))
        await self.host.spieler_aktion({"aktion": "wiederherstellen", "kennung": kennung})
        self.assertEqual([da["name"] for da in (await self.liste())["spieler"]], ["Eva"])
        await self.host.spieler_aktion({"aktion": "loeschen", "kennung": kennung})
        await self.host.spieler_aktion({"aktion": "papierkorb_leeren"})
        self.assertEqual((await self.liste())["papierkorb"], [])

    async def test_nothing_of_a_player_is_left_after_deleting_at_once(self):
        kennung = await self.anlegen()
        await self.host.spieler_aktion({"aktion": "loeschen", "kennung": kennung, "sofort": True})
        liste = await self.liste()
        self.assertEqual((liste["spieler"], liste["papierkorb"]), ([], []))
        self.assertEqual([datei for datei in self.ordner.rglob("*") if datei.is_file()], [])

    async def test_what_cannot_be_done_with_a_player(self):
        await self.anlegen()
        for daten, art in (
            ({"aktion": "anlegen", "name": ""}, "name"),
            ({"aktion": "anlegen", "name": 7}, "name"),
            ({"aktion": "anlegen", "name": "Bob", "altersstufe": ["x"]}, "wert"),
            ({"aktion": "anlegen", "name": "Bob", "bild": "rot"}, "wert"),
            ({"aktion": "anlegen", "name": "Bob", "bild": {"symbol": [1]}}, "wert"),
            ({"aktion": "aendern", "kennung": None}, "unbekannt"),
            ({"aktion": "aendern", "kennung": "../../etc", "name": "Bob"}, "unbekannt"),
            ({"aktion": "loeschen", "kennung": "00000000"}, "unbekannt"),
            ({"aktion": "formatieren"}, "unbekannt_befehl"),
            ({}, "unbekannt_befehl"),
        ):
            with self.subTest(daten=daten):
                with self.assertRaises((SpielerFehler, StandFehler)) as gefangen:
                    await self.host.spieler_aktion(daten)
                if isinstance(gefangen.exception, SpielerFehler):
                    self.assertEqual(gefangen.exception.art, art)
        self.assertEqual([da["name"] for da in (await self.liste())["spieler"]], ["Ada"])

    async def test_who_is_practising_cannot_be_deleted(self):
        kennung = await self.anlegen()
        await self.starte(aufgabe="P1-04", spieler=kennung)
        with self.assertRaises(SpielerFehler) as gefangen:
            await self.host.spieler_aktion({"aktion": "loeschen", "kennung": kennung})
        self.assertEqual(gefangen.exception.art, "uebt")
        await self.host.aktion({"aktion": "beenden", "ziel": "sofort"})
        await self.host.spieler_aktion({"aktion": "loeschen", "kennung": kennung})
        self.assertEqual((await self.liste())["spieler"], [])

    async def test_a_deleted_player_can_sign_in_no_more(self):
        self.host.konten = konten = unittest.mock.AsyncMock()
        verwalter = True

        async def loesche(kennung, auftrag):
            if not verwalter:
                await asyncio.to_thread(auftrag)
            return not verwalter

        async def fuege_hinzu(besucher, name, von, passwort, adresse, auftrag):
            await asyncio.to_thread(auftrag)

        konten.delete, konten.add = loesche, fuege_hinzu
        kennung = await self.anlegen()
        with self.assertRaises(SpielerFehler) as gefangen:
            await self.host.spieler_aktion({"aktion": "loeschen", "kennung": kennung})
        self.assertEqual((gefangen.exception.art, len((await self.liste())["spieler"])), ("verwalter", 1))
        konten.went.assert_not_called()
        verwalter = False
        konten.went.side_effect = OSError("the disk is full")  # the player is gone all the same
        await self.host.spieler_aktion({"aktion": "loeschen", "kennung": kennung})
        await self.host.spieler_aktion({"aktion": "papierkorb_leeren"})
        andere = await self.anlegen("Bob")
        await self.host.spieler_aktion({"aktion": "loeschen", "kennung": andere, "sofort": True})
        self.assertEqual([ruf.args for ruf in konten.went.call_args_list], [(kennung, False), (kennung, True), (andere, True)])
        konten.went.reset_mock()
        with unittest.mock.patch.object(await self.host.verzeichnis(), "raeume_papierkorb", return_value=[kennung]):
            with unittest.mock.patch("trainer.host.uhr_gestellt", unittest.mock.AsyncMock(return_value=True)):
                await self.host.raeume()
        konten.went.assert_called_once_with(kennung, True)

    async def test_nobody_takes_the_name_of_another_player(self):
        ada, bob = await self.anlegen("Ada"), await self.anlegen("Jürgen  B")
        for name in ("Ada", "ada", " ADA ", "\uff21da"):
            with self.assertRaises(SpielerFehler) as gefangen:
                await self.host.spieler_aktion({"aktion": "aendern", "kennung": bob, "name": name}, bob)
            self.assertEqual(gefangen.exception.art, "name_vergeben", name)
        with self.assertRaises(SpielerFehler) as gefangen:
            await self.host.spieler_aktion({"aktion": "aendern", "kennung": ada, "name": "Ju\u0308rgen B"}, ada)
        self.assertEqual(gefangen.exception.art, "name_vergeben")
        for name in ("jürgen B", "Eva", None):  # the own one, a free one, and only another age
            await self.host.spieler_aktion({"aktion": "aendern", "kennung": bob, "name": name, "altersstufe": "kinder"}, bob)
        for name, art in ((7, "name"), ("", "name")):
            with self.assertRaises(SpielerFehler) as gefangen:
                await self.host.spieler_aktion({"aktion": "aendern", "kennung": bob, "name": name}, bob)
            self.assertEqual(gefangen.exception.art, art)
        await self.host.spieler_aktion({"aktion": "aendern", "kennung": bob, "name": "Ada"})  # an administrator may
        await self.host.spieler_aktion({"aktion": "aendern", "kennung": bob, "name": "Ada", "altersstufe": "kinder"}, bob)
        self.assertEqual([einer["name"] for einer in (await self.liste())["spieler"]], ["Ada", "Ada"])

    async def test_a_limited_device_adds_nobody_while_no_accounts_decide(self):
        """Who may add players is for the accounts to say. Without them a device of one player may not, as before."""
        ada = await self.anlegen("Ada")
        self.assertIsNone(self.host.konten)
        with self.assertRaises(SpielerFehler) as gefangen:
            await self.host.spieler_aktion({"aktion": "anlegen", "name": "Eva"}, ada)
        self.assertEqual(gefangen.exception.art, "nur_eigener")
        self.assertEqual([einer["name"] for einer in (await self.liste())["spieler"]], ["Ada"])
        await self.host.spieler_aktion({"aktion": "anlegen", "name": "Eva"})  # the computer itself, an administrator
        self.assertEqual([einer["name"] for einer in (await self.liste())["spieler"]], ["Ada", "Eva"])

    async def test_of_two_who_want_a_name_only_one_gets_it(self):
        ada, bob = await self.anlegen("Ada"), await self.anlegen("Bob")
        antworten = await asyncio.gather(
            *(self.host.spieler_aktion({"aktion": "aendern", "kennung": wer, "name": "Eva"}, wer) for wer in (ada, bob)),
            return_exceptions=True,
        )
        self.assertEqual([getattr(antwort, "art", None) for antwort in antworten], [None, "name_vergeben"])

    async def test_a_device_of_one_player(self):
        ada, bob = await self.anlegen("Ada"), await self.anlegen("Bob")
        start = {"aktion": "start", "lektion": "P.1", "aufgabe": "P1-04"}
        for spieler in ({"spieler": bob}, {}, {"spieler": "gast"}):
            with self.assertRaises(Abgelehnt) as gefangen:
                await self.host.aktion({**start, **spieler}, ada)
            self.assertEqual(gefangen.exception.grund, "kein_spieler")
        self.assertNotIn("besetzt", str(self.host.status(ada)))
        await self.host.aktion({**start, "spieler": ada}, ada)
        self.assertEqual(self.host.status(ada), self.host.status())
        fremd = self.host.status(bob)  # nothing of the lesson, and not who practises
        self.assertEqual((fremd["an"], fremd["sperre"]["grund"], fremd["nr"]), (False, "besetzt", self.host.nr))
        self.assertNotIn("Ada", str(fremd))
        for aktion in ({"aktion": "beenden", "ziel": "sofort"}, {"aktion": "tipp"}, {**start, "spieler": bob}):
            with self.assertRaises(Abgelehnt) as gefangen:
                await self.host.aktion(aktion, bob)
            self.assertEqual(gefangen.exception.grund, "besetzt")
        self.assertTrue(self.host.on)
        await self.host.aktion({"aktion": "beenden", "ziel": "sofort"}, ada)
        await self.host.aktion(start)  # a guest on the display
        self.assertEqual(self.host.status(ada)["sperre"]["grund"], "besetzt")

    async def test_the_progress_names_the_solved_tasks(self):
        kennung = await self.anlegen()
        self.assertEqual(await self.host.lernstand(kennung), {"geloest": [], "zuletzt": None})
        verzeichnis = await self.host.verzeichnis()
        self.assertNotIn(kennung, verzeichnis._offen)  # only looked at
        await self.host._verbuche(kennung, "P.1", "P1-04", "richtig", 0, 0)
        stand = await self.host.lernstand(kennung)
        self.assertEqual(stand["geloest"], ["P1-04"])
        self.assertEqual(stand["zuletzt"], {"lektion": "P.1", "aufgabe": "P1-04"})
        with self.assertRaises(SpielerFehler):
            await self.host.lernstand("00000000")

    async def test_the_bin_waits_for_a_set_clock(self):
        kennung = await self.anlegen()
        await self.host.spieler_aktion({"aktion": "loeschen", "kennung": kennung})
        verzeichnis = await self.host.verzeichnis()
        with unittest.mock.patch.object(verzeichnis, "raeume_papierkorb", return_value=[]) as raeumen:
            with unittest.mock.patch("trainer.host.uhr_gestellt", unittest.mock.AsyncMock(return_value=False)):
                await self.host.raeume()
            raeumen.assert_not_called()
            with unittest.mock.patch("trainer.host.uhr_gestellt", unittest.mock.AsyncMock(return_value=True)):
                await self.host.raeume()
                await self.host.raeume()  # once a day
            raeumen.assert_called_once()

    async def test_nothing_gets_out_of_the_care_for_the_bin(self):
        laeufe = []

        async def raeume():
            laeufe.append(1)
            raise RuntimeError("broken")

        self.host.raeume = raeume
        with unittest.mock.patch("trainer.host.PFLEGE_NACH", 0.0), unittest.mock.patch("trainer.host.PFLEGE_TAKT", 0.0):
            with self.assertLogs("trainer.host", "ERROR"):
                task = asyncio.create_task(self.host.pflege())
                for _ in range(300):
                    if len(laeufe) >= 2:
                        break
                    await asyncio.sleep(0.01)
        self.assertFalse(task.done())
        task.cancel()
        self.assertGreaterEqual(len(laeufe), 2)

    async def test_the_pages_hear_that_the_trainer_has_the_board(self):
        await self.starte(aufgabe="P1-04")
        self.assertEqual(self.main.shared["system_info"]["trainer"], {"enabled": True})
        await self.host.aktion({"aktion": "am_display"})
        await self.host.aktion({"aktion": "beenden", "ziel": "sofort"})
        await self.ruhe()
        self.assertEqual(self.main.shared["system_info"]["trainer"], {"enabled": False})
        self.assertEqual(
            [client["msg"]["trainer"]["enabled"] for client in self.clients if client["event"] == "SystemInfo"],
            [True, False],
        )

    async def test_a_folder_that_cannot_be_used_is_said_and_tried_again_only_now_and_then(self):
        self.ordner.write_text("in the way", encoding="utf-8")  # a file where the folder should be
        with self.assertLogs("trainer.host", "WARNING"):
            self.assertEqual(await self.host.spielerliste(), {"bereit": False})
            for _ in range(200):
                liste = await self.host.spielerliste()
                if liste["bereit"]:
                    break
                await asyncio.sleep(0.01)
        self.assertEqual((liste["spieler"], liste["papierkorb"], liste["frei"]), ([], [], []))
        self.assertTrue(liste["fehler"])
        with unittest.mock.patch.object(self.host, "_do") as starten:
            await self.host.spielerliste()
        starten.assert_not_called()
        self.ordner.unlink()
        with unittest.mock.patch("trainer.host.NEUER_VERSUCH", 0.0):
            for _ in range(200):
                liste = await self.host.spielerliste()
                if "fehler" not in liste and liste["bereit"]:
                    break
                await asyncio.sleep(0.01)
        self.assertEqual(liste["spieler"], [])
        self.assertNotIn("fehler", liste)

    async def test_the_bin_takes_the_date_after_the_clock_was_asked(self):
        verzeichnis = await self.host.verzeichnis()
        tage = [datetime.date(2030, 1, 1), datetime.date(2026, 1, 1)]  # before and after the clock is set

        class Datum(datetime.date):
            @classmethod
            def today(cls):
                return tage[0]

        async def gestellt():
            tage.pop(0)
            return True

        with unittest.mock.patch.object(verzeichnis, "raeume_papierkorb", return_value=[]) as raeumen:
            with unittest.mock.patch("trainer.host.datetime.date", Datum), unittest.mock.patch("trainer.host.uhr_gestellt", gestellt):
                await self.host.raeume()
        raeumen.assert_called_once_with(datetime.date(2026, 1, 1))


class UhrGestelltTest(unittest.IsolatedAsyncioTestCase):
    async def antwort(self, befehl):
        echt = asyncio.create_subprocess_exec

        async def statt(*args, **kwargs):
            self.assertEqual(args[0], "timedatectl")
            return await echt(*befehl, **kwargs)

        with unittest.mock.patch("trainer.host.asyncio.create_subprocess_exec", statt):
            return await uhr_gestellt()

    async def test_only_yes_counts(self):
        self.assertTrue(await self.antwort(["echo", "yes"]))
        self.assertFalse(await self.antwort(["echo", "no"]))
        self.assertFalse(await self.antwort(["false"]))

    async def test_a_computer_that_does_not_answer(self):
        with unittest.mock.patch("trainer.host.UHR_FRIST", 0.05):
            self.assertFalse(await self.antwort(["sleep", "30"]))

    async def test_a_computer_without_that_program(self):
        fehlt = unittest.mock.AsyncMock(side_effect=FileNotFoundError())
        with unittest.mock.patch("trainer.host.asyncio.create_subprocess_exec", fehlt):
            self.assertFalse(await uhr_gestellt())


class GrenzeTest(unittest.TestCase):
    def test_the_setting_for_the_limit(self):
        for wert, grenze in (("256", 256), ("10", 10), ("0", 1), ("99999", 1024), ("viele", 256), (None, 256)):
            self.assertEqual(_player_limit(wert), grenze, wert)


class InstallTest(unittest.IsolatedAsyncioTestCase):
    async def test_the_lessons_are_read_in_the_background(self):
        self.addCleanup(gate.set_host, None)
        main = types.SimpleNamespace(shared={}, non_main_tasks=set(), state=None)
        host = install(main)
        self.assertIs(main.shared["trainer"], host)
        # a page that was open before PicoChess started again hears at once that the board is free
        self.assertEqual(main.shared["system_info"]["trainer"], {"enabled": False})
        self.assertIsNone(host.lektionen)
        self.assertEqual(host.warum_nicht(), "liest")
        self.assertFalse(trainer_on(main))
        (task,) = main.non_main_tasks
        nr = host.nr
        await task
        self.assertEqual([eine.id for eine in host.lektionen], ["P.1", "P.2", "P.3", "P.4", "P.5"])
        self.assertEqual(host.ausgelassen, 0)
        self.assertGreater(host.nr, nr)

    async def test_a_broken_lesson_file_is_left_out_and_named_in_the_log(self):
        with tempfile.TemporaryDirectory() as ordner:
            for name in os.listdir(ROOT / "lektionen"):
                if name.endswith(".json"):
                    Path(ordner, name).write_bytes((ROOT / "lektionen" / name).read_bytes())
            Path(ordner, "kaputt.json").write_text("{")
            host = TrainerHost(types.SimpleNamespace(shared={}), ordner)
            with self.assertLogs("trainer.host", "WARNING") as log:
                await host.lies_lektionen()
            self.assertEqual((len(host.lektionen), host.ausgelassen), (5, 1))
            self.assertEqual(len([zeile for zeile in log.output if "left out" in zeile and "WARNING" in zeile]), 1)


class WebTest(tornado.testing.AsyncHTTPTestCase):
    def setUp(self):
        german = unittest.mock.patch("trainer.web.appliance.ini_setting", return_value="de")
        german.start()
        self.addCleanup(german.stop)
        super().setUp()

    def get_app(self):
        self.erlaubt, self.fremd = True, False
        self.main = types.SimpleNamespace(shared={})
        self.host = unittest.mock.MagicMock()
        self.host.status.return_value = {"nr": 3, "an": False, "text": "<b>fett</b>"}
        self.host.lektionen = lektionen()
        self.host.ausgelassen = 0
        self.host.uebersicht.return_value = [{"id": "P.1"}]
        self.host.nr = 3

        async def warte(nr):
            self.gewartet.append(nr)

        async def aktion(daten, nur=None):
            self.aktionen.append(daten)
            self.nur_gefragt.append(nur)
            if daten.get("aktion") == "nein":
                raise Abgelehnt("jetzt_nicht")

        self.gewartet, self.aktionen, self.nur_gefragt = [], [], []
        self.nur = None
        self.host.warte = warte
        self.host.aktion = aktion
        self.shared = {"trainer": self.host}

        def allowed(handler, realm):
            if not self.erlaubt:
                handler.set_status(401)
                handler.finish("Authentication required")
            return self.erlaubt

        return tornado.web.Application(
            handlers(tornado.web.RequestHandler, self.shared, allowed, lambda request: self.fremd, lambda handler: self.nur)
        )

    def json(self, antwort):
        self.assertEqual(antwort.headers["Content-Type"], "application/json; charset=UTF-8")
        self.assertEqual(antwort.headers["Cache-Control"], "no-store")
        return json.loads(antwort.body)

    def test_the_state(self):
        antwort = self.fetch("/trainer/status")
        self.assertEqual(self.json(antwort), {"nr": 3, "an": False, "text": "<b>fett</b>"})
        self.assertNotIn(b"<", antwort.body)  # also inside a script of a page it ends nothing
        self.assertEqual(self.gewartet, [])

    def test_the_state_waits_for_news(self):
        self.fetch("/trainer/status?nr=3")
        self.fetch("/trainer/status?nr=x")
        self.assertEqual(self.gewartet, [3])

    def test_the_lessons(self):
        antwort = self.fetch("/trainer/lektionen?altersstufe=kinder")
        self.assertEqual(self.json(antwort), {"bereit": True, "ausgelassen": 0, "lektionen": [{"id": "P.1"}]})
        self.host.uebersicht.assert_called_with("kinder")
        self.fetch("/trainer/lektionen?altersstufe=<script>")
        self.host.uebersicht.assert_called_with(None)

    def test_an_action(self):
        antwort = self.fetch("/trainer/action", method="POST", body=json.dumps({"aktion": "tipp", "schritt": 4}))
        self.assertEqual(antwort.code, 200)
        self.assertEqual(self.json(antwort), {"grund": "", "text": "", "status": self.host.status.return_value})
        self.assertEqual(self.aktionen, [{"aktion": "tipp", "schritt": 4}])

    def test_what_cannot_be_done_is_said_in_words(self):
        antwort = self.fetch("/trainer/action", method="POST", body=json.dumps({"aktion": "nein"}))
        self.assertEqual(antwort.code, 409)
        daten = self.json(antwort)
        self.assertEqual((daten["grund"], daten["text"]), ("jetzt_nicht", "Das geht gerade nicht."))
        self.assertEqual(daten["status"], self.host.status.return_value)

    def test_what_is_no_action(self):
        for body in ("", "{", "[1]", '"tipp"', "7", "null", json.dumps({"aktion": "x" * 5000}), "[" * 3000):
            antwort = self.fetch("/trainer/action", method="POST", body=body)
            self.assertEqual(antwort.code, 400, body[:20])
            self.assertEqual(self.json(antwort)["grund"], "unbekannt")
        self.assertEqual(self.aktionen, [])

    def test_another_web_site_is_refused(self):
        self.fremd = True
        for antwort in (
            self.fetch("/trainer/action", method="POST", body="{}"),
            self.fetch("/trainer/status"),
            self.fetch("/trainer/lektionen"),
        ):
            self.assertEqual(antwort.code, 403)
        self.assertEqual(self.aktionen, [])
        self.host.status.assert_not_called()

    def test_another_device_needs_the_password(self):
        self.erlaubt = False
        for antwort in (
            self.fetch("/trainer/action", method="POST", body=json.dumps({"aktion": "start"})),
            self.fetch("/trainer/status"),
            self.fetch("/trainer/lektionen"),
        ):
            self.assertEqual(antwort.code, 401)
        self.assertEqual(self.aktionen, [])
        self.host.status.assert_not_called()  # the state names a player

    def post(self, daten, pfad="/trainer/spieler"):
        return self.fetch(pfad, method="POST", body=json.dumps(daten))

    def test_the_players(self):
        gesagt = []

        async def spielerliste():
            return {"bereit": True, "spieler": [{"name": "<b>Ada</b>"}]}

        async def spieler_aktion(daten, nur=None):
            gesagt.append(daten)
            if daten.get("aktion") == "nein":
                raise SpielerFehler("voll", "Es ist voll.")

        async def lernstand(kennung):
            gesagt.append(kennung)
            if kennung != "ab":
                raise SpielerFehler("unbekannt", "Diesen Spieler gibt es nicht.")
            return {"geloest": [], "zuletzt": None}

        self.host.spielerliste, self.host.spieler_aktion, self.host.lernstand = spielerliste, spieler_aktion, lernstand
        antwort = self.fetch("/trainer/spieler")
        self.assertEqual(self.json(antwort)["spieler"], [{"name": "<b>Ada</b>"}])
        self.assertNotIn(b"<", antwort.body)
        self.assertEqual(self.json(self.post({"aktion": "anlegen"}))["bereit"], True)
        antwort = self.post({"aktion": "nein"})
        self.assertEqual((antwort.code, self.json(antwort)), (409, {"grund": "voll", "text": "Es ist voll."}))
        self.assertEqual(self.fetch("/trainer/spieler", method="POST", body="[").code, 400)
        self.assertEqual(self.json(self.fetch("/trainer/lernstand?spieler=ab")), {"geloest": [], "zuletzt": None})
        self.assertEqual(self.fetch("/trainer/lernstand?spieler=cd").code, 409)
        self.assertEqual(gesagt, [{"aktion": "anlegen"}, {"aktion": "nein"}, "ab", "cd"])

    def test_a_player_on_another_device_sees_only_themselves(self):
        gesagt = []
        ada, ben = {"kennung": "ada", "name": "Ada"}, {"kennung": "ben", "name": "Ben"}

        async def spielerliste():
            return {"bereit": True, "spieler": [ada, ben], "defekte": ["x"], "papierkorb": [{"name": "Weg"}]}

        async def spieler_aktion(daten, nur=None):
            gesagt.append((daten, nur))

        async def lernstand(kennung):
            gesagt.append(kennung)
            return {"geloest": []}

        self.host.spielerliste, self.host.spieler_aktion, self.host.lernstand = spielerliste, spieler_aktion, lernstand
        self.nur = "ada"
        nur_ada = {"bereit": True, "nur": "ada", "spieler": [ada], "defekte": [], "papierkorb": []}
        self.assertEqual(self.json(self.fetch("/trainer/spieler")), nur_ada)
        for daten in (
            {"aktion": "aendern", "kennung": "ben"}, {"aktion": "loeschen", "kennung": "ada"}, {"aktion": "anlegen", "name": "C"},
            {"aktion": "papierkorb_leeren"}, {"aktion": "wiederherstellen", "kennung": "ada"}, {"aktion": "aendern"},
        ):
            antwort = self.post(daten)
            self.assertEqual((antwort.code, self.json(antwort)["grund"]), (403, "nur_eigener"), daten)
        for wer in ("ben", "", "-"):
            self.assertEqual(self.fetch("/trainer/lernstand?spieler=" + wer).code, 403)
        self.assertEqual(gesagt, [])
        self.assertEqual(self.json(self.post({"aktion": "aendern", "kennung": "ada"})), nur_ada)
        self.assertEqual(self.fetch("/trainer/lernstand?spieler=ada").code, 200)
        self.assertEqual(gesagt, [({"aktion": "aendern", "kennung": "ada"}, "ada"), "ada"])
        self.fetch("/trainer/status")
        self.host.status.assert_called_with("ada")
        self.post({"aktion": "tipp"}, "/trainer/action")
        self.assertEqual(self.nur_gefragt, ["ada"])

    def test_who_signs_out_while_the_state_waits_gets_none(self):
        async def warte(nr):
            self.erlaubt = False

        self.host.warte = warte
        self.assertEqual(self.fetch("/trainer/status?nr=3").code, 401)
        self.host.status.assert_not_called()

    def test_the_players_are_guarded(self):
        self.host.spielerliste.side_effect = AssertionError("not asked")
        for fremd, erlaubt, code in ((True, True, 403), (False, False, 401)):
            self.fremd, self.erlaubt = fremd, erlaubt
            for antwort in (
                self.fetch("/trainer/spieler"),
                self.post({"aktion": "papierkorb_leeren"}),
                self.fetch("/trainer/lernstand?spieler=ab"),
            ):
                self.assertEqual(antwort.code, code)
        self.host.spieler_aktion.assert_not_called()
        self.host.lernstand.assert_not_called()

    def test_the_page(self):
        antwort = self.fetch("/trainer")
        self.assertEqual(antwort.code, 200)
        seite = antwort.body.decode()
        for teil in ("/static/js/trainer.js?v=", "/static/css/trainer.css?v=", 'data-pieces="merida"'):
            self.assertIn(teil, seite)
        self.erlaubt = False
        self.assertEqual(self.fetch("/trainer").code, 401)

    def test_without_a_trainer(self):
        self.shared.clear()
        antwort = self.fetch("/trainer/status")
        self.assertEqual(antwort.code, 503)
        self.assertEqual(self.json(antwort)["grund"], "fehler")


class TexteTest(unittest.TestCase):
    def quelltexte(self):
        return {datei.name: datei.read_text(encoding="utf-8") for datei in sorted((ROOT / "trainer").glob("*.py"))}

    def test_the_clock_can_show_every_text(self):
        for kennung, sprachen in texte.UHRTEXTE.items():
            self.assertEqual(len(sprachen), 2, kennung)
            for formen in sprachen:
                web, gross, mittel, klein = formen
                self.assertLessEqual(len(web), 38, web)
                self.assertLessEqual(len(gross), 11, gross)
                self.assertLessEqual(len(mittel), 8, mittel)  # the DGT 3000 behind the board
                self.assertLessEqual(len(klein), 6, klein)
                for form in (gross, mittel, klein):
                    self.assertTrue(form.isascii() and form.strip() == form and form, form)

    def test_every_text_that_is_said_is_there(self):
        gesagt = set()
        quellen = self.quelltexte()
        for name in ("ablauf.py", "sitzung.py", "host.py"):
            gesagt |= set(re.findall(r'ansagen\.append\("(\w+)"\)', quellen[name]))
            gesagt |= set(re.findall(r'_zurueck\("(\w+)"\)', quellen[name]))
            gesagt |= set(re.findall(r'self\._ende\([A-Z]+, "\w+", "(\w+)"', quellen[name]))
            gesagt |= set(re.findall(r'_zeige\("(\w+)"', quellen[name]))
            gesagt |= set(re.findall(r'else "(an)"\)', quellen[name]))
        gesagt.discard("gezeigt")  # shown on the page only
        self.assertEqual(gesagt, set(texte.UHRTEXTE))
        self.assertLessEqual(set(texte.GESPROCHEN), set(texte.UHRTEXTE))
        self.assertEqual(texte.clip("aufbauen"), "trainer_aufbauen.ogg")
        self.assertIsNone(texte.clip("an"))

    def test_every_refusal_has_its_sentence(self):
        gruende = set()
        for quelle in self.quelltexte().values():
            gruende |= set(re.findall(r'Abgelehnt\("(\w+)"\)', quelle))
            gruende |= set(re.findall(r'return "(\w+)"\n', quelle)) & {"liest", "lichess", "app", "zu_zweit", "gesperrt", "spielart", "stellung_offen", "engine_rechnet", "zug_offen"}
            gruende |= set(re.findall(r'ABSAGEN\["(\w+)"\]', quelle))
        self.assertEqual(gruende, set(texte.ABSAGEN))
        for satz in texte.ABSAGEN.values():
            self.assertTrue(satz.endswith(".") and "<" not in satz, satz)

    def test_every_sentence_is_used(self):
        alles = "\n".join(self.quelltexte().values())
        for satz in texte.SAETZE:
            self.assertRegex(alles, rf'"{satz}"', satz)
        gesagt = set(re.findall(r'sage\(\s*"(\w+)"', alles)) | {"partie", "neue_partie", "gedreht"}
        self.assertEqual(gesagt, set(texte.SAETZE))
        for hinweis in texte.BRETT_SAETZE:
            self.assertIn(f'"{hinweis}"', self.quelltexte()["brett.py"])

    def test_the_speaker_thorsten_has_every_clip(self):
        ordner = ROOT / "talker" / "voices" / "de" / "thorsten"
        zeilen = (ordner / "texts.txt").read_text(encoding="utf-8")
        for ansage in texte.GESPROCHEN:
            self.assertTrue((ordner / texte.clip(ansage)).is_file(), ansage)
            self.assertRegex(zeilen, rf"(?m)^trainer_{ansage}\b", ansage)


class HooksTest(unittest.TestCase):
    """The few lines in the original files. When one is missing after a merge
    from upstream, put it back; do not change this test."""

    def _has(self, name, *texts):
        source = (ROOT / name).read_text(encoding="utf-8")
        for text in texts:
            self.assertIn(text, source, name)
        return source

    def test_no_engine_works_and_no_event_reaches_the_game(self):
        source = self._has(
            "mainloop.py",
            "from trainer.gate import trainer_on, trainer_take_event",
            "if await trainer_take_event(self, event):\n            return",
        )
        for function in ("def need_engine_analyser", "def tutor_analysis_enabled_for_current_mode", "async def analyse"):
            body = source.split(function, 1)[1].split("\n    def ", 1)[0].split("\n    async def ", 1)[0]
            self.assertIn("trainer_on(self)", body.split("\n            return", 1)[0], function)
        tor = source.index("await trainer_take_event(self, event)")
        self.assertLess(tor, source.index("isinstance(event, Event.FEN)", source.index("async def process_main_events")))
        self.assertGreater(tor, source.index("async def process_main_events"))

    def test_the_positions_of_the_board_go_to_the_lesson(self):
        source = self._has("dgt/display.py", "if trainer_take_message(message, self):\n            return")
        tor = source.index("if trainer_take_message(message, self)")
        self.assertGreater(tor, source.index("async def _process_message(self, message)"))
        # and the buttons of the clock, before its menu hears of them
        self.assertLess(tor, source.index("isinstance(message, Message.DGT_BUTTON)", source.index("async def _process_message(self, message)")))
        self.assertLess(tor, source.index("isinstance(message, Message.DGT_FEN)", source.index("async def _process_message(self, message)")))

    def test_the_pages(self):
        source = self._has(
            "server.py",
            "trainer_handlers(ServerRequestHandler, shared, guard.user, _request_from_another_site, guard.only, guard.me, guard)",
            "if action in APPBOARD_REFUSES and trainer_holds(self.shared):",
        )
        refused = source.index("trainer_holds(self.shared)")
        self.assertLess(refused, source.index('if action == "broadcast":'))
        self._has("boardview/host.py", "if trainer_on(self.main):", "return trainer_picture(self.main)")

    def test_the_rest(self):
        self._has("picochess.py", "install_trainer(my_main)")
        self._has("lichess/host.py", 'if trainer_on(self):\n            return "the chess trainer uses the board"')
        self._has("appboard/host.py", 'if before is None and trainer_on(self):\n            return "the chess trainer uses the board"')
        self._has("appliance/web.py", "if trainer_in_use(main.shared):\n        return True")

    def test_the_gate_loads_nothing(self):
        source = (ROOT / "trainer" / "gate.py").read_text(encoding="utf-8")
        imports = re.findall(r"(?m)^(?:from|import) (\S+)", source)
        self.assertEqual(sorted(imports), ["__future__", "typing"])


if __name__ == "__main__":
    unittest.main()
