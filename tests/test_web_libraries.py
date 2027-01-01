# Copyright (C) 2027 riegertbb-cmd
#
# Part of the riegertbb-cmd/picochess fork of PicoChess.
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

"""The libraries of the web pages are there, and in the version that the list of licences names."""

import re
import unittest
from pathlib import Path

import licenses

WEB = Path(__file__).resolve().parents[1] / "web" / "picoweb"


def version(component: str) -> str:
    return next(entry["version"] for entry in licenses.components() if entry["id"] == component)


def head(name: str) -> str:
    return (WEB / "static" / "js" / name).read_text(encoding="utf-8")[:300]


class WebLibrariesTest(unittest.TestCase):
    def test_every_file_of_a_page_is_there(self):
        for page in sorted((WEB / "templates").glob("*.html")):
            for name in re.findall(r'(?:src|href)="/static/((?:css|js)/[^"?{]+)[?"]', page.read_text(encoding="utf-8")):
                with self.subTest(page=page.name, file=name):
                    self.assertTrue((WEB / "static" / name).is_file())

    def test_engine_of_the_browser(self):
        program = re.search(r"new Worker\('/static/js/([^']+)'\)", (WEB / "static/js/app.js").read_text(encoding="utf-8"))[1]
        major = version("stockfish-js").split(".")[0]
        self.assertIn(f"Stockfish.js {major} ", head(program))
        # the program looks for its second half under the same name beside it
        self.assertEqual(b"\0asm", (WEB / "static/js" / program).with_suffix(".wasm").read_bytes()[:4])
        self.assertIn(f'title="Web client Stockfish {major}"', (WEB / "templates/clock.html").read_text(encoding="utf-8"))

    def test_versions_in_the_list_of_licences(self):
        self.assertIn(f"jQuery v{version('jquery')} ", head(f"jquery-{version('jquery')}.min.js"))
        self.assertIn(f"DataTables {version('datatables').split(',')[0]}\n", head("jquery.dataTables.min.js"))


if __name__ == "__main__":
    unittest.main()
