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

"""What people read about the emulated boards, in English and in German.

The clock texts have four lengths, like those of ``lichess.texts``: for the web
clock, for an 11 character display, for the 8 characters of a DGT 3000 behind the
board, and for 6 characters. The short forms avoid umlauts. DgtTranslate asks this
module for every text id that starts with ``appboard_``.
"""

Forms = tuple[str, str, str, str]

# text id -> (English, German); "{}" takes the argument of the text
CLOCK_TEXTS: dict[str, tuple[Forms, Forms]] = {
    # the menu
    "appboard_menu": (
        ("Board for chess apps", "App board", "AppBoard", "appbrd"),
        ("Brett für Schach-Apps", "App-Brett", "AppBrett", "appbrt"),
    ),
    "appboard_pegasus": (
        ("DGT Pegasus", "Pegasus", "Pegasus", "pegass"),
        ("DGT Pegasus", "Pegasus", "Pegasus", "pegass"),
    ),
    "appboard_millennium": (
        ("Millennium ChessLink", "Millennium", "Millenni", "millen"),
        ("Millennium ChessLink", "Millennium", "Millenni", "millen"),
    ),
    "appboard_chessnut": (
        ("Chessnut Air", "Chessnut", "Chessnut", "chsnut"),
        ("Chessnut Air", "Chessnut", "Chessnut", "chsnut"),
    ),
    "appboard_off": (
        ("Switch the app board off", "App off", "App off", "ap off"),
        ("App-Brett ausschalten", "App aus", "App aus", "ap aus"),
    ),
    "appboard_both": (
        ("Moves on clock and by voice", "Clock+Voice", "Clk+Voic", "clk+vo"),
        ("Züge auf Uhr und Stimme", "Uhr+Stimme", "Uhr+Stim", "uhr+st"),
    ),
    "appboard_clock": (
        ("Moves only on the clock", "only clock", "onlClock", "clock"),
        ("Züge nur auf der Uhr", "nur Uhr", "nur Uhr", "uhr"),
    ),
    "appboard_voice": (
        ("Moves only by voice", "only voice", "onlVoice", "voice"),
        ("Züge nur ansagen", "nur Stimme", "nur Stim", "stimme"),
    ),
    "appboard_none": (
        ("Do not announce moves", "no moves", "no moves", "none"),
        ("Züge nicht ansagen", "ohne Ansage", "ohneAnsg", "ohne"),
    ),
    "appboard_ok": (
        ("ok app board", "ok App", "ok App", "ok app"),
        ("ok App-Brett", "ok App", "ok App", "ok app"),
    ),
    # how things stand
    "appboard_starting": (
        ("Taking over Bluetooth", "Bluetooth", "BT start", "bt"),
        ("Übernehme Bluetooth", "Bluetooth", "BT start", "bt"),
    ),
    "appboard_waiting": (
        ("Waiting for the app", "wait f. App", "wait App", "app ?"),
        ("Warte auf die App", "warte a.App", "wart App", "app ?"),
    ),
    "appboard_connected": (
        ("The app is connected", "App is here", "App here", "app ok"),
        ("Die App ist verbunden", "App ist da", "App da", "app da"),
    ),
    "appboard_error": (
        ("The app board does not work", "App error", "AppError", "aperr"),
        ("Das App-Brett geht nicht", "App Fehler", "AppFehlr", "aperr"),
    ),
    "appboard_switched_off": (
        ("The app board is off", "App off", "App off", "ap off"),
        ("Das App-Brett ist aus", "App aus", "App aus", "ap aus"),
    ),
    "appboard_your_move": (
        ("Your move", "your move", "yourmove", "you"),
        ("Dein Zug", "dein Zug", "dein Zug", "du"),
    ),
    "appboard_move_ok": (
        ("The move is on the board", "move ok", "move ok", "ok"),
        ("Der Zug steht auf dem Brett", "Zug ok", "Zug ok", "ok"),
    ),
    "appboard_new_game": (
        ("New game", "new game", "new game", "new"),
        ("Neue Partie", "neue Partie", "neuParti", "neu"),
    ),
    "appboard_takeback": (
        ("Taken back", "taken back", "takeback", "back"),
        ("Zurückgenommen", "zurueck", "zurueck", "zurck"),
    ),
    "appboard_squares": (
        ("The app has lit {}", "{}", "{}", "{}"),
        ("Die App lässt {} leuchten", "{}", "{}", "{}"),
    ),
    "appboard_differs": (
        ("The app has another position", "position?", "positio?", "pos ?"),
        ("Die App hat eine andere Stellung", "Stellung?", "Stellng?", "stlg ?"),
    ),
    "appboard_agreed": (
        ("The board and the app have the same position", "position ok", "posit ok", "pos ok"),
        ("Brett und App haben dieselbe Stellung", "Stellung ok", "Stellgok", "stl ok"),
    ),
    "appboard_refused": (
        ("Not while an app uses the board", "App board", "AppBoard", "appbrd"),
        ("Nicht, solange das App-Brett an ist", "App-Brett", "AppBrett", "appbrt"),
    ),
    "appboard_not_now": (
        ("The app board cannot be switched on now", "not now", "not now", "notnow"),
        ("Das App-Brett geht gerade nicht an", "geht nicht", "gehtnich", "nein"),
    ),
}

# What the voice says with some of them, if the speaker has these clips. Most have.
CLIPS = {"appboard_differs": "position_setup.ogg", "appboard_agreed": "ok.ogg"}


def clock_text(text_id: str, argument: str = "") -> tuple[Forms, Forms] | None:
    """Return the English and German forms of a clock text, or None."""
    forms = CLOCK_TEXTS.get(text_id)
    if forms is None:
        return None
    english, german = forms
    return (
        tuple(form.format(argument) for form in english),  # type: ignore[return-value]
        tuple(form.format(argument) for form in german),  # type: ignore[return-value]
    )


# Why a command did not work, as the page shows it to a German reader. The keys are
# the answers of appboard/host.py; a test keeps the two in step.
PAGE_MESSAGES_DE = {
    "unknown board": "Dieses Brett gibt es nicht.",
    "the board itself is connected over Bluetooth": "Dein Brett ist selbst über Bluetooth verbunden. "
    "Das App-Brett braucht den Adapter für das Handy, beides zusammen geht nicht.",
    "two players use the board beside the chess clock": "Zwei Spieler benutzen gerade das Brett mit der Schachuhr. "
    "Beende dort zuerst die Partie.",
    "the chess trainer uses the board": "Der Schachtrainer benutzt gerade das Brett. Beende dort zuerst die Lektion.",
    "switch Lichess off first": "Erst Lichess ausschalten: Beides zusammen geht nicht.",
    "not in this playing mode": "In diesem Spielmodus geht das nicht. Bitte erst den normalen Modus wählen.",
    "the app board is switched off": "Das App-Brett ist ausgeschaltet.",
    "unknown command": "Unbekannter Befehl.",
    "the pieces are moved on the real board": "Die Figuren werden auf dem echten Brett bewegt.",
    "this move is not possible": "Dieser Zug geht nicht.",
    "the app has not shown a move": "Die App hat keinen Zug gezeigt.",
    "the app does not tell its position": "Die Stellung der App ließ sich nicht herausfinden.",
}

# Why the board is not visible -> (English, German). The keys are the reasons that
# the helper, the adapter and the session give; a test keeps them in step.
REASONS: dict[str, tuple[str, str]] = {
    "no helper": (
        "The Bluetooth service of PicoChess is not installed. Run install-appboard.sh once.",
        "Der Bluetooth-Dienst von PicoChess ist nicht eingerichtet. Dafür einmal install-appboard.sh ausführen.",
    ),
    "helper gone": (
        "The Bluetooth service of PicoChess has stopped.",
        "Der Bluetooth-Dienst von PicoChess hat sich beendet.",
    ),
    "in use": (
        "Another program already shows a board to the phone.",
        "Ein anderes Programm zeigt dem Handy schon ein Brett.",
    ),
    "missing": (
        "There is no Bluetooth adapter.",
        "Es ist kein Bluetooth-Adapter da.",
    ),
    "permission": (
        "The right to use the Bluetooth adapter is missing.",
        "Die Berechtigung für den Bluetooth-Adapter fehlt.",
    ),
    "busy": (
        "Another program keeps the Bluetooth adapter busy.",
        "Ein anderes Programm hält den Bluetooth-Adapter fest.",
    ),
    "taken": (
        "Another program has taken over the Bluetooth adapter.",
        "Ein anderes Programm hat den Bluetooth-Adapter übernommen.",
    ),
    "blocked": (
        "Bluetooth is blocked on this computer (rfkill).",
        "Bluetooth ist auf diesem Rechner gesperrt (rfkill).",
    ),
    "unsupported": (
        "This computer has no Bluetooth support.",
        "Dieser Rechner unterstützt kein Bluetooth.",
    ),
    "silent": (
        "The Bluetooth adapter does not answer.",
        "Der Bluetooth-Adapter antwortet nicht.",
    ),
    "lost": (
        "The Bluetooth adapter is gone.",
        "Der Bluetooth-Adapter ist verschwunden.",
    ),
    "failed": (
        "The Bluetooth adapter refuses to show the board.",
        "Der Bluetooth-Adapter kann das Brett nicht zeigen.",
    ),
    "bad request": (
        "The Bluetooth service did not understand PicoChess. Do both have the same version?",
        "Der Bluetooth-Dienst hat PicoChess nicht verstanden. Haben beide denselben Stand?",
    ),
}

# Instead of "no helper" on an appliance. That sets the service up by itself, see appliance/system.py.
NO_HELPER_YET = (
    "The Bluetooth service of PicoChess is still being set up, which needs the internet once. "
    "Please try again in a few minutes.",
    "Der Bluetooth-Dienst von PicoChess wird noch eingerichtet, dafür braucht es einmal Internet. "
    "Bitte in ein paar Minuten noch einmal versuchen.",
)


# What the radio says about a phone -> German; the English form is the key itself.
DETAILS_DE = {
    "ended by the app": "von der App getrennt",
    "ended by this side": "von hier getrennt",
    "out of range": "keine Verbindung mehr",
    "interference": "Funkstörung",
    "the phone was switched off": "Handy ausgeschaltet",
    "the connection was never established": "die Verbindung kam nicht zustande",
}


def detail_text(detail: str, german: bool) -> str:
    """Return what the radio has said about the phone in the language of the reader."""
    return DETAILS_DE.get(detail, detail) if german else detail


def reason_text(reason: str, german: bool) -> str:
    """Return the sentence for a reason. An unknown reason stays as it is."""
    texts = REASONS.get(reason)
    return texts[german] if texts else reason
