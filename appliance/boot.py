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

"""Settings of the Raspberry Pi firmware: fan, sound card, and a start without text on the display.

Only one marked block of config.txt and single words of cmdline.txt are changed. The
first change keeps a copy of each file beside it.
"""

import shutil
from pathlib import Path

from appliance.common import Config, write_file

FOLDERS = (Path("/boot/firmware"), Path("/boot"))
BEGIN = "# BEGIN PicoChess appliance"
END = "# END PicoChess appliance"
BACKUP = ".before-picochess-appliance"
FAN_PIN = 14  # where the control wire of the Raspberry Pi 4 Case Fan is meant to go
QUIET = ("quiet", "loglevel=3", "logo.nologo", "vt.global_cursor_default=0")
SERIAL = ("console=serial0", "console=ttyS0", "console=ttyAMA0", "console=ttyAMA10")


def fan_lines(config: Config, folder: Path) -> list[str]:
    """Return the lines of config.txt for the fan.

    ``steps`` lets it run in four speeds from 55 degrees on, ``switch`` only on and off.
    The pin is also the serial port of the Raspberry Pi, which therefore has to be off.
    The other pins stay as they are; a WM8960 sound card uses 2, 3 and 17 to 21.
    """
    if config.fan == "off":
        return []
    overlay = f"dtoverlay=pwm-gpio-fan,fan_gpio={FAN_PIN}"
    if config.fan == "switch" or not (folder / "overlays/pwm-gpio-fan.dtbo").is_file():
        overlay = f"dtoverlay=gpio-fan,gpiopin={FAN_PIN},temp=60000"
    return ["enable_uart=0", overlay]


def sound_lines(config: Config) -> list[str]:
    """Return the lines of config.txt for a WM8960 sound card, which then is the only one."""
    return ["dtparam=audio=off", "dtoverlay=wm8960-soundcard"] if config.sound == "wm8960" else []


def without_block(text: str) -> str:
    """Return config.txt without our block; a block that somebody has cut is left alone."""
    lines = text.splitlines()
    if lines.count(BEGIN) != 1 or lines.count(END) != 1 or lines.index(BEGIN) > lines.index(END):
        return text
    kept = lines[: lines.index(BEGIN)] + lines[lines.index(END) + 1:]
    return "\n".join(kept).rstrip("\n") + "\n"


def config_text(text: str, wanted: list[str]) -> str:
    text = without_block(text)
    if BEGIN in text.splitlines() or not wanted:
        return text
    return text.rstrip("\n") + "\n" + "\n".join([BEGIN, "[all]", *wanted, END]) + "\n"


def command_line(text: str, config: Config, original: str) -> str:
    """Return the line of cmdline.txt. Words that were there before the appliance come back."""
    words = text.split()
    before = original.split()
    # Start from how it was, and keep what others have added since. The order counts: the
    # last console of the line is the one that the system writes to.
    if "console=tty1" in before and "console=tty3" not in before:
        words = ["console=tty1" if word == "console=tty3" else word for word in words]
    gone = [word for word in before if word not in words and (word.startswith(SERIAL) or word == "console=tty1")]
    words = gone + words
    words = [word for word in words if word in before or word not in (*QUIET, "console=tty3")]
    if config.quiet == "on":
        words = ["console=tty3" if word == "console=tty1" else word for word in words]
        words += [word for word in QUIET if word not in words]
    if config.fan != "off":
        words = [word for word in words if not word.startswith(SERIAL)]
    return " ".join(words) + "\n"


def change(path: Path, text: str, backup: Path) -> bool:
    if path.read_text(encoding="utf-8") == text:
        return False
    if not backup.exists():
        shutil.copyfile(path, backup)
    write_file(path, text, 0o755)
    return True


def apply(config: Config) -> list[str]:
    """Write the settings. Returns what was done, in words."""
    folder = next((path for path in FOLDERS if (path / "config.txt").is_file()), None)
    if folder is None:
        changed = config.fan != "off" or config.quiet != "off" or config.sound != "keep"
        return ["No config.txt found, so fan, sound card and start stay as they are."] if changed else []
    done = []
    settings = folder / "config.txt"
    text = settings.read_text(encoding="utf-8")
    saved = settings.with_name(f"config.txt{BACKUP}")
    if change(settings, config_text(text, fan_lines(config, folder) + sound_lines(config)), saved):
        done.append(f"Changed {settings}.")
    line = folder / "cmdline.txt"
    if line.is_file():
        backup = line.with_name(f"cmdline.txt{BACKUP}")
        original = (backup if backup.exists() else line).read_text(encoding="utf-8")
        text = line.read_text(encoding="utf-8")
        if (config.quiet == "on" or config.fan != "off" or backup.exists()) and change(
            line, command_line(text, config, original), backup
        ):
            done.append(f"Changed {line}.")
    return done
