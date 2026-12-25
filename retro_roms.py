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

"""Retro chess computers without their ROMs.

This fork does not install ROMs (see docs/appliance.md). Without them MAME reports
"Required files are missing" and then stays alive, so that the start of the engine
would never finish. MameUciProtocol ends MAME when it says so, and the clock tells
the player why the computer did not start.
"""

import logging
import os
import signal

from chess.engine import UciProtocol

logger = logging.getLogger(__name__)

# MAME's words when a machine, a cartridge or an expansion lacks files it needs
MISSING_ROMS = "Required files are missing"

# (web, 11 characters, 8 characters, 6 characters) in English and German
CLOCK_TEXT_ID = "missing_roms"
CLOCK_TEXTS = (
    ("ROM files missing for this computer", "no ROMs", "no ROMs", "noroms"),
    ("ROM-Dateien für diesen Computer fehlen", "ROMs fehlen", "no ROMs", "noroms"),
)


class MameUciProtocol(UciProtocol):
    """UCI with a retro computer, which is ended when its ROMs are missing."""

    missing_roms = False

    def error_line_received(self, line: str) -> None:
        super().error_line_received(line)
        if MISSING_ROMS in line and not self.missing_roms:
            self.missing_roms = True
            logger.warning("ROMs are missing, ending MAME")
            self._end_mame()

    def _end_mame(self) -> None:
        """Kill the start script and MAME, which share a process group of their own."""
        transport = self.transport
        if transport is None:
            return
        try:
            if hasattr(os, "killpg"):
                os.killpg(transport.get_pid(), signal.SIGKILL)
            else:
                transport.kill()
        except ProcessLookupError:
            pass
        except OSError as error:
            logger.warning("could not end MAME: %s", error)
