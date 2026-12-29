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

"""What the pages for signing in say when something cannot be done: key -> (English, German)."""

from __future__ import annotations

from typing import Dict, Tuple

from web import words

REASONS: Dict[str, Tuple[str, str]] = {
    "admin_only": ("Only an administrator may do that.", "Das darf nur ein Verwalter."),
    "code": ("This is not the setup code, or it is too old.", "Das ist nicht der Einrichtungscode, oder er ist zu alt."),
    "confirm": (
        "An administrator or somebody who may add users has to allow this with their password.",
        "Das muss ein Verwalter oder ein berechtigter Benutzer mit seinem Passwort erlauben.",
    ),
    "confirm_admin": (
        "An administrator has to allow this with their password.",
        "Das muss ein Verwalter mit seinem Passwort erlauben.",
    ),
    "disk": ("This could not be saved.", "Das ließ sich nicht speichern."),
    "last_admin": (
        "This is the only administrator. Make somebody else one first.",
        "Das ist der einzige Verwalter. Mach zuerst jemand anderen zum Verwalter.",
    ),
    "may_not_add": (
        "You may not add users. An administrator can allow you to.",
        "Du darfst keine Benutzer anlegen. Ein Verwalter kann es dir erlauben.",
    ),
    "name_twice": (
        "Several players have this name. Please take another one.",
        "Mehrere Spieler heißen so. Nimm bitte einen anderen Namen.",
    ),
    "newer": (
        "The accounts were written by a newer version of PicoChess. Please install the update again.",
        "Die Anmeldungen stammen von einer neueren Version. Spiel bitte das Update wieder ein.",
    ),
    "no_password": ("This user needs a password first.", "Dieser Benutzer braucht zuerst ein Passwort."),
    "password": ("This is no password.", "Das ist kein Passwort."),
    "password_long": ("The password is too long.", "Das Passwort ist zu lang."),
    "password_old": ("Your own password is not right.", "Dein eigenes Passwort stimmt nicht."),
    "password_short": ("The password needs at least 4 characters.", "Das Passwort braucht mindestens 4 Zeichen."),
    "password_short_admin": (
        "The password of an administrator needs at least 8 characters.",
        "Das Passwort eines Verwalters braucht mindestens 8 Zeichen.",
    ),
    "password_wrong": ("This password is not right.", "Dieses Passwort stimmt nicht."),
    "request": ("PicoChess did not understand that.", "Das hat PicoChess nicht verstanden."),
    "sign_in": ("Please sign in first.", "Bitte melde dich zuerst an."),
    "starting": ("PicoChess is still starting. One moment, please.", "PicoChess startet noch. Einen Moment, bitte."),
    "too_often": (
        "Too many wrong attempts. Please wait {n} seconds.",
        "Zu viele falsche Versuche. Bitte {n} Sekunden warten.",
    ),
    "unknown": ("There is no such user.", "Diesen Benutzer gibt es nicht."),
    "wrong": ("Name or password is not right.", "Name oder Passwort stimmt nicht."),
}


def say(reason: str, language: str, seconds: int = 0) -> str:
    english, german = REASONS[reason]
    return words.say(german, english, language).replace("{n}", str(seconds))
