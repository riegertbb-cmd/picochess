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

"""The fixed German sentences of the trainer.

What the player is told when a move does not count, what the trainer says on
the way through a task, and the short words for the clock on the table and the
voice. The sentences of a lesson itself are in its file.
"""

from __future__ import annotations

from typing import Dict, Optional, Tuple

import chess

from trainer import regeln

#: Why a move is against the rules, for each reason of ``regeln.GRUENDE``.
GRUND_SAETZE = {
    "kein_stein": "Auf diesem Feld steht keine Figur.",
    "falsche_farbe": "Diese Figur gehört der anderen Seite.",
    "rochade_recht_weg": "König oder Turm hat schon gezogen. Diese Rochade ist nicht mehr erlaubt.",
    "rochade_versperrt": "Zwischen König und Turm müssen alle Felder leer sein.",
    "rochade_im_schach": "Im Schach darfst du nicht rochieren.",
    "rochade_durch_schach": "Der König darf nicht über ein angegriffenes Feld ziehen.",
    "rochade_ins_schach": "Der König stünde nach der Rochade im Schach.",
    "zielfeld_eigen": "Dort steht schon eine eigene Figur.",
    "enpassant_nicht_sofort": "En passant geht nur direkt nach einem Doppelschritt.",
    "enpassant_deckt_koenig_auf": "Danach stünde dein König im Schach.",
    "bauer_schlaegt_schraeg": "Geradeaus darf ein Bauer nicht schlagen.",
    "bauer_nichts_zu_schlagen": "Schräg zieht ein Bauer nur, wenn er etwas schlägt.",
    "bauer_blockiert": "Der Bauer kommt nicht vorbei, vor ihm steht eine Figur.",
    "gangart": "So zieht diese Figur nicht.",
    "weg_versperrt": "Der Weg ist versperrt. Nur der Springer darf springen.",
    "koenig_schlagen": "Der König wird nie geschlagen.",
    "koenig_ins_schach": "Dort stünde dein König im Schach.",
    "doppelschach": "Zwei Figuren geben Schach. Da hilft nur ein Königszug.",
    "koenig_im_schach": "Dein König steht dann immer noch im Schach.",
    "gefesselt": "Diese Figur schützt deinen König und darf nicht weg.",
}

#: What is said when no rule forbids the move, for each hint of ``regeln.HINWEISE``.
HINWEIS_SAETZE = {
    "falsche_figur": "In dieser Aufgabe zieht nur die markierte Figur.",
    "umwandlung_fehlt": "Tausche den Bauern gegen eine neue Figur.",
}


def satz(urteil: regeln.Urteil) -> str:
    """Return the sentence for a move that does not count. Raises ValueError for a move that is allowed."""
    if urteil.grund is not None:
        return GRUND_SAETZE[urteil.grund]
    if urteil.hinweis is not None:
        return HINWEIS_SAETZE[urteil.hinweis]
    raise ValueError("Zu einem erlaubten Zug gibt es keinen Satz.")


#: What a step on the board still lacks, for each hint of ``brett.HINWEISE``.
BRETT_SAETZE = {
    "turm_fehlt": "Jetzt noch der Turm.",
    "bauer_wegnehmen": "Nimm den geschlagenen Bauern vom Brett.",
    "umwandeln": "Tausche den Bauern gegen eine neue Figur.",
}

FARBEN = {chess.WHITE: "Weiß", chess.BLACK: "Schwarz"}
#: "Zieh mit ..."
MIT_FIGUR = {
    chess.PAWN: "einem Bauern",
    chess.KNIGHT: "dem Springer",
    chess.BISHOP: "dem Läufer",
    chess.ROOK: "dem Turm",
    chess.QUEEN: "der Dame",
    chess.KING: "dem König",
}

#: What the trainer says on the way through a task. ``{}`` fields are filled by ``sage``.
SAETZE = {
    "aufstellen": "Stell die Figuren so auf, wie das Bild es zeigt.",
    "steht": "Die Stellung steht. Du bist dran.",
    "weiter": "Gut! Weiter.",
    "weiter_folge": "Richtig! Jetzt zieht {farbe}.",
    "geloest": "Richtig, gelöst!",
    "geloest_zuege": "Geschafft in {zuege}. Kürzer geht es nicht!",
    "umweg": "Geschafft in {zuege}. Es geht aber in {zuege_min}.",
    "noch": "Richtig! Such noch {zuege}.",
    "schon": "Diesen Zug hast du schon gefunden.",
    "zurueck": "Stell die Figuren wieder zurück.",
    "turm_zuerst": "Bei der Rochade zieht zuerst der König.",
    "fehlen": "Bis hierher stimmt alles. {felder}.",
    "ein_feld_falsch": "Ein Feld stimmt nicht: {grund}",
    "felder_falsch": "Die markierten Felder stimmen nicht.",
    "antwort_richtig": "Richtig!",
    "antwort_falsch": "Das stimmt leider nicht.",
    "display": "Diese Aufgabe löst du am Display.",
    "gezeigt": "Hier ist die Lösung.",
    "tipp_figur": "Zieh mit {figur}.",
    "tipp_feld": "Die Figur steht auf {feld}.",
    "tipp_naechster": "Zieh als Nächstes nach {feld}.",
    "gedreht": "Sitzt du auf der anderen Seite des Bretts?",
    "gedreht_zurueck": "Sitzt du jetzt auf der Seite von Weiß?",
    "umwandlung": "In welche Figur soll sich der Bauer verwandeln?",
    "brett_weg": "Das Brett ist nicht verbunden.",
    "fertig": "Die Lektion ist geschafft!",
    "nicht_gespeichert": "Dein Lernstand wird gerade nicht gespeichert.",
    "partie": "Stell die Figuren wieder so auf, wie sie in der Partie standen.",
    "neue_partie": "Stell die Figuren für eine neue Partie auf.",
}

#: An allowed move that is not the one asked for, by what the task asks (``regeln.BEDINGUNGEN``, and ``folge``).
NICHT_GEFRAGT = {
    "frei": "Der Zug ist erlaubt, aber gesucht ist ein anderer.",
    "schach_wegziehen": "Der Zug ist erlaubt. Gesucht ist aber: Der König zieht weg.",
    "schach_schlagen": "Der Zug ist erlaubt. Gesucht ist aber: Schlage die Figur, die Schach gibt.",
    "schach_dazwischen": "Der Zug ist erlaubt. Gesucht ist aber: Stell eine Figur dazwischen.",
    "schach_abwehren": "Der Zug ist erlaubt, aber gesucht ist ein anderer.",
    "rochade": "Der Zug ist erlaubt, aber er ist keine Rochade.",
    "enpassant": "Der Zug ist erlaubt, aber er ist kein Schlagen en passant.",
    "matt": "Der Zug ist erlaubt, aber er setzt nicht matt.",
    "folge": "Der Zug ist erlaubt, aber hier ist ein anderer an der Reihe.",
}

#: Why the trainer does not start, or does not do what it was asked.
ABSAGEN = {
    "liest": "Die Lektionen werden noch gelesen. Versuch es gleich noch einmal.",
    "keine_lektion": "Diese Lektion gibt es nicht.",
    "keine_aufgabe": "Diese Aufgabe gibt es in der Lektion nicht.",
    "kein_spieler": "Diesen Spieler gibt es nicht.",
    "lichess": "Lichess ist eingeschaltet. Schalte es zuerst aus.",
    "app": "Eine Schach-App benutzt das Brett. Schalte das zuerst aus.",
    "zu_zweit": "Zwei Spieler benutzen gerade das Brett mit der Schachuhr.",
    "gesperrt": "Das Brett ist gerade anders belegt.",
    "spielart": "In dieser Spielart geht der Trainer nicht.",
    "engine_rechnet": "Warte den Zug von PicoChess ab.",
    "stellung_offen": "Stell zuerst die Stellung der Partie auf.",
    "zug_offen": "Führe zuerst den Zug von PicoChess auf dem Brett aus.",
    "altersstufe": "Diese Altersstufe gibt es nicht.",
    "ziel": "So kann der Trainer nicht enden.",
    "aus": "Der Trainer ist aus.",
    "veraltet": "Die Seite war nicht auf dem neuesten Stand.",
    "jetzt_nicht": "Das geht gerade nicht.",
    "unbekannt": "Diesen Befehl kennt der Trainer nicht.",
    "kein_zug": "Das ist kein Zug.",
    "am_brett": "Zieh die Figur auf dem Brett.",
    "fehler": "Der Trainer konnte nicht starten.",
    "uebt": "Dieser Spieler übt gerade. Beende zuerst die Lektion.",
    "besetzt": "Gerade übt jemand anders.",
    "verwalter": "Das ist ein Verwalter. Nimm ihm das zuerst auf der Seite „Benutzer“ ab.",
    "name_vergeben": "So heißt schon jemand. Nimm bitte einen anderen Namen.",
    "nur_eigener": "Das geht nur am Schachcomputer oder als Verwalter.",
}

#: What the clock on the table shows: (English, German), each for the web clock,
#: for 11, for 8 (DGT 3000 behind the board) and for 6 characters. The short
#: forms have no umlauts, which the clocks cannot show.
UHRTEXTE: Dict[str, Tuple[Tuple[str, str, str, str], Tuple[str, str, str, str]]] = {
    "an": (("Chess trainer", "Trainer", "Trainer", "train"), ("Schachtrainer", "Trainer", "Trainer", "train")),
    "aus": (("Trainer off", "Trainer off", "Trn off", "tr off"), ("Trainer aus", "Trainer aus", "Trn aus", "tr aus")),
    "gesperrt": (("The trainer has the board", "Trainer", "Trainer", "train"), ("Der Trainer hat das Brett", "Trainer", "Trainer", "train")),
    "aufbauen": (("Set up the pieces", "Set up", "Set up", "set up"), ("Stellung aufbauen", "Aufbauen", "Aufbauen", "aufbau")),
    "steht": (("Your move", "Your move", "Yourmove", "move"), ("Du bist dran", "Dein Zug", "Dein Zug", "ziehen")),
    "weiter": (("Good, go on", "Go on", "Go on", "go on"), ("Gut, weiter", "Weiter", "Weiter", "weiter")),
    "richtig": (("Right", "Right", "Right", "right"), ("Richtig", "Richtig", "Richtig", "richtg")),
    "geloest": (("Solved", "Solved", "Solved", "solved"), ("Gelöst", "Geloest", "Geloest", "gelost")),
    "umweg": (("Solved, but there is a shorter way", "Longer way", "Detour", "detour"), ("Geschafft, aber es geht kürzer", "Umweg", "Umweg", "umweg")),
    "verboten": (("Not allowed", "Not allowed", "No move", "nomove"), ("Nicht erlaubt", "Verboten", "Verboten", "verbot")),
    "nicht_gefragt": (("Allowed, but not asked for", "Other move", "Other", "other"), ("Erlaubt, aber nicht gefragt", "Anderer Zug", "Anderer", "andere")),
    "zurueck": (("Put the pieces back", "Put back", "Put back", "back"), ("Figuren zurückstellen", "Zurueck", "Zurueck", "zuruck")),
    "falsch": (("Wrong", "Wrong", "Wrong", "wrong"), ("Falsch", "Falsch", "Falsch", "falsch")),
    "display": (("Solve it on the display", "On display", "Display", "displ"), ("Am Display lösen", "Am Display", "Display", "displ")),
    "fertig": (("Lesson done", "Lesson done", "Done", "done"), ("Lektion geschafft", "Geschafft", "Fertig", "fertig")),
    "partie": (("Set up the game", "Set up game", "Set game", "game"), ("Partie aufbauen", "Partie", "Partie", "partie")),
}

#: What the voice says as well, if the chosen speaker has the clip ``trainer_<id>.ogg``.
GESPROCHEN: Tuple[str, ...] = (
    "aufbauen",
    "steht",
    "weiter",
    "richtig",
    "geloest",
    "umweg",
    "verboten",
    "nicht_gefragt",
    "zurueck",
    "falsch",
    "display",
    "fertig",
)


def clip(ansage: str) -> Optional[str]:
    """Return the name of the clip for something the trainer says, or None if it is only shown."""
    return f"trainer_{ansage}.ogg" if ansage in GESPROCHEN else None


def anzahl(zahl: int, eins: str, mehrere: str) -> str:
    """Return a number with its noun: "1 Zug", "3 Zügen"."""
    return f"1 {eins}" if zahl == 1 else f"{zahl} {mehrere}"


def sage(satz: str, **werte: object) -> str:
    """Return a sentence of ``SAETZE`` with its fields filled."""
    return SAETZE[satz].format(**werte)
