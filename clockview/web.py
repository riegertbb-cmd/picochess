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
the commands of playing (``PLAYING``: a press, start, pause, continue), which
need no password, as the moves on the page of PicoChess do not. Everything else
(time control, corrections, tones) goes to ``/chessclock/command`` and needs one
from another device, as the settings of PicoChess do. The computer itself is
never asked. A page of another web site is refused in both places.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Callable, Optional

import tornado.web  # type: ignore
import tornado.websocket  # type: ignore

from appliance import common
from clockview.controller import PLAYING

logger = logging.getLogger(__name__)

FOLDER = Path(__file__).parent
MAX_MESSAGE = 4000
#: So many refused commands of one page are written to the log.
MAX_COMPLAINTS = 3
#: A page that is gone is noticed after the two together, in seconds.
PING_EVERY = 15.0
PONG_WITHIN = 10.0


def handlers(base: Any, shared: Optional[dict], allowed: Callable, foreign: Callable) -> list:
    """The routes, for ``WebServer.make_app``. ``base`` is the request handler
    of PicoChess, ``allowed`` asks another device for the password, ``foreign``
    finds requests of other web sites."""

    def controller() -> Any:
        return (shared or {}).get("chess_clock")

    class PageHandler(base):
        def get(self):
            clock = controller()
            if clock is None:
                # The display has no button to go back with.
                self.set_status(503)
                self.finish(
                    '<!doctype html><html><body style="font:2em sans-serif;text-align:center;padding-top:20vh">'
                    '<p>The chess clock could not be started.</p><p><a href="/">&#9823; PicoChess</a></p></body></html>'
                )
                return
            translate = (shared or {}).get("dgttranslate")
            if translate is not None:  # the language may have been changed in the menu
                clock.set_language(translate.language)
            self.set_header("Cache-Control", "no-store")
            self.render(
                str(FOLDER / "chessclock.html"),
                theme=(shared or {}).get("theme", "dark"),
                look=common.web_look((shared or {}).get("web-look")),
                language=clock.language,
                choices=json.dumps(clock.choices(), ensure_ascii=False).replace("<", "\\u003c"),
            )

    class CommandHandler(base):
        def post(self):
            clock = controller()
            if clock is None:
                self.set_status(503)
            elif foreign(self.request):
                self.set_status(403)
            elif allowed(self, "Control"):
                try:
                    clock.command(json.loads(self.request.body[: MAX_MESSAGE + 1]))
                    self.write({"error": ""})
                except (ValueError, RecursionError) as error:
                    self.set_status(400)
                    self.write({"error": str(error)})

    class SocketHandler(tornado.websocket.WebSocketHandler):
        max_message_size = MAX_MESSAGE
        ping_interval = PING_EVERY
        ping_timeout = PONG_WITHIN
        complaints = 0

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
            try:
                command = json.loads(message)
                name = command.get("cmd") if isinstance(command, dict) else None
                if name == "here":  # a page asks whether the connection still lives
                    self.clock.hands_being_set(self.view, command.get("setting") is True)
                    self._send(self.clock.view())
                elif name in tuple(PLAYING):
                    self.clock.command(command)
                else:
                    raise ValueError(f"{name!r} is no command of playing")
            except (ValueError, RecursionError) as error:
                self.complaints += 1
                if self.complaints <= MAX_COMPLAINTS:
                    logger.warning("chess clock: command refused: %s", str(error)[:200])

        def on_close(self):
            if getattr(self, "view", None) is not None:
                self.clock.unsubscribe(self.view)

    return [(r"/chessclock", PageHandler), (r"/chessclock/ws", SocketHandler), (r"/chessclock/command", CommandHandler)]
