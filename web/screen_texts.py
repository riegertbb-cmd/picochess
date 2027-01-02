# Copyright (C) 2026 riegertbb-cmd and PicoChess contributors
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

"""The words of static/js/screen-play.js and of the setting player-below, in the languages of the page.

What Lichess asks in the same way has its words in ``lichess/view_texts.py``. The reasons of
``screenplay.py`` stand here under their own names.
"""

LANGUAGES = ("en", "de", "nl", "fr", "es", "it")

WORDS: dict[str, tuple[str, str, str, str, str, str]] = {
    "move_text": (
        "PicoChess is waiting for moves on the electronic board, so nobody would answer this move. Do you want to play on the screen?",
        "PicoChess wartet auf Züge am elektronischen Brett. Auf diesen Zug käme keine Antwort. Willst du am Bildschirm spielen?",
        "PicoChess wacht op zetten op het elektronische bord. Op deze zet zou geen antwoord komen. Wil je op het scherm spelen?",
        "PicoChess attend les coups de l'échiquier électronique : ce coup resterait sans réponse. Voulez-vous jouer à l'écran ?",
        "PicoChess espera las jugadas del tablero electrónico; esta jugada quedaría sin respuesta. ¿Quieres jugar en la pantalla?",
        "PicoChess aspetta le mosse dalla scacchiera elettronica: questa mossa resterebbe senza risposta. Vuoi giocare sullo schermo?",
    ),
    "new_text": (
        "Connect the board, or play on the screen.",
        "Schließ das Brett an, oder spiel am Bildschirm.",
        "Sluit het bord aan, of speel op het scherm.",
        "Connectez l'échiquier ou jouez à l'écran.",
        "Conecta el tablero o juega en la pantalla.",
        "Collega la scacchiera o gioca sullo schermo.",
    ),
    "try": (
        "Only try out",
        "Nur ausprobieren",
        "Alleen uitproberen",
        "Seulement essayer",
        "Solo probar",
        "Solo provare",
    ),
    "only_tried": (
        "The electronic board counts. Here you only try out moves.",
        "Es zählt das elektronische Brett. Hier probierst du Züge nur aus.",
        "Het elektronische bord telt. Hier probeer je zetten alleen uit.",
        "C'est l'échiquier électronique qui compte. Ici, vous essayez seulement des coups.",
        "Cuenta el tablero electrónico. Aquí solo pruebas jugadas.",
        "Vale la scacchiera elettronica. Qui provi soltanto le mosse.",
    ),
    "lost_text": (
        "The game goes on when the board is there again. Or go on playing on the screen.",
        "Die Partie geht weiter, sobald das Brett wieder da ist. Oder spiel am Bildschirm weiter.",
        "De partij gaat verder zodra het bord er weer is. Of speel verder op het scherm.",
        "La partie reprend dès que l'échiquier est de retour. Ou continuez à l'écran.",
        "La partida sigue cuando vuelva el tablero. O sigue jugando en la pantalla.",
        "La partita continua quando la scacchiera torna. Oppure continua sullo schermo.",
    ),
    "back_text": (
        "To change over, all pieces have to stand as in the game. Setting them up costs none of your time.",
        "Zum Wechseln müssen alle Figuren wie in der Partie stehen. Das Aufstellen kostet keine Bedenkzeit.",
        "Om te wisselen moeten alle stukken staan zoals in de partij. Het opstellen kost geen bedenktijd.",
        "Pour changer, toutes les pièces doivent être placées comme dans la partie. Cela ne coûte pas de temps de réflexion.",
        "Para cambiar, todas las piezas deben estar como en la partida. Colocarlas no gasta tu tiempo.",
        "Per cambiare, tutti i pezzi devono stare come nella partita. Sistemarli non consuma il tuo tempo.",
    ),
    "where": ("Your moves", "Deine Züge", "Je zetten", "Vos coups", "Tus jugadas", "Le tue mosse"),
    "here": ("on the screen", "am Bildschirm", "op het scherm", "à l'écran", "en la pantalla", "sullo schermo"),
    "to_board": ("On the board", "Am Brett", "Op het bord", "Sur l'échiquier", "En el tablero", "Sulla scacchiera"),
    "board_is_there": (
        "The board is connected. Play on it.",
        "Das Brett ist verbunden. Spiel darauf.",
        "Het bord is verbonden. Speel daarop.",
        "L'échiquier est connecté. Jouez dessus.",
        "El tablero está conectado. Juega en él.",
        "La scacchiera è collegata. Gioca su di essa.",
    ),
    "not_now": ("Not possible now.", "Das geht gerade nicht.", "Dat kan nu niet.", "Impossible pour le moment.", "Ahora no es posible.", "Ora non è possibile."),
    "cannot_join": (
        "This board cannot join a running game. Finish it on the screen.",
        "Dieses Brett kann nicht in eine laufende Partie einsteigen. Spiel sie am Bildschirm zu Ende.",
        "Dit bord kan niet instappen in een lopende partij. Speel die op het scherm uit.",
        "Cet échiquier ne peut pas rejoindre une partie en cours. Terminez-la à l'écran.",
        "Este tablero no puede entrar en una partida en curso. Termínala en la pantalla.",
        "Questa scacchiera non può entrare in una partita in corso. Finiscila sullo schermo.",
    ),
    "not_there": (
        "The board is not connected.",
        "Das Brett ist nicht verbunden.",
        "Het bord is niet verbonden.",
        "L'échiquier n'est pas connecté.",
        "El tablero no está conectado.",
        "La scacchiera non è collegata.",
    ),
    "not_taken": (
        "PicoChess has not taken this move.",
        "PicoChess hat diesen Zug nicht angenommen.",
        "PicoChess heeft deze zet niet aangenomen.",
        "PicoChess n'a pas accepté ce coup.",
        "PicoChess no ha aceptado esta jugada.",
        "PicoChess non ha accettato questa mossa.",
    ),
}

#: The tile in the menu "Display"
TILE: dict[str, tuple[str, str, str, str, str, str]] = {
    "display.below": ("At the bottom", "Unten stehen", "Onderaan", "En bas", "Abajo", "In basso"),
    "display.below_own": ("Your own pieces", "Deine Figuren", "Je eigen stukken", "Vos pièces", "Tus piezas", "I tuoi pezzi"),
    "display.below_white": ("Always White", "Immer Weiß", "Altijd wit", "Toujours les blancs", "Siempre las blancas", "Sempre il bianco"),
}

SCREEN_TEXTS: dict[str, dict[str, str]] = {
    language: {
        **{"screen." + key: words[number] for key, words in WORDS.items()},
        **{key: words[number] for key, words in TILE.items()},
    }
    for number, language in enumerate(LANGUAGES)
}
