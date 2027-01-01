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


def _written(name: str) -> str:
    """Return a name as it stands in the game: the headers of a PGN stand in quotation marks."""
    return name.replace('"', "'")


def note_own(system_info: dict[str, Any], news: dict[str, Any]) -> None:
    """Keep the name and the rating of picochess.ini. Called for what is said about them at the start."""
    for shown, own in (("user_name", "own_name"), ("user_elo", "own_elo")):
        if shown in news:
            system_info[own] = news[shown]


def note_news(shared: dict[str, Any], news: dict[str, Any]) -> None:
    """Take over what PicoChess says about the player, after it went into ``system_info``.

    PicoChess says the rating again before every game and after a change of the engine. It is that of
    picochess.ini, and stays beside the game while a user with another name plays.
    """
    system_info = shared.setdefault("system_info", {})
    note_own(system_info, news)
    player = shared.get(KEY)
    if player and "user_elo" in news and _written(player) != system_info.get("own_name"):
        system_info["user_elo"] = "-"


def rating_counts(state: Any, shared: dict[str, Any]) -> bool:
    """Return whether the result of this game belongs to the rating that PicoChess keeps.

    There is one rating, that of the name in picochess.ini. The game of a user with another name does not change
    it. As long as no name stands there, nobody in particular owns it, and every game counts.
    """
    player = getattr(state, "player", "")
    own_name = str((shared.get("system_info") or {}).get("own_name") or "")
    return not player or own_name.lower() in ("", "player") or _written(player) == own_name


def set_own(shared: dict[str, Any], news: dict[str, Any]) -> dict[str, Any]:
    """Take over what was set in the menu; returns what the pages have to know.

    The name in the game changes only if nobody has signed in for it.
    """
    system_info = shared.setdefault("system_info", {})
    shown = system_info.get("user_name")
    of_the_owner = shown == system_info.get("own_name")
    note_own(system_info, news)
    if shared.get(KEY):
        own = {f"own_{key[5:]}": value for key, value in news.items()}
        if of_the_owner and "user_elo" in news and news.get("user_name", shown) == shown:
            system_info["user_elo"] = own["user_elo"] = news["user_elo"]  # the owner has signed in
        return own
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
    name = _written(player) or own_name
    news = {"user_name": name, "user_elo": own_elo if name == own_name else "-"}  # the rating is that of its owner
    system_info["user_name_orig"] = name  # a change of the mode brings it back
    if (shared.get("game_info") or {}).get("interaction_mode") != Mode.OBSERVE:  # there two others play
        system_info.update(news)
    return news
