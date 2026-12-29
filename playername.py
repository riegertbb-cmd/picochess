# Copyright (C) 2026 Andreas Rieger und Claude (KI von Anthropic)
# This file is part of the PicoChess fork riegertbb-cmd/picochess.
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

"""Whose name stands in the game: that of the user who started it on a page, else the one of picochess.ini.

``gamekeys.note_new_game()`` finds out who plays, every ``Message.START_NEW_GAME`` carries it as
``player`` (empty: nobody has signed in), and the web display calls ``give_name()`` before it makes the
headers of the game, which the saved PGN takes over. ``pgn-user`` in picochess.ini is never changed by
this. See docs/accounts.md.

``system_info`` holds the name that is shown (``user_name``, ``user_elo``) and beside it the one of
picochess.ini (``own_name``, ``own_elo``), which the menu shows and changes.
"""

from typing import Any

from dgt.util import Mode

#: The name of the user who plays now, in the shared data; empty for the name of picochess.ini.
KEY = "player_signed_in"


def note_own(system_info: dict[str, Any], news: dict[str, Any]) -> None:
    """Keep the name and the rating of picochess.ini. Called for what is said about them at the start."""
    for shown, own in (("user_name", "own_name"), ("user_elo", "own_elo")):
        if shown in news:
            system_info[own] = news[shown]


def set_own(shared: dict[str, Any], news: dict[str, Any]) -> dict[str, Any]:
    """Take over what was set in the menu; returns what the pages have to know.

    The name in the game changes only if nobody has signed in for it.
    """
    system_info = shared.setdefault("system_info", {})
    note_own(system_info, news)
    if shared.get(KEY):
        return {f"own_{key[5:]}": value for key, value in news.items()}
    system_info.update(news)
    if system_info.get("user_name_orig") and "user_name" in news:
        system_info["user_name_orig"] = news["user_name"]  # what a change of the mode brings back
    return {**news, **{f"own_{key[5:]}": value for key, value in news.items()}}


def give_name(shared: dict[str, Any], message: Any) -> dict[str, Any]:
    """Show the player of the game that begins; returns the new name and rating, nothing if it is the same player."""
    player = getattr(message, "player", None)
    if player is None or player == shared.get(KEY, ""):
        return {}
    shared[KEY] = player
    system_info = shared.setdefault("system_info", {})
    own_name, own_elo = system_info.get("own_name", "Player"), system_info.get("own_elo", "-")
    name = player.replace('"', "'") or own_name  # the headers of a PGN stand in quotation marks
    news = {"user_name": name, "user_elo": own_elo if name == own_name else "-"}  # the rating is that of its owner
    system_info["user_name_orig"] = name  # a change of the mode brings it back
    if (shared.get("game_info") or {}).get("interaction_mode") != Mode.OBSERVE:  # there two others play
        system_info.update(news)
    return news
