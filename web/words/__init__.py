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

"""The words of the sub pages in every language that the menu offers.

The pages were written in German and English. The other languages are looked up
here by the English sentence, or by the German one for the trainer, which was
written in German only. The catalogs are the JSON files of this folder, one row
per sentence. A part in braces stands for something that is filled in while the
program runs: "Connected to {name}" also translates "Connected to Home".

``words.js`` next to this file does the same in the browser. Standard library only.
"""

from __future__ import annotations

import functools
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

FOLDER = Path(__file__).resolve().parent
LANGUAGES = ("de", "en", "nl", "fr", "es", "it")
CATALOGS = ("ui", "trainer", "lektionen")
PLACEHOLDER = re.compile(r"\{[^{}]*\}")
NUMBERS = ("{n}", "{all}")  # these stand for a number only, or "{n} moves" would take any text that ends that way
# A German sentence in the data of the trainer may be several of the catalog in a row
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
# Where the data of the trainer holds sentences. Everything else is a code or a name that somebody has typed.
TEXT_KEYS = ("text", "titel", "einleitung", "anweisung", "erklaerung", "nicht_gespeichert")


def language(setting: Optional[str]) -> str:
    """Return the language of a page for the setting of picochess.ini."""
    return setting if setting in LANGUAGES else "en"


@functools.lru_cache(maxsize=None)
def rows() -> Tuple[Dict[str, str], ...]:
    found: List[Dict[str, str]] = []
    for catalog in CATALOGS:
        data = json.loads((FOLDER / f"{catalog}.json").read_text(encoding="utf-8"))
        found += [dict(zip(data["languages"], words), catalog=catalog) for words in data["words"]]
    return tuple(found)


@functools.lru_cache(maxsize=None)
def table(source: str, target: str) -> Tuple[Dict[str, str], Tuple[Tuple[re.Pattern, List[str], str], ...]]:
    """Return the sentences from ``source`` into ``target``: whole ones, and those with filled in parts."""
    exact: Dict[str, str] = {}
    patterns: List[Tuple[int, re.Pattern, List[str], str]] = []
    # "Weiß" is a word of the pages and one of the sentences of the trainer; a German text comes from the trainer
    for row in sorted(rows(), key=lambda row: source == "de" and row["catalog"] == "ui"):
        given, wanted = row[source], row[target]
        if not given:
            continue
        names = PLACEHOLDER.findall(given)
        if not names:
            exact.setdefault(given, wanted)
            continue
        literal = PLACEHOLDER.split(given)
        length = len("".join(literal).strip())
        if length:  # a placeholder alone would take every sentence
            parts = [r"(\d+|\{n\}|\{all\})" if name in NUMBERS else r"([\s\S]*?)" for name in names] + [""]
            pattern = re.compile("".join(re.escape(part) + gap for part, gap in zip(literal, parts)))
            patterns.append((length, pattern, names, wanted))
    patterns.sort(key=lambda entry: -entry[0])
    return exact, tuple((pattern, names, wanted) for _, pattern, names, wanted in patterns)


def find(text: str, target: str, source: str = "en") -> Optional[str]:
    """Return ``text`` of the language ``source`` in ``target``, None if the catalog has no such sentence."""
    if target == source:
        return text
    exact, patterns = table(source, target)
    if text in exact:
        return exact[text]
    for pattern, names, wanted in patterns:
        match = pattern.fullmatch(text)
        if match:
            # what is filled in may be a sentence with a part of its own: "Done in {zuege}." with "3 moves"
            values = (find(value, target, source) for value in match.groups())
            filled = {name: old if new is None else new for name, new, old in zip(names, values, match.groups())}
            return PLACEHOLDER.sub(lambda name: filled.get(name.group(0), name.group(0)), wanted)
    return None


def say(german: str, english: str, target: str) -> str:
    """Return a sentence that the program has in German and English in the language ``target``."""
    if target == "de":
        return german
    found = find(english, language(target))
    return english if found is None else found


def from_german(text: str, target: str) -> str:
    """Translate a text of the trainer. What the catalog does not know stays as it is."""
    found = find(text, target, "de")
    if found is not None:
        return found
    parts = SENTENCE_END.split(text)
    if len(parts) > 1:
        return " ".join(from_german(part, target) for part in parts)
    return text


def tree(value: Any, target: str, key: str = "") -> Any:
    """Return the data for a page of the trainer with its German sentences in the language ``target``."""
    if target == "de":
        return value
    if isinstance(value, str):
        return from_german(value, target) if key in TEXT_KEYS else value
    if isinstance(value, dict):
        return {name: tree(item, target, name) for name, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [tree(item, target, key) for item in value]
    return value


def script(target: str) -> str:
    """Return ``words.js`` with the English sentences in the language ``target``."""
    exact: Dict[str, str] = {}
    patterns: List[List[str]] = []
    if target != "en":
        for row in rows():
            if PLACEHOLDER.search(row["en"]):
                patterns.append([row["en"], row[target]])
            else:
                exact.setdefault(row["en"], row[target])
    patterns.sort(key=lambda pair: -len(PLACEHOLDER.sub("", pair[0]).strip()))
    patterns = [pair for pair in patterns if PLACEHOLDER.sub("", pair[0]).strip()]
    data = json.dumps({"lang": target, "exact": exact, "patterns": patterns}, ensure_ascii=False)
    code = (FOLDER / "words.js").read_text(encoding="utf-8")
    return code.replace("null /* the words */", data.replace("<", "\\u003c"))
