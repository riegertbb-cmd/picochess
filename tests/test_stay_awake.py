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


"""The screen of a phone or a computer stays on during a game: static/js/stay-awake.js."""

import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "web/picoweb/static/js/stay-awake.js"


class StayAwakeTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_the_script(self):
        done = subprocess.run(
            ["node", str(ROOT / "tests/stay_awake_test.js"), str(SCRIPT)],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        self.assertEqual((0, ""), (done.returncode, done.stderr))

    def test_the_hooks_in_the_page(self):
        page = (ROOT / "web/picoweb/templates/clock.html").read_text(encoding="utf-8")
        self.assertLess(page.index("/js/game-keys.js"), page.index("/js/stay-awake.js"))
        for hook in ("key:'awake'", "PicoAwake.toggle()", "'Not possible in this browser'"):
            self.assertIn(hook, page)


if __name__ == "__main__":
    unittest.main()
