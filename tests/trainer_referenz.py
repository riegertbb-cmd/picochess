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

"""A second, slow way to tell which moves the trainer allows.

It is written without python-chess and without a look at ``trainer/regeln.py``:
squares are names, pieces are letters, and every move is found by walking over
the board. The tests compare the trainer with it on many positions, with and
without kings.

The rules: pieces move as in chess, castling and en passant included; a king of
the side to move is never left in check; a side without a king cannot be in
check; no king is ever captured.
"""

LINIEN = "abcdefgh"
GERADE = ((1, 0), (-1, 0), (0, 1), (0, -1))
SCHRAEG = ((1, 1), (1, -1), (-1, 1), (-1, -1))
SPRUENGE = ((1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1), (-2, 1), (-1, 2))
ROCHADEN = {
    # letter of the right: (king from, king to, rook from, rook to, squares that must be empty)
    "K": ("e1", "g1", "h1", "f1", ("f1", "g1")),
    "Q": ("e1", "c1", "a1", "d1", ("b1", "c1", "d1")),
    "k": ("e8", "g8", "h8", "f8", ("f8", "g8")),
    "q": ("e8", "c8", "a8", "d8", ("b8", "c8", "d8")),
}


def xy(feld):
    return LINIEN.index(feld[0]), int(feld[1]) - 1


def name(x, y):
    return LINIEN[x] + str(y + 1) if 0 <= x < 8 and 0 <= y < 8 else None


def farbe(stein):
    return "w" if stein.isupper() else "b"


def andere(seite):
    return "b" if seite == "w" else "w"


class Stellung:
    """Pieces as ``{"e4": "R"}`` (capital letters are White), the side to move, castling rights and the en passant square."""

    def __init__(self, steine, am_zug, rochade="", ep=None):
        self.steine = dict(steine)
        self.am_zug = am_zug
        self.rochade = "".join(recht for recht in "KQkq" if recht in rochade)
        self.ep = ep

    @classmethod
    def aus_fen(cls, fen):
        """Read the first four parts of a FEN."""
        reihen, am_zug, rochade, ep = fen.split()[:4]
        steine = {}
        for y, reihe in zip(range(7, -1, -1), reihen.split("/")):
            x = 0
            for zeichen in reihe:
                if zeichen.isdigit():
                    x += int(zeichen)
                else:
                    steine[name(x, y)] = zeichen
                    x += 1
        return cls(steine, am_zug, "" if rochade == "-" else rochade, None if ep == "-" else ep)

    # --- what attacks a square

    def angreifer(self, feld, seite, steine=None):
        """Return the squares of the pieces of ``seite`` that attack ``feld``."""
        steine = self.steine if steine is None else steine
        x, y = xy(feld)
        treffer = []
        vor = 1 if seite == "w" else -1
        for dx in (-1, 1):
            von = name(x + dx, y - vor)
            if von and steine.get(von) == ("P" if seite == "w" else "p"):
                treffer.append(von)
        for dx, dy in SPRUENGE:
            von = name(x + dx, y + dy)
            if von and steine.get(von) == ("N" if seite == "w" else "n"):
                treffer.append(von)
        for dx, dy in GERADE + SCHRAEG:
            von = name(x + dx, y + dy)
            if von and steine.get(von) == ("K" if seite == "w" else "k"):
                treffer.append(von)
        for richtungen, arten in ((GERADE, "RQ"), (SCHRAEG, "BQ")):
            for dx, dy in richtungen:
                weit = 1
                while True:
                    von = name(x + dx * weit, y + dy * weit)
                    if von is None:
                        break
                    stein = steine.get(von)
                    if stein is not None:
                        if farbe(stein) == seite and stein.upper() in arten:
                            treffer.append(von)
                        break
                    weit += 1
        return sorted(treffer)

    def koenig(self, seite):
        for feld, stein in self.steine.items():
            if stein == ("K" if seite == "w" else "k"):
                return feld
        return None

    def im_schach(self, seite=None):
        seite = self.am_zug if seite is None else seite
        koenig = self.koenig(seite)
        return bool(koenig and self.angreifer(koenig, andere(seite)))

    # --- how a piece moves on an empty board

    @staticmethod
    def kann_gehen(stein, von, nach):
        """Tell whether the piece gets from ``von`` to ``nach`` if nothing else is on the board (pawns: by moving or capturing)."""
        (x1, y1), (x2, y2) = xy(von), xy(nach)
        dx, dy = x2 - x1, y2 - y1
        if dx == 0 and dy == 0:
            return False
        art = stein.upper()
        if art == "N":
            return (abs(dx), abs(dy)) in ((1, 2), (2, 1))
        if art == "K":
            return max(abs(dx), abs(dy)) == 1
        if art == "R":
            return dx == 0 or dy == 0
        if art == "B":
            return abs(dx) == abs(dy)
        if art == "Q":
            return dx == 0 or dy == 0 or abs(dx) == abs(dy)
        vor = 1 if stein == "P" else -1
        if dy == vor and abs(dx) <= 1:
            return True
        return dx == 0 and dy == 2 * vor and y1 == (1 if stein == "P" else 6)

    @staticmethod
    def zwischen(von, nach):
        """Return the squares strictly between two squares on one line."""
        (x1, y1), (x2, y2) = xy(von), xy(nach)
        dx, dy = x2 - x1, y2 - y1
        if not (dx == 0 or dy == 0 or abs(dx) == abs(dy)):
            return []
        schritte = max(abs(dx), abs(dy))
        sx, sy = (dx > 0) - (dx < 0), (dy > 0) - (dy < 0)
        return [name(x1 + sx * i, y1 + sy * i) for i in range(1, schritte)]

    # --- moves

    def ist_ep(self, zug):
        """Tell whether a pawn of the side to move captures en passant with this move."""
        von, nach = zug[:2], zug[2:4]
        stein = self.steine.get(von)
        if stein is None or farbe(stein) != self.am_zug or stein.upper() != "P" or self.ep != nach:
            return False
        (x1, y1), (x2, y2) = xy(von), xy(nach)
        vor = 1 if self.am_zug == "w" else -1
        geschlagen = self.steine.get(name(x2, y1))
        return abs(x2 - x1) == 1 and y2 - y1 == vor and nach not in self.steine and geschlagen == ("p" if self.am_zug == "w" else "P")

    def geht(self, zug, koenige_schlagbar=False):
        """Tell whether the piece could make this move if kings did not matter (castling aside)."""
        von, nach = zug[:2], zug[2:4]
        stein = self.steine.get(von)
        if stein is None or farbe(stein) != self.am_zug or not self.kann_gehen(stein, von, nach):
            return False
        ziel = self.steine.get(nach)
        if ziel is not None and farbe(ziel) == self.am_zug:
            return False
        if ziel is not None and ziel.upper() == "K" and not koenige_schlagbar:
            return False
        if any(feld in self.steine for feld in self.zwischen(von, nach)):
            return False
        letzte = "8" if self.am_zug == "w" else "1"
        wandelt = stein.upper() == "P" and nach[1] == letzte
        if wandelt != (len(zug) == 5) or (wandelt and zug[4] not in "qrbn"):
            return False
        if stein.upper() == "P":
            if von[0] == nach[0]:
                return ziel is None
            return ziel is not None or self.ist_ep(zug)
        return True

    def rochade_geht(self, recht):
        if recht not in self.rochade or farbe(recht) != self.am_zug:
            return False
        k_von, k_nach, t_von, t_nach, leer = ROCHADEN[recht]
        if self.steine.get(k_von) != ("K" if self.am_zug == "w" else "k"):
            return False
        if self.steine.get(t_von) != ("R" if self.am_zug == "w" else "r"):
            return False
        if any(feld in self.steine for feld in leer):
            return False
        gegner = andere(self.am_zug)
        ohne = {feld: stein for feld, stein in self.steine.items() if feld != k_von}
        if self.angreifer(k_von, gegner) or self.angreifer(t_nach, gegner, ohne):
            return False
        return not self.nach(k_von + k_nach).im_schach(self.am_zug)

    def nach(self, zug):
        """Return the position after a move, whoever's king is in check then."""
        von, nach = zug[:2], zug[2:4]
        steine = dict(self.steine)
        stein = steine.pop(von)
        rochade = self.rochade
        ep = None
        if stein.upper() == "K" and abs(xy(von)[0] - xy(nach)[0]) == 2:
            for recht, (k_von, k_nach, t_von, t_nach, _leer) in ROCHADEN.items():
                if (k_von, k_nach) == (von, nach):
                    steine[t_nach] = steine.pop(t_von)
        if stein.upper() == "P":
            if self.ist_ep(zug):
                del steine[name(xy(nach)[0], xy(von)[1])]
            if abs(xy(von)[1] - xy(nach)[1]) == 2:
                ep = name(xy(von)[0], (xy(von)[1] + xy(nach)[1]) // 2)
            if len(zug) == 5:
                stein = zug[4].upper() if stein == "P" else zug[4]
        steine[nach] = stein
        for recht, (k_von, _k_nach, t_von, _t_nach, _leer) in ROCHADEN.items():
            if von in (k_von, t_von) or nach == t_von:
                rochade = rochade.replace(recht, "")
        return Stellung(steine, andere(self.am_zug), rochade, ep)

    def zuege(self):
        """Return all allowed moves as a set of words like ``e2e4`` and ``e7e8q``."""
        kandidaten = []
        for von, stein in self.steine.items():
            if farbe(stein) != self.am_zug:
                continue
            for x in range(8):
                for y in range(8):
                    nach = name(x, y)
                    letzte = "8" if self.am_zug == "w" else "1"
                    if stein.upper() == "P" and nach[1] == letzte:
                        kandidaten.extend(von + nach + figur for figur in "qrbn")
                    else:
                        kandidaten.append(von + nach)
        erlaubt = set()
        for zug in kandidaten:
            if self.geht(zug) and not self.nach(zug).im_schach(self.am_zug):
                erlaubt.add(zug)
        for recht, (k_von, k_nach, _t_von, _t_nach, _leer) in ROCHADEN.items():
            if self.rochade_geht(recht):
                erlaubt.add(k_von + k_nach)
        return erlaubt

    # --- is a reason true?

    def grund_stimmt(self, zug, grund):
        """Tell whether what a reason says is true of a move that is not allowed."""
        von, nach = zug[:2], zug[2:4]
        stein = self.steine.get(von)
        ziel = self.steine.get(nach)
        ich, gegner = self.am_zug, andere(self.am_zug)
        if grund == "kein_stein":
            return stein is None
        if grund == "falsche_farbe":
            return stein is not None and farbe(stein) == gegner
        if stein is None or farbe(stein) != ich:
            return False
        art = stein.upper()
        (x1, y1), (x2, y2) = xy(von), xy(nach)
        vor = 1 if ich == "w" else -1

        if grund.startswith("rochade_"):
            rechte = [recht for recht, daten in ROCHADEN.items() if daten[:2] == (von, nach) and farbe(recht) == ich]
            if art != "K" or not rechte:
                return False
            recht = rechte[0]
            _k_von, _k_nach, t_von, t_nach, leer = ROCHADEN[recht]
            if self.steine.get(t_von) != ("R" if ich == "w" else "r"):
                return False  # without a rook in the corner it is no castling
            if grund == "rochade_recht_weg":
                return recht not in self.rochade
            if grund == "rochade_versperrt":
                return any(feld in self.steine for feld in leer)
            if grund == "rochade_im_schach":
                return bool(self.angreifer(von, gegner))
            ohne = {feld: s for feld, s in self.steine.items() if feld != von}
            if grund == "rochade_durch_schach":
                return bool(self.angreifer(t_nach, gegner, ohne))
            fertig = dict(ohne)
            fertig[t_nach] = fertig.pop(t_von, stein)
            return bool(self.angreifer(nach, gegner, fertig))

        if grund == "zielfeld_eigen":
            return von != nach and ziel is not None and farbe(ziel) == ich
        schraeg_vor = art == "P" and abs(x2 - x1) == 1 and y2 - y1 == vor
        if grund == "enpassant_nicht_sofort":
            neben = self.steine.get(name(x2, y1))
            return schraeg_vor and ziel is None and not self.ist_ep(zug) and y1 == (4 if ich == "w" else 3) and neben == ("p" if ich == "w" else "P")
        if grund == "bauer_nichts_zu_schlagen":
            return schraeg_vor and ziel is None and not self.ist_ep(zug)
        gerade_vor = art == "P" and x1 == x2 and (y2 - y1 == vor or (y2 - y1 == 2 * vor and y1 == (1 if ich == "w" else 6)))
        if grund == "bauer_schlaegt_schraeg":
            return gerade_vor and ziel is not None and farbe(ziel) == gegner
        if grund == "bauer_blockiert":
            return gerade_vor and abs(y2 - y1) == 2 and name(x1, y1 + vor) in self.steine
        if grund == "gangart":
            for recht, daten in ROCHADEN.items():
                if art == "K" and daten[:2] == (von, nach) and farbe(recht) == ich and self.steine.get(daten[2]) == ("R" if ich == "w" else "r"):
                    return False  # that is castling, and it has a reason of its own
            return not self.kann_gehen(stein, von, nach)
        if grund == "weg_versperrt":
            return art in "RBQ" and self.kann_gehen(stein, von, nach) and any(f in self.steine for f in self.zwischen(von, nach))

        # The remaining reasons are about a move the piece could make.
        voll = zug if len(zug) == 5 or not (art == "P" and nach[1] == ("8" if ich == "w" else "1")) else zug + "q"
        if not self.geht(voll, koenige_schlagbar=True):
            return False
        if grund == "koenig_schlagen":
            return ziel is not None and ziel.upper() == "K"
        koenig = self.koenig(ich)
        if koenig is None:
            return False
        danach = self.nach(voll)
        if grund == "koenig_ins_schach":
            return art == "K" and bool(danach.angreifer(nach, gegner))
        if art == "K":
            return False
        geber = self.angreifer(koenig, gegner)
        bleibt = [feld for feld in danach.angreifer(koenig, gegner) if feld in geber]
        offen = bool(danach.angreifer(koenig, gegner))
        if grund == "doppelschach":
            return len(geber) >= 2 and offen
        if grund == "koenig_im_schach":
            return len(geber) == 1 and bool(bleibt)
        neu = offen and len(geber) < 2 and not bleibt
        if grund == "enpassant_deckt_koenig_auf":
            return neu and self.ist_ep(voll)
        if grund == "gefesselt":
            return neu and not self.ist_ep(voll)
        raise ValueError(grund)

    # --- one piece alone

    def allein(self, figur, am_ziel, grenze=200000):
        """Return the smallest number of moves of the piece on ``figur`` after which ``am_ziel(position, square)`` holds, the other side never moving."""
        start = Stellung(self.steine, self.am_zug, self.rochade, self.ep)
        if am_ziel(start, figur):
            return 0
        gesehen = {(tuple(sorted(start.steine.items())), start.rochade, figur)}
        rand = [(start, figur)]
        zugzahl = 0
        while rand:
            zugzahl += 1
            weiter = []
            for lage, feld in rand:
                for zug in sorted(lage.zuege()):
                    if zug[:2] != feld:
                        continue
                    neu = lage.nach(zug)
                    neu.am_zug = lage.am_zug
                    neu.ep = None
                    schluessel = (tuple(sorted(neu.steine.items())), neu.rochade, zug[2:4])
                    if schluessel in gesehen:
                        continue
                    if am_ziel(neu, zug[2:4]):
                        return zugzahl
                    gesehen.add(schluessel)
                    if len(gesehen) > grenze:
                        raise RuntimeError("zu viele Stellungen")
                    weiter.append((neu, zug[2:4]))
            rand = weiter
        return None
