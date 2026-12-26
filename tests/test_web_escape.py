"""Names, comments and texts of other people stay text on the web page (fork).

Copyright (C) 2026 riegertbb-cmd and PicoChess contributors.
This file is part of PicoChess and is licensed under the GNU General Public
License, version 3 or (at your option) any later version. See LICENSE.
"""

import shutil
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from dgt.api import Dgt
from dgt.util import ClockSide
from server import EventHandler, WebVr

ROOT = Path(__file__).resolve().parents[1]
MARKUP = '<b title="x">A & B\'s</b>'


class TestPageScripts(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_the_page_writes_names_comments_and_results_as_text(self):
        done = subprocess.run(
            [
                "node",
                str(ROOT / "tests/web_escape_test.js"),
                str(ROOT / "web/picoweb/static/js/app.js"),
                str(ROOT / "web/picoweb/templates/clock.html"),
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


class TestClockText(unittest.TestCase):
    """The page shows the clock text as HTML, and PicoChess reads out PGN headers there."""

    def _shown(self, text: str) -> str:
        web_clock = WebVr.__new__(WebVr)
        web_clock.shared = {}
        web_clock.side_running = ClockSide.NONE
        message = Dgt.DISPLAY_TEXT(web_text=text, large_text=text[:11], devs={"web"})
        with patch.object(EventHandler, "write_to_clients") as write, patch.object(WebVr, "get_name", lambda _: "web"):
            web_clock.display_text_on_clock(message)
        sent = write.call_args[0][0]
        self.assertEqual(sent["msg"], web_clock.shared["clock_text"])  # also for a page opened later
        return sent["msg"]

    def test_a_text_is_escaped(self):
        self.assertEqual(self._shown("<b>A & B</b>"), "&lt;b&gt;A &amp; B&lt;/b&gt;")
        self.assertEqual(self._shown(MARKUP), '&lt;b title="x"&gt;A &amp; B\'s&lt;/b&gt;')

    def test_the_short_form_is_escaped_as_well(self):
        web_clock = WebVr.__new__(WebVr)
        web_clock.shared = {}
        web_clock.side_running = ClockSide.NONE
        message = Dgt.DISPLAY_TEXT(web_text="", large_text="<i>x</i>", devs={"web"})
        with patch.object(EventHandler, "write_to_clients"), patch.object(WebVr, "get_name", lambda _: "web"):
            web_clock.display_text_on_clock(message)
        self.assertEqual(web_clock.shared["clock_text"], "&lt;i&gt;x&lt;/i&gt;")

    def test_an_ordinary_text_is_unchanged(self):
        self.assertEqual(self._shown("l'ordinateur"), "l'ordinateur")


if __name__ == "__main__":
    unittest.main()
