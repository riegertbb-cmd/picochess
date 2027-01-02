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

"""What the keys of the main page need from the main loop: a new game with Black, and an answer to a draw offer.

The functions take the main loop as an argument; mainloop.py calls them at four places.
See docs/look.md, "Starting and ending a game".
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import chess

from dgt.api import Event, Message
from dgt.util import EBoard, GameResult, Mode, PlayMode
from lichess.host import lichess_online
from pgn import ModeInfo
from server import EventHandler
from utilities import DisplayMsg, Observable
from web.game_texts import DRAW_REFUSED_TEXT_ID

logger = logging.getLogger(__name__)

#: The engine plays for one side here. In Mode.ENGINE_MATCH another engine plays for the other.
AGAINST_ENGINE = (Mode.NORMAL, Mode.BRAIN, Mode.TRAINING)
#: Both sides are moved by people, who agree with each other.
AGREED = (Mode.ANALYSIS, Mode.KIBITZ, Mode.OBSERVE, Mode.REMOTE)

#: So much worse, in hundredths of a pawn, the engine has to stand to be glad of a draw at any time.
GLAD_BELOW = -150
#: From this move on it also takes a draw when it is no better than this.
LATE_MOVE = 30
EVEN_BELOW = 15
#: The search the answer rests on may be this many half-moves old.
OPINION_PLIES = 4


@dataclass(frozen=True)
class Opinion:
    """What the engine thought of the game when it last chose a move."""

    generation: int  # of the game, see PicochessState.game_generation
    ply: int
    centipawns: int  # from the side of the engine


@dataclass(frozen=True)
class BlackWish:
    """The player wants Black in the game that begins."""

    generation: int
    sides_changed: bool = False


# ------------------------------------------------------------------- new game


def note_new_game(main: Any, event: Any) -> bool:
    """Remember which colour the player wants. Called first of all for every Event.NEW_GAME.

    A new game always begins with White for the player. Black is reached by changing sides
    afterwards, and with an electronic board only when the pieces stand in the starting position:
    setting them up is a new game of its own, which would give White back.

    Returns True when the player asked for a colour and the game before has to be replaced although nothing
    was moved in it: the player had Black, and the engine is thinking, or the clock of White runs on the screen.
    """
    state = main.state
    side = getattr(event, "side", "")
    wish = getattr(state, "black_wish", None)
    generation = state.game_generation  # already that of the new game
    _note_player(main, event)
    if side:
        state.black_wish = BlackWish(generation) if side == "black" else None
        _tell_pages(main, side == "black")
        clock_runs = getattr(main, "board_type", None) == EBoard.NOEBOARD and state.game_started
        return clock_runs or state.play_mode != PlayMode.USER_WHITE
    if wish is None:
        return False
    still_wanted = (
        wish.generation == generation - 1
        and not state.game.move_stack
        and (not wish.sides_changed or state.play_mode == PlayMode.USER_BLACK)
    )
    state.black_wish = BlackWish(generation) if still_wanted else None
    _tell_pages(main, still_wanted)
    return False


def _note_player(main: Any, event: Any) -> None:
    """Remember whose game begins (playername.py).

    A page tells it. Pieces that are set up on the board belong to the game that was started just before;
    after a game that was played somebody else may sit there, and nobody has signed in at the board.
    Who has a page open then may lend the game their name, see presence.py.
    """
    state, presence = main.state, main.shared.get("presence")
    player = getattr(event, "player", None)
    control = main.shared.get("control")
    if control is not None:  # who may control it, see gamecontrol.py
        control.new_game(from_page=player is not None, was_over=_is_over(state))
    if player is not None:
        state.player = player
    elif getattr(state, "player", "") and _is_over(state):
        state.player = ""
    if presence is not None:
        if player is not None or _is_over(state):
            presence.guest = bool(getattr(event, "guest", False))
        if player:
            presence.forget()
        elif not getattr(state, "player", ""):
            state.player = presence.name_for_new_game()


def _is_over(state: Any) -> bool:
    """Return whether the game that is replaced was played, or has a result."""
    return bool(state.game.move_stack or state.game_declared or ModeInfo.get_game_ending() != "*")


def _tell_pages(main: Any, comes: bool) -> None:
    """Let the pages turn the board to Black at once. The message about the colour ends it, see server.py."""
    system_info = main.shared.setdefault("system_info", {})
    if bool(system_info.get("black_comes")) != comes:
        system_info["black_comes"] = comes
        EventHandler.write_to_clients({"event": "SystemInfo", "msg": {"black_comes": comes}})


async def give_black(main: Any, event_generation: int) -> None:
    """Change sides if the player wants Black and the pieces are ready. Called at the end of Event.NEW_GAME."""
    state = main.state
    wish = getattr(state, "black_wish", None)
    if wish is None or wish.sides_changed or not event_generation == wish.generation == state.game_generation:
        return
    if (
        state.interaction_mode not in AGAINST_ENGINE
        or state.game.move_stack
        or main.online_mode()  # Lichess, too
        or main.pgn_mode()
    ):
        state.black_wish = None
        _tell_pages(main, False)
        return
    if main.board_type != EBoard.NOEBOARD and state.dgtmenu.get_dgt_fen() != state.game.board_fen():
        logger.info("the player gets Black when the pieces are set up")
        return
    state.black_wish = BlackWish(wish.generation, sides_changed=True)
    if state.play_mode == PlayMode.USER_WHITE:
        await Observable.fire(Event.SWITCH_SIDES())
    else:
        _tell_pages(main, False)


async def start_whites_clock(main: Any, event: Any, event_generation: int) -> None:
    """Let the time of the player run at once in a game that was begun with White on the screen.

    Called at the end of Event.NEW_GAME. Only for who has pressed "Start game": with an electronic
    board the time runs from the first move, as in the original program, and opening a page or a
    restart of PicoChess starts no clock.
    """
    state = main.state
    if (
        getattr(event, "side", "") == "white"
        and event_generation == state.game_generation
        and main.board_type == EBoard.NOEBOARD
        and state.interaction_mode in AGAINST_ENGINE
        and not (main.online_mode() or main.pgn_mode())
        and not (state.game.move_stack or state.game_declared)
        and state.play_mode == PlayMode.USER_WHITE
        and not state.time_control.internal_running()
    ):
        main._set_game_started(True)
        await state.start_clock()


# ----------------------------------------------------------------- draw offer


def note_opinion(main: Any, info: Any, fen: str) -> None:
    """Keep the evaluation of the search that has just chosen a move of the engine."""
    state = main.state
    state.engine_opinion = None
    score = info.get("score") if info else None
    if score is None or not fen:
        return
    fields = fen.split()
    white = fields[1] == "w"
    state.engine_opinion = Opinion(
        generation=state.game_generation,
        ply=2 * int(fields[5]) - (2 if white else 1),
        centipawns=score.pov(chess.WHITE if white else chess.BLACK).score(mate_score=100000),
    )


def takes_draw(opinion: Opinion | None, generation: int, board: chess.Board) -> bool:
    """Decide for the engine. Without a fresh evaluation, such as with a retro computer, it plays on."""
    if opinion is None or opinion.generation != generation:
        return False
    if not 0 <= board.ply() - opinion.ply <= OPINION_PLIES:
        return False
    if opinion.centipawns <= GLAD_BELOW:
        return True
    return board.fullmove_number >= LATE_MOVE and opinion.centipawns <= EVEN_BELOW


async def handle_draw_offer(main: Any) -> None:
    """Answer a draw that was offered on the main page."""
    state = main.state
    if lichess_online(main):
        await main.lichess_handle_drawresign(GameResult.DRAW)  # the opponent decides
        return
    if state.game_declared or not state.game_started or main.pgn_mode():
        return
    if state.interaction_mode in AGREED:
        accepted = True
    elif state.interaction_mode in AGAINST_ENGINE and not main.online_mode():
        accepted = takes_draw(getattr(state, "engine_opinion", None), state.game_generation, state.game)
    elif state.interaction_mode in (Mode.PONDER, Mode.PGNREPLAY):
        return
    else:
        accepted = False
    logger.info("draw offer %s: %s", "accepted" if accepted else "declined", getattr(state, "engine_opinion", None))
    if accepted:
        await Observable.fire(Event.DRAWRESIGN(result=GameResult.DRAW))
        return
    EventHandler.write_to_clients({"event": "DrawRefused"})
    await DisplayMsg.show(Message.SHOW_TEXT(text_string=DRAW_REFUSED_TEXT_ID))
