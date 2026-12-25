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

"""The page of the chess clock and the channel over which it is worked.

``/chessclock`` is the page. ``/chessclock/ws`` sends it what to show and takes
its commands. As the playing actions of PicoChess it needs no password; a page
of another web site is refused (the check of the origin that tornado does).
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Optional

import tornado.web  # type: ignore
import tornado.websocket  # type: ignore

logger = logging.getLogger(__name__)

FOLDER = Path(__file__).parent
MAX_MESSAGE = 4000


def handlers(base: Any, shared: Optional[dict]) -> list:
    """The routes, for ``WebServer.make_app``. ``base`` is the request handler of PicoChess."""

    def controller() -> Any:
        return (shared or {}).get("chess_clock")

    class PageHandler(base):
        def get(self):
            clock = controller()
            if clock is None:
                raise tornado.web.HTTPError(503, "the chess clock is not running")
            self.set_header("Cache-Control", "no-store")
            self.render(
                str(FOLDER / "chessclock.html"),
                theme=(shared or {}).get("theme", "dark"),
                language=clock.language,
                choices=json.dumps(clock.choices(), ensure_ascii=False).replace("<", "\\u003c"),
            )

    class SocketHandler(tornado.websocket.WebSocketHandler):
        def open(self, *args: str, **kwargs: str):
            self.clock = controller()
            if self.clock is None:
                self.close()
                return
            self.set_nodelay(True)  # a press must not wait in a buffer
            self.view = self._send
            self.clock.subscribe(self.view)

        def _send(self, state: dict) -> None:
            try:
                self.write_message(state)
            except tornado.websocket.WebSocketClosedError:
                pass  # ``on_close`` follows

        def on_message(self, message):
            if len(message) > MAX_MESSAGE:
                self.close(1009)
                return
            try:
                self.clock.command(json.loads(message))
            except (ValueError, RecursionError) as error:
                logger.warning("chess clock: command refused: %s", error)

        def on_close(self):
            if getattr(self, "view", None) is not None:
                self.clock.unsubscribe(self.view)

    return [(r"/chessclock", PageHandler), (r"/chessclock/ws", SocketHandler)]
