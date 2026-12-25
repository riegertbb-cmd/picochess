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

import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from tools import check_types

OLD = "a.py:3: error: Old thing  [misc]"
KEY = "a.py: error: Old thing  [misc]"


class CheckTypesTest(unittest.TestCase):
    def run_main(self, output, code, known, arguments=()):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "known.txt")
            path.write_text("# comment\n" + known, encoding="utf-8")
            with (
                patch.object(check_types, "KNOWN", path),
                patch.object(check_types.subprocess, "run") as run,
                patch("builtins.print") as printed,
            ):
                run.return_value.stdout = output
                run.return_value.returncode = code
                result = check_types.main(list(arguments))
            text = "\n".join(str(call.args[0]) for call in printed.call_args_list)
            return result, text, path.read_text(encoding="utf-8")

    def test_known_message_passes_on_another_line(self):
        output = OLD.replace(":3:", ":99:") + "\na.py:99: note: See\nFound 1 error in 1 file (checked 2 source files)\n"
        self.assertEqual(0, self.run_main(output, 1, KEY + "\n")[0])

    def test_new_message_fails_and_is_shown_with_its_line(self):
        output = OLD + "\nb.py:7: error: New thing  [misc]\nFound 2 errors in 2 files (checked 2 source files)\n"
        code, text, _ = self.run_main(output, 1, KEY + "\n")
        self.assertEqual(1, code)
        self.assertIn("b.py:7: error: New thing", text)
        self.assertNotIn("a.py:3", text)

    def test_second_occurrence_of_a_known_message_fails(self):
        output = OLD + "\n" + OLD.replace(":3:", ":8:") + "\nFound 2 errors in 1 file (checked 2 source files)\n"
        self.assertEqual(1, self.run_main(output, 1, KEY + "\n")[0])
        self.assertEqual(0, self.run_main(output, 1, KEY + "\n" + KEY + "\n")[0])

    def test_message_that_is_gone_is_named(self):
        code, text, _ = self.run_main("Success: no issues found in 2 source files\n", 0, KEY + "\n")
        self.assertEqual(0, code)
        self.assertIn(KEY, text)

    def test_mypy_that_broke_off_never_passes(self):
        for output, code in (
            ("No module named mypy\n", 1),
            ("", 0),
            (OLD + "\n", 1),
            (OLD + "\nFound 1 error in 1 file (errors prevented further checking)\n", 2),
            (OLD + "\nFound 2 errors in 1 file (checked 2 source files)\n", 1),
        ):
            with self.subTest(output=output):
                self.assertEqual(2, self.run_main(output, code, KEY + "\n")[0])
                self.assertEqual("# comment\n" + KEY + "\n", self.run_main(output, code, KEY + "\n", ["--update"])[2])

    def test_update_writes_the_list_and_keeps_its_comment(self):
        output = OLD + "\nFound 1 error in 1 file (checked 2 source files)\n"
        _, text, written = self.run_main(output, 1, "gone\n", ["--update"])
        self.assertEqual("# comment\n" + KEY + "\n", written)
        self.assertIn("accepted as known: " + OLD, text)
        self.assertIn("taken off the list: gone", text)
        self.assertNotIn("accepted", self.run_main(output, 1, KEY + "\n", ["--update"])[1])

    def test_list_of_the_repository_can_be_read(self):
        known = check_types.read_known(check_types.KNOWN)
        self.assertIsInstance(known, Counter)
        self.assertTrue(all(": error: " in message for message in known))


if __name__ == "__main__":
    unittest.main()
