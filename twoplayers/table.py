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

"""Board, clock and game brought together.

``Table`` follows the game that two players play on the electronic board while
the chess clock of the display runs. It writes the moves down and, if wanted,
presses the clock for the player who has made one. A move counts from the
moment its position first stood on the board, however long the board and this
program took to be sure of it.

It runs on the event loop of PicoChess and never waits. What it needs of
PicoChess it gets from a ``Host``.
"""

from __future__ import annotations

import asyncio
import enum
import logging
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple

import chess

from chessclock.core import ClockEvent, ClockSnapshot, EventKind, Phase
from chessclock.service import ClockService
from chessclock.settings import NS_PER_SECOND, Method, Side
from twoplayers.feed import KEPT, Feed
from twoplayers.follow import Kind, Reading, differing, may_become_castling, pieces_of, read
from twoplayers.record import RESULTS, ClockGame, GameStore, clean_name

logger = logging.getLogger(__name__)

MS = NS_PER_SECOND // 1000
#: So long a position has to stand until it counts as a move. A piece on its
#: way over the board stands on many squares, but not for long.
REST = 400 * MS
#: A rook that stands where castling would put it: the king may follow.
CASTLING_REST = 1500 * MS
#: A move back, or the pieces set up for a new game.
BACK_REST = 1000 * MS
#: A mate on the board, until the clock is stopped for it.
OVER_REST = 2000 * MS
#: After this two moves are looked for of which only the end was seen.
DEEP_AFTER = 1000 * MS
#: After this the players are told that the board shows no legal move.
UNKNOWN_AFTER = 6000 * MS
#: A piece that is picked up again within this time after the clock was switched
#: was not finished: when it goes elsewhere, the clock is set back as if it had
#: not been switched.
CHANGED_WITHIN = 3 * NS_PER_SECOND
#: Pieces that went back to their first squares so long before all of them stood
#: there were set up, not moved.
SETTING_UP = 120 * NS_PER_SECOND
#: So long a press by hand waits for the board to show the move.
TAP_WAIT = 1000 * MS
#: Pressed once more within this time, the clock does without the board.
TAP_AGAIN = 10 * NS_PER_SECOND
#: While the board works the clock, a flag waits so long for a last move that
#: the board has not reported yet.
GRACE = 300 * MS
#: The players press the clock themselves: after this a player who has moved and
#: not pressed is reminded, if they want that.
REMIND_AFTER = 10 * NS_PER_SECOND
#: How often to see whether the players have left.
ANYBODY_THERE = 60 * NS_PER_SECOND
#: So many squares are named at most when the board shows no legal move.
NAMED_SQUARES = 4
#: When moves are taken back their bonus is taken off again. This much time is
#: left all the same, if there was that much.
LEFT_AT_LEAST = NS_PER_SECOND
#: So many readings are kept. More than positions in the feed, or each of them
#: would be read anew with every change on the board.
READINGS = 4 * KEPT

#: The first one is the factory setting: the players press the clock themselves.
MODES = ("write", "switch", "off")


class Stage(enum.Enum):
    OFF = "off"  # the board belongs to PicoChess
    PLAYING = "playing"  # the board belongs to the two players, and no engine works
    #: The game is over. The pieces still stand as they do, which is nothing
    #: that PicoChess should react to, until they are set up again.
    OVER = "over"


class Host:
    """What the table needs of PicoChess. This one has no board."""

    def why_not(self) -> str:
        """Why the board cannot be had now, or ""."""
        return "no_board"

    def placement(self) -> Optional[str]:
        """What the board shows, as far as that is known."""
        return None

    def assume(self, placement: str) -> None:
        """The players go on from this position. A board that reports moves only
        cannot say whether it shows it, so take it for granted there."""

    def hold(self) -> None:
        """Stop the game of PicoChess and all engines."""

    def release(self) -> None:
        """PicoChess may go on."""

    def show(self, name: str) -> None:
        """Load a file of games into PicoChess."""

    def promote(self, move: chess.Move) -> None:
        """Tell a board that does not know its pieces which one a pawn became."""


@dataclass(frozen=True)
class Stay:
    """A position that stood on the board for a while."""

    placement: str
    start: int
    end: int
    last: bool  # it still stands

    @property
    def length(self) -> int:
        return self.end - self.start


def _turned(placement: str) -> str:
    return placement[::-1]


class Table:
    """The game of two players on the board."""

    def __init__(
        self,
        service: ClockService,
        feed: Feed,
        host: Optional[Host] = None,
        store: Optional[GameStore] = None,
        changed: Callable[[], None] = lambda: None,
        in_use: Callable[[], bool] = lambda: True,
        mode: str = MODES[0],
        call_later: Optional[Callable[[float, Callable[[], None]], Any]] = None,
    ) -> None:
        self.service = service
        self.feed = feed
        self.host = host or Host()
        self._store = store
        self._changed = changed
        self._in_use = in_use
        self.mode = mode
        #: Remind a player who forgets to press the clock.
        self.remind = False
        #: Since when a press of each side may be waited for.
        self._to_press: Dict[Side, int] = {}
        self.stage = Stage.OFF
        self.game: Optional[ClockGame] = None
        self.notice = ""
        self.squares: List[str] = []
        #: A pawn has arrived and the board cannot tell what it became.
        self.promotion: Optional[chess.Move] = None
        #: The board is used the other way round.
        self._turned = False
        #: Which way round it is used is not known: it has not shown anything yet.
        self._way_unknown = False
        #: Since when the board shows, or showed, the position of the game.
        self._since = 0
        #: The clock runs, but the pieces were not set up yet when it started.
        self._may_begin = False
        #: What was read from a position, by the moment it appeared: everything
        #: that was seen before it stays the same.
        self._readings: Dict[Tuple[str, int, bool], Reading] = {}
        #: Half-move and moment of the last press given by the board.
        self._pressed: Tuple[int, int] = (0, 0)
        self._tap: Optional[Tuple[Side, int]] = None
        self._refused: Tuple[int, int] = (0, 0)
        #: The players went on although the pieces were set up again.
        self._set_up_known = False
        self._correcting = False
        #: The game as it was before its last changes, each with its moment.
        self._earlier: List[Tuple[int, bool, ClockGame]] = []
        self._call_later = call_later
        self._timer: Any = None
        self._writer = Writer()
        service.subscribe(self._heard)

    def load(self) -> None:
        """Take up the game that was under way before a restart. Reads the
        disk, so call it before the loop is busy."""
        if self._store is None or self.service.clock.phase is Phase.IDLE:
            return
        self.game = self._store.load()
        if self.game is not None and self.game.result == "*":
            self.stage = Stage.OVER  # until the players go on, or set the pieces up

    def arrive(self) -> None:
        """PicoChess is ready, and the host with it. The page works some seconds
        earlier: when the clock was started meanwhile, take the board now."""
        if not self._running() or self.stage is Stage.PLAYING:
            return
        if self.game is not None:
            self._go_on()
        else:
            self._take_board()
        self._changed()

    @property
    def by_hand(self) -> bool:
        return self.game is not None and self.game.by_hand

    async def close(self) -> None:
        self._stop_timer()
        await self._writer.close()

    # ---------------------------------------------------------------- the view

    def view(self) -> Dict[str, Any]:
        """The game as plain values for the page."""
        game = self.game
        state: Dict[str, Any] = {
            "mode": self.mode,
            "remind": self.remind,
            "stage": self.stage.value,
            "board": self._board_now(),
            "by_hand": self.by_hand,
            "notice": self.notice,
            "squares": " ".join(self.squares),
            "promotion": self.promotion is not None,
            "plies": 0,
        }
        if game is not None:
            state.update(
                plies=len(game),
                white=game.names[chess.WHITE],
                black=game.names[chess.BLACK],
                result=game.result,
                last=game.sans[-2:],
                suggest=game.board.result(),
            )
            if self.service.clock.phase is not Phase.RUNNING:  # not with every tenth of a second
                state["moves"] = list(game.sans)
        return state

    def _board_now(self) -> str:
        """What the page says of the board before a game: "ready", "other"
        (it shows something else) or "none"."""
        shown = None if self.host.why_not() else self.host.placement()
        if shown is None:
            return "none"
        return "ready" if chess.STARTING_BOARD_FEN in (shown, _turned(shown)) else "other"

    def _say(self, notice: str = "", squares: Any = ()) -> None:
        self.notice = notice
        self.squares = [chess.square_name(square) for square in sorted(squares)[:NAMED_SQUARES]]

    # --------------------------------------------------------------- the clock

    def _heard(self, event: ClockEvent, snapshot: ClockSnapshot) -> None:
        """A listener of the clock."""
        if self._correcting:
            return
        kind = event.kind
        if kind is EventKind.STARTED:
            self._begin()
        elif kind is EventKind.RESUMED:
            self._go_on()
        elif kind is EventKind.RESET:
            self._close_game()
        elif kind is EventKind.PRESSED:
            if self._may_begin:
                self._may_begin = False
            if self.stage is Stage.PLAYING and self.game is not None and not self.by_hand and event.side is not None:
                times = (snapshot.side(event.side).main_ns, event.data["used_ns"])
                self.game.pressed(event.side, times, event.at_ns)
                self._save()
                if self.notice == "not_pressed":
                    self._say()
                self._to_press[event.side.other] = self.service.now_ns()
                if self.remind:
                    self._look_after(0)
        elif kind is EventKind.RETRACTED:
            if self.stage is Stage.PLAYING and self.game is not None and event.side is not None:
                self.game.retracted(event.side)
        elif kind is EventKind.PAUSED or (kind is EventKind.FLAG and not self._running()):
            self._wait_for_tap(None)
            if self.notice == "not_pressed":
                self._say()
            self._look_after(ANYBODY_THERE)
        elif kind is EventKind.ADJUSTED and event.data["what"] == "turn" and self.game is not None:
            self.game.turn_corrected()
        self._changed()

    def _begin(self) -> None:
        """The clock was started."""
        self._close_game()
        self._say()
        self._take_board()

    def _take_board(self) -> None:
        """A game may begin, if the board is there and shows it."""
        if self.mode == "off":
            return
        why = self.host.why_not()
        if why:
            self._say("" if why == "no_board" else why)
            return
        snapshot = self.service.snapshot()
        self._may_begin = not any(snapshot.side(side).moves for side in Side)
        placement = self.host.placement()  # None: the board has not reported yet
        if placement is not None and not (self._may_begin and self._begin_at(placement)):
            self._say("not_set_up")

    def _begin_at(self, placement: str) -> bool:
        """Begin if the pieces stand for it. They may be set up late, as long
        as nobody has moved."""
        if chess.STARTING_BOARD_FEN not in (placement, _turned(placement)):
            return False
        snapshot = self.service.snapshot()
        if self.mode == "off" or snapshot.phase is not Phase.RUNNING or snapshot.turn is not Side.WHITE:
            return False
        if self.host.why_not():
            return False
        self._may_begin = False
        self._turned = placement != chess.STARTING_BOARD_FEN
        self.game = ClockGame(snapshot.settings)
        self._hold()
        self._agree(self.service.now_ns())
        self._save()
        return True

    def _go_on(self) -> None:
        """The clock goes on after a pause. Moves made in it count from now."""
        if self.game is not None and self.stage is not Stage.PLAYING and self.mode != "off":
            why = self.host.why_not()
            if why:
                self._say("" if why == "no_board" else why)
                return
            shown = self.host.placement()
            fits = shown is not None and self._find_way(shown)
            if self.stage is Stage.OFF and shown is not None and not fits:
                # PicoChess has the board back, perhaps for a game of its own.
                self._say("other_position")
                return
            self._way_unknown = not fits
            if self.game.looked_at:  # with an engine: it is not written on as a game without help
                self.game.by_hand = True
            self.host.assume(self._oriented(self.game.board.board_fen()))
            self._hold()
            if self.by_hand:
                self._say("by_hand")
        if self.stage is Stage.PLAYING and self.game is not None:
            self._set_up_known = self.notice == "set_up"
            if self._set_up_known:
                self.host.assume(self._oriented(self.game.board.board_fen()))
            self._agree(self.service.now_ns())
            self._to_press = {side: self.service.now_ns() for side in Side}
            self.look()

    def _find_way(self, placement: str) -> bool:
        """Turn the board so that it shows the position of the game. False if
        it does not show it either way."""
        assert self.game is not None
        fen = self.game.board.board_fen()
        if self._oriented(placement) == fen:
            return True
        if _turned(self._oriented(placement)) != fen:
            return False
        self._turned = not self._turned
        return True

    def _hold(self) -> None:
        self.stage = Stage.PLAYING
        self._set_grace()
        self.host.hold()
        logger.info("two players use the board")

    def _let_go(self) -> None:
        """The game is over, or nobody is there any more."""
        self._stop_timer()
        self._tap = self.promotion = None
        self.service.grace_ns = 0
        if self.stage is not Stage.PLAYING:
            return
        self.stage = Stage.OVER
        self.host.release()
        logger.info("two players no longer use the board")
        shown = self.host.placement()
        if shown is not None and chess.STARTING_BOARD_FEN in (shown, _turned(shown)):
            self.stage = Stage.OFF

    def _close_game(self) -> None:
        """Another game comes."""
        self._let_go()
        self._say()
        self._may_begin = False
        self._earlier.clear()
        game, self.game = self.game, None
        if game is not None and self._store is not None:
            store = self._store
            if len(game):
                pgn = game.pgn()
                self._writer.do("last", lambda: store.finished(pgn))
                self._writer.do("", lambda: store.collect(pgn))
            self._writer.do("state", lambda: store.save(None))

    def _save(self) -> None:
        if self.game is not None and self._store is not None:
            store, state = self._store, self.game.to_dict()
            self._writer.do("state", lambda: store.save(state))

    # --------------------------------------------------------------- the board

    def takes_position(self, placement: str) -> Optional[str]:
        """The board shows a settled position. Returns it the right way round
        when it is none of PicoChess' business, else None."""
        self.feed.settled(placement)
        if self.stage is Stage.OFF and not (self._may_begin and self._begin_at(placement)):
            return None
        if self.stage is Stage.OVER and chess.STARTING_BOARD_FEN in (placement, _turned(placement)):
            self.stage = Stage.OFF
            return None
        self.look()
        self._changed()
        return self._oriented(placement)

    def glimpse(self) -> None:
        """The board shows something else. Whether it means anything is seen later."""
        if self.stage is Stage.PLAYING:
            before = (self.notice, self.game)
            self.look()
            if before != (self.notice, self.game):
                self._changed()

    def takes_move(self, move: chess.Move) -> bool:
        """A board that reports moves instead of positions."""
        if self.stage is Stage.PLAYING and self.game is not None:
            board = self._shown_board()
            if move in board.legal_moves:
                board.push(move)
                self.takes_position(self._oriented(board.board_fen()))
            else:
                self._say("unknown", (move.from_square, move.to_square))
                self._changed()
        return self.stage is not Stage.OFF

    def takes_back(self) -> bool:
        """Such a board reports that the last move was taken back."""
        if self.stage is Stage.PLAYING and self.game is not None:
            board = self._shown_board()
            if board.move_stack:
                board.pop()
                self.takes_position(self._oriented(board.board_fen()))
        return self.stage is not Stage.OFF

    def _shown_board(self) -> chess.Board:
        """The game with the move that the board shows but that does not count yet."""
        assert self.game is not None
        board = self.game.board.copy()
        last = self.feed.last()
        if last is not None:
            reading = read(board, self._oriented(last[0]))
            for _ in range(reading.back + (reading.kind is Kind.INSTEAD)):
                board.pop()
            for move in reading.moves:
                board.push(move)
        return board

    def taken_over(self) -> None:
        """The player asks PicoChess for something that needs the board."""
        if self.stage is Stage.OVER:
            self.stage = Stage.OFF

    def promotion_asked(self, move: chess.Move) -> None:
        if self.stage is Stage.PLAYING:
            self.promotion = move
            self._changed()

    def promote(self, piece: str) -> None:
        """The player has said what the pawn became."""
        if piece not in ("q", "r", "b", "n"):
            raise ValueError(f"{piece!r} is no piece for a promotion")
        move, self.promotion = self.promotion, None
        if move is not None:
            self.host.promote(chess.Move(move.from_square, move.to_square, chess.Piece.from_symbol(piece).piece_type))

    def _oriented(self, placement: str) -> str:
        return _turned(placement) if self._turned else placement

    # ----------------------------------------------------------- reading moves

    def look(self) -> None:
        """See what the board shows now, and look again when that may tell more."""
        self._stop_timer()
        try:
            wait = self._look()
        except Exception:  # the clock has to go on
            logger.exception("the game on the board cannot be followed any more")
            if self.game is not None:
                self._by_hand_from_here(self.game)
            return
        if wait is not None:
            self._look_after(wait)

    def _look_after(self, wait_ns: int) -> None:
        self._stop_timer()
        if self.stage is Stage.PLAYING:
            call_later = self._call_later or asyncio.get_running_loop().call_later
            self._timer = call_later(max(0, wait_ns) / NS_PER_SECOND + 0.001, self._timed)

    def _timed(self) -> None:
        self._timer = None
        self.look()
        self._changed()

    def _stop_timer(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _follows(self) -> bool:
        return self.stage is Stage.PLAYING and self.game is not None and not self.by_hand

    def _running(self) -> bool:
        return self.service.clock.phase is Phase.RUNNING

    def _look(self) -> Optional[int]:
        """Returns in how many nanoseconds to look again, if nothing comes before."""
        if self._way_unknown and self._follows():
            last = self.feed.last()
            self._way_unknown = last is None or not self._find_way(last[0])
        while self._follows() and self._running():
            now = self.service.now_ns()
            waits: List[int] = []
            if not self._step(now, waits):
                self._see_to_tap(now, waits)
                self._see_to_press(now, waits)
                if not self._game_over_on_board(now, waits):
                    if waits:
                        return min(waits)
                    break
        if self.stage is not Stage.PLAYING:
            return None
        if not self._in_use():  # nobody has come back to a pause or a flag
            self._let_go()
            return None
        return ANYBODY_THERE

    def _stays(self, now: int) -> List[Stay]:
        """What stood on the board since the game was at its present position."""
        seen = self.feed.after(self._since)
        before = self.feed.at(self._since)
        if before is not None:
            seen.insert(0, (before, self._since))
        ends = [moment for _placement, moment in seen[1:]] + [max(now, seen[-1][1])] if seen else []
        return [
            Stay(self._oriented(placement), start, end, index == len(seen) - 1)
            for index, ((placement, start), end) in enumerate(zip(seen, ends))
        ]

    def _step(self, now: int, waits: List[int]) -> bool:
        """Find the next thing that has happened on the board. False if there is none (yet)."""
        assert self.game is not None
        stays = self._stays(now)
        for index, stay in enumerate(stays):
            deep = stay.last and stay.length >= DEEP_AFTER
            reading = self._read(stays[: index + 1], deep)
            if reading.kind is Kind.SAME:
                if index:  # a piece was lifted and put back
                    self._agree(stay.start)
                    return True
                if stay.last and self.notice == "unknown":
                    self._say()
                continue
            if reading.kind is Kind.UNKNOWN:
                if stay.last:
                    self._wait_for_sense(stay, waits)
                continue
            if reading.kind is Kind.SET_UP and self._set_up_known:
                if stay.last:
                    self._wait_for_sense(stay, waits)
                continue
            if self._stands(reading, stay, None if stay.last else stays[index + 1], waits):
                self._happened(reading, stays[: index + 1])
                return True
        return False

    def _read(self, stays: List[Stay], deep: bool) -> Reading:
        assert self.game is not None
        key = (stays[-1].placement, stays[-1].start, deep)
        if key not in self._readings:
            if len(self._readings) >= READINGS:
                self._readings = {old: value for old, value in self._readings.items() if old[1] >= stays[0].start}
            between = [stay.placement for stay in stays[:-1]]
            self._readings[key] = read(self.game.board, stays[-1].placement, between, deep)
        return self._readings[key]

    def _wait_for_sense(self, stay: Stay, waits: List[int]) -> None:
        """The board shows no legal move. Mostly a piece is in the air."""
        assert self.game is not None
        if stay.length < DEEP_AFTER:
            waits.append(DEEP_AFTER - stay.length)
        elif stay.length < UNKNOWN_AFTER and self.notice != "unknown":
            waits.append(UNKNOWN_AFTER - stay.length)
        elif self.promotion is None:  # said once, it stays, with the squares of now
            pieces = pieces_of(stay.placement)
            self._say("unknown", () if pieces is None else differing(self.game.board, pieces))

    def _stands(self, reading: Reading, stay: Stay, following: Optional[Stay], waits: List[int]) -> bool:
        """Whether a position stood long enough to be meant."""
        assert self.game is not None
        rest = REST
        if reading.kind in (Kind.BACK, Kind.SET_UP):
            rest = BACK_REST
        elif len(reading.moves) == 1 and reading.kind is Kind.MOVES:
            if may_become_castling(self.game.board, reading.moves[0]):
                rest = CASTLING_REST
        if stay.length >= rest:
            return True
        if following is None:
            waits.append(rest - stay.length)
            return False
        return reading.kind in (Kind.MOVES, Kind.INSTEAD) and self._opponent_goes_on(reading, stay, following)

    def _opponent_goes_on(self, reading: Reading, stay: Stay, following: Stay) -> bool:
        """Whether the opponent already lifts a piece, of their own or one that
        they take: the move is complete then."""
        assert self.game is not None
        after = pieces_of(following.placement)
        if after is None:
            return False
        board = self.game.board.copy()
        if reading.kind is Kind.INSTEAD:
            board.pop()
        for move in reading.moves[:-1]:
            board.push(move)
        if may_become_castling(board, reading.moves[-1]):
            return False  # the king may follow
        board.push(reading.moves[-1])
        gone = [square for square in differing(board, after) if board.piece_at(square)]
        taken = {move.to_square for move in board.legal_moves} - {reading.moves[-1].to_square}
        return bool(gone) and all(board.color_at(square) == board.turn or square in taken for square in gone)

    # ----------------------------------------------------------- what happened

    def _agree(self, moment: int) -> None:
        """Game and board are at the same position since this moment."""
        self._since = moment
        self._readings.clear()
        self.promotion = None
        if self.notice in ("unknown", "no_move", "not_set_up", "set_up", "online", "other_position"):
            self._say()

    def _happened(self, reading: Reading, stays: List[Stay]) -> None:
        assert self.game is not None
        stay = stays[-1]
        # Since when the board does not show the position of the game any more.
        moved_on = len(stays) > 1 and stays[0].placement == self.game.board.board_fen()
        left = stays[1 if moved_on else 0].start
        self._agree(stay.start)
        self._say()
        self._set_up_known = False
        if reading.kind is not Kind.SET_UP:
            self._keep_earlier(reading, stay.start)
            self.game.result = "*"  # they play on
        if reading.kind is Kind.SET_UP:
            self.service.pause()
            self._forget_setting_up(stay.start)
            self._say("set_up")
        elif reading.kind is Kind.BACK:
            self._take_back(reading.back, left)
        else:
            moments = self._moments(reading, stays)
            old = None
            if reading.kind is Kind.INSTEAD:
                retracted = self._retract(left)
                old = None if retracted else self.game.times[-1]
                self.game.pop()
            for move, moment in zip(reading.moves, moments):
                self._play(move, moment, old)
                old = None
        self._save()

    def _moments(self, reading: Reading, stays: List[Stay]) -> List[int]:
        """Since when each of the moves stood on the board."""
        assert self.game is not None
        first_seen: Dict[str, int] = {}
        for seen in stays:
            first_seen.setdefault(seen.placement, seen.start)
        board = self.game.board.copy()
        if reading.kind is Kind.INSTEAD:
            board.pop()
        moments = []
        for move in reading.moves:
            board.push(move)
            moments.append(first_seen.get(board.board_fen(), stays[-1].start))
        return moments

    def _keep_earlier(self, reading: Reading, moment: int) -> None:
        """Remember the game as it is, and whether what comes now may be a piece
        on its way back to its first square."""
        assert self.game is not None
        self._earlier = [entry for entry in self._earlier if moment - entry[0] <= SETTING_UP]
        homeward = reading.kind is Kind.BACK
        if reading.moves:
            board = self.game.board.copy()
            if reading.kind is Kind.INSTEAD:
                board.pop()
            for move in reading.moves:
                board.push(move)
            square = reading.moves[-1].to_square
            homeward = chess.Board().piece_at(square) == board.piece_at(square)
        self._earlier.append((moment, homeward, self.game.copy()))

    def _forget_setting_up(self, moment: int) -> None:
        """The pieces were set up for a new game while the clock was running. The
        first of them may have looked like moves, or like moves taken back."""
        assert self.game is not None
        while self._earlier:
            when, homeward, game = self._earlier.pop()
            if not homeward or moment - when > SETTING_UP:
                break
            game.names = self.game.names
            self.game = game

    def _play(self, move: chess.Move, moment: int, times: Optional[Tuple[int, int]] = None) -> None:
        """A move stands on the board since ``moment``."""
        assert self.game is not None
        side = Side.from_chess(self.game.board.turn)
        self.game.push(move, moment)
        if times is not None:
            self.game.times[-1] = times
        self._to_press[side] = moment
        tap = self._tap
        self._wait_for_tap(None)
        if self.mode != "switch" or self.service.snapshot().turn is not side:
            return
        if tap is not None and tap[0] is side:
            moment = min(moment, tap[1])
        events = self.service.press(side, earlier_ns=self.service.now_ns() - moment)
        if any(event.kind is EventKind.PRESSED for event in events):
            self._pressed = (len(self.game), moment)

    def _retract(self, left: int) -> bool:
        """The last move was not finished when the clock was switched for it, if
        its piece was picked up again (``left``) so soon. How long the player
        keeps it in the hand then makes no difference: it is the player's time."""
        assert self.game is not None
        ply, moment = self._pressed
        if ply != len(self.game) or left - moment > CHANGED_WITHIN:
            return False
        self._pressed = (0, 0)
        return any(event.kind is EventKind.RETRACTED for event in self.service.retract())

    def _take_back(self, back: int, left: int) -> None:
        assert self.game is not None
        if back == 1 and self._retract(left):
            self.game.pop()
            return
        gone = {Side.WHITE: 0, Side.BLACK: 0}
        for _ in range(back):
            self.game.pop()
            gone[Side.from_chess(self.game.board.turn)] += 1
        if self.mode != "switch":
            return
        self._correcting = True  # this pause is none for the players
        try:
            self.service.pause()
            snapshot = self.service.snapshot()
            self.service.set_turn(Side.from_chess(self.game.board.turn))
            for side, count in gone.items():
                before = snapshot.side(side)
                self.service.set_moves(side, max(0, before.moves - count))
                period = snapshot.settings.periods[before.period]
                if period.method is Method.FISCHER and not before.expired:  # it comes again with the next move
                    bonus = min(count, before.moves) * period.bonus[side] * NS_PER_SECOND
                    self.service.add_time(side, -max(0, min(bonus, before.main_ns - LEFT_AT_LEAST)))
            self.service.resume()
        finally:
            self._correcting = False

    def _game_over_on_board(self, now: int, waits: List[int], due: Optional[int] = None) -> bool:
        """Mate, stalemate and too few pieces end a game at once. The clock is
        stopped as of then, the result is for the players to enter. A piece may
        have given mate on its way only, so this takes a moment longer than a
        move, but not until a flag falls (``due``) that has no meaning any more."""
        assert self.game is not None
        board = self.game.board
        if board.is_checkmate():
            notice = "checkmate"
        elif board.is_stalemate():
            notice = "stalemate"
        elif board.is_insufficient_material():
            notice = "no_material"
        else:
            return False
        if self.notice == notice:
            return False  # the players went on in spite of it
        if due is not None:
            if self._since > due:
                return False
        else:
            if len(self._stays(now)) > 1:
                return False  # the pieces are being moved
            left = self._since + OVER_REST - now
            if left > 0:
                waits.append(left)
                return False
        self.service.pause(earlier_ns=now - self._since)
        self._say(notice)
        return True

    # ---------------------------------------------------------------- by hand

    def catch_up(self, stops: bool = False) -> None:
        """A flag is about to fall, or something ``stops`` the clock. A move that
        stands on the board now, but not long enough yet to be sure of it,
        counts before that. A piece that has only touched a square and is in
        the hand again has not moved."""
        now = self.service.now_ns()
        due = self.service.clock.next_event_ns()
        flag = due is not None and due <= now
        if not (stops or flag) or not self._follows() or not self._running():
            return
        self.look()
        if self.mode == "switch" and self._follows() and self._running():
            self._count_what_stands(now)
        due = self.service.clock.next_event_ns()  # perhaps a move has saved the time
        if due is not None and due <= now and self._follows() and self._running():
            self._game_over_on_board(now, [], due)

    def _count_what_stands(self, now: int) -> None:
        assert self.game is not None
        stays = self._stays(now)
        if not stays:
            return
        reading = self._read(stays, False)
        if reading.kind not in (Kind.MOVES, Kind.INSTEAD):
            return
        moment = self._moments(reading, stays)[0]
        mover = Side.from_chess(self.game.board.turn ^ (reading.kind is Kind.INSTEAD))
        if self._tap is not None and self._tap[0] is mover:
            moment = min(moment, self._tap[1])  # pressed in time, reported too late
        due = self.service.clock.next_event_ns()
        if due is None or moment <= due:
            self._happened(reading, stays)
            self.look()

    def takes_press(self, side: Side, moment_ns: int) -> bool:
        """The clock is pressed by hand. True: it must not be told (yet), because
        the board works it and shows no move."""
        if not self._follows() or not self._running() or self.mode != "switch":
            return False
        assert self.game is not None
        if self.service.snapshot().turn is not side:
            # It would change nothing, but fix the moment: the move that the
            # other player has made just before could not count from its own.
            return True
        if Side.from_chess(self.game.board.turn) is not side:
            return False
        now = self.service.now_ns()
        ply, refused = self._refused
        if self.notice == "no_move" and ply == len(self.game) and now - refused < TAP_AGAIN:
            logger.info("the clock is worked by hand from here on")
            self._by_hand_from_here(self.game)
            return False
        if self._tap is None:
            self._wait_for_tap((side, moment_ns))
        self.look()
        return True

    def _wait_for_tap(self, tap: Optional[Tuple[Side, int]]) -> None:
        self._tap = tap
        self._set_grace()

    def _set_grace(self) -> None:
        """How long a flag waits for a move that the board may still report. A
        player who has pressed in time has made one, says the hand."""
        works = self.stage is Stage.PLAYING and self.mode == "switch" and not self.by_hand
        self.service.grace_ns = 0 if not works else GRACE if self._tap is None else TAP_WAIT

    def _by_hand_from_here(self, game: ClockGame) -> None:
        game.by_hand = True
        self._wait_for_tap(None)
        self._say("by_hand")
        self._save()
        self._look_after(ANYBODY_THERE)

    def _see_to_tap(self, now: int, waits: List[int]) -> None:
        if self._tap is None or self.game is None:
            return
        left = self._tap[1] + TAP_WAIT - now
        if left > 0:
            waits.append(left)
            return
        self._wait_for_tap(None)
        self._refused = (len(self.game), now)
        self._say("no_move")

    def _see_to_press(self, now: int, waits: List[int]) -> None:
        """A player has moved, but the clock was not pressed."""
        if not self.remind or self.mode != "write" or self.game is None or self.notice:
            return
        snapshot = self.service.snapshot()
        side = snapshot.turn
        if snapshot.side(side).expired or not self.game.waits_for_press(side):
            return
        left = self._to_press.get(side, now) + REMIND_AFTER - now
        if left > 0:
            waits.append(left)
        else:
            self._say("not_pressed")

    # ------------------------------------------------------ what players enter

    def set_remind(self, on: bool) -> None:
        if not isinstance(on, bool):
            raise ValueError("on is yes or no")
        self.remind = on
        if self.notice == "not_pressed":
            self._say()
        if self._follows() and self._running():
            self.look()

    def set_mode(self, mode: str) -> None:
        if mode not in MODES:
            raise ValueError(f"{mode!r} is not one of {MODES}")
        if mode != self.mode:
            self.catch_up(stops=True)
            if self.notice == "not_pressed":
                self._say()
        self.mode = mode
        self._wait_for_tap(None)
        if mode == "off":
            self._may_begin = False
            self._say()
            self._let_go()

    def set_names(self, white: Any, black: Any) -> None:
        names = {chess.WHITE: clean_name(white), chess.BLACK: clean_name(black)}
        if self.game is None:
            return
        self.game.names = names
        self._save()
        self._finished()

    def set_result(self, result: Any) -> None:
        if result not in RESULTS:
            raise ValueError(f"{result!r} is no result")
        if self.game is None:
            return
        if self._running():
            self.catch_up(stops=True)
            self.service.pause()
        self.game.result = result
        self._say()
        self._save()
        self._finished()
        if result != "*":
            self._let_go()

    def _finished(self) -> None:
        if self.game is not None and self._store is not None and len(self.game) and self.game.result != "*":
            store, pgn = self._store, self.game.pgn()
            self._writer.do("last", lambda: store.finished(pgn))

    def show(self) -> None:
        """Look at the game in PicoChess, with an engine. Only after its result
        was entered: nobody gets help in a pause."""
        if self.game is None or self._store is None or not len(self.game) or self._running():
            return
        if self.game.result == "*":
            return
        self.game.looked_at = True
        self._save()
        self._let_go()
        self.taken_over()
        store, pgn = self._store, self.game.pgn()
        self._writer.do("last", lambda: store.finished(pgn))
        self._writer.then(lambda: self.host.show(GameStore.LAST))


class Writer:
    """Writes to the disk, one thing after the other and off the event loop."""

    def __init__(self) -> None:
        self._waiting: List[Tuple[str, Callable[[], None]]] = []
        self._task: Optional["asyncio.Task[None]"] = None

    def do(self, name: str, job: Callable[[], None]) -> None:
        """Do this soon. Something of the same name that still waits is not needed any more."""
        if name:
            self._waiting = [entry for entry in self._waiting if entry[0] != name]
        self._waiting.append((name, job))
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(self._work())

    async def _work(self) -> None:
        while self._waiting:
            _name, job = self._waiting.pop(0)
            try:
                await asyncio.to_thread(job)
            except OSError as error:
                logger.warning("the game beside the clock could not be written: %s", error)

    def then(self, job: Callable[[], None]) -> None:
        """Do this in the event loop when all that is asked for so far is on the disk."""

        async def wait() -> None:
            await self.close()
            job()

        self._after = asyncio.get_running_loop().create_task(wait())

    async def close(self) -> None:
        while self._task is not None and not self._task.done():
            await asyncio.wait([self._task])
