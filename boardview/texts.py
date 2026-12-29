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

"""The words of the board view, in the languages of the web page."""

# "{piece}" is "Rook (white)": the colour follows in brackets, so that no language has to bend the words.
TEXTS: dict[str, dict[str, str]] = {
    "en": {
        "K": "King", "Q": "Queen", "R": "Rook", "B": "Bishop", "N": "Knight", "P": "Pawn",
        "white": "white", "black": "black",
        "move": "{piece}: from {source} to {target}",
        "remove": "{piece} on {source}: take away",
        "put": "{piece}: put on {target}",
        "aside": "{piece} on {source}: set aside for a moment",
        "one_more": "then one more",
        "more": "then {count} more",
        "resign": "To resign: king to {target}",
        "resigning": "Leave the king on {target} to resign",
    },
    "de": {
        "K": "König", "Q": "Dame", "R": "Turm", "B": "Läufer", "N": "Springer", "P": "Bauer",
        "white": "weiß", "black": "schwarz",
        "move": "{piece}: von {source} nach {target}",
        "remove": "{piece} auf {source}: wegnehmen",
        "put": "{piece}: auf {target} stellen",
        "aside": "{piece} auf {source}: kurz zur Seite stellen",
        "one_more": "danach noch 1 Handgriff",
        "more": "danach noch {count} Handgriffe",
        "resign": "Zum Aufgeben König auf {target}",
        "resigning": "König auf {target} stehen lassen heißt aufgeben",
    },
    "nl": {
        "K": "Koning", "Q": "Dame", "R": "Toren", "B": "Loper", "N": "Paard", "P": "Pion",
        "white": "wit", "black": "zwart",
        "move": "{piece}: van {source} naar {target}",
        "remove": "{piece} op {source}: wegnemen",
        "put": "{piece}: op {target} zetten",
        "aside": "{piece} op {source}: even opzij zetten",
        "one_more": "daarna nog 1 handeling",
        "more": "daarna nog {count} handelingen",
        "resign": "Opgeven: koning op {target}",
        "resigning": "Koning op {target} laten staan is opgeven",
    },
    "fr": {
        "K": "Roi", "Q": "Dame", "R": "Tour", "B": "Fou", "N": "Cavalier", "P": "Pion",
        "white": "blanc", "black": "noir",
        "move": "{piece} : de {source} à {target}",
        "remove": "{piece} en {source} : à enlever",
        "put": "{piece} : à poser en {target}",
        "aside": "{piece} en {source} : à mettre de côté un instant",
        "one_more": "puis encore 1 geste",
        "more": "puis encore {count} gestes",
        "resign": "Pour abandonner : roi en {target}",
        "resigning": "Laisser le roi en {target}, c'est abandonner",
    },
    "es": {
        "K": "Rey", "Q": "Dama", "R": "Torre", "B": "Alfil", "N": "Caballo", "P": "Peón",
        "white": "blancas", "black": "negras",
        "move": "{piece}: de {source} a {target}",
        "remove": "{piece} en {source}: quitar",
        "put": "{piece}: colocar en {target}",
        "aside": "{piece} en {source}: apartar un momento",
        "one_more": "luego 1 más",
        "more": "luego {count} más",
        "resign": "Para abandonar: rey a {target}",
        "resigning": "Dejar el rey en {target} es abandonar",
    },
    "it": {
        "K": "Re", "Q": "Donna", "R": "Torre", "B": "Alfiere", "N": "Cavallo", "P": "Pedone",
        "white": "bianco", "black": "nero",
        "move": "{piece}: da {source} a {target}",
        "remove": "{piece} in {source}: togliere",
        "put": "{piece}: mettere in {target}",
        "aside": "{piece} in {source}: mettere da parte un momento",
        "one_more": "poi ancora 1 spostamento",
        "more": "poi ancora {count} spostamenti",
        "resign": "Per abbandonare: re in {target}",
        "resigning": "Lasciare il re in {target} significa abbandonare",
    },
}

# The square on which the own king resigns (kingsign.py), on the clocks, English and German: web, 11, 8 and
# 6 characters. The other languages stand in dgt/fork_texts.py.
RESIGN_TEXT_ID = "resign_square"
RESIGN_CLOCK_TEXTS = (
    ("To resign: king to {}", "resign K{}", "resgn {}", "end {}"),
    ("Aufgeben: König auf {}", "aufgeben {}", "aufg. {}", "auf {}"),
)

# The entry of the display menu, for web/menu_translate.py.
MENU_TEXTS: dict[str, dict[str, str]] = {
    "en": {"display.hints": "Setup help", "display.hints_blink": "Blinking", "display.hints_steady": "Steady"},
    "de": {"display.hints": "Aufstellhilfe", "display.hints_blink": "Blinkend", "display.hints_steady": "Ruhig"},
    "nl": {"display.hints": "Opstelhulp", "display.hints_blink": "Knipperend", "display.hints_steady": "Rustig"},
    "fr": {"display.hints": "Aide au placement", "display.hints_blink": "Clignotant", "display.hints_steady": "Fixe"},
    "es": {"display.hints": "Ayuda al colocar", "display.hints_blink": "Parpadeante", "display.hints_steady": "Fija"},
    "it": {"display.hints": "Aiuto disposizione", "display.hints_blink": "Lampeggiante", "display.hints_steady": "Fisso"},
}
