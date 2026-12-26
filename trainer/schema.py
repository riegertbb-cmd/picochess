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

"""Check data against a JSON Schema, as far as the lesson format needs it.

PicoChess has no library for JSON Schema and gets none for one file. This
module understands the words of the schema that ``lektion-v1.schema.json``
uses, in the meaning of the draft 2020-12, and refuses a schema with any other
word: nothing a schema asks for is ever skipped in silence. A test compares it
with the library ``jsonschema`` on many right and wrong lessons.

Where Python and JSON Schema differ, JSON Schema counts: ``true`` is no number,
``1.0`` is an integer, and ``$`` at the end of a pattern does not match before
a line break at the end.
"""

from __future__ import annotations

import functools
import re
from typing import Any, Dict, List, Optional

#: Words that say something about the schema, not about the data.
_OHNE_WIRKUNG = frozenset(("$schema", "$id", "$comment", "$defs", "title", "description"))
#: Words whose value is a schema.
_EIN_SCHEMA = frozenset(("additionalProperties", "propertyNames", "items", "if", "then", "else"))
#: Words whose value is a list of schemas.
_VIELE_SCHEMAS = frozenset(("allOf", "oneOf"))
#: Words with a plain value.
_WERTE = frozenset(
    (
        "$ref", "type", "const", "enum", "pattern", "minLength", "maxLength", "minimum", "maximum",
        "required", "minItems", "maxItems", "uniqueItems",
    )
)
_TYPEN = frozenset(("object", "array", "string", "boolean", "integer", "number", "null"))


class SchemaFehler(Exception):
    """The schema itself uses something this module does not know."""


def _art(wert: Any) -> str:
    """Return the JSON type of a value."""
    if wert is None:
        return "null"
    if isinstance(wert, bool):
        return "boolean"
    if isinstance(wert, int):
        return "integer"
    if isinstance(wert, float):
        return "integer" if wert.is_integer() else "number"
    if isinstance(wert, str):
        return "string"
    if isinstance(wert, list):
        return "array"
    if isinstance(wert, dict):
        return "object"
    raise TypeError(f"{type(wert).__name__} kommt in JSON nicht vor.")


def _kennung(wert: Any) -> Any:
    """Return something that is equal for two values exactly when JSON takes them for equal."""
    if isinstance(wert, bool) or wert is None:
        return (type(wert).__name__, wert)
    if isinstance(wert, (int, float)):
        return ("zahl", wert)
    if isinstance(wert, str):
        return ("text", wert)
    if isinstance(wert, list):
        return ("liste", tuple(_kennung(teil) for teil in wert))
    return ("objekt", tuple(sorted((name, _kennung(teil)) for name, teil in wert.items())))


@functools.lru_cache(maxsize=64)
def _muster(text: str) -> "re.Pattern[str]":
    """Compile a pattern of a schema. Its ``$`` means the very end, as in JSON Schema.

    Patterns that mean something else in Python than in JavaScript, such as
    ``\\d`` or a ``$`` inside square brackets, are not translated; the lesson
    schema has none.
    """
    teile = re.split(r"(\\.)", text)
    return re.compile("".join(teil if teil.startswith("\\") else teil.replace("$", r"\Z") for teil in teile))


def pruefe_schema(schema: Any, wurzel: Any = None, ort: str = "#") -> None:
    """Raise SchemaFehler if the schema uses anything that ``pruefe`` does not understand."""
    wurzel = schema if wurzel is None else wurzel
    if isinstance(schema, bool):
        return
    if not isinstance(schema, dict):
        raise SchemaFehler(f"{ort}: ein Schema ist ein Objekt oder true/false")
    for wort, wert in schema.items():
        hier = f"{ort}/{wort}"
        if wort in _OHNE_WIRKUNG:
            if wort == "$defs":
                for name, teil in wert.items():
                    pruefe_schema(teil, wurzel, f"{hier}/{name}")
        elif wort == "properties":
            for name, teil in wert.items():
                pruefe_schema(teil, wurzel, f"{hier}/{name}")
        elif wort in _EIN_SCHEMA:
            pruefe_schema(wert, wurzel, hier)
        elif wort in _VIELE_SCHEMAS:
            for nummer, teil in enumerate(wert):
                pruefe_schema(teil, wurzel, f"{hier}/{nummer}")
        elif wort not in _WERTE:
            raise SchemaFehler(f"{hier}: dieses Wort kennt die Prüfung nicht")
        elif wort == "$ref":
            _ziel(wurzel, wert)
        elif wort == "type":
            for name in wert if isinstance(wert, list) else [wert]:
                if name not in _TYPEN:
                    raise SchemaFehler(f"{hier}: unbekannter Typ {name!r}")
        elif wort == "pattern":
            try:
                _muster(wert)
            except re.error as fehler:
                raise SchemaFehler(f"{hier}: {fehler}") from fehler
    if ("then" in schema or "else" in schema) and "if" not in schema:
        raise SchemaFehler(f"{ort}: then oder else ohne if")


def _ziel(wurzel: Any, verweis: str) -> Any:
    """Return the part of the schema that a ``$ref`` names."""
    if not verweis.startswith("#/$defs/") or verweis[8:] not in wurzel.get("$defs", {}):
        raise SchemaFehler(f"Verweis {verweis!r} führt nirgends hin")
    return wurzel["$defs"][verweis[8:]]


def pruefe(daten: Any, schema: Any, wurzel: Any = None, ort: str = "", genug: Optional[int] = None) -> List[str]:
    """Return what in ``daten`` does not fit the schema, each with the place it was found; nothing if all fits.

    With ``genug`` the check of a list or an object stops as soon as it has
    that many messages; the result may then be a little longer than that, and
    it is never empty for data that do not fit. A list that is longer than the
    schema allows is refused without a look at its entries.
    """
    if genug is not None and genug < 1:
        raise ValueError("genug ist mindestens 1.")  # nothing would be found in data that do not fit
    wurzel = schema if wurzel is None else wurzel
    if schema is True:
        return []
    wo = ort or "(Datei)"
    if schema is False:
        return [f"{wo}: darf hier nicht stehen"]
    fehler: List[str] = []
    art = _art(daten)

    if "$ref" in schema:
        fehler += pruefe(daten, _ziel(wurzel, schema["$ref"]), wurzel, ort, genug)
    if "type" in schema:
        erlaubt = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if art not in erlaubt and not (art == "integer" and "number" in erlaubt):
            fehler.append(f"{wo}: falscher Typ {art}, erwartet {' oder '.join(erlaubt)}")
    if "const" in schema and _kennung(daten) != _kennung(schema["const"]):
        fehler.append(f"{wo}: muss {schema['const']!r} sein")
    if "enum" in schema and _kennung(daten) not in [_kennung(wert) for wert in schema["enum"]]:
        fehler.append(f"{wo}: {daten!r} ist keiner der erlaubten Werte")

    if art == "string":
        if "minLength" in schema and len(daten) < schema["minLength"]:
            fehler.append(f"{wo}: zu kurz, mindestens {schema['minLength']} Zeichen")
        if "maxLength" in schema and len(daten) > schema["maxLength"]:
            fehler.append(f"{wo}: zu lang, höchstens {schema['maxLength']} Zeichen")
        if "pattern" in schema and not _muster(schema["pattern"]).search(daten):
            fehler.append(f"{wo}: {daten!r} hat nicht die verlangte Form")
    elif art in ("integer", "number"):
        if "minimum" in schema and daten < schema["minimum"]:
            fehler.append(f"{wo}: kleiner als {schema['minimum']}")
        if "maximum" in schema and daten > schema["maximum"]:
            fehler.append(f"{wo}: größer als {schema['maximum']}")
    elif art == "array":
        if "minItems" in schema and len(daten) < schema["minItems"]:
            fehler.append(f"{wo}: zu wenige Einträge, mindestens {schema['minItems']}")
        zu_viele = "maxItems" in schema and len(daten) > schema["maxItems"]
        if zu_viele:
            fehler.append(f"{wo}: zu viele Einträge, höchstens {schema['maxItems']}")
        elif schema.get("uniqueItems") and len({_kennung(teil) for teil in daten}) != len(daten):
            fehler.append(f"{wo}: ein Eintrag steht doppelt")
        if "items" in schema and not zu_viele:
            for nummer, teil in enumerate(daten):
                if genug is not None and len(fehler) >= genug:
                    break
                fehler += pruefe(teil, schema["items"], wurzel, f"{ort}/{nummer}" if ort else str(nummer), genug)
    elif art == "object":
        fehler += _pruefe_objekt(daten, schema, wurzel, ort, genug)

    for teil in schema.get("allOf", ()):
        fehler += pruefe(daten, teil, wurzel, ort, genug)
    if "oneOf" in schema:
        passend = sum(1 for teil in schema["oneOf"] if not pruefe(daten, teil, wurzel, ort, genug))
        if passend != 1:
            fehler.append(f"{wo}: passt zu {'keiner' if passend == 0 else 'mehr als einer'} der erlaubten Formen")
    if "if" in schema:
        zweig = "then" if not pruefe(daten, schema["if"], wurzel, ort, genug) else "else"
        if zweig in schema:
            fehler += pruefe(daten, schema[zweig], wurzel, ort, genug)
    return fehler


def _pruefe_objekt(daten: Dict[str, Any], schema: Dict[str, Any], wurzel: Any, ort: str, genug: Optional[int]) -> List[str]:
    wo = ort or "(Datei)"
    fehler: List[str] = []
    felder = schema.get("properties", {})
    for name in schema.get("required", ()):
        if name not in daten:
            fehler.append(f"{wo}: {name!r} fehlt")
    for name, wert in daten.items():
        if genug is not None and len(fehler) >= genug:
            break
        hier = f"{ort}/{name}" if ort else name
        if "propertyNames" in schema:
            fehler += pruefe(name, schema["propertyNames"], wurzel, f"{hier} (Name)", genug)
        if name in felder:
            fehler += pruefe(wert, felder[name], wurzel, hier, genug)
        elif "additionalProperties" in schema:
            if schema["additionalProperties"] is False:
                fehler.append(f"{hier}: dieses Feld gibt es nicht")
            else:
                fehler += pruefe(wert, schema["additionalProperties"], wurzel, hier, genug)
    return fehler
