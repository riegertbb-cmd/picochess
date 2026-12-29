# Copyright (C) 2026 riegertbb-cmd and PicoChess contributors
# License: GPL-3.0-or-later (see LICENSE)
"""The explanations of the settings page in the languages of the pages."""

import unittest
from pathlib import Path

from web import settings_help, words

ROOT = Path(__file__).parent.parent


def explained_in_the_ini_files():
    """Return every setting that has a comment in one of the ini files that come with PicoChess."""
    from server import _parse_ini_entries

    found = set()
    for path in ROOT.glob("picochess.ini.example*"):
        entries = _parse_ini_entries(path.read_text(encoding="utf-8").splitlines(keepends=True))
        found |= {key for key, entry in entries.items() if entry["help"]}
    return found


class SettingsHelpTest(unittest.TestCase):
    def test_every_explained_setting_has_every_language(self):
        explained = explained_in_the_ini_files()
        self.assertGreater(len(explained), 80)
        for language in words.LANGUAGES:
            if language == "en":
                continue
            with self.subTest(language=language):
                texts = settings_help.explanations(language)
                self.assertEqual(explained, set(texts), "add or remove the line in web/settings_help")
                self.assertTrue(all(text.strip() for text in texts.values()))

    def test_english_comes_from_the_ini_file(self):
        self.assertEqual({}, settings_help.explanations("en"))
        self.assertEqual({}, settings_help.explanations("../de"))


if __name__ == "__main__":
    unittest.main()
