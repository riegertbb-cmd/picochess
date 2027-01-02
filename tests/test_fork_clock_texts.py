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

"""The clock texts of this fork exist in every language of the clock."""

import unittest

import retro_roms
from appboard.texts import CLOCK_TEXTS as APPBOARD
from appliance.texts import CLOCK_TEXTS as APPLIANCE
from boardview.texts import RESIGN_TEXT_ID
from dgt import fork_texts
from dgt.translate import DgtTranslate
from lichess.session import SEEK_PRESETS
from lichess.texts import CLOCK_TEXTS as LICHESS
from trainer.texte import UHRTEXTE

LIMITS = (38, 11, 8, 6)


def ids() -> set:
    return (
        set(LICHESS)
        | set(APPBOARD)
        | {f"trainer_{name}" for name in UHRTEXTE}
        | set(APPLIANCE)
        | {retro_roms.CLOCK_TEXT_ID, RESIGN_TEXT_ID, "draw_refused", "control_ask"}
    )


class ForkClockTextsTest(unittest.TestCase):
    def test_every_text_has_every_language(self):
        self.assertEqual(set(fork_texts.TEXTS), ids())

    def test_the_forms_fit_the_clocks(self):
        for text_id in fork_texts.TEXTS:
            # what is filled in: squares of the app board, the square of the king, else the longest time control of the menu
            longest = max((label for label, _, _ in SEEK_PRESETS), key=len)
            argument = {"appboard_squares": "", RESIGN_TEXT_ID: "h5"}.get(text_id, longest)
            for language in fork_texts.LANGUAGES:
                forms = fork_texts.forms(text_id, language, argument)
                self.assertEqual(len(forms), 4)
                for place, (form, limit) in enumerate(zip(forms, LIMITS)):
                    self.assertLessEqual(len(form), limit, f"{text_id} {language} {form!r}")
                    if place:
                        self.assertTrue(form.isascii(), f"{text_id} {language} {form!r}")

    def test_the_clock_speaks_the_language_that_is_set(self):
        translate = DgtTranslate("none", 0, "fr", "4")
        self.assertEqual(translate.text("K20_lichess_error").large_text, "erreur")
        self.assertEqual(translate.text("K20_appboard_waiting").medium_text, "attend")
        self.assertEqual(translate.text("B00_lichess_seek", "15+10").large_text, "Cher. 15+10")
        self.assertEqual(translate.text("N20_resign_square", "h5").large_text, "abandon Rh5")
        translate.set_language("it")
        self.assertEqual(translate.text("K20_draw_refused").small_text, "nopatt")
        translate.set_language("de")
        self.assertEqual(translate.text("K20_lichess_error").large_text, "Fehler")
