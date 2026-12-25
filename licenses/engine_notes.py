#!/usr/bin/env python3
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

"""Put a source note and the licence text beside every chess engine.

Usage: engine_notes.py ENGINES_FOLDER. Called by install-engines.sh and
install-picochess.sh. It only adds files of its own: ``<name>.source.txt`` (for
Lc0 nets one ``SOURCES.txt``) and ``COPYING.<licence>.txt``. The details of the
list are only claimed for a file whose checksum is the recorded one: an engine of
the same name that somebody replaced is named as not surveyed. Folders that are
links are left alone: the engine updater links to the live folders while it works.
Standard library only.
"""

import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

FOLDER = Path(__file__).resolve().parent
ARCHITECTURES = ("aarch64", "x86_64")
# files beside the engines that are not engines
NOT_ENGINES = {".ini", ".uci", ".txt", ".rc", ".md", ".bin", ".nnue", ".dll", ".json", ".copyright"}


def components() -> list[dict]:
    return json.loads((FOLDER / "components.json").read_text(encoding="utf-8"))["components"]


def known() -> dict[str, dict]:
    return {name: entry for entry in components() for name in entry.get("engine_files", ())}


def checksum(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while block := file.read(1 << 20):
            digest.update(block)
    return digest.hexdigest()


def compare(path: Path, name: str, entry: dict | None, architecture: str = "") -> str:
    """Return "same" for the surveyed file, "other" for a different one and "unchecked" when nobody can tell."""
    recorded = (entry or {}).get("sha256", {}).get(name)
    if not recorded or not path.is_file():
        return "unchecked"
    if checksum(path) in recorded:
        return "same"
    # only the files for aarch64 were surveyed; nets are the same on all machines
    return "unchecked" if architecture not in ("", "aarch64") else "other"


def note(name: str, entry: dict | None, state: str = "unchecked") -> str:
    if entry is None:
        lines = [
            f"{name}",
            "",
            "Herkunft und Lizenz sind nicht erfasst, die Rechte sind ungeklärt.",
            "Origin and licence are not on record, the rights are unclear.",
        ]
    elif state == "other":
        lines = [
            f"{name}",
            "",
            "Diese Datei ist nicht die erhobene (die Prüfsumme weicht ab). Ihre Herkunft und Lizenz sind",
            "nicht erfasst, die Rechte sind ungeklärt.",
            "This is not the surveyed file (the checksum differs). Its origin and licence are not on record,",
            "the rights are unclear.",
            "",
            "Unter diesem Namen liefert das Release v4.4.1: / Release v4.4.1 ships under this name:",
            " ".join(part for part in (entry["name"], entry["version"]) if part),
        ]
    else:
        lines = [
            " ".join(part for part in (entry["name"], entry["version"]) if part),
            "",
            f"Author / Urheber: {entry['author'] or 'unknown / unbekannt'}",
            f"Licence / Lizenz: {entry['license'] or 'unknown / unbekannt'}",
            f"Source / Quelle: {entry['source'] or 'unknown / unbekannt'}",
        ]
        if "note" in entry:
            lines += ["", entry["note"]["de"], entry["note"]["en"]]
        lines += [f"Text: COPYING.{text}.txt" for text in entry.get("texts", ())]
        if state != "same":
            lines += [
                "",
                "Diese Angaben gelten für das, was das Release v4.4.1 unter diesem Namen liefert. Was hier liegt,",
                "wurde damit nicht verglichen.",
                "These details are for what release v4.4.1 ships under this name. What is here was not compared",
                "with it.",
            ]
    return "\n".join(lines) + "\n"


def write(path: Path, content: str) -> None:
    if not path.is_file() or path.read_text(encoding="utf-8", errors="replace") != content:
        path.write_text(content, encoding="utf-8")


def copy_texts(folder: Path, entry: dict) -> None:
    for text in entry.get("texts", ()):
        target = folder / f"COPYING.{text}.txt"
        if not target.exists():
            shutil.copyfile(FOLDER / "texts" / f"{text}.txt", target)


def real_folder(path: Path) -> bool:
    return path.is_dir() and not path.is_symlink()


def beside(path: Path, entry: dict | None, name: str = "", architecture: str = "") -> None:
    state = compare(path, name, entry, architecture)
    write(path.with_name(path.name + ".source.txt"), note(path.name, entry, state))
    if entry and state != "other":
        copy_texts(path.parent, entry)


def architecture_engines(folder: Path, entries: dict) -> None:
    for sub in ("", "NNUE", "extra"):
        place = folder / sub
        if not real_folder(place):
            continue
        for path in sorted(place.iterdir()):
            name = f"{sub}/{path.name}" if sub else path.name
            if path.is_symlink() or path.name.endswith(".source.txt"):
                continue
            entry = entries.get(name)
            # an engine that is on the list, or else any other program
            program = path.is_file() and path.suffix not in NOT_ENGINES and os.access(path, os.X_OK)
            if (entry and path.is_file()) or program:
                beside(path, entry, name, folder.name)


def write_notes(engines: Path) -> None:
    entries = known()
    # engines is the folder for this machine and for what all machines share
    for architecture in ARCHITECTURES:
        if real_folder(engines / architecture):
            architecture_engines(engines / architecture, entries)
    scripts = engines / "script_engines"
    if real_folder(scripts):
        for path in sorted(scripts.iterdir()):
            if real_folder(path):
                beside(path, entries.get(path.name))
    weights = engines / "lc0_weights"
    if real_folder(weights):
        # the default net has the ending .txt, so the known names count as well
        nets = sorted(
            p.name for p in weights.iterdir()
            if p.is_file() and (p.name.endswith((".pb.gz", ".pb")) or p.name in entries)
        )
        if nets:
            notes = []
            for net in nets:
                entry = entries.get(net)
                state = compare(weights / net, net, entry)
                notes.append(f"== {net} ==\n{note(net, entry, state)}")
                if entry and state != "other":
                    copy_texts(weights, entry)
            write(weights / "SOURCES.txt", "\n".join(notes))
    for name in ("mame_emulation", "rodent3", "rodent4"):
        if real_folder(engines / name):
            entry = entries.get("mame_emulation" if name == "mame_emulation" else name)
            beside(engines / name, entry)


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("Usage: engine_notes.py ENGINES_FOLDER", file=sys.stderr)
        return 2
    try:
        write_notes(Path(argv[0]))
    except (OSError, ValueError, KeyError) as error:  # also a damaged components.json
        print(f"Source notes: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
