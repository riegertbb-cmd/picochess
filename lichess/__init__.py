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

"""Play on Lichess from the physical board through the Lichess Board API."""

from lichess.http import LichessHttp, LichessHttpError
from lichess.session import (
    LichessGame,
    LichessHost,
    LichessSession,
    SEEK_PRESETS,
    board_api_allows,
    read_token_file,
)

__all__ = [
    "LichessGame",
    "LichessHost",
    "LichessHttp",
    "LichessHttpError",
    "LichessSession",
    "SEEK_PRESETS",
    "board_api_allows",
    "read_token_file",
]
