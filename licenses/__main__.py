# Part of the riegertbb-cmd/picochess fork of PicoChess, licence GPL-3.0-or-later.
"""``python3 -m licenses`` writes THIRD-PARTY.md from components.json."""

from licenses import FOLDER, markdown

(FOLDER.parent / "THIRD-PARTY.md").write_text(markdown(), encoding="utf-8")
