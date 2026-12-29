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

"""A small stand-in for the Lichess Board API, for tests only.

It speaks just enough HTTP/1.1 on 127.0.0.1 to exercise the PicoChess Lichess
client: the account, the event stream, the game stream, moves, seeks, resign,
abort and draw offers. It keeps real clocks so that the clock handling can be
checked. Run it directly to try PicoChess against a random-moving opponent:

    python tests/lichess_fake.py 8765
"""

import asyncio
import base64
import hashlib
import json
import random
import sys
import time
from urllib.parse import parse_qs, urlencode

import chess

TOKEN = "fake_token_for_tests_only"
ACCOUNT = {"id": "boardplayer", "username": "BoardPlayer"}
OPPONENT = {"id": "opponent", "name": "Opponent", "rating": 1500}


class FakeGame:
    def __init__(self, game_id: str, user_color: chess.Color, initial_ms: int, increment_ms: int, rated: bool):
        self.game_id = game_id
        self.user_color = user_color
        self.initial_ms = initial_ms
        self.increment_ms = increment_ms
        self.rated = rated
        self.board = chess.Board()
        self.times = {chess.WHITE: initial_ms, chess.BLACK: initial_ms}
        self.turn_started = time.monotonic()
        self.status = "started"
        self.winner: chess.Color | None = None
        self.draw_offers: set[chess.Color] = set()
        self.draw_offered_at: dict[chess.Color, int] = {}  # ply of each side's last draw offer
        self.takeback_offers: set[chess.Color] = set()
        self.listeners: list[asyncio.Queue] = []

    def _time_left(self, color: chess.Color) -> int:
        left = self.times[color]
        if self.status == "started" and len(self.board.move_stack) >= 2 and self.board.turn == color:
            left -= int((time.monotonic() - self.turn_started) * 1000)
        return max(0, left)

    def state(self) -> dict:
        data = {
            "type": "gameState",
            "moves": " ".join(move.uci() for move in self.board.move_stack),
            "wtime": self._time_left(chess.WHITE),
            "btime": self._time_left(chess.BLACK),
            "winc": self.increment_ms,
            "binc": self.increment_ms,
            "status": self.status,
        }
        if self.winner is not None:
            data["winner"] = "white" if self.winner == chess.WHITE else "black"
        if chess.WHITE in self.takeback_offers:
            data["wtakeback"] = True
        if chess.BLACK in self.takeback_offers:
            data["btakeback"] = True
        if chess.WHITE in self.draw_offers:
            data["wdraw"] = True
        if chess.BLACK in self.draw_offers:
            data["bdraw"] = True
        return data

    def full(self) -> dict:
        user = dict(ACCOUNT, name=ACCOUNT["username"], rating=1500)
        white, black = (user, OPPONENT) if self.user_color == chess.WHITE else (OPPONENT, user)
        return {
            "type": "gameFull",
            "id": self.game_id,
            "variant": {"key": "standard", "name": "Standard"},
            "clock": {"initial": self.initial_ms, "increment": self.increment_ms},
            "speed": "rapid",
            "perf": {"name": "Rapid"},
            "rated": self.rated,
            "createdAt": 0,
            "white": white,
            "black": black,
            "initialFen": "startpos",
            "state": self.state(),
        }

    def broadcast(self) -> None:
        state = self.state()
        for queue in self.listeners:
            queue.put_nowait(state)
        if self.status != "started":
            for queue in self.listeners:
                queue.put_nowait(None)

    def push(self, move: chess.Move) -> None:
        mover = self.board.turn
        if len(self.board.move_stack) >= 2:
            self.times[mover] = self._time_left(mover) + self.increment_ms
        self.board.push(move)
        self.turn_started = time.monotonic()
        self.draw_offers.clear()
        if self.board.is_checkmate():
            self.status, self.winner = "mate", mover
        elif self.board.is_stalemate():
            self.status = "stalemate"
        elif self.board.is_insufficient_material():
            self.status = "draw"
        self.broadcast()

    def take_back(self, plies: int) -> None:
        """Both players agreed to take back the last moves."""
        for _ in range(plies):
            self.board.pop()
        self.turn_started = time.monotonic()
        self.takeback_offers.clear()
        self.broadcast()

    def offer_draw(self, color: chess.Color) -> bool:
        """Offer a draw like Lichess: not before both have moved, not again within 20 plies."""
        ply = len(self.board.move_stack)
        last = self.draw_offered_at.get(color)
        if ply < 2 or color in self.draw_offers or (last is not None and last >= ply - 20):
            return False  # Lichess answers "ok" all the same and passes nothing on
        self.draw_offers.add(color)
        self.draw_offered_at[color] = ply
        self.broadcast()
        return True

    def opponent_gone(self, claim_in_seconds: int | None) -> None:
        """The opponent left (Lichess repeats this every five seconds) or, with None, is back."""
        if claim_in_seconds is None:
            event = {"type": "opponentGone", "gone": False}
        else:
            event = {"type": "opponentGone", "gone": True, "claimWinInSeconds": claim_in_seconds}
        for queue in self.listeners:
            queue.put_nowait(event)

    def finish(self, status: str, winner: chess.Color | None) -> None:
        if self.status != "started":
            return
        self.times = {color: self._time_left(color) for color in (chess.WHITE, chess.BLACK)}
        self.status, self.winner = status, winner
        self.broadcast()


class FakeLichess:
    """The server. ``auto_opponent`` lets the opponent answer with random moves."""

    def __init__(self, auto_opponent: float | None = None, seek_delay: float = 0.3):
        self.auto_opponent = auto_opponent
        self.seek_delay = seek_delay
        self.server: asyncio.AbstractServer | None = None
        self.port = 0
        self.games: dict[str, FakeGame] = {}
        self.event_listeners: list[asyncio.Queue] = []
        self.requests: list[tuple[str, str]] = []
        self.rejected_tokens = 0
        self.tokens: dict[str, tuple[dict, str]] = {TOKEN: (ACCOUNT, "board:play")}  # token -> account, scopes
        self.codes: dict[str, tuple[dict, dict]] = {}  # code -> what the first request asked for, account
        self.active_seeks = 0
        self.next_user_color = chess.WHITE
        self.opponent_script: list[str] = []  # moves the automatic opponent plays first
        self.challenges: dict[str, dict] = {}  # incoming challenges that wait for an answer
        self.odd_events: list[dict] = []  # sent first on every new event stream
        self.game_stream_delay = 0.0  # seconds before a game stream answers
        self.refuse_game_streams = 0  # HTTP status for every game stream, 0 = normal
        self.lose_move_answers = 0  # so many moves are taken without the client hearing of it
        self.unanswered_moves: list[bool] = []  # per move that is never answered: does it count all the same?
        self.force_status: dict[str, int] = {}  # path -> HTTP status answered instead of the real answer
        self.refusals: dict[str, tuple[int, str]] = {}  # path -> HTTP status and reason of a refusal
        self.keep_alive = 1.0  # seconds between empty lines; Lichess takes 7 (events, games) and 10 (seek)
        self.lost_connections = 0  # raise it and the streams opened so far never show anything again
        self._counter = 0
        self._tasks: set[asyncio.Task] = set()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    async def start(self, port: int = 0) -> None:
        self.server = await asyncio.start_server(self._handle, "127.0.0.1", port)
        self.port = self.server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        for task in list(self._tasks):
            task.cancel()
        for queue in self.event_listeners:
            queue.put_nowait(None)
        for game in self.games.values():
            for queue in game.listeners:
                queue.put_nowait(None)
        if self.server is not None:
            self.server.close()
            await self.server.wait_closed()

    # ------------------------------------------------------------- controls

    def start_game(
        self,
        user_color: chess.Color = chess.WHITE,
        minutes: int = 10,
        increment: int = 5,
        rated: bool = False,
        game_id: str = "",
    ) -> FakeGame:
        self._counter += 1
        game_id = game_id or f"game{self._counter:04d}"
        game = FakeGame(game_id, user_color, minutes * 60000, increment * 1000, rated)
        self.games[game.game_id] = game
        event = {
            "type": "gameStart",
            "game": {
                "gameId": game.game_id,
                "id": game.game_id,
                "fullId": game.game_id + "abcd",
                "color": "white" if user_color == chess.WHITE else "black",
                "variant": {"key": "standard", "name": "Standard"},
                "speed": "rapid",
                "compat": {"bot": False, "board": True},
                "opponent": {"id": OPPONENT["id"], "username": OPPONENT["name"]},
            },
        }
        for queue in self.event_listeners:
            queue.put_nowait(event)
        if self.auto_opponent is not None and user_color == chess.BLACK:
            self._spawn(self._auto_reply(game))
        return game

    def send_challenge(
        self,
        challenge_id: str = "chal0001",
        minutes: int = 10,
        increment: int = 5,
        rated: bool = False,
        challenger_color: str = "white",
        variant: str = "standard",
    ) -> dict:
        """The opponent challenges the user."""
        challenge = {
            "id": challenge_id,
            "url": f"https://lichess.org/{challenge_id}",
            "status": "created",
            "challenger": {"id": OPPONENT["id"], "name": OPPONENT["name"], "rating": OPPONENT["rating"]},
            "destUser": {"id": ACCOUNT["id"], "name": ACCOUNT["username"], "rating": 1500},
            "variant": {"key": variant, "name": variant.capitalize()},
            "rated": rated,
            "speed": "rapid",
            "timeControl": {
                "type": "clock",
                "limit": minutes * 60,
                "increment": increment,
                "show": f"{minutes}+{increment}",
            },
            "color": challenger_color,
            "finalColor": challenger_color,
            "perf": {"icon": "", "name": "Rapid"},
            "direction": "in",
        }
        self.challenges[challenge_id] = challenge
        self._broadcast_event({"type": "challenge", "challenge": challenge, "compat": {"bot": False, "board": True}})
        return challenge

    def cancel_challenge(self, challenge_id: str = "chal0001") -> None:
        """The opponent withdraws the challenge."""
        challenge = self.challenges.pop(challenge_id, None)
        if challenge is not None:
            self._broadcast_event({"type": "challengeCanceled", "challenge": challenge})

    def _broadcast_event(self, event: dict) -> None:
        for queue in self.event_listeners:
            queue.put_nowait(event)

    def _spawn(self, coro) -> None:
        task = asyncio.create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _auto_reply(self, game: FakeGame) -> None:
        await asyncio.sleep(self.auto_opponent or 0)
        if game.status == "started" and game.board.turn != game.user_color:
            move = None
            if self.opponent_script:
                try:
                    move = game.board.parse_uci(self.opponent_script.pop(0))
                except ValueError:
                    move = None
            game.push(move or random.choice(list(game.board.legal_moves)))

    # ----------------------------------------------------------------- http

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            request_line = (await reader.readline()).decode("latin-1").split()
            if len(request_line) < 2:
                return
            method, path = request_line[0], request_line[1]
            headers = {}
            while True:
                line = await reader.readline()
                if line in (b"\r\n", b"\n", b""):
                    break
                name, _, value = line.decode("latin-1").partition(":")
                headers[name.strip().lower()] = value.strip()
            body = b""
            if int(headers.get("content-length", "0") or 0):
                body = await reader.readexactly(int(headers["content-length"]))
            form = {key: values[0] for key, values in parse_qs(body.decode("ascii")).items()}
            self.requests.append((method, path))
            if path == "/api/token/test" and method == "POST":  # answers for any token, without one of its own
                tested = body.decode("ascii").split(",")
                await self._json(writer, 200, {token: self._known(token) for token in tested})
                return
            if path.startswith("/oauth?") and method == "GET":  # the page where the user says yes, without the page
                back = self.allow(path)
                asked = self.codes[back["code"]][0]
                writer.write(f"HTTP/1.1 302 X\r\nLocation: {asked['redirect_uri']}?{urlencode(back)}\r\nContent-Length: 0\r\n\r\n".encode())
                await writer.drain()
                return
            if path == "/api/token" and method == "POST":
                await self._give_token(writer, form)
                return
            token = headers.get("authorization", "").removeprefix("Bearer ")
            if token not in self.tokens:
                self.rejected_tokens += 1
                await self._json(writer, 401, {"error": "No such token"})
                return
            if path in self.force_status:
                await self._json(writer, self.force_status[path], {})
                return
            if path in self.refusals:
                status, reason = self.refusals[path]
                accept = headers.get("accept", "*/*")
                if accept not in ("*/*", "application/x-ndjson") and not accept.startswith("application/json"):
                    # Lichess compares the whole header; a list of formats is not understood
                    status, reason = 406, "This endpoint only returns JSON"
                await self._json(writer, status, {"error": reason})
                return
            if "/move/" in path and self.unanswered_moves:
                if self.unanswered_moves.pop(0):
                    self.lose_move_answers += 1
                    await self._route(method, path, form, reader, writer)
                await reader.read()  # until the client gives up
                return
            if path == "/api/account" and method == "GET":
                await self._json(writer, 200, self.tokens[token][0])
                return
            if path == "/api/token" and method == "DELETE":
                del self.tokens[token]
                writer.write(b"HTTP/1.1 204 No Content\r\n\r\n")
                await writer.drain()
                return
            await self._route(method, path, form, reader, writer)
        except (ConnectionError, asyncio.IncompleteReadError):
            pass
        finally:
            try:
                writer.close()
            except Exception:
                pass

    def _known(self, token: str) -> "dict | None":
        found = self.tokens.get(token)
        return {"userId": found[0]["id"], "scopes": found[1], "expires": None} if found else None

    def allow(self, address: str, account: "dict | None" = None) -> dict:
        """The user has signed in at the page ``address`` and says yes. Returns what the browser takes back."""
        asked = {key: values[0] for key, values in parse_qs(address.partition("?")[2]).items()}
        code = f"liu_code{len(self.codes)}"
        self.codes[code] = (asked, account or ACCOUNT)
        return {"code": code, "state": asked["state"]}

    async def _give_token(self, writer: asyncio.StreamWriter, form: dict) -> None:
        """Exchange a code like Lichess: once, and only with what fits the first request (PKCE)."""
        asked, account = self.codes.pop(form.get("code", ""), ({}, {}))
        digest = hashlib.sha256(form.get("code_verifier", "").encode()).digest()
        challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
        if (
            form.get("grant_type") != "authorization_code"
            or asked.get("code_challenge_method") != "S256"
            or (asked["code_challenge"], asked["redirect_uri"], asked["client_id"])
            != (challenge, form.get("redirect_uri"), form.get("client_id"))
        ):
            await self._json(writer, 400, {"error": "invalid_grant", "error_description": "hash of code_verifier"})
            return
        token = f"lio_{account['id']}{len(self.tokens)}"
        self.tokens[token] = (account, asked["scope"])
        await self._json(writer, 200, {"token_type": "Bearer", "access_token": token, "expires_in": 31536000})

    async def _json(self, writer: asyncio.StreamWriter, status: int, data: dict) -> None:
        raw = json.dumps(data).encode()
        head = f"HTTP/1.1 {status} X\r\nContent-Type: application/json\r\nContent-Length: {len(raw)}\r\n\r\n"
        writer.write(head.encode() + raw)
        await writer.drain()

    async def _stream(self, writer: asyncio.StreamWriter, reader: asyncio.StreamReader, queue: asyncio.Queue) -> None:
        """Send queue items as chunked ndjson until a None item or until the client leaves."""
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: application/x-ndjson\r\nTransfer-Encoding: chunked\r\n\r\n")
        gone = asyncio.create_task(reader.read())
        lost_connections = self.lost_connections
        try:
            while True:
                getter = asyncio.create_task(queue.get())
                done, _ = await asyncio.wait({getter, gone}, timeout=self.keep_alive, return_when=asyncio.FIRST_COMPLETED)
                if lost_connections != self.lost_connections:
                    getter.cancel()
                    await gone  # as after a restart of the router: no end, but no line any more
                    return
                if gone in done:
                    getter.cancel()
                    return
                if getter not in done:
                    getter.cancel()
                    line = b"\n"  # keep-alive
                else:
                    item = getter.result()
                    if item is None:
                        writer.write(b"0\r\n\r\n")
                        await writer.drain()
                        return
                    line = json.dumps(item).encode() + b"\n"
                writer.write(f"{len(line):x}\r\n".encode() + line + b"\r\n")
                await writer.drain()
        finally:
            gone.cancel()

    async def _route(self, method, path, form, reader, writer) -> None:
        parts = path.strip("/").split("/")
        if method == "GET" and path == "/api/stream/event":
            queue: asyncio.Queue = asyncio.Queue()
            for event in self.odd_events:
                queue.put_nowait(event)
            for game in self.games.values():
                if game.status == "started":
                    queue.put_nowait(
                        {"type": "gameStart", "game": {"gameId": game.game_id, "compat": {"board": True}}}
                    )
            for challenge in self.challenges.values():
                queue.put_nowait({"type": "challenge", "challenge": challenge, "compat": {"board": True}})
            self.event_listeners.append(queue)
            try:
                await self._stream(writer, reader, queue)
            finally:
                self.event_listeners.remove(queue)
        elif method == "POST" and path == "/fake/challenge":
            # not part of Lichess: lets a manual test run make the opponent send a challenge
            self.send_challenge(
                form.get("id", "chal0001"),
                int(form.get("minutes", "10")),
                int(form.get("increment", "5")),
                form.get("rated") == "true",
                form.get("color", "white"),
            )
            await self._json(writer, 200, {"ok": True})
        elif method == "POST" and len(parts) == 4 and parts[:2] == ["api", "challenge"]:
            answered = self.challenges.pop(parts[2], None)
            if answered is None or parts[3] not in ("accept", "decline"):
                await self._json(writer, 404, {"error": "Not found"})
                return
            await self._json(writer, 200, {"ok": True})
            if parts[3] == "accept":
                control = answered["timeControl"]
                user_color = chess.BLACK if answered["finalColor"] == "white" else chess.WHITE
                # the game keeps the id of the challenge
                self.start_game(user_color, control["limit"] // 60, control["increment"], answered["rated"], parts[2])
        elif method == "POST" and path == "/api/board/seek":
            minutes, increment = int(float(form.get("time", "0"))), int(form.get("increment", "0"))
            if minutes * 60 + 40 * increment < 480:
                await self._json(writer, 400, {"error": "Only rapid, classical and correspondence"})
                return
            queue = asyncio.Queue()
            self.active_seeks += 1

            async def pair() -> None:
                await asyncio.sleep(self.seek_delay)
                color = self.next_user_color
                self.start_game(color, minutes, increment, form.get("rated") == "true")
                queue.put_nowait(None)

            task = asyncio.create_task(pair())
            try:
                await self._stream(writer, reader, queue)
            finally:
                self.active_seeks -= 1
                if not task.done():
                    task.cancel()  # the client closed the connection: the seek is withdrawn
        elif len(parts) >= 5 and parts[:3] == ["api", "board", "game"]:
            if method == "GET" and parts[3] == "stream":
                await asyncio.sleep(self.game_stream_delay)
                if self.refuse_game_streams:
                    await self._json(writer, self.refuse_game_streams, {"error": "refused"})
                    return
                played = self.games.get(parts[4])
                if played is None:
                    await self._json(writer, 404, {"error": "Not found"})
                    return
                queue = asyncio.Queue()
                queue.put_nowait(played.full())
                if played.status != "started":
                    queue.put_nowait(None)
                played.listeners.append(queue)
                try:
                    await self._stream(writer, reader, queue)
                finally:
                    played.listeners.remove(queue)
                return
            played = self.games.get(parts[3])
            if played is None:
                await self._json(writer, 404, {"error": "Not found"})
            elif played.status != "started":
                await self._json(writer, 400, {"error": "Game is over"})
            elif parts[4] == "move" and len(parts) == 6:
                await self._move(played, parts[5], writer)
            elif parts[4] == "resign":
                if len(played.board.move_stack) < 2:
                    await self._json(writer, 400, {"error": "Cannot resign yet"})
                    return
                played.finish("resign", not played.user_color)
                await self._json(writer, 200, {"ok": True})
            elif parts[4] == "abort":
                if len(played.board.move_stack) >= 2:
                    await self._json(writer, 400, {"error": "This game can no longer be aborted"})
                    return
                played.finish("aborted", None)
                await self._json(writer, 200, {"ok": True})
            elif parts[4] == "draw" and len(parts) == 6:
                if parts[5] == "yes":
                    if (not played.user_color) in played.draw_offers:
                        played.finish("draw", None)
                    else:
                        played.offer_draw(played.user_color)
                else:
                    played.draw_offers.discard(not played.user_color)
                    played.broadcast()
                await self._json(writer, 200, {"ok": True})
            elif parts[4] == "takeback" and len(parts) == 6:
                opponent = not played.user_color
                if parts[5] == "yes" and opponent in played.takeback_offers:
                    # the opponent just moved: one move back; else the player's reply goes as well
                    played.take_back(1 if played.board.turn == played.user_color else 2)
                elif parts[5] == "yes":
                    if len(played.board.move_stack) >= 2:
                        played.takeback_offers.add(played.user_color)
                        played.broadcast()
                else:
                    played.takeback_offers.clear()
                    played.broadcast()
                await self._json(writer, 200, {"ok": True})
            else:
                await self._json(writer, 404, {"error": "Not found"})
        else:
            await self._json(writer, 404, {"error": "Not found"})

    async def _move(self, game: FakeGame, uci: str, writer: asyncio.StreamWriter) -> None:
        if game.board.turn != game.user_color:
            await self._json(writer, 400, {"error": "Not your turn"})
            return
        try:
            move = game.board.parse_uci(uci)
        except ValueError:
            await self._json(writer, 400, {"error": "Illegal move"})
            return
        game.push(move)
        if self.lose_move_answers > 0:
            self.lose_move_answers -= 1
            return  # the connection closes without an answer
        await self._json(writer, 200, {"ok": True})
        if self.auto_opponent is not None and game.status == "started":
            self._spawn(self._auto_reply(game))


async def _main(port: int, color: str, script: list[str]) -> None:
    fake = FakeLichess(auto_opponent=2.0, seek_delay=2.0)
    fake.next_user_color = chess.BLACK if color == "black" else chess.WHITE
    fake.opponent_script = script
    await fake.start(port)
    print(f"fake lichess on {fake.url} (token {TOKEN})", flush=True)
    await asyncio.Event().wait()


if __name__ == "__main__":
    # usage: lichess_fake.py [port] [white|black] [opponent moves in UCI ...]
    _args = sys.argv[1:]
    asyncio.run(_main(int(_args[0]) if _args else 8765, _args[1] if len(_args) > 1 else "white", _args[2:]))
