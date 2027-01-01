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
A file that cannot be read or a note that cannot be written is reported and does
not keep the others from being written. The checksums are remembered in
``.source-checksums.json`` with size and times of each file, so that an update
reads only what has changed. Standard library only.
"""

import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

FOLDER = Path(__file__).resolve().parent
ARCHITECTURES = ("aarch64", "x86_64")
CACHE = ".source-checksums.json"
# files beside the engines that are not engines
NOT_ENGINES = {".ini", ".uci", ".txt", ".rc", ".md", ".bin", ".nnue", ".dll", ".json", ".copyright"}


def components() -> list[dict]:
    return json.loads((FOLDER / "components.json").read_text(encoding="utf-8"))["components"]


def known() -> dict[str, list[dict]]:
    """Return what the packages ship under each name; the small and the large one do not always ship the same."""
    found: dict[str, list[dict]] = {}
    for entry in components():
        for name in entry.get("engine_files", ()):
            found.setdefault(name, []).append(entry)
    return found


def checksum(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while block := file.read(1 << 20):
            digest.update(block)
    return digest.hexdigest()


class Run:
    """One pass over the engines: the checksums known from the last one and what went wrong."""

    def __init__(self, engines: Path):
        self.cache = engines / CACHE
        self.problems: list[str] = []
        self.seen: dict[str, list] = {}
        try:
            self.known = dict(json.loads(self.cache.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError):
            self.known = {}

    def checksum(self, path: Path) -> str:
        status = path.stat()
        # the time of the last change (ctime) cannot be set back by a copy that keeps the other times
        state = [status.st_size, status.st_mtime_ns, status.st_ctime_ns, status.st_ino]
        key = str(path.relative_to(self.cache.parent))
        old = self.known.get(key)
        value = old[1] if isinstance(old, list) and len(old) == 2 and old[0] == state else checksum(path)
        self.seen[key] = [state, value]
        return value

    def attempt(self, what: Path, action, *arguments) -> None:
        try:
            action(*arguments)
        except OSError as error:
            self.problems.append(f"{what}: {error.strerror or error}")

    def save(self) -> None:
        if self.seen != self.known:
            draft = self.cache.with_name(self.cache.name + ".new")
            try:
                draft.write_text(json.dumps(self.seen), encoding="utf-8")
                os.replace(draft, self.cache)
            except OSError:
                pass  # without it the next run only takes longer


def identify(run: Run, path: Path, name: str, entries: dict[str, list[dict]]) -> tuple[dict | None, str]:
    """Return the entry of a file and how sure that is.

    "same" is the surveyed file, "other" a different one, and "unchecked" means that nobody can tell.
    """
    candidates = entries.get(name, [])
    first = candidates[0] if candidates else None
    recorded = [entry for entry in candidates if entry.get("sha256", {}).get(name)]
    if not recorded or not path.is_file():
        return first, "unchecked"
    try:
        value = run.checksum(path)
    except OSError as error:
        run.problems.append(f"{path}: {error.strerror or error}")
        return first, "unchecked"
    for entry in recorded:
        if value in entry["sha256"][name]:
            return entry, "same"
    return first, "other"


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


def beside(run: Run, path: Path, entries: dict, name: str) -> None:
    entry, state = identify(run, path, name, entries)
    target = path.with_name(path.name + ".source.txt")
    run.attempt(target, write, target, note(path.name, entry, state))
    if entry and state != "other":
        run.attempt(path.parent, copy_texts, path.parent, entry)


def architecture_engines(run: Run, folder: Path, entries: dict) -> None:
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
                beside(run, path, entries, name)


def script_engines(run: Run, folder: Path, entries: dict) -> None:
    for path in sorted(folder.iterdir()):
        if real_folder(path):
            beside(run, path, entries, path.name)


def net_notes(run: Run, weights: Path, entries: dict) -> None:
    # the default net has the ending .txt, so the known names count as well
    nets = sorted(
        p.name for p in weights.iterdir()
        if p.is_file() and (p.name.endswith((".pb.gz", ".pb")) or p.name in entries)
    )
    if not nets:
        return
    notes = []
    for net in nets:
        entry, state = identify(run, weights / net, net, entries)
        notes.append(f"== {net} ==\n{note(net, entry, state)}")
        if entry and state != "other":
            run.attempt(weights, copy_texts, weights, entry)
    run.attempt(weights / "SOURCES.txt", write, weights / "SOURCES.txt", "\n".join(notes))


def write_notes(engines: Path) -> list[str]:
    """Write all notes that can be written and return what went wrong."""
    entries = known()
    run = Run(engines)
    # engines is the folder for this machine and for what all machines share
    for architecture in ARCHITECTURES:
        if real_folder(engines / architecture):
            run.attempt(engines / architecture, architecture_engines, run, engines / architecture, entries)
    for name, action in (("script_engines", script_engines), ("lc0_weights", net_notes)):
        if real_folder(engines / name):
            run.attempt(engines / name, action, run, engines / name, entries)
    for name in ("mame_emulation", "rodent3", "rodent4"):
        if real_folder(engines / name):
            beside(run, engines / name, entries, name)
    run.save()
    return run.problems


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("Usage: engine_notes.py ENGINES_FOLDER", file=sys.stderr)
        return 2
    try:
        problems = write_notes(Path(argv[0]))
    except (OSError, ValueError, KeyError) as error:  # also a damaged components.json
        print(f"Source notes: {error}", file=sys.stderr)
        return 1
    for problem in problems:
        print(f"Source notes: {problem}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
