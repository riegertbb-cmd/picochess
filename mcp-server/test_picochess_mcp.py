import base64
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import AsyncMock, Mock, patch

import picochess_mcp as mcp


class TestCommandCompletion(unittest.IsolatedAsyncioTestCase):
    async def test_full_strength_waits_for_reselection_without_catalog_elo(self):
        engine = {"name": "Stockfish 16", "file": "a-stockf", "elo": "3541"}
        info = {"engine_name": engine["name"], "engine_elo": 3190, "engine_ready_revision": 1}
        ready = dict(info, engine_ready_revision=2)
        with patch.multiple(
            mcp,
            _engine_catalog=AsyncMock(return_value=[engine]),
            _current_settings=AsyncMock(return_value={"engine_file": engine["file"]}),
            _system_info=AsyncMock(side_effect=[info, info, ready, ready]),
            _post_channel_action=AsyncMock(),
            ENGINE_SETTLE_SECONDS=0,
            POLL_INTERVAL_SECONDS=0,
        ):
            result = await mcp.set_engine(engine["name"])
            self.assertEqual(4, mcp._system_info.await_count)
            self.assertEqual(3190, result["engine_elo"])

    async def test_load_uses_server_slot_and_checks_returned_game(self):
        message = {"play": "reload", "history_scope": {"gameid": "loaded"}}
        with patch.multiple(
            mcp,
            _read_slot=Mock(side_effect=AssertionError("local slots are unrelated")),
            _request_json=Mock(return_value={"gameid": "loaded"}),
            _last_move_message=AsyncMock(return_value=message),
            _system_info=AsyncMock(return_value={}),
            _current_settings=AsyncMock(return_value={}),
        ):
            result = await mcp.load_game("1")
            self.assertIn("loaded slot 1", result["status"])
            self.assertEqual({"action": "load_game", "slot": "1", "wait": "1"}, mcp._request_json.call_args.args[1])
            message.update(history_scope={"gameid": "other"}, game_result=True)
            with self.assertRaisesRegex(mcp.ToolError, "no longer matches"):
                await mcp.load_game("1")

    async def test_missing_acknowledgement_or_failed_load_cannot_report_success(self):
        for response, error in (({}, "did not confirm"), ({"error": "empty slot"}, "empty slot")):
            with patch.object(mcp, "_request_json", return_value=response):
                with self.assertRaisesRegex(mcp.ToolError, error):
                    await mcp.load_game("last game")


class _Chess(BaseHTTPRequestHandler):
    """A PicoChess that knows one administrator. Without "users" it is the original program."""

    users = True
    cookies: set[str] = set()
    seen: list[tuple[str, dict]] = []

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"])).decode()
        self.seen.append((self.path, dict(self.headers)))
        if self.path == "/channel":
            cookie = (self.headers["Cookie"] or "").partition("=")[2]
            basic = "Basic " + base64.b64encode(b"Ada:secret").decode()
            known = cookie in self.cookies if self.users else self.headers["Authorization"] == basic
            self.answer(200 if known else 401)
        elif not self.users:
            self.answer(404)
        elif json.loads(body)["action"] == "out":
            self.cookies.discard((self.headers["Cookie"] or "").partition("=")[2])
            self.answer(200)
        elif json.loads(body) == {"action": "in", "name": "Ada", "password": "secret"}:
            token = f"token{len(self.seen)}"
            self.cookies.add(token)
            self.answer(200, f"picochess_login={token}; HttpOnly; Path=/")
        else:
            self.answer(429 if "often" in body else 401)

    def answer(self, code, cookie=""):
        data = json.dumps({} if code == 200 else {"error": "reason", "text": f"Words for {code}."}).encode()
        self.send_response(code)
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


class TestLogin(unittest.TestCase):
    def setUp(self):
        chess_server = ThreadingHTTPServer(("127.0.0.1", 0), _Chess)
        threading.Thread(target=chess_server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(chess_server.server_close)
        self.addCleanup(chess_server.shutdown)
        _Chess.users, _Chess.cookies, _Chess.seen = True, set(), []
        self.use(PICOCHESS_URL=f"http://127.0.0.1:{chess_server.server_port}", _login=mcp._Login())
        self.use(PICOCHESS_USER="Ada", PICOCHESS_PASSWORD="secret")

    def use(self, **values):
        patcher = patch.multiple(mcp, **values)
        patcher.start()
        self.addCleanup(patcher.stop)

    def set_mode(self):
        return mcp._request_json("/channel", {"action": "set_mode"}, True)

    def paths(self):
        return [path for path, _headers in _Chess.seen]

    def test_it_signs_in_once_and_only_for_settings(self):
        with self.assertRaises(mcp.ToolError):
            mcp._request_json("/channel", {"action": "move"}, True)
        self.assertNotIn("Cookie", _Chess.seen[0][1])
        self.set_mode()
        self.set_mode()
        self.assertEqual(["/channel", "/login/action", "/channel", "/channel"], self.paths())
        self.assertFalse(any("Authorization" in headers for _path, headers in _Chess.seen))

    def test_it_signs_in_again_when_it_was_signed_out(self):
        self.set_mode()
        _Chess.cookies.clear()
        self.set_mode()
        self.assertEqual(["/login/action", "/channel", "/channel", "/login/action", "/channel"], self.paths())

    def test_it_signs_out_at_the_end(self):
        mcp._login.sign_out()
        self.assertEqual([], _Chess.seen)
        self.set_mode()
        mcp._login.sign_out()
        self.assertEqual(set(), _Chess.cookies)

    def test_the_original_program_gets_the_login_of_the_computer(self):
        _Chess.users = False
        self.set_mode()
        self.assertIn("Authorization", _Chess.seen[-1][1])

    def test_a_refusal_is_told(self):
        self.use(PICOCHESS_PASSWORD="wrong")
        with self.assertRaisesRegex(mcp.ToolError, "login for user Ada was refused"):
            self.set_mode()
        self.use(PICOCHESS_PASSWORD="too often")
        with self.assertRaisesRegex(mcp.ToolError, "Words for 429"):
            self.set_mode()
        self.use(PICOCHESS_USER="")
        with self.assertRaisesRegex(mcp.ToolError, "needs an administrator of PicoChess"):
            self.set_mode()


if __name__ == "__main__":
    unittest.main()
