# Copyright (C) 2026 riegertbb-cmd and PicoChess contributors
# License: GPL-3.0-or-later (see LICENSE)
"""Fork: the explanations of the settings page in the language of the page.

The English ones are the comments of picochess.ini itself. The other languages have a file of their own,
looked up by the name of the setting, so that an older picochess.ini gets them as well.
"""

import functools
from pathlib import Path
from typing import Dict

FOLDER = Path(__file__).parent


@functools.lru_cache(maxsize=None)
def explanations(language: str) -> Dict[str, str]:
    """Return setting -> explanation for a language, nothing for English and unknown ones."""
    path = FOLDER / f"{language}.txt"
    if not path.is_file():
        return {}
    pairs = (
        line.split(" = ", 1)
        for line in path.read_text(encoding="utf-8").splitlines()
        if " = " in line and not line.startswith("#")
    )
    return {key: text for key, text in pairs}
