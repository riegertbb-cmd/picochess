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

So far: what the player is told when a move does not count. The sentences of a
lesson itself are in its file.
"""

from __future__ import annotations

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
