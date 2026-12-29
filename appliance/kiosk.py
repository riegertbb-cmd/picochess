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

"""The kiosk: PicoChess fills the display, and there is nothing else on it.

``launch`` runs as the systemd service picochess-kiosk. It waits for a display and then
becomes labwc, a small Wayland compositor without panel, menu or shortcuts. labwc
starts ``session``, which looks after one Chromium window. As long as PicoChess does not
answer, that window shows a page of this program, from which the computer can be
switched off. An update of PicoChess is followed there as well.
"""

import argparse
import json
import logging
import os
import signal
import struct
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Optional, Sequence

from appliance import common
from appliance.common import Config
from appliance.update import service_pid

logger = logging.getLogger("picochess-kiosk")

DRM = Path("/sys/class/drm")
UDEV_DATA = Path("/run/udev/data")
SILENT_FOR = 60.0  # PicoChess runs but does not answer for this time: show our own page
PAGE_GONE = 180.0  # the page of PicoChess in the window has not said for this time that it is there: open it again
SHOW_RESULT_FOR = 900  # after an update, open the page with its result instead of the board

CURSOR_NAMES = (
    "default", "left_ptr", "pointer", "hand1", "hand2", "text", "xterm", "wait", "watch", "progress", "left_ptr_watch",
    "help", "crosshair", "cross", "move", "grab", "grabbing", "openhand", "closedhand", "fleur", "not-allowed",
    "no-drop", "all-scroll", "col-resize", "row-resize", "n-resize", "s-resize", "e-resize", "w-resize", "ne-resize",
    "nw-resize", "se-resize", "sw-resize", "ew-resize", "ns-resize", "nesw-resize", "nwse-resize", "context-menu",
    "cell", "alias", "copy", "vertical-text", "zoom-in", "zoom-out",
)  # fmt: skip


# -- before the compositor starts ------------------------------------------------------------


def connected_output(drm: Path = DRM) -> str:
    """Return the name of the connected display, a built-in one before all others."""
    names = []
    for status in sorted(drm.glob("card*-*/status")):
        try:
            if status.read_text(encoding="ascii").strip() == "connected":
                names.append(status.parent.name.split("-", 1)[1])
        except OSError:
            continue
    return next((name for name in names if name.startswith("DSI")), names[0] if names else "")


def mouse_connected(data: Path = UDEV_DATA) -> bool:
    for path in data.glob("c13:*"):
        try:
            if "E:ID_INPUT_MOUSE=1" in path.read_text(encoding="utf-8", errors="replace").splitlines():
                return True
        except OSError:
            continue
    return False


def compositor_settings(output: str) -> str:
    """Return the settings of labwc: no decorations, no shortcuts but the one PicoChess uses itself.

    Alt+Tab switches between PicoChess and the window of a retro engine (see get_window_command()
    in utilities.py). Naming one shortcut and one mouse action keeps labwc from adding its own.
    """
    touch = f'<touch mapToOutput="{output}"/>' if output else ""
    return f"""<?xml version="1.0"?>
<labwc_config>
  <core><decoration>server</decoration><gap>0</gap></core>
  <keyboard>
    <keybind key="A-Tab"><action name="NextWindow"/></keybind>
  </keyboard>
  <mouse><context name="Root"><mousebind button="Left" action="Press"/></context></mouse>
  {touch}
  <windowRules>
    <windowRule identifier="chromium*" serverDecoration="no"/>
  </windowRules>
</labwc_config>
"""


EMPTY_MENU = """<?xml version="1.0"?>
<openbox_menu><menu id="root-menu" label=""/><menu id="client-menu" label=""/></openbox_menu>
"""


def write_empty_cursors(folder: Path) -> None:
    """Write a cursor theme whose cursors are one transparent pixel."""
    cursors = folder / "picochess-empty" / "cursors"
    cursors.mkdir(parents=True, exist_ok=True)
    image = struct.pack("<9I", 36, 0xFFFD0002, 24, 1, 1, 1, 0, 0, 0) + bytes(4)
    header = b"Xcur" + struct.pack("<3I", 16, 0x10000, 1) + struct.pack("<3I", 0xFFFD0002, 24, 28)
    for name in CURSOR_NAMES:
        (cursors / name).write_bytes(header + image)
    (cursors.parent / "index.theme").write_text("[Icon Theme]\nName=picochess-empty\n", encoding="utf-8")


def launch() -> None:
    """Wait for a display, then become the compositor."""
    config = Config.load()
    output = connected_output()
    if not output:
        logger.info("no display connected, waiting for one")
    while not output:
        time.sleep(5)
        output = connected_output()
    logger.info("display %s", output)
    folder = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp") / "picochess-kiosk"
    common.write_file(folder / "rc.xml", compositor_settings(output))
    common.write_file(folder / "menu.xml", EMPTY_MENU)
    environment = dict(os.environ, PICOCHESS_KIOSK_OUTPUT=output)
    environment.setdefault("LIBSEAT_BACKEND", "logind")
    if config.cursor == "hide" or (config.cursor == "auto" and not mouse_connected()):
        write_empty_cursors(folder / "icons")
        environment.update(XCURSOR_PATH=str(folder / "icons"), XCURSOR_THEME="picochess-empty")
    os.execvpe("labwc", ["labwc", "-C", str(folder), "-S", f"{sys.executable} -m appliance.kiosk session"], environment)


# -- inside the compositor ----------------------------------------------------------------------


def rotation(config: Config, modes: Sequence[dict[str, Any]], output: str) -> str:
    """Return how far to turn the picture. A built-in display in upright format is turned to landscape."""
    if config.rotate != "auto":
        return config.rotate
    mode = next((mode for mode in modes if mode.get("current")), modes[0] if modes else {})
    upright = mode.get("height", 0) > mode.get("width", 0)
    return "90" if output.startswith("DSI") and upright else "0"


def turn_display(config: Config, output: str) -> None:
    try:
        listing = subprocess.run(["wlr-randr", "--json"], capture_output=True, text=True, timeout=20, check=True)
        modes: list[dict[str, Any]] = next((entry.get("modes", []) for entry in json.loads(listing.stdout) if entry.get("name") == output), [])
        angle = rotation(config, modes, output)
        transform = "normal" if angle == "0" else angle
        subprocess.run(["wlr-randr", "--output", output, "--transform", transform], timeout=20, check=True)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        logger.warning("could not turn the display: %s", exc)


class Kiosk:
    """Looks after one Chromium window and decides what it shows."""

    def __init__(self, config: Config):
        self.config = config
        self.browser: Optional[subprocess.Popen] = None
        self.shown_pid = 0  # the PicoChess process whose page is on the display; 0: our own page
        self.shown_since = self.last_look = self.last_answer = time.monotonic()
        self.waiting_since = time.monotonic()
        self.result_shown = 0
        self.lock = threading.Lock()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.server.kiosk = self  # type: ignore[attr-defined]
        self.own_url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def ask_picochess(self) -> tuple[int, dict[str, Any]]:
        """Return the port on which PicoChess answers and what it says about itself, or 0."""
        for port in common.web_ports(self.config.repo):
            answer = common.fetch(port, "/update/status", 3)
            if answer:
                try:
                    return port, json.loads(answer[1])
                except ValueError:  # a version from before the appliance
                    return port, {}
        return 0, {}

    def state(self) -> dict[str, Any]:
        """Tell our own page how things stand; as soon as PicoChess is ready, the page goes there."""
        status = common.read_status()
        answer: dict[str, Any] = {
            "language": common.ini_setting(self.config.repo, "language", "en"),
            "update": {key: status.get(key) for key in ("state", "kind", "step")},
            "waiting": int(time.monotonic() - self.waiting_since),
            "url": "",
        }
        pid = service_pid()
        if status.get("state") != "switching" and pid:
            port, _ = self.ask_picochess()
            if port:
                result = status.get("result") or {}
                fresh = result.get("time", 0) > max(self.result_shown, time.time() - SHOW_RESULT_FOR)
                page = "/"
                if fresh and result.get("code") not in ("checked", None) and result.get("kind") != "check":
                    page = "/update"
                    self.result_shown = result["time"]
                answer["url"] = f"http://127.0.0.1{'' if port == 80 else f':{port}'}{page}"
                with self.lock:
                    self.shown_pid = pid
                    self.shown_since = self.last_look = self.last_answer = time.monotonic()
        return answer

    def start_browser(self) -> None:
        """Open the window with our own page, which goes on to PicoChess by itself."""
        with self.lock:
            self.shown_pid = 0
            self.waiting_since = time.monotonic()
        profile = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "picochess-kiosk"
        for name, crashed, normal in (
            ("Local State", '"exited_cleanly":false', '"exited_cleanly":true'),
            ("Default/Preferences", '"exit_type":"Crashed"', '"exit_type":"Normal"'),
        ):
            try:
                text = (profile / name).read_text(encoding="utf-8")
                (profile / name).write_text(text.replace(crashed, normal), encoding="utf-8")
            except OSError:
                pass
        for name in ("SingletonLock", "SingletonSocket", "SingletonCookie"):
            # Left behind by a power cut, they can keep Chromium from starting; no other one uses this profile.
            (profile / name).unlink(missing_ok=True)
        language = common.ini_setting(self.config.repo, "language", "en")
        command = [
            os.environ.get("PICOCHESS_KIOSK_CHROMIUM", "/usr/bin/chromium"),
            *os.environ.get("PICOCHESS_KIOSK_CHROMIUM_FLAGS", "").split(),
            "--kiosk",
            f"--user-data-dir={profile}",
            "--ozone-platform=wayland",
            "--no-first-run",
            "--disable-component-update",
            "--disable-background-networking",
            "--noerrdialogs",
            "--disable-infobars",
            "--disable-session-crashed-bubble",
            "--password-store=basic",
            "--disable-pinch",
            "--overscroll-history-navigation=0",
            f"--force-device-scale-factor={self.config.zoom}",
            f"--lang={language}",
            f"{self.own_url}/",
        ]
        self.browser = subprocess.Popen(command, stdin=subprocess.DEVNULL, start_new_session=True)

    def stop_browser(self) -> None:
        if self.browser is None:
            return
        for sign in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(self.browser.pid, sign)
            except ProcessLookupError:
                pass
            try:
                self.browser.wait(5)
                break
            except subprocess.TimeoutExpired:
                continue
        self.browser = None

    def look(self) -> str:
        """Look once whether the window still shows the right thing. Returns why it does not."""
        if self.browser is None or self.browser.poll() is not None:
            return "the browser is not running"
        if not self.shown_pid:
            return ""  # our own page asks by itself
        if not Path(f"/proc/{self.shown_pid}").exists():  # asking systemd each second would cost more
            return "PicoChess has ended"
        if common.read_status().get("state") == "switching":
            return "an update begins"
        now = time.monotonic()
        if now - self.last_look > SILENT_FOR / 4:
            self.last_look = now
            port, status = self.ask_picochess()
            if port:
                self.last_answer = now
            elif now - self.last_answer > SILENT_FOR:
                return "PicoChess does not answer"
            silent = status.get("page_silent", 0)
            if port and now - self.shown_since > PAGE_GONE and (silent is None or silent > PAGE_GONE):
                return "the page of PicoChess has gone"
        return ""

    def run(self) -> None:
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        while True:
            reason = self.look()
            if reason:
                logger.info("opening the browser: %s", reason)
                self.stop_browser()
                self.start_browser()
                time.sleep(2)  # not faster than this when it fails at once
            time.sleep(1)


class Handler(BaseHTTPRequestHandler):
    """Our own page, for this computer only."""

    protocol_version = "HTTP/1.1"

    @property
    def kiosk(self) -> Kiosk:
        return self.server.kiosk  # type: ignore[attr-defined]

    def answer(self, status: int, content: bytes, kind: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self) -> None:
        if self.path == "/":
            language = common.ini_setting(self.kiosk.config.repo, "language", "en")
            page = (Path(__file__).parent / "waiting.html").read_text(encoding="utf-8")
            setting = common.ini_setting(self.kiosk.config.repo, "web-look")
            look = ' class="ivory"' if common.web_look(setting) == "ivory" else ""
            lang = language if language in ("de", "nl", "fr", "es", "it") else "en"
            page = page.replace('<html lang="en">', f'<html lang="{lang}"{look}>')
            self.answer(200, page.encode(), "text/html; charset=utf-8")
        elif self.path == "/state":
            self.note_page()
            self.answer(200, json.dumps(self.kiosk.state()).encode(), "application/json")
        else:
            self.answer(404, b"", "text/plain")

    @staticmethod
    def note_page() -> None:
        """Leave word that our page is on the display; an update waits for this, see wait_for_display()."""
        try:
            common.page_seen_file(os.getuid()).touch()
        except OSError:
            pass  # not started by the service

    def do_POST(self) -> None:
        self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 10000))
        command = {"/shutdown": common.SHUTDOWN, "/reboot": common.REBOOT}.get(self.path)
        if self.headers.get("Origin") != self.kiosk.own_url:  # only our own page may ask for this
            self.answer(403, b"", "text/plain")
        elif command is None:
            self.answer(404, b"", "text/plain")
        else:
            result = subprocess.run(["sudo", "-n", *command], capture_output=True, text=True, check=False)
            if result.returncode != 0:
                logger.error("%s: %s", command[0], result.stderr.strip())
            self.answer(200 if result.returncode == 0 else 500, b"", "text/plain")

    def log_message(self, format: str, *args: Any) -> None:
        """Keep the requests of the page, one each second, out of the journal."""


def session() -> None:
    config = Config.load()
    turn_display(config, os.environ.get("PICOCHESS_KIOSK_OUTPUT", ""))
    kiosk = Kiosk(config)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    try:
        kiosk.run()
    finally:
        kiosk.stop_browser()


def main(arguments: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="appliance.kiosk")
    parser.add_argument("action", choices=("launch", "session"))
    action = parser.parse_args(arguments).action
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    if action == "launch":
        launch()
    else:
        session()
    return 0


if __name__ == "__main__":
    sys.exit(main())
