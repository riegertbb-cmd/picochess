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

"""Which speakers there are (fork).

A speaker is a folder ``talker/voices/<language>/<name>`` with clips. The user may add speakers or take them away, and
an update may bring or remove some, so nothing here relies on a list that was written once:

* ``choose()`` finds somebody who speaks when the chosen speaker is gone, so that PicoChess never falls silent.
* ``menu()`` completes ``voices.ini`` of the clock menu with what is really there.
* ``added()`` tells which speakers do not belong to the project; the page shows a note about their rights.
"""

import logging
import os
from pathlib import Path

from configobj import ConfigObj, ConfigObjError  # type: ignore

import licenses

logger = logging.getLogger(__name__)

VOICES = Path("talker", "voices")
LANGUAGES = ("en", "de", "nl", "fr", "es", "it")  # the clock menu has a name for these only
FREE = {"de": "thorsten", "en": "clara"}  # belong to every installation, free licence, all clips
NO_SPEECH = "beeper"  # en:beeper has tones only
MUTE = "mute"


def speaks(folder: Path) -> bool:
    """Is this a folder with clips?"""
    try:
        with os.scandir(folder) as entries:
            return any(entry.name.endswith(".ogg") for entry in entries)
    except OSError:
        return False


def names(language: str) -> list[str]:
    """The speakers of a language that have clips, in alphabetical order."""
    try:
        folders = sorted(path for path in (VOICES / language).iterdir() if not path.name.startswith("."))
    except OSError:
        return []
    return [folder.name for folder in folders if speaks(folder)]


def choose(language: str, name: str) -> str | None:
    """Return "language/name" of the speaker, or of the one who stands in: same language first, then English.

    Nobody stands in for "mute" and for the tones: who has chosen these wants no speech.
    """
    if name in (MUTE, NO_SPEECH):
        return f"{language}/{name}" if speaks(VOICES / language / name) else None
    for tongue in (language, "en", "de"):
        there = [one for one in names(tongue) if one != NO_SPEECH]
        for one in ([name] if tongue == language else []) + [FREE.get(tongue, "")] + there:
            if one in there:
                return f"{tongue}/{one}"
    return None


def resolve(voice: str | None) -> str | None:
    """Return a setting such as "en:christina" with the speaker who really speaks; what says "nobody" stays as it is."""
    if not voice or voice.strip().lower() in ("none", MUTE):
        return voice
    language, separator, name = voice.strip().partition(":")
    found = choose(language.strip().lower(), name.strip()) if separator else choose("en", language)
    return found.replace("/", ":") if found else voice


def free_folder(language: str) -> Path | None:
    """The folder of the free speaker of this language, who has every clip."""
    folder = VOICES / language / FREE.get(language, "")
    return folder if language in FREE and speaks(folder) else None


def _read(path: Path) -> dict:
    try:
        return ConfigObj(str(path)).dict()
    except (ConfigObjError, OSError, UnicodeDecodeError) as error:
        logger.warning("cannot read %s: %s", path, error)
        return {}


def _texts(name: str, *tables) -> dict:
    """The name of a speaker in the three widths of the clocks, from the first table that has all of them."""
    for table in tables:
        entry = table.get(name) if isinstance(table, dict) else None
        if isinstance(entry, dict) and all(isinstance(entry.get(size), str) for size in ("small", "medium", "large")):
            return {size: entry[size] for size in ("small", "medium", "large")}
    plain = "".join(sign if sign.isascii() and sign.isalnum() else " " for sign in name).strip() or "?"
    return {"small": plain[:6], "medium": plain[:8].capitalize(), "large": plain[:11].capitalize()}


def menu() -> ConfigObj:
    """Return the speakers for the clock menu: those of voices.ini that exist, then all others that exist.

    voices.ini is written at the installation and never again; it may name speakers that are gone and miss new ones.
    """
    own, delivered = _read(VOICES / "voices.ini"), _read(Path("voices-example.ini"))
    found = ConfigObj()
    for language in [*(key for key in own if key in LANGUAGES), *(key for key in LANGUAGES if key not in own)]:
        there = [name for name in names(language) if name != NO_SPEECH]
        entries = own.get(language)
        listed: dict = entries if isinstance(entries, dict) else {}
        order = [name for name in listed if name in there] + [name for name in there if name not in listed]
        if order:
            found[language] = {name: _texts(name, listed, delivered.get(language)) for name in order}
    return found


def added(language: str) -> list[str]:
    """The speakers of a language that are not part of this project: the user has added them."""
    try:
        known = {entry["name"] for entry in licenses.components() if entry["section"] == "voices"}
    except (OSError, ValueError, KeyError, TypeError) as error:
        logger.warning("cannot read the list of licences: %s", error)
        return []
    own = {name.split(" (")[0] for name in known}
    return [name for name in names(language) if f"{language}: {name}" not in own]
