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

"""What the web server of PicoChess adds when PicoChess runs as an appliance.

``/update`` shows and installs updates, ``/network`` is in network.py. ``appliance.js`` is put into every page: it tells
of updates when nobody plays, and makes the pages usable on a display without keyboard
and browser buttons. ``server.py`` hands in its own checks of who asks.
"""

import asyncio
import html
import json
import logging
import subprocess
import time
from pathlib import Path
from typing import Any, Callable, Optional, Sequence

import tornado.web  # type: ignore

from appliance import common, health, network
from web import words

logger = logging.getLogger(__name__)

FOLDER = Path(__file__).parent
ACTIONS = {"check": common.START_CHECK, "pico": common.START_UPDATE, "system": common.START_SYSTEM_UPDATE}


def game_running(main: Any) -> bool:
    """Return whether somebody plays, so that nothing may interrupt: on the board, on Lichess or in an app."""
    from lichess.host import lichess_online
    from pgn import ModeInfo

    if lichess_online(main) or app_board_on(main.shared) or chess_clock_in_use(main.shared):
        return True
    if trainer_in_use(main.shared):
        return True
    state = main.state
    if state.game_declared or ModeInfo.get_game_ending() != "*" or state.game.is_game_over():
        return False
    return bool(state.game_started or state.game.move_stack)


def app_board_on(shared: Optional[dict]) -> bool:
    """Return whether a chess app has the board (docs/appboard.md)."""
    status = ((shared or {}).get("system_info") or {}).get("appboard")
    return isinstance(status, dict) and bool(status.get("enabled"))


def chess_clock_in_use(shared: Optional[dict]) -> bool:
    """Return whether two players have a game on the chess clock of the display (docs/chessclock.md)."""
    clock = (shared or {}).get("chess_clock")
    return clock is not None and clock.in_use()


def trainer_in_use(shared: Optional[dict]) -> bool:
    """Return whether somebody practises with the chess trainer just now (docs/trainer.md)."""
    trainer = (shared or {}).get("trainer")
    return trainer is not None and trainer.in_use()


def play_goes_on(shared: Optional[dict]) -> bool:
    """Ask the main loop, which hands in its answer as shared["game_running"]."""
    ask: Optional[Callable[[], bool]] = (shared or {}).get("game_running")
    if ask is None:
        return False
    try:
        return bool(ask())
    except Exception:  # a question about updates must not get in the way of a game
        logger.exception("cannot tell whether a game is running")
        return True


async def run_as_root(command: Sequence[str]) -> bool:
    """Run one of the commands that the user of PicoChess may run as root."""
    try:
        process = await asyncio.create_subprocess_exec(
            "sudo", "-n", *command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE
        )
        _, problem = await process.communicate()
    except OSError as exc:
        logger.error("%s: %s", command, exc)
        return False
    if process.returncode != 0:
        logger.error("%s: %s", command, problem.decode(errors="replace").strip())
    return process.returncode == 0


async def start_update(shared: Optional[dict]) -> str:
    """Install the newest version of PicoChess. Returns why not, or nothing when it has begun."""
    if play_goes_on(shared):
        return "game"
    return "" if await run_as_root(common.START_UPDATE) else "refused"


def update_status(shared: Optional[dict]) -> dict[str, Any]:
    status = common.read_status()
    status.setdefault("state", "idle")
    status["installed"] = common.installed()
    status["game"] = play_goes_on(shared)
    news = [str((status.get("available") or {}).get("sha", "")), str((status.get("system") or {}).get("id", ""))]
    if news[0] and news[0] == status.get("refused"):  # it did not work here; the update page still offers it
        news[0] = ""
    status["notice"] = "+".join(news) if any(news) and status["state"] == "idle" and not status["game"] else ""
    return status


def handlers(base: Any, shared: Optional[dict], allowed: Callable, foreign: Callable) -> list[tuple]:
    """Return the pages of the appliance. ``allowed`` asks others for a password, ``foreign`` finds other sites."""

    computer = health.Health()

    class UpdatePageHandler(base):
        def get(self):
            if allowed(self, "Settings"):
                self.render(
                    str(FOLDER / "update.html"),
                    theme=(shared or {}).get("theme", "dark"),
                    look=common.web_look((shared or {}).get("web-look")),
                    language=common.ini_setting(repository(), "language", "en"),
                )

    class UpdateStatusHandler(base):
        page_seen = 0.0  # when the page on the display last said that it is there

        def get(self):
            if self.get_argument("kiosk", "") and common.is_here(self.request):
                UpdateStatusHandler.page_seen = time.monotonic()
            silent = time.monotonic() - self.page_seen if self.page_seen else None
            self.set_header("Cache-Control", "no-store")
            computer.look()
            status = update_status(shared)
            self.write({**status, "page_silent": silent, "health": [] if status["game"] else computer.notices()})

    class UpdateActionHandler(base):
        async def post(self):
            if foreign(self.request):
                self.set_status(403)
                return
            if not allowed(self, "Settings"):
                return
            action = self.get_argument("action", "")
            if action not in ACTIONS or not common.installed():
                self.set_status(400)
                self.write({"error": "unknown"})
            elif action != "check" and play_goes_on(shared):
                self.set_status(409)
                self.write({"error": "game"})
            elif not await run_as_root(ACTIONS[action]):
                self.set_status(500)
                self.write({"error": "refused"})
            else:
                self.write({"error": ""})

    class ScriptHandler(base):
        def get(self):
            self.set_header("Content-Type", "text/javascript; charset=utf-8")
            self.set_header("Cache-Control", "no-cache")
            self.write((FOLDER / "appliance.js").read_bytes())

    return [
        *health.handlers(base, shared, allowed, computer),
        *network.handlers(base, shared, allowed, foreign, lambda: common.ini_setting(FOLDER.parent, "language", "en")),
        (r"/update", UpdatePageHandler),
        (r"/update/status", UpdateStatusHandler),
        (r"/update/action", UpdateActionHandler),
        (r"/update/appliance.js", ScriptHandler),
    ]


class ApplianceTransform(tornado.web.OutputTransform):
    """Put appliance.js into every page, those of later additions included."""

    def __init__(self, request: Any):
        self.kiosk = common.is_here(request)
        self.active = request.method == "GET" and common.installed()

    def transform_first_chunk(self, status_code, headers, chunk, finishing):
        end = chunk.rfind(b"</body>")  # an answer without it is no page, whatever its type says
        if (
            self.active and finishing and end >= 0 and status_code < 400
            and headers.get("Content-Type", "").startswith("text/html")
        ):
            folder = repository()
            settings = json.dumps(
                {
                    "kiosk": self.kiosk,
                    "language": common.ini_setting(folder, "language", "en"),
                    "look": common.web_look(common.ini_setting(folder, "web-look")),
                }
            )
            language = words.language(common.ini_setting(folder, "language", "en"))
            tag = (
                f'<script src="/words.js?lang={language}" defer></script>'
                f'<script src="/update/appliance.js" data-settings="{html.escape(settings)}" defer></script>'
            )
            chunk = chunk[:end] + tag.encode() + chunk[end:]
            if "Content-Length" in headers:
                headers["Content-Length"] = str(len(chunk))
        return status_code, headers, chunk


def repository() -> str:
    return common.Config.load().repo
