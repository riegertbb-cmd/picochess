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

"""Ending a game with the kings on the electronic board, see docs/board-hints.md.

* Both kings on the centre squares d4, e4, d5, e5 end the game, also when other pieces
  stand on these ranks. ``dgt/display.py`` still takes the signs of the original program,
  for which the two ranks are clear, and takes them at once.
* If the own king has stood wrong for a while, PicoChess names a square, and the king
  left standing there resigns. No move of the king can lead to that square.

``KingSigns`` looks at the state of the main loop a few times a second. It fires the same
event as the original sign and changes nothing else.
"""

import asyncio
import logging
import time
from collections.abc import Iterator
from typing import Any

import chess

from boardview.follow import Known, differ
from boardview.host import WITHOUT_PIECES, known_position
from boardview.texts import RESIGN_TEXT_ID
from dgt.api import Event, Message
from dgt.util import EBoard, GameResult, Mode, PlayMode
from pgn import ModeInfo
from trainer.gate import trainer_on
from twoplayers.host import two_players_have_pieces
from utilities import DispatchDgt, DisplayMsg, Observable

#: Seconds between two looks.
LOOK_EVERY = 0.25
#: Seconds that the kings have to rest in the centre while other pieces are around.
CENTRE_REST = 1.0
#: Seconds that the own king stands wrong before a square is named. The clock says "set pieces" at the same time.
WRONG_REST = 4.0
#: Seconds that the king has to rest on the named square.
RESIGN_REST = 3.0
#: Seconds after which the clock names the square again; between them it says what stands wrong.
SAY_EVERY = 6.0
#: This many other squares may be wrong: the hand puts pieces aside to make room for a king.
MOST_BESIDE = 2
#: Variants in which kings may stand side by side in a game.
KINGS_MAY_TOUCH = ("atomic", "antichess")
#: Modes in which the player has a colour and an engine has the other one.
AGAINST_ENGINE = (Mode.NORMAL, Mode.BRAIN, Mode.TRAINING)

logger = logging.getLogger(__name__)


def centre_result(pieces: chess.BaseBoard) -> GameResult | None:
    """Return the result that both kings on the centre squares stand for."""
    kings = [pieces.pieces(chess.KING, colour) for colour in chess.COLORS]
    if any(len(squares) != 1 or not int(squares) & chess.BB_CENTER for squares in kings):
        return None
    first, second = (squares.pop() for squares in kings)
    if chess.square_rank(first) == chess.square_rank(second):
        return GameResult.DRAW
    if chess.square_file(first) == chess.square_file(second):
        return None
    return GameResult.WIN_WHITE if chess.BB_SQUARES[first] & chess.BB_LIGHT_SQUARES else GameResult.WIN_BLACK


def _beside(pieces: chess.BaseBoard, position: chess.BaseBoard, but: chess.Bitboard) -> bool:
    """Return whether nearly all pieces stand as in ``position``, apart from the squares ``but``."""
    return chess.popcount(differ(pieces, position) & ~but) <= MOST_BESIDE


def centre_is_meant(pieces: chess.BaseBoard, known: Known) -> bool:
    """Return whether the kings were put into the centre of this game, and nobody clears the board or sets it up."""
    fits = False
    for position in (known.pieces, known.goal):
        both = [position.king(colour) for colour in chess.COLORS]
        now = [pieces.king(colour) for colour in chess.COLORS]
        steps = [9 if a is None or b is None else chess.square_distance(a, b) for a, b in zip(both, now)]
        if sorted(steps) == [0, 1]:
            return False  # in an ending this may just as well be a step that is not allowed
        fits = fits or _beside(pieces, position, position.kings | chess.BB_CENTER)
    return fits


def _boards(known: Known) -> Iterator[chess.Board]:
    """Yield the game before and after the announced move."""
    if known.board is not None:
        yield known.board
        if known.announced is not None:
            after = known.board.copy(stack=False)
            after.push(known.announced)
            yield after


def squares_of_king(known: Known, colour: chess.Color) -> chess.SquareSet:
    """Return where the king may come in this game: where it stands and has stood, and where it can go next."""
    squares = chess.SquareSet(known.pieces.pieces(chess.KING, colour) | known.goal.pieces(chess.KING, colour))
    for board in _boards(known):
        king = board.king(colour)
        if king is None:
            continue
        rights = board.castling_rights & (chess.BB_RANK_1 if colour == chess.WHITE else chess.BB_RANK_8)
        if rights:
            rank = chess.square_rank(king)
            squares |= rights | chess.BB_SQUARES[chess.square(2, rank)] | chess.BB_SQUARES[chess.square(6, rank)]
        if board.turn == colour:
            squares |= chess.SquareSet(m.to_square for m in board.legal_moves if m.from_square == king)
        else:
            squares |= chess.BB_KING_ATTACKS[king]
    if known.board is not None:
        earlier = known.board.copy()
        while earlier.move_stack:
            earlier.pop()
            squares |= earlier.pieces(chess.KING, colour)
    return squares


def resign_square(pieces: chess.BaseBoard, known: Known, colour: chess.Color) -> chess.Square | None:
    """Return a free square to which no move of the king can lead, with much room around it and not far away."""
    home = known.goal.king(colour)
    if home is None:
        return None
    taken = pieces.occupied | known.pieces.occupied | known.goal.occupied
    never = chess.SquareSet(taken | chess.BB_CENTER) | squares_of_king(known, colour)
    for position in (known.pieces, known.goal):
        king = position.king(colour)
        if king is not None:
            never |= chess.BB_KING_ATTACKS[king]
    free = [square for square in chess.SQUARES if square not in never]

    def room(square: chess.Square) -> tuple[int, int, int]:
        return chess.popcount(chess.BB_KING_ATTACKS[square] & taken), chess.square_distance(square, home), square

    return min(free, key=room, default=None)


class KingSigns:
    """Watches the kings while a game is played on the board."""

    def __init__(self, main: Any) -> None:
        self.main = main
        self.offer: chess.Square | None = None  # where the own king resigns
        self._said: chess.Square | None = None  # the square that the voice has named
        self._on_it: float | None = None  # since when the king stands there
        self._wrong: float | None = None  # since when it stands wrong
        self._game: tuple[str, str] = ("", "")
        self._standing = ""
        self._since = 0.0
        self._told: str | None = None  # the pieces that have ended the game
        self._next_text = 0.0
        self._failed = False

    async def run(self) -> None:
        """Look until PicoChess ends. An error that got out of here would end PicoChess."""
        while True:
            try:
                now = time.monotonic()
                result = self.look(now)
                if result is not None:
                    logger.info("the kings on the board end the game: %s", result)
                    await Observable.fire(Event.DRAWRESIGN(result=result))
                elif self.offer is not None and self._on_it is None and now >= self._next_text:
                    self._next_text = now + SAY_EVERY
                    if self._said != self.offer:  # the voice names a square once, the clock again and again
                        self._said = self.offer
                        await DisplayMsg.show(Message.RESIGN_SQUARE(square=chess.square_name(self.offer)))
                    text = self.main.state.dgttranslate.text(f"N20_{RESIGN_TEXT_ID}", chess.square_name(self.offer))
                    text.wait = True
                    await DispatchDgt.fire(text)
            except Exception:
                if not self._failed:
                    logger.exception("signs of the kings: this position was not understood")
                self._failed = True
                self._forget()
            await asyncio.sleep(LOOK_EVERY)

    def _forget(self) -> None:
        self.offer = self._said = self._on_it = self._wrong = None
        self._next_text = 0.0
        self.main.shared["resign_offer"] = None

    def _nobody_plays(self) -> bool:
        """Return whether there is no running game whose pieces stand on the board."""
        main, state = self.main, self.main.state
        return (
            state.dgtmenu is None
            or main.board_type is EBoard.NOEBOARD
            or main.board_type in WITHOUT_PIECES
            or main.appboard is not None
            or trainer_on(main)
            or two_players_have_pieces(main)
            or bool(main.shared.get("board_view_rests"))
            or state.flag_startup
            or state.game_declared
            or ModeInfo.get_game_ending() != "*"
            or not (state.game_started or state.game.move_stack)
            or state.set_position_ack_pending
            or state.position_checkpoint_restore_pending
            or state.interaction_mode in (Mode.PONDER, Mode.PGNREPLAY)
            or main.online_mode()  # the server decides, and a resignation cannot be taken back
            or main.pgn_mode()
            or state.dgtmenu.inside_main_menu()  # as for the sign of the original
        )

    def look(self, now: float) -> GameResult | None:
        """Return the result if the kings have just ended the game."""
        standing = "" if self._nobody_plays() else self.main.state.dgtmenu.get_dgt_fen() or ""
        if standing != self._standing:
            self._standing, self._since, self._told = standing, now, None
        if not standing or standing == self._told:
            self._forget()
            return None
        state = self.main.state
        if standing in (state.get_board_fen(), (state.done_computer_fen or "").split(" ")[0]):
            self._forget()
            return None
        pieces, known = chess.BaseBoard(standing), known_position(state)
        result = self._centre(pieces, known, now) or self._own_king(pieces, known, now)
        if result is None:
            return None
        self._told = standing
        self._forget()
        return None if state.check_game_state() else result

    def _centre(self, pieces: chess.BaseBoard, known: Known, now: float) -> GameResult | None:
        result = centre_result(pieces)
        if result is None or self.main.state.variant in KINGS_MAY_TOUCH or now - self._since < CENTRE_REST:
            return None
        return result if centre_is_meant(pieces, known) else None

    def _own_king(self, pieces: chess.BaseBoard, known: Known, now: float) -> GameResult | None:
        state = self.main.state
        game = (known.pieces.board_fen(), known.goal.board_fen())
        if game != self._game:
            self._game = game
            self._forget()
        if state.interaction_mode not in AGAINST_ENGINE or state.variant == "antichess":
            self._forget()
            return None
        colour = chess.WHITE if state.play_mode == PlayMode.USER_WHITE else chess.BLACK
        kings = pieces.pieces(chess.KING, colour)
        homes = known.pieces.pieces(chess.KING, colour) | known.goal.pieces(chess.KING, colour)
        but = int(kings | homes)
        fits = _beside(pieces, known.pieces, but) or _beside(pieces, known.goal, but)
        if not fits or len(kings) > 1 or kings & homes:
            self._forget()
            return None
        king = pieces.king(colour)
        if king is None or king != self.offer:
            self._on_it = None
        if self.offer is None:
            if king is None or king in squares_of_king(known, colour):
                self._wrong = None  # in the hand, or a move of the king or a part of one
                return None
            self._wrong = now if self._wrong is None else self._wrong
            if now - self._wrong >= WRONG_REST:
                self.offer = resign_square(pieces, known, colour)
        elif king == self.offer:
            self._on_it = now if self._on_it is None else self._on_it
            if now - self._on_it >= RESIGN_REST:
                return GameResult.WIN_BLACK if colour == chess.WHITE else GameResult.WIN_WHITE
        self.main.shared["resign_offer"] = (
            None if self.offer is None else (chess.square_name(self.offer), self._on_it is not None)
        )
        return None


def install(main: Any) -> KingSigns:
    """Start to watch the kings of this main loop. Needs the running loop."""
    signs = KingSigns(main)
    main.non_main_tasks.add(asyncio.get_running_loop().create_task(signs.run()))
    return signs
