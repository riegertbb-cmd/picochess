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

"""Clock texts and clock menu entries for Lichess.

Each text has four lengths: for the web clock, for an 11 character display,
for the 8 characters of a DGT 3000 behind the board, and for 6 characters.
The short forms avoid umlauts, which the clocks cannot show. DgtTranslate
asks this module for every text id that starts with ``lichess_``.
"""

import time

from lichess.session import SEEK_PRESETS

# text id -> (English, German), each (web, 11 characters, 8 characters, 6 characters);
# "{}" takes the argument of the text, for example a time control
CLOCK_TEXTS: dict[str, tuple[tuple[str, str, str, str], tuple[str, str, str, str]]] = {
    # the menu
    "lichess_menu": (
        ("Lichess", "Lichess", "Lichess", "liches"),
        ("Lichess", "Lichess", "Lichess", "liches"),
    ),
    "lichess_on": (
        ("Switch Lichess on", "Lichess on", "Lich on", "li on"),
        ("Lichess einschalten", "Lichess ein", "Lich ein", "li ein"),
    ),
    "lichess_off": (
        ("Switch Lichess off", "Lichess off", "Lich off", "li off"),
        ("Lichess ausschalten", "Lichess aus", "Lich aus", "li aus"),
    ),
    "lichess_seek": (
        ("Find an opponent {}", "Seek {}", "Sk {}", "{}"),
        ("Gegner suchen {}", "Suche {}", "Su {}", "{}"),
    ),
    "lichess_cancel": (
        ("Cancel the search", "Cancel seek", "noSearch", "cancel"),
        ("Suche abbrechen", "Suche stopp", "SuchStop", "stopp"),
    ),
    "lichess_accept": (
        ("Accept the challenge", "Accept", "Accept", "accept"),
        ("Herausforderung annehmen", "Annehmen", "Annehmen", "annehm"),
    ),
    "lichess_decline": (
        ("Decline the challenge", "Decline", "Decline", "declin"),
        ("Herausforderung ablehnen", "Ablehnen", "Ablehnen", "ablehn"),
    ),
    "lichess_draw": (
        ("Offer or accept a draw", "Draw", "Draw", "draw"),
        ("Remis anbieten oder annehmen", "Remis", "Remis", "remis"),
    ),
    "lichess_takeback_yes": (
        ("Allow the takeback", "Takeback ok", "Tb yes", "tb yes"),
        ("Zugrücknahme erlauben", "Zurueck ja", "Zurck ja", "zur ja"),
    ),
    "lichess_takeback_no": (
        ("Refuse the takeback", "Takeback no", "Tb no", "tb no"),
        ("Zugrücknahme ablehnen", "ZurueckNein", "Zurck no", "zur no"),
    ),
    "lichess_resign": (
        ("Resign the game", "Resign", "Resign", "resign"),
        ("Partie aufgeben", "Aufgeben", "Aufgeben", "aufgeb"),
    ),
    "lichess_resign_yes": (
        ("Really resign? Yes", "Resign? yes", "Sure yes", "ok yes"),
        ("Wirklich aufgeben? Ja", "Sicher ja", "OK? ja", "ok ja"),
    ),
    "lichess_resign_no": (
        ("Really resign? No", "Resign? no", "Sure no", "ok no"),
        ("Wirklich aufgeben? Nein", "Sicher nein", "OK? nein", "oknein"),
    ),
    "lichess_play_on": (
        ("Play on", "Play on", "Play on", "playon"),
        ("Weiterspielen", "Weiter", "Weiter", "weiter"),
    ),
    "lichess_ok": (
        ("ok Lichess", "ok Lichess", "okLiches", "ok li"),
        ("ok Lichess", "ok Lichess", "okLiches", "ok li"),
    ),
    # notices
    "lichess_is_off": (
        ("Lichess is switched off", "Lichess off", "Lich off", "li off"),
        ("Lichess ist ausgeschaltet", "Lichess aus", "Lich aus", "li aus"),
    ),
    "lichess_toofast": (
        ("Too fast for the board", "too fast", "too fast", "2 fast"),
        ("Zu schnell für das Brett", "zu schnell", "zuschnel", "schnel"),
    ),
    "lichess_variant": (
        ("Only standard chess with a clock", "only std", "only std", "onlstd"),
        ("Nur Standardschach mit Uhr", "nurStandard", "nurStand", "nurstd"),
    ),
    "lichess_gone": (
        ("Your opponent left the game", "opp. gone", "opp gone", "gone"),
        ("Der Gegner hat die Partie verlassen", "Gegner weg", "Gegn weg", "weg"),
    ),
    "lichess_drawoffer": (
        ("Your opponent offers a draw", "draw offer", "draw ?", "draw ?"),
        ("Der Gegner bietet Remis an", "Remis ?", "Remis ?", "remis?"),
    ),
    "lichess_takeback": (
        ("Your opponent asks to take back a move", "takeback ?", "takebk ?", "back ?"),
        ("Der Gegner bittet um Zugrücknahme", "Ruecknahme?", "zurueck?", "zurck?"),
    ),
    "lichess_challenge": (
        ("You are challenged on Lichess", "challenge", "challeng", "chall"),
        ("Herausforderung auf Lichess", "Herausford.", "Herausf.", "heraus"),
    ),
    "lichess_moveerror": (
        ("Lichess rejected the move", "move error", "moveErr", "mverr"),
        ("Lichess hat den Zug abgelehnt", "Zug Fehler", "ZugFehl", "zugerr"),
    ),
    "lichess_seekerror": (
        ("The search failed", "seek error", "seek err", "skerr"),
        ("Die Suche ist fehlgeschlagen", "Suchfehler", "SuchFehl", "suerr"),
    ),
    "lichess_drawsent": (
        ("Draw offer sent", "draw sent", "drawSent", "sent"),
        ("Remis angeboten", "angeboten", "angebot.", "remis"),
    ),
    "lichess_error": (
        ("Lichess error", "error", "error", "error"),
        ("Lichess-Fehler", "Fehler", "Fehler", "fehler"),
    ),
    "lichess_refused": (
        ("Not possible right now", "not now", "not now", "notnow"),
        ("Geht gerade nicht", "geht nicht", "gehtnich", "nein"),
    ),
}

# what the session and the host call a notice -> text id
NOTICE_TEXT_IDS = {
    "Lichess off": "lichess_is_off",
    "too fast": "lichess_toofast",
    "variant": "lichess_variant",
    "unsupported": "lichess_variant",
    "opp. gone": "lichess_gone",
    "draw?": "lichess_drawoffer",
    "takeback?": "lichess_takeback",
    "challenge": "lichess_challenge",
    "move error": "lichess_moveerror",
    "seek error": "lichess_seekerror",
    "draw sent": "lichess_drawsent",
    "draw err": "lichess_error",
    "error": "lichess_error",
    "refused": "lichess_refused",
}

# Why a command did not work, as the Lichess page shows it to a German reader. The
# keys are the reasons that lichess/host.py and lichess/session.py give; a test
# keeps the two in step. Answers of the Lichess server itself stay as they come,
# except for the last two: {n} stands for the number in them.
PAGE_MESSAGES_DE = {
    "switch the app board off first": "Erst das App-Brett ausschalten: Beides zusammen geht nicht.",
    "Lichess needs the normal playing mode": "Lichess braucht den normalen Spielmodus.",
    "Lichess needs standard chess": "Lichess braucht Standardschach.",
    "select a normal chess engine first": "Wähle zuerst eine gewöhnliche Schach-Engine.",
    "two players use the board beside the chess clock": (
        "Zwei Spieler benutzen gerade das Brett mit der Schachuhr. Beende dort zuerst die Partie."
    ),
    "the chess trainer uses the board": "Der Schachtrainer benutzt gerade das Brett. Beende dort zuerst die Lektion.",
    "no Lichess token found": "Auf dem PicoChess-Rechner ist kein Lichess-Token hinterlegt.",
    "the Lichess token file cannot be read": (
        "PicoChess darf die Datei mit dem Lichess-Token nicht lesen. "
        "Sie muss dem Benutzer gehören, unter dem PicoChess läuft."
    ),
    "the Lichess token file holds no valid token": (
        "In der Datei mit dem Lichess-Token steht kein gültiges Token. "
        "Sie darf nur das Token enthalten, als einfachen Text."
    ),
    "finish the Lichess game first": "Ausschalten geht erst, wenn die Lichess-Partie beendet ist.",
    "Lichess is switched off": "Lichess ist ausgeschaltet.",
    "unknown command": "Unbekannter Befehl.",
    "not connected": "Keine Verbindung zu Lichess.",
    "game in progress": "Es läuft schon eine Partie.",
    "too fast for the Board API": "Lichess erlaubt Brettern nur Rapid und langsamer.",
    "this game is too fast for the board": "Diese Partie ist zu schnell für das Brett.",
    "the board plays only standard chess with a clock": "Am Brett geht nur Standardschach mit Uhr.",
    "no challenge": "Die Herausforderung gibt es nicht mehr.",
    "no game": "Es läuft keine Partie.",
    "Lichess does not pass a draw offer on right now": (
        "Lichess gibt gerade kein Remisangebot weiter: zu früh in der Partie, "
        "zu bald nach dem letzten Angebot oder gegen den Lichess-Computer."
    ),
    "bot account": "Das ist ein Bot-Konto. Die Brett-Schnittstelle braucht ein normales Konto.",
    "token rejected": "Lichess lehnt das Token ab. Es braucht das Recht board:play.",
    "nobody answered the search": "Es hat sich kein Gegner gefunden.",
    "This game can no longer be aborted": "Abbrechen geht nicht mehr, weil beide schon gezogen haben.",
    "Too many requests. Try again later.": "Das waren zu viele Anfragen an Lichess. Bitte warte eine Minute.",
    "Banned from playing for {n} minutes. Reason: Too many aborts, unplayed games, or rage quits.": (
        "Lichess lässt dich noch {n} Minuten lang nicht spielen: Zu viele Partien wurden abgebrochen, "
        "nicht begonnen oder verlassen."
    ),
}

# The Lichess submenu of the clock: (action, text id, text argument, minutes, increment).
# Games are always unrated from the clock. "resign" stands last and the menu asks before it.
CLOCK_MENU_ITEMS: list[tuple[str, str, str, int, int]] = (
    [("on", "lichess_on", "", 0, 0)]
    + [("seek", "lichess_seek", label, minutes, increment) for label, minutes, increment in SEEK_PRESETS]
    + [
        ("cancel_seek", "lichess_cancel", "", 0, 0),
        ("challenge_yes", "lichess_accept", "", 0, 0),
        ("challenge_no", "lichess_decline", "", 0, 0),
        ("draw", "lichess_draw", "", 0, 0),
        ("takeback_yes", "lichess_takeback_yes", "", 0, 0),
        ("takeback_no", "lichess_takeback_no", "", 0, 0),
        ("off", "lichess_off", "", 0, 0),
        ("resign", "lichess_resign", "", 0, 0),
    ]
)


# What the clock menu should offer first; the host keeps it up to date.
_menu_context = {"state": "off", "challenge": False, "takeback": False}


def set_menu_context(status: dict) -> None:
    """Remember the parts of the Lichess status that decide the first menu entry."""
    game = status.get("game") or {}
    _menu_context["state"] = str(status.get("state") or "off")
    _menu_context["challenge"] = bool(status.get("challenge"))
    _menu_context["takeback"] = bool(game.get("opponent_proposes_takeback"))


def lichess_is_on() -> bool:
    """Return whether Lichess is switched on. For the clock, which asks before it acts on a button."""
    return _menu_context["state"] != "off"


def waiting_text_id() -> str:
    """Return the text that the clock keeps while Lichess is connecting or searching, "" at other times."""
    text_id = {"connecting": "N00_login", "seeking": "N00_seeking"}.get(str(_menu_context["state"]), "")
    if text_id == "N00_login":
        login_text_shown()
    return text_id


# When the connection is back, "login..." has to leave the clock. The result of a game that
# ended during an outage has to stay there, so it counts what was shown since.
_login_text = {"shown": False}


def login_text_shown() -> None:
    """The clock shows "login..." from now on."""
    _login_text["shown"] = True


def login_text_is_over() -> bool:
    """The connection stands. Return whether "login..." was shown since it stood the last time."""
    shown, _login_text["shown"] = _login_text["shown"], False
    return shown


# DgtDisplay closes an open clock menu when the clock stops, because a move or a result
# follows. When the host only sets the clock, it starts again at once and the menu stays.
_clock_correction = {"running": False}


def set_clock_correction(running: bool) -> None:
    """Note that the host stops the clock on the table only to start it on the server's times."""
    _clock_correction["running"] = running


def clock_is_corrected() -> bool:
    return _clock_correction["running"]


# Positions that the host sets up inside a running game: a takeback, a refused move. The
# speaker must not call that a new game. It reads its messages later than the host sends
# them, so the host leaves a note here and the speaker picks it up, once.
CORRECTION_MEMORY = 30.0  # seconds; a note for a setup that never came must not stay
_corrections: dict[str, float] = {}


def expect_correction(fen: str) -> None:
    """Note that this position is about to be set up inside a running Lichess game."""
    _corrections[fen] = time.monotonic()


def is_correction(fen: str) -> bool:
    """Return whether this position was set up inside a running Lichess game. Asked once."""
    stamp = _corrections.pop(fen, None)
    return stamp is not None and time.monotonic() - stamp < CORRECTION_MEMORY


def menu_start_index() -> int:
    """Return the entry the Lichess submenu opens with: the likely next step."""
    state = _menu_context["state"]
    if state == "playing":
        action = "takeback_yes" if _menu_context["takeback"] else "draw"
    elif _menu_context["challenge"] and state in ("idle", "seeking"):
        action = "challenge_yes"
    elif state == "seeking":
        action = "cancel_seek"
    elif state == "idle":
        action = "seek"
    elif state == "off":
        action = "on"
    else:
        action = "off"  # connecting or an error: the way out
    return next(index for index, item in enumerate(CLOCK_MENU_ITEMS) if item[0] == action)


def clock_text(text_id: str, argument: str = "") -> tuple[tuple[str, str, str, str], tuple[str, str, str, str]] | None:
    """Return the English and German forms of a Lichess clock text, or None."""
    forms = CLOCK_TEXTS.get(text_id)
    if forms is None:
        return None
    english, german = forms
    return (
        tuple(form.format(argument) for form in english),  # type: ignore[return-value]
        tuple(form.format(argument) for form in german),  # type: ignore[return-value]
    )
