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

"""Lichess Board API session.

The session keeps two views of one game: the move list the Lichess server
reports and the move list PicoChess holds locally. It never trusts a single
event to carry a move across. Instead a small loop compares both lists again
and again and does the one thing that brings them closer together:

- the server is one opponent move ahead: hand that move to PicoChess,
- PicoChess is one own move ahead: send that move to Lichess,
- anything else: ask PicoChess to take over the server position.

That makes a dropped connection, a repeated event or a restart harmless.

Only the Board API is used. The Bot API is deliberately not touched: calling
its upgrade endpoint would turn the account into a bot account for good.
"""

import asyncio
import logging
import os
import re
import stat
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

import chess

from lichess.http import LichessHttp, LichessHttpError

logger = logging.getLogger(__name__)

# (label, minutes, increment in seconds) - all rapid or classical on Lichess
SEEK_PRESETS: list[tuple[str, int, int]] = [
    ("10+0", 10, 0),
    ("10+5", 10, 5),
    ("15+10", 15, 10),
    ("30+0", 30, 0),
    ("30+20", 30, 20),
]

RAPID_MIN_SECONDS = 480  # Lichess: estimated duration = initial + 40 * increment
REFUSED_STREAM_LIMIT = 5  # give a game up when its stream is refused or not understood so often in a row
FINAL_STATUSES_WITHOUT_RESULT = ("aborted", "noStart")
RECONCILE_INTERVAL = 2.0
RETRY_INTERVAL = 0.5  # while PicoChess could not take something yet
REDELIVER_AFTER = 4.0
STREAM_IDLE_TIMEOUT = 12.0  # Lichess sends an empty line every seven seconds
MOVE_SHOWN_WITHIN = 3.0  # the game stream shows an accepted move at once, if that connection is alive
MOVE_ANSWER_WITHIN = 5.0  # then a move is sent once more; Lichess answers in a fraction of a second
ANSWER_AFTER_NEWS = 1.0  # how long that answer may still take when the game stream shows the move
GAME_SHOWN_WITHIN = 1.5  # the event stream shows a new game at once, if that connection is alive
NO_GAME_AFTER = 5.0  # seconds after the end of a search in which its game must have begun
# The longest pause between two attempts to reach a running game again. The pause
# grows with every failed attempt, but time goes on at the server: the opponent's
# move must not wait much longer than the network was away.
GAME_RETRY_MAX = 4.0
DECLINE_WITHIN = 2.0  # switching off does not wait longer for that
DRAW_ANSWER_WAIT = 1.5  # how long the game stream may take to show an own draw offer
OPPONENT_GONE_FOR = 15.0  # Lichess repeats every five seconds that the opponent is away
RUNNING_GAMES_WITHIN = 3.0  # Lichess reports the games that are running already at once after the connection
# why the board does not take a game over: the notice on the clock, the reason on the page
GAME_LEFT_TO_THE_APP = {
    "too fast": "this game is too fast for the board",
    "variant": "the board plays only standard chess with a clock",
    "unsupported": "the board plays only standard chess with a clock",
}
TOKEN_RE = re.compile(r"^[A-Za-z0-9_\-]{8,200}$")


def board_api_allows(initial_seconds: int, increment_seconds: int) -> bool:
    """Return whether a public seek with this clock is allowed for boards.

    https://lichess.org/page/eboards: the Board API is restricted to rapid,
    classical and correspondence. Blitz is only possible in direct challenges
    and against the AI, which are started on Lichess itself, not by a seek.
    """
    return initial_seconds + 40 * increment_seconds >= RAPID_MIN_SECONDS


def read_token_file(path: str) -> tuple[str, str]:
    """Read the personal access token from its own file: (token, "") or ("", why there is none).

    The token is kept out of picochess.ini on purpose: that file is shown and
    edited in the web settings page. The token itself is never logged.
    """
    try:
        # a mark in front and other encodings come from editors on Windows
        with open(path, "r", encoding="utf-8-sig", errors="replace") as handle:
            token = handle.read().strip()
        mode = os.stat(path).st_mode
    except FileNotFoundError:
        return "", "no Lichess token found"
    except OSError as exc:
        logger.error("%s cannot be read: %s", path, exc.strerror)
        return "", "the Lichess token file cannot be read"
    if mode & (stat.S_IRGRP | stat.S_IROTH):
        logger.warning("%s is readable by other users; run: chmod 600 %s", path, path)
    if not TOKEN_RE.match(token):
        logger.error("%s does not contain a valid Lichess token", path)
        return "", "the Lichess token file holds no valid token"
    return token, ""


@dataclass
class LichessGame:
    """What the server says about the game being played."""

    game_id: str
    color: chess.Color
    own_name: str = ""
    opponent: str = "?"
    opponent_rating: int | None = None
    own_rating: int | None = None
    rated: bool = False
    speed: str = ""
    initial_ms: int = 0
    increment_ms: int = 0
    moves: list[chess.Move] = field(default_factory=list)
    board: chess.Board = field(default_factory=chess.Board)
    wtime_ms: int = 0
    btime_ms: int = 0
    clock_stamp: float = 0.0
    status: str = "started"
    winner: chess.Color | None = None
    opponent_offers_draw: bool = False
    own_draw_offer: bool = False
    opponent_proposes_takeback: bool = False
    opponent_gone: bool = False

    @property
    def finished(self) -> bool:
        return self.status not in ("created", "started")

    @property
    def url(self) -> str:
        return f"https://lichess.org/{self.game_id}"

    def clock_now(self, now: float | None = None) -> tuple[float, float, chess.Color | None]:
        """Return (white seconds, black seconds, running colour) as of now.

        The server times are authoritative. They are valid at ``clock_stamp``;
        since then only the side to move has used time. Lichess starts the
        clocks once both sides have made their first move.
        """
        white = self.wtime_ms / 1000.0
        black = self.btime_ms / 1000.0
        if self.finished or len(self.moves) < 2:
            return white, black, None
        elapsed = max(0.0, (time.monotonic() if now is None else now) - self.clock_stamp)
        if self.board.turn == chess.WHITE:
            white = max(0.0, white - elapsed)
        else:
            black = max(0.0, black - elapsed)
        return white, black, self.board.turn

    def pgn_headers(self) -> dict[str, str]:
        """Return the PGN tags that say whom this game was played against."""
        own = self.own_name or "?"
        own_elo = str(self.own_rating) if self.own_rating else "-"
        opp_elo = str(self.opponent_rating) if self.opponent_rating else "-"
        white_is_own = self.color == chess.WHITE
        return {
            "Event": "{} {} game".format("Rated" if self.rated else "Casual", self.speed or "online").strip(),
            "Site": self.url,
            "White": own if white_is_own else self.opponent,
            "Black": self.opponent if white_is_own else own,
            "WhiteElo": own_elo if white_is_own else opp_elo,
            "BlackElo": opp_elo if white_is_own else own_elo,
            "TimeControl": "{}+{}".format(self.initial_ms // 1000, self.increment_ms // 1000),
        }

    def result(self) -> str:
        """PGN result of the finished game ("*" when there is none)."""
        if not self.finished:
            return "*"
        if self.winner is not None:  # also "noStart": the player who did not start loses
            return "1-0" if self.winner == chess.WHITE else "0-1"
        return "*" if self.status in FINAL_STATUSES_WITHOUT_RESULT else "1/2-1/2"


class LichessHost(Protocol):
    """What the session needs from PicoChess."""

    def lichess_local_position(self) -> tuple[list[chess.Move], chess.Move | None]:
        """Return the local move stack and an announced, not yet executed opponent move."""

    async def lichess_game_started(self, game: LichessGame) -> None:
        """A game was attached; set colours, names and clock. The position follows separately."""

    async def lichess_install_position(self, game: LichessGame) -> None:
        """Replace the local game with the server position."""

    async def lichess_opponent_move(self, game: LichessGame, move: chess.Move) -> bool:
        """The opponent played ``move`` in the current local position. False: not taken yet."""

    async def lichess_clock_changed(self, game: LichessGame) -> bool:
        """New authoritative clock times are available. False: the clock cannot follow yet."""

    async def lichess_look_at_board(self, game: LichessGame) -> bool:
        """Take a move again that stands on the board and went unnoticed. True: look again soon."""

    async def lichess_game_finished(self, game: LichessGame) -> None:
        """The server ended the game."""

    async def lichess_notice(self, text: str) -> None:
        """Show a short text to the player."""

    async def lichess_connected(self) -> None:
        """The connection stands, for the first time or again. Not told during a game."""

    async def lichess_text_over(self) -> None:
        """What the clock may still show is over: the challenge the player was told of is gone."""

    def lichess_status_changed(self) -> None:
        """Something in status() changed."""


class LichessSession:
    """One signed-in Lichess account playing through the Board API."""

    def __init__(self, http: LichessHttp, host: LichessHost):
        self._http = http
        self._host = host
        self.enabled = False
        self.connected = False
        self.account = ""
        self._account_id = ""
        self.error = ""
        self.game: LichessGame | None = None
        self.last_result = ""
        self.seeking = ""
        self.seek_error = ""  # why the last search or game in the app led to none on the board
        self.challenge: dict[str, Any] | None = None  # an incoming challenge waiting for an answer
        self._tasks: set[asyncio.Task] = set()
        self._main_task: asyncio.Task | None = None
        self._game_task: asyncio.Task | None = None
        self._game_id = ""  # the game that _game_task follows
        self._waiting_start: dict | None = None  # gameStart of a further game, taken up afterwards
        self._seek_task: asyncio.Task | None = None
        self._wake = asyncio.Event()
        self._started_reported = False
        self._finish_reported = False
        self._gone_stamp = 0.0  # when Lichess last said that the opponent is away
        self._opened_at = 0.0  # when Lichess accepted the present event stream
        self._event_due: asyncio.Timeout | None = None  # ends the present event stream, see _expect_game()
        self._news_due: asyncio.Timeout | None = None  # ends the present game stream, see _expect_news()
        self._answer_due: asyncio.Timeout | None = None  # ends the sending of a move, see _answer_not_needed()
        self._game_open = False  # the present game stream was accepted
        self._anew = False  # see take_over_anew()
        self._clock_dirty = False
        self._soon = False  # the next round comes early: PicoChess was busy
        self._send_after = 0.0
        self._forget_exchanged_moves()

    def _forget_exchanged_moves(self) -> None:
        """Start afresh: nothing was sent, announced or set up for the present position."""
        self._sent: list[chess.Move] | None = None  # the local moves up to the last one sent
        self._refused_at: float | None = None  # when Lichess refused the last move
        self._delivered: tuple[int, float] = (-1, 0.0)
        self._installed: tuple[int, tuple, float] | None = None
        self._server_went_back = False

    # ------------------------------------------------------------------ status

    @property
    def game_in_progress(self) -> bool:
        return self.game is not None and not self.game.finished

    @property
    def unreachable(self) -> bool:
        """Lichess was reached before and is not at this moment: of a running game nothing is heard."""
        if not self.enabled or self.error or not self._account_id:
            return False
        return not (self._game_open if self.game_in_progress else self.connected)

    def status(self) -> dict[str, Any]:
        """Return a JSON-safe description for the web page. Never contains the token."""
        if not self.enabled:
            state = "off"
        elif self.error:
            state = "error"
        elif self.game_in_progress:
            state = "playing"
        elif self.seeking:
            state = "seeking"
        elif self.connected:
            state = "idle"
        else:
            state = "connecting"
        info: dict[str, Any] = {
            "enabled": self.enabled,
            "state": state,
            "account": self.account,
            "error": self.error,
            "seeking": self.seeking,
            "seek_error": self.seek_error,
            "last_result": self.last_result,
            "game": None,
            "challenge": dict(self.challenge) if self.challenge and not self.game_in_progress else None,
        }
        game = self.game
        if game is not None:
            info["game"] = {
                "id": game.game_id,
                "url": game.url,
                "color": "white" if game.color == chess.WHITE else "black",
                "opponent": game.opponent,
                "opponent_rating": game.opponent_rating,
                "rated": game.rated,
                "speed": game.speed,
                "clock": f"{game.initial_ms // 60000}+{game.increment_ms // 1000}",
                "status": game.status,
                "winner": {chess.WHITE: "white", chess.BLACK: "black"}.get(game.winner),  # type: ignore[arg-type]
                "moves": len(game.moves),
                "finished": game.finished,
                "opponent_offers_draw": game.opponent_offers_draw,
                "own_draw_offer": game.own_draw_offer,
                "opponent_proposes_takeback": game.opponent_proposes_takeback,
                "opponent_gone": game.opponent_gone and not game.finished,
            }
        return info

    def _changed(self) -> None:
        try:
            self._host.lichess_status_changed()
        except Exception:  # the web page must never break the game
            logger.exception("lichess status update failed")

    def _spawn(self, coro, name: str) -> asyncio.Task:
        task = asyncio.create_task(coro, name=name)
        self._tasks.add(task)

        def done(finished: asyncio.Task) -> None:
            self._tasks.discard(finished)
            if finished.cancelled():
                return
            exc = finished.exception()
            if exc is not None:
                logger.error("lichess task %s failed: %s", name, repr(exc))

        task.add_done_callback(done)
        return task

    # --------------------------------------------------------------- lifecycle

    def start(self) -> None:
        if self.enabled:
            return
        self.enabled = True
        self.error = ""
        self._main_task = self._spawn(self._run(), "lichess-events")
        self._spawn(self._reconcile_loop(), "lichess-reconcile")
        self._changed()

    async def stop(self) -> None:
        """Disconnect. A running game continues on Lichess; it is not resigned."""
        self.enabled = False
        self.connected = False
        self.seeking = ""
        self.seek_error = ""
        tasks = list(self._tasks)
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._main_task = self._game_task = self._seek_task = None
        self._game_id = ""
        self._waiting_start = None
        self.game = None
        self._changed()

    def clock_shown(self, at_once: bool = True) -> None:
        """The host has started the clock on the server's current times. If it starts late, they are wrong by then."""
        self._clock_dirty = not at_once

    def clock_stopped(self) -> None:
        """PicoChess stops the clock for something of its own; the clock has to follow the server again."""
        self._clock_dirty = True

    def take_over_anew(self) -> None:
        """Set the position of the server up again: what waited to be made on the board will not be made there."""
        self._anew = True
        self._wake.set()

    def local_position_changed(self) -> None:
        """PicoChess made or executed a move; compare with the server soon."""
        self._wake.set()

    # ----------------------------------------------------------- event stream

    async def _run(self) -> None:
        backoff = 1.0
        while self.enabled:
            try:
                if not self._account_id:
                    account = await self._http.request("GET", "/api/account")
                    if str(account.get("title") or "").upper() == "BOT":
                        self.error = "bot account"
                        logger.error("this is a Lichess bot account; the Board API needs a normal account")
                        self._changed()
                        return
                    self._account_id = str(account.get("id") or "").lower()
                    self.account = str(account.get("username") or self._account_id)
                    logger.info("lichess account verified")
                async with asyncio.timeout(None) as self._event_due:
                    async for event in self._http.stream(
                        "GET", "/api/stream/event", idle_timeout=STREAM_IDLE_TIMEOUT, on_open=self._event_stream_opened
                    ):
                        backoff = 1.0
                        if event is None:
                            continue
                        self._event_due.reschedule(None)
                        try:
                            await self._on_event(event)
                        except Exception:  # Lichess repeats it at every connection; the others count all the same
                            logger.exception("lichess event skipped")
                # the server closed the stream (for example another client opened one)
                self.connected = False
                self._changed()
            except asyncio.TimeoutError:
                logger.warning("lichess event stream: no news of the new game, connecting anew")
                continue
            except LichessHttpError as exc:
                self.connected = False
                if exc.status in (401, 403):
                    self.error = "token rejected"
                    logger.error("lichess rejected the token (HTTP %s); it needs the board:play scope", exc.status)
                    self._changed()
                    await self._host.lichess_notice("login error")
                    return
                if exc.status == 429:
                    backoff = 60.0  # Lichess asks for a full minute after a 429
                logger.warning("lichess event stream: %s", exc.message)
                self._changed()
            except Exception:  # nothing odd may end the connection for good
                self.connected = False
                logger.exception("lichess event stream failed")
                self._changed()
            finally:
                self._event_due = None
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 30.0) if backoff < 60.0 else 60.0

    def _event_stream_opened(self) -> None:
        """Lichess has accepted the event stream. Without news its first line takes seven seconds."""
        self.connected = True
        self._opened_at = time.monotonic()
        self.error = ""
        self._changed()
        if not self.game_in_progress:
            self._spawn(self._host.lichess_connected(), "lichess-login")

    async def _on_event(self, event: dict) -> None:
        kind = event.get("type")
        info = event.get("game") or {}
        game_id = str(info.get("gameId") or info.get("id") or "")
        if kind == "gameStart" and game_id:
            if info.get("speed") == "correspondence":
                # Such games stay in the Lichess app, and the running ones are reported at every
                # connection. But one that has just begun was perhaps meant for the board: against
                # its computer or a friend, Lichess proposes a game without a clock.
                if time.monotonic() - self._opened_at > RUNNING_GAMES_WITHIN:
                    await self._leave_to_the_app("unsupported")
                return
            if self.challenge is not None and self.challenge["id"] == game_id:
                self.challenge = None  # accepted, perhaps in the Lichess app; the game keeps its id
            following = self._game_id if self._game_task is not None and not self._game_task.done() else ""
            if following == game_id:
                return
            compat = info.get("compat") or {}
            if compat.get("board") is False:
                logger.info("lichess game is not playable through the Board API (too fast)")
                await self._leave_to_the_app("too fast")
                return
            variant = (info.get("variant") or {}).get("key", "standard")
            if variant != "standard":
                logger.info("lichess variant %s is not supported", variant)
                await self._leave_to_the_app("variant")
                return
            if following and not (self.game is not None and self.game.finished):
                logger.info("a second lichess game has to wait until the first is over")
                self._waiting_start = event
                return
            if following and self._game_task is not None:
                self._game_task.cancel()
            self._game_id = game_id
            self._game_task = self._spawn(self._game_loop(game_id), "lichess-game")
        elif kind == "gameFinish" and game_id:
            waiting = (self._waiting_start or {}).get("game") or {}
            if game_id in (waiting.get("gameId"), waiting.get("id")):
                self._waiting_start = None
            self._wake.set()
        elif kind == "challenge":
            await self._on_challenge(event)
        elif kind in ("challengeCanceled", "challengeDeclined"):
            gone = str((event.get("challenge") or {}).get("id") or "")
            if self.challenge is not None and self.challenge["id"] == gone:
                await self._drop_challenge()

    async def _leave_to_the_app(self, notice: str) -> None:
        """Say on the clock and on the page why a game that has begun is not taken over."""
        if self.game_in_progress:
            return  # nothing about another game while one is played on the board
        self.seek_error = GAME_LEFT_TO_THE_APP[notice]
        self._changed()
        await self._host.lichess_notice(notice)

    async def _start_waiting_game(self) -> None:
        event, self._waiting_start = self._waiting_start, None
        if event is not None:
            await self._on_event(event)

    async def _on_challenge(self, event: dict) -> None:
        """Remember an incoming challenge that can be played on the board. Never answers it."""
        data = event.get("challenge") or {}
        challenge_id = str(data.get("id") or "")
        challenger = data.get("challenger") or {}
        if not challenge_id or data.get("direction") == "out":
            return
        if self._account_id and str(challenger.get("id") or "").lower() == self._account_id:
            return  # the player's own challenge to somebody else
        if str(data.get("status") or "created") != "created":
            return
        control = data.get("timeControl") or {}
        playable = (
            (data.get("variant") or {}).get("key", "standard") == "standard"
            and str(data.get("initialFen") or chess.STARTING_FEN).split()[0] == chess.STARTING_BOARD_FEN
            and control.get("type") == "clock"
            and (event.get("compat") or {}).get("board") is not False
        )
        if not playable:
            logger.info("lichess challenge %s cannot be played on the board; left for the Lichess app", challenge_id)
            return
        known = self.challenge is not None and self.challenge["id"] == challenge_id
        rating = challenger.get("rating")
        self.challenge = {
            "id": challenge_id,
            "from": str(challenger.get("name") or challenger.get("id") or "?"),
            "rating": rating if isinstance(rating, int) else None,
            "rated": bool(data.get("rated")),
            "speed": str(data.get("speed") or ""),
            "clock": str(control.get("show") or "")
            or "{:g}+{}".format(int(control.get("limit") or 0) / 60, int(control.get("increment") or 0)),
            # Lichess names the challenger's colour; the page shows the player's own
            "color": {"white": "black", "black": "white"}.get(
                str(data.get("finalColor") or data.get("color") or ""), "random"
            ),
        }
        self._changed()
        if not known and not self.game_in_progress:
            await self._host.lichess_notice("challenge")

    # ------------------------------------------------------------ game stream

    async def _game_loop(self, game_id: str) -> None:
        if self.game is not None and self.game.game_id != game_id:
            self.game = None  # the last game must not be reported as this one
        self._started_reported = False
        self._finish_reported = False
        self._forget_exchanged_moves()
        await self.cancel_seek()
        await self._follow_game(game_id)
        if self.game is None:  # never attached, or given up
            self._game_id = ""
            await self._start_waiting_game()

    async def _follow_game(self, game_id: str) -> None:
        refused = 0
        backoff = 1.0
        while self.enabled:
            try:
                async with asyncio.timeout(None) as self._news_due:
                    async for item in self._http.stream(
                        "GET",
                        f"/api/board/game/stream/{game_id}",
                        idle_timeout=STREAM_IDLE_TIMEOUT,
                        on_open=self._game_stream_opened,
                    ):
                        if item is None:
                            backoff = 1.0
                            continue
                        self._news_due.reschedule(None)
                        kind = item.get("type")
                        if kind == "gameFull":
                            if not self._on_game_full(game_id, item):
                                await self._give_game_up("unsupported")
                                return
                        elif kind == "gameState":
                            self._apply_state(item)
                        elif kind == "opponentGone":
                            await self._on_opponent_gone(bool(item.get("gone")))
                        backoff = 1.0
                        refused = 0
                        self._answer_not_needed()
                        self._wake.set()
                        self._changed()
            except asyncio.TimeoutError:
                logger.warning("lichess game stream: no news of the last move, connecting anew")
                continue
            except LichessHttpError as exc:
                logger.warning("lichess game stream: %s", exc.message)
                if exc.status in (401, 403, 404):
                    refused += 1
                    if refused >= REFUSED_STREAM_LIMIT:
                        await self._give_game_up("login error" if self.game is not None else "")
                        return
                if exc.status == 429:
                    backoff = 60.0
            except Exception:  # not understood; the next connection begins with the whole game again
                logger.exception("lichess game stream failed")
                refused += 1
                if refused >= REFUSED_STREAM_LIMIT:
                    await self._give_game_up("unsupported")
                    return
            finally:
                self._news_due = None
                self._game_open = False
            if self.game is not None and self.game.game_id == game_id and self.game.finished:
                return
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, GAME_RETRY_MAX) if backoff < 60.0 else 60.0

    def _game_stream_opened(self) -> None:
        self._game_open = True

    async def _give_game_up(self, notice: str) -> None:
        """Follow the present game no longer. With it Lichess could never be switched off again."""
        logger.error("lichess game cannot be followed (%s); giving it up", notice or "refused")
        self.game = None
        self.seek_error = GAME_LEFT_TO_THE_APP.get(notice, "")
        self._changed()
        if notice:
            await self._host.lichess_notice(notice)

    def _expect_news(self, within: float) -> None:
        """Connect the game stream anew unless it shows something within so many seconds.

        A connection can be dead without a word, for example after a restart of the
        router. The answer to a move has just come over a new one, so a stream that
        stays silent now is not worth waiting for the idle timeout.
        """
        self._end_within(self._news_due, within)

    def _expect_game(self) -> None:
        """Connect the event stream anew unless it announces something soon.

        For a search or a challenge that has just led to a game: a new connection
        begins with the running games, while a dead one never shows them.
        """
        self._end_within(self._event_due, GAME_SHOWN_WITHIN)

    @staticmethod
    def _end_within(due: asyncio.Timeout | None, seconds: float) -> None:
        if due is not None and not due.expired():
            due.reschedule(asyncio.get_running_loop().time() + seconds)

    def _answer_not_needed(self) -> None:
        """Soon stop waiting for the answer to a move when the game stream shows that it has arrived.

        That answer can get lost without a word. Until it comes nothing else is done, so
        the opponent's next move, already known here, would be announced far too late.
        """
        due, sent, game = self._answer_due, self._sent, self.game
        if due is None or due.when() is not None or sent is None or game is None:
            return
        if game.finished or game.moves[: len(sent)] == sent:
            self._end_within(due, ANSWER_AFTER_NEWS)

    async def _on_opponent_gone(self, gone: bool) -> None:
        """Tell the player once that the opponent left; Lichess repeats it every few seconds."""
        game = self.game
        if game is None or game.finished:
            return
        self._gone_stamp = time.monotonic()
        was_gone, game.opponent_gone = game.opponent_gone, gone
        if gone and not was_gone:
            await self._host.lichess_notice("opp. gone")

    def _on_game_full(self, game_id: str, full: dict) -> bool:
        if (full.get("variant") or {}).get("key", "standard") != "standard":
            return False
        if str(full.get("initialFen") or "startpos") != "startpos":
            return False
        white = full.get("white") or {}
        black = full.get("black") or {}
        if str(white.get("id") or "").lower() == self._account_id:
            color, own, other = chess.WHITE, white, black
        elif str(black.get("id") or "").lower() == self._account_id:
            color, own, other = chess.BLACK, black, white
        else:
            return False  # a game of somebody else
        clock = full.get("clock") or {}
        if not clock:
            return False  # correspondence: no clock to follow
        opponent = str(other.get("name") or "")
        if not opponent and other.get("aiLevel"):
            opponent = f"Stockfish {other.get('aiLevel')}"
        previous = self.game if self.game is not None and self.game.game_id == game_id else None
        game = previous or LichessGame(game_id=game_id, color=color)
        game.color = color
        game.own_name = str(own.get("name") or self.account)
        game.opponent = opponent or "?"
        game.opponent_rating = other.get("rating") if isinstance(other.get("rating"), int) else None
        game.own_rating = own.get("rating") if isinstance(own.get("rating"), int) else None
        game.rated = bool(full.get("rated"))
        game.speed = str(full.get("speed") or "")
        game.initial_ms = int(clock.get("initial") or 0)
        game.increment_ms = int(clock.get("increment") or 0)
        self.game = game
        self._apply_state(full.get("state") or {})
        return True

    def _apply_state(self, state: dict) -> None:
        game = self.game
        if game is None:
            return
        board = chess.Board()
        moves: list[chess.Move] = []
        try:
            for uci in str(state.get("moves") or "").split():
                move = board.parse_uci(uci)
                board.push(move)
                moves.append(move)
        except ValueError:
            logger.error("lichess sent a move list that cannot be replayed")
            return
        if moves[: len(game.moves)] != game.moves:
            # A takeback. What was sent or announced before no longer counts: the
            # next move may have the same number, or even be the same move again.
            self._forget_exchanged_moves()
            self._server_went_back = True
        elif len(moves) > len(game.moves) and board.turn == game.color:
            game.opponent_gone = False  # a move has just come from there
        game.moves = moves
        game.board = board
        game.wtime_ms = int(state.get("wtime") or 0)
        game.btime_ms = int(state.get("btime") or 0)
        game.clock_stamp = time.monotonic()
        game.status = str(state.get("status") or "started")
        winner = state.get("winner")
        game.winner = chess.WHITE if winner == "white" else chess.BLACK if winner == "black" else None
        white_draw, black_draw = bool(state.get("wdraw")), bool(state.get("bdraw"))
        white_takeback, black_takeback = bool(state.get("wtakeback")), bool(state.get("btakeback"))
        if game.color == chess.WHITE:
            game.own_draw_offer, game.opponent_offers_draw = white_draw, black_draw
            game.opponent_proposes_takeback = black_takeback
        else:
            game.own_draw_offer, game.opponent_offers_draw = black_draw, white_draw
            game.opponent_proposes_takeback = white_takeback
        self._clock_dirty = True

    # -------------------------------------------------------------- reconcile

    async def _reconcile_loop(self) -> None:
        offered_draw = False
        asked_takeback = False
        while self.enabled:
            timeout = RETRY_INTERVAL if self._soon else RECONCILE_INTERVAL
            self._soon = False
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=timeout)
            except asyncio.TimeoutError:
                pass
            self._wake.clear()
            game = self.game
            if game is None:
                continue
            if game.opponent_gone and time.monotonic() - self._gone_stamp > OPPONENT_GONE_FOR:
                # That somebody is back is not always told: not of an opponent who plays through
                # the Board API as well, and not while this side was without a connection.
                game.opponent_gone = False
                self._changed()
            try:
                if not self._started_reported:
                    self._started_reported = True
                    leftover, pending = self._host.lichess_local_position()
                    await self._host.lichess_game_started(game)
                    if (leftover or pending) and not game.finished:
                        # Moves from before this game. They must never be taken for
                        # moves in it, not even when they happen to fit.
                        await self._install(game, leftover)
                if game.opponent_offers_draw and not offered_draw:
                    await self._host.lichess_notice("draw?")
                offered_draw = game.opponent_offers_draw
                if game.opponent_proposes_takeback and not asked_takeback and not game.finished:
                    await self._host.lichess_notice("takeback?")
                asked_takeback = game.opponent_proposes_takeback
                await self._reconcile(game)
                if await self._host.lichess_look_at_board(game):
                    self._soon = True
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("lichess reconcile failed")

    async def _reconcile(self, game: LichessGame) -> None:
        local, pending = self._host.lichess_local_position()
        effective = local + ([pending] if pending else [])
        server = game.moves
        if self._anew:
            self._anew = False
            if not game.finished and server[: len(local)] == local:  # else an own move is on its way
                await self._install(game, effective)
                return
        now = time.monotonic()
        if server[: len(effective)] == effective:
            self._server_went_back = False  # PicoChess has followed the takeback
            self._refused_at = None  # the refused move had arrived before, or it is off the board
        one_opponent_move_ahead = (
            pending is None
            and len(server) == len(effective) + 1
            and server[: len(effective)] == effective
            and self._mover(len(effective)) != game.color
        )
        if game.finished:
            # A finished game is never forced onto the board again: the player may
            # already be setting up the pieces. Only a last opponent move (mate) is
            # still handed over before the result.
            if self._finish_reported:
                return
            if one_opponent_move_ahead:
                ply, stamp = self._delivered
                if ply != len(server):
                    self._delivered = (len(server), now)
                    await self._host.lichess_opponent_move(game, server[-1])
                    return
            self._finish_reported = True
            self.last_result = f"{game.result()} ({game.status})"
            await self._host.lichess_game_finished(game)
            self._changed()
            await self._start_waiting_game()
            return
        if effective == server:
            if self._clock_dirty and pending is None:
                self._clock_dirty = False  # first: a new reading may come in while the host works
                if not await self._host.lichess_clock_changed(game):
                    self._clock_dirty = True  # the board is still being set up; asked again
                    self._soon = True
            return
        if one_opponent_move_ahead:
            ply, stamp = self._delivered
            if ply != len(server) or now - stamp > REDELIVER_AFTER:
                self._delivered = (len(server), now)
                if not await self._host.lichess_opponent_move(game, server[-1]):
                    # The board is still being set up. The move is offered again as
                    # soon as that is done, not seconds later.
                    self._delivered = (-1, 0.0)
            self._soon = True  # until the move is announced
            return
        if (
            pending is None
            and not self._server_went_back
            and len(effective) == len(server) + 1
            and effective[: len(server)] == server
            and self._mover(len(server)) == game.color
        ):
            if self._refused_at is not None:
                if game.clock_stamp > self._refused_at:
                    await self._host.lichess_notice("move error")
                    await self._install(game, effective)
            elif self._sent != effective and now >= self._send_after:
                self._sent = effective
                await self._send_move(game, effective)
            return
        if pending is not None and len(effective) <= len(server) and server[: len(effective)] == effective:
            return  # the announced move still has to be made on the board
        key = (len(server), tuple(effective))
        if self._installed is not None and self._installed[:2] == key and now - self._installed[2] < 15.0:
            return
        logger.info("lichess position differs from the board (%s local, %s server moves)", len(effective), len(server))
        await self._install(game, effective)

    async def _install(self, game: LichessGame, local: list[chess.Move]) -> None:
        """Ask PicoChess to take over the server position."""
        went_back = self._server_went_back
        self._forget_exchanged_moves()
        # Only a board that has followed ends a takeback. If the setup fails, the
        # move that was taken back must not look like a new move of the player.
        self._server_went_back = went_back
        self._installed = (len(game.moves), tuple(local), time.monotonic())
        await self._host.lichess_install_position(game)
        self._clock_dirty = True  # the clock follows as soon as the board shows the position
        local_now, _pending = self._host.lichess_local_position()
        if local_now == game.moves[: len(local_now)]:
            self._server_went_back = False

    @staticmethod
    def _mover(ply_index: int) -> chess.Color:
        return chess.WHITE if ply_index % 2 == 0 else chess.BLACK

    async def _send_move(self, game: LichessGame, local: list[chess.Move]) -> None:
        """Send the last of the local moves."""
        path = f"/api/board/game/{game.game_id}/move/{local[-1].uci()}"
        try:
            async with asyncio.timeout(None) as self._answer_due:
                await self._http.request("POST", path, answer_within=MOVE_ANSWER_WITHIN)
        except asyncio.TimeoutError:
            logger.warning("lichess has gone on without an answer to the move")
        except LichessHttpError as exc:
            logger.warning("lichess did not take the move: %s", exc.message)
            if self.game is not game or game.finished:
                return  # the game ended in the meantime
            if exc.status == 429:
                self._sent = None
                self._send_after = time.monotonic() + 60.0  # Lichess asks for a full minute
            elif exc.status == 0 or exc.status >= 500:
                self._sent = None  # no answer: try again on the next round, although it may have arrived
            else:
                # Only the present state of the game tells why: an attempt before may have
                # arrived without an answer, or the game may be over.
                self._refused_at = time.monotonic()
                self._expect_news(0.0)
        else:
            if len(game.moves) < len(local):
                self._expect_news(MOVE_SHOWN_WITHIN)
        finally:
            self._answer_due = None

    # ---------------------------------------------------------------- actions

    async def seek(self, minutes: int, increment: int, rated: bool) -> str:
        """Look for an opponent. Returns "" or a short reason why not."""
        if not self.enabled or not self.connected:
            return "not connected"
        if self.game_in_progress:
            return "game in progress"
        if not board_api_allows(minutes * 60, increment):
            return "too fast for the Board API"
        await self.cancel_seek()
        label = f"{minutes}+{increment}"
        self.seeking = label
        self._seek_task = self._spawn(self._seek(minutes, increment, rated, label), "lichess-seek")
        self._changed()
        return ""

    async def _seek(self, minutes: int, increment: int, rated: bool, label: str) -> None:
        form = {"time": str(minutes), "increment": str(increment), "rated": "true" if rated else "false"}
        try:
            # The server keeps the seek alive as long as this connection stays open.
            async for _ in self._http.stream("POST", "/api/board/seek", form=form, idle_timeout=90.0):
                pass
            if self.seeking == label and not self.game_in_progress:
                # The game that was found is announced on the event stream, which ends this task.
                self._expect_game()
                await asyncio.sleep(NO_GAME_AFTER)
                if not self.game_in_progress:
                    self.seek_error = "nobody answered the search"
                    await self._host.lichess_notice("no opponent")
        except LichessHttpError as exc:
            logger.warning("lichess seek failed: %s", exc.message)
            self.seek_error = exc.reason
            await self._host.lichess_notice("seek error")
        finally:
            if self.seeking == label:
                self.seeking = ""
                self._changed()

    async def cancel_seek(self) -> None:
        task = self._seek_task
        self._seek_task = None
        self.seeking = ""
        self.seek_error = ""
        if task is not None and not task.done():
            task.cancel()  # closes the connection, which withdraws the seek
            await asyncio.gather(task, return_exceptions=True)
        self._changed()

    async def answer_challenge(self, accept: bool) -> str:
        """Accept or decline the remembered challenge. Only ever called on the player's command."""
        challenge = self.challenge
        if challenge is None:
            return "no challenge"
        if accept and self.game_in_progress:
            return "game in progress"
        if accept:
            await self.cancel_seek()
        action = "accept" if accept else "decline"
        try:
            await self._http.request("POST", f"/api/challenge/{challenge['id']}/{action}")
        except LichessHttpError as exc:
            logger.warning("lichess challenge %s failed: %s", action, exc.message)
            if exc.status == 404:
                await self._drop_challenge()  # withdrawn; Lichess does not always tell that of a rematch
                return "no challenge"
            return exc.reason
        if not accept:
            await self._drop_challenge()
            return ""
        self.challenge = None  # comes back as gameStart on the event stream
        self._expect_game()
        self._changed()
        return ""

    async def decline_before_leaving(self) -> None:
        """Decline an open challenge when the player switches Lichess off: somebody waits for the answer."""
        challenge, self.challenge = self.challenge, None
        if challenge is None or not self.connected:
            return
        try:
            async with asyncio.timeout(DECLINE_WITHIN):
                await self._http.request("POST", f"/api/challenge/{challenge['id']}/decline")
        except (LichessHttpError, asyncio.TimeoutError):
            logger.info("the open lichess challenge could not be declined; Lichess lets it expire")

    async def _drop_challenge(self) -> None:
        """The challenge can no longer be accepted; nothing may go on offering it."""
        self.challenge = None
        self._changed()
        if not self.game_in_progress:
            await self._host.lichess_text_over()

    async def _game_action(self, action: str) -> str:
        game = self.game
        if game is None or game.finished:
            return "no game"
        try:
            await self._http.request("POST", f"/api/board/game/{game.game_id}/{action}")
        except LichessHttpError as exc:
            logger.warning("lichess %s failed: %s", action.split("/")[0], exc.message)
            # Perhaps only the answer got lost. When the game is over, nothing is left to be done.
            return "" if game.finished else exc.reason
        return ""

    async def resign(self) -> str:
        """Resign, or abort while the game has not really begun."""
        game = self.game
        if game is not None and not game.finished and len(game.moves) < 2:
            return await self._game_action("abort")
        return await self._game_action("resign")

    async def abort(self) -> str:
        """Abort a game that has not really begun, or say that it is too late. Never resigns."""
        game = self.game
        if game is not None and not game.finished and len(game.moves) >= 2:
            return "This game can no longer be aborted"
        return await self._game_action("abort")

    async def offer_or_accept_draw(self) -> str:
        """Offer a draw, or accept the opponent's offer. Returns "" or why nothing was offered.

        Lichess answers "ok" also when it passes no offer on: before both sides
        have moved, within 20 half-moves of the last offer, against its computer.
        Only the game stream tells whether the offer stands.
        """
        game = self.game
        error = await self._game_action("draw/yes")
        if error or game is None:
            return error
        deadline = time.monotonic() + DRAW_ANSWER_WAIT
        while not (game.finished or game.own_draw_offer):
            if time.monotonic() >= deadline:
                return "Lichess does not pass a draw offer on right now"
            await asyncio.sleep(0.05)
        return ""

    async def decline_draw(self) -> str:
        return await self._game_action("draw/no")

    async def answer_takeback(self, accept: bool) -> str:
        return await self._game_action("takeback/yes" if accept else "takeback/no")
