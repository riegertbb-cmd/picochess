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

"""Third-party components, their licences and sources. Standard library only.

``components.json`` is the only list. The page ``/licenses``, ``THIRD-PARTY.md``
(written with ``python3 -m licenses``) and the source notes beside the chess
engines (``engine_notes.py``) are all made from it.
"""

import json
from pathlib import Path

FOLDER = Path(__file__).parent
TEXTS = FOLDER / "texts"
LANGUAGES = ("de", "en")

SECTIONS = {
    "program": ("Programm", "Program"),
    "web": ("Weboberfläche: Skripte, Schriften, Bilder", "Web client: scripts, fonts, images"),
    "data": ("Bücher, Partien, Dokumente", "Books, games, documents"),
    "voices": ("Stimmen", "Voices"),
    "engines": ("Schachprogramme (Paket small)", "Chess engines (package small)"),
    "nets": ("Netze für Lc0", "Nets for Lc0"),
    "scripts": ("Skript-Engines", "Script engines"),
    "large": ("Nur im Paket large", "Package large only"),
    "python": ("Python-Pakete", "Python packages"),
    "system": ("Betriebssystem und andere Plattformen", "Operating system and other platforms"),
}

STATUS = {
    "clear": ("belegt", "on record"),
    "likely": ("wahrscheinlich", "likely"),
    "unclear": ("ungeklärt", "unclear"),
    "restricted": ("eingeschränkt oder widersprüchlich", "restricted or conflicting"),
}

PAGE = {
    "title": ("Lizenzen und Quellen", "Licences and sources"),
    "intro": (
        "PicoChess ist freie Software unter der GNU General Public License, Version 3 oder später, ohne jede "
        "Gewährleistung. Der Quelltext dieses Forks liegt unter https://github.com/riegertbb-cmd/picochess.",
        "PicoChess is free software under the GNU General Public License, version 3 or later, without any "
        "warranty. The source of this fork is at https://github.com/riegertbb-cmd/picochess.",
    ),
    "honest": (
        "Einige Bestandteile, die PicoChess heute noch mitbringt oder herunterlädt, haben ungeklärte oder "
        "eingeschränkte Rechte. Sie sind unten so gekennzeichnet. Diese Liste ist keine Rechtsberatung. "
        "Stand: 25.12.2026.",
        "Some components that PicoChess still brings or downloads today have unclear or restricted rights. "
        "They are marked below. This list is not legal advice. As of 25 December 2026.",
    ),
    "name": ("Bestandteil", "Component"),
    "version": ("Version", "Version"),
    "author": ("Urheber", "Author"),
    "license": ("Lizenz", "Licence"),
    "source": ("Quelle", "Source"),
    "status": ("Stand", "Status"),
    "unknown": ("unbekannt", "unknown"),
    "texts": ("Lizenztexte", "Licence texts"),
    "back": ("♟ Zum Brett", "♟ To the board"),
    "list": ("‹ Alle Lizenzen", "‹ All licences"),
    "broken": (
        "Die Liste der Lizenzen kann nicht gelesen werden. Sie liegt im Quelltext dieses Forks unter "
        "https://github.com/riegertbb-cmd/picochess.",
        "The list of licences cannot be read. It is in the source of this fork at "
        "https://github.com/riegertbb-cmd/picochess.",
    ),
}


def pick(pair, language: str) -> str:
    return pair[0] if language == "de" else pair[1]


def components() -> list[dict]:
    return json.loads((FOLDER / "components.json").read_text(encoding="utf-8"))["components"]


def sections() -> list[tuple[str, list[dict]]]:
    everything = components()
    return [(key, [entry for entry in everything if entry["section"] == key]) for key in SECTIONS]


def notice(language: str) -> str:
    """The note about content that the user adds, as one paragraph."""
    path = FOLDER / f"notice.{'de' if language == 'de' else 'en'}.txt"
    return " ".join(path.read_text(encoding="utf-8").split())


def text_names() -> list[str]:
    return sorted(path.stem for path in TEXTS.glob("*.txt"))


def markdown() -> str:
    """The content of THIRD-PARTY.md."""
    both = lambda pair: f"{pair[1]} / {pair[0]}"  # noqa: E731
    cell = lambda value: value.replace("|", "\\|")  # noqa: E731
    lines = [
        "# Third-party components / Fremde Bestandteile",
        "",
        "<!-- Made from licenses/components.json with: python3 -m licenses. Do not edit by hand. -->",
        "",
        f"{PAGE['intro'][1]} {PAGE['honest'][1]}",
        "",
        f"{PAGE['intro'][0]} {PAGE['honest'][0]}",
        "",
        notice("en"),
        "",
        notice("de"),
        "",
        "Licence texts / Lizenztexte: [`licenses/texts/`](licenses/texts).",
        "",
        "Status: " + ", ".join(f"{en} = {de}" for de, en in STATUS.values()) + ".",
    ]
    for key, entries in sections():
        lines += ["", f"## {both(SECTIONS[key])}", ""]
        heads = [both(PAGE[head]) for head in ("name", "version", "author", "license", "source", "status")]
        lines.append("| " + " | ".join(heads) + " |")
        lines.append("|" + "---|" * len(heads))
        for entry in entries:
            row = [
                entry["name"],
                entry["version"] or "–",
                entry["author"] or "unknown",
                entry["license"] or "unknown",
                entry["source"] or "–",
                STATUS[entry["status"]][1],
            ]
            lines.append("| " + " | ".join(cell(value) for value in row) + " |")
        noted = [entry for entry in entries if "note" in entry]
        if noted:
            lines.append("")
            lines += [f"- **{entry['name']}:** {entry['note']['en']} / {entry['note']['de']}" for entry in noted]
    return "\n".join(lines) + "\n"
