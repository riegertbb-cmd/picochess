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

"""Try out an emulated board without a chess board: python -m appboard.tryout

The program shows the phone one of the three boards, with pieces that are moved by
typing. It says how far an app gets with it and writes everything into a file. With
--direct it needs no installation, only the right to use the Bluetooth adapter
(sudo). Bluetooth of the computer works as before once the program has ended.

With --check it only shows each of the boards for a moment and says whether that
works. This needs neither a phone nor any typing.
"""

import argparse
import asyncio
import contextlib
import os
import re
import sys
import tempfile
import time
from collections.abc import Iterator
from pathlib import Path

import chess

from appboard.boards import BOARDS
from appboard.link import SOCKET_PATH
from appboard.moves import Pieces, Reading, last_squares, with_turn
from appboard.session import AppBoard
from appboard.texts import detail_text, reason_text

CHECK_TIME = 1.0  # seconds that each board stays visible when only checking
CHECK_TIMEOUT = 30.0
NEXT_MOVE_TIME = 2.0  # seconds that Enter waits for the next move of an app that is known to have made more
MOST_SQUARES = 8  # an app that lights more than this has another position

GERMAN_PIECES = {"S": "N", "L": "B", "T": "R", "D": "Q"}

TEXTS = {
    "title": ("Bluetooth test with a virtual board", "Bluetooth-Test mit einem virtuellen Brett"),
    "choose": ("Which board shall the phone see?", "Welches Brett soll das Handy sehen?"),
    "starting": ("Taking over Bluetooth ...", "Übernehme Bluetooth ..."),
    "unblocked": (
        "Bluetooth is blocked on this computer (rfkill). It is free while this program runs.",
        "Bluetooth ist auf diesem Rechner gesperrt (rfkill). Solange dieses Programm läuft, ist es frei.",
    ),
    "waiting": (
        'The phone can see the board "{}" now. Choose {} in the chess app and connect there. '
        "Nothing has to be paired in the settings of the phone.",
        'Das Handy kann jetzt das Brett "{}" sehen. In der Schach-App {} wählen und dort verbinden. '
        "In den Einstellungen des Handys wird nichts gekoppelt.",
    ),
    "connected": ("The phone is connected.", "Das Handy ist verbunden."),
    "gone": ("The phone is gone ({}).", "Das Handy ist weg ({})."),
    "spoken": (
        "The app talks to the board. Start a game there now.",
        "Die App spricht mit dem Brett. Jetzt dort eine Partie beginnen.",
    ),
    "app move": (
        "The app shows its move: {}. Enter makes it on the board.",
        "Die App zeigt ihren Zug: {}. Mit Enter wird er auf dem Brett ausgeführt.",
    ),
    "app squares": ("The app has lit: {}", "Die App lässt leuchten: {}"),
    "undone": (
        "There are moves on the board that the app does not have: {}. Enter takes them back.",
        "Auf dem Brett stehen Züge, die die App nicht hat: {}. Enter nimmt sie zurück.",
    ),
    "app differs": (
        "The app has another position than the board, it has lit {} squares.",
        "Die App hat eine andere Stellung als das Brett, sie lässt {} Felder leuchten.",
    ),
    "take over": (
        "Enter takes over the position of the app. n sets up the starting position, z takes the last move back.",
        "Enter übernimmt die Stellung der App. n stellt die Grundstellung auf, z nimmt den letzten Zug zurück.",
    ),
    "set up": (
        "This board cannot take the position over. Begin a new game in the app and type n, or type the position "
        "of the app as a FEN.",
        "Dieses Brett kann die Stellung nicht übernehmen. Beginne in der App eine neue Partie und gib n ein, oder "
        "gib die Stellung der App als FEN ein.",
    ),
    "asking": (
        "Trying which pieces the app has. That takes a few seconds ...",
        "Probiere aus, welche Figuren die App hat. Das dauert einige Sekunden ...",
    ),
    "asked in vain": (
        "The app did not tell its position. Is it still connected, and is the game still open there?",
        "Die App hat ihre Stellung nicht verraten. Ist sie noch verbunden und die Partie dort noch offen?",
    ),
    "agreed": ("The app and the board have the same position.", "App und Brett haben dieselbe Stellung."),
    "gone dark": (
        "The app does not show its move {} any more. It is made all the same.",
        "Die App zeigt ihren Zug {} nicht mehr. Er wird trotzdem ausgeführt.",
    ),
    "moved": ("On the board: {}", "Auf dem Brett: {}"),
    "new game": ("The pieces are in the starting position.", "Die Figuren stehen in der Grundstellung."),
    "error": ("That did not work: {}", "Das hat nicht geklappt: {}"),
    "no move": ("The app has not shown a move.", "Die App hat keinen Zug gezeigt."),
    "last move": (
        "It has lit the last move on the board. Either it only repeats this move, or it does not have it: "
        "then z takes it back.",
        "Sie lässt den letzten Zug auf dem Brett leuchten. Entweder wiederholt sie ihn nur, oder sie hat ihn nicht: "
        "dann nimmt z ihn zurück.",
    ),
    "wrong": (
        "{} is no move here, it is {}'s turn. ? shows what can be typed.",
        "{} ist hier kein Zug, {} ist dran. ? zeigt, was man eingeben kann.",
    ),
    "wrong for both": (
        "{} is no move here. ? shows what can be typed.",
        "{} ist hier kein Zug. ? zeigt, was man eingeben kann.",
    ),
    "black": ("Black", "Schwarz"),
    "white": ("White", "Weiß"),
    "app first": (
        "The app still waits for its own move {}, Enter makes it. "
        "If yours shall come first all the same, type it once more.",
        "Die App wartet noch auf ihren Zug {}, Enter führt ihn aus. "
        "Soll deiner trotzdem zuerst aufs Brett, gib ihn noch einmal ein.",
    ),
    "instead": (
        "But the app waits for {}. z takes the other move back.",
        "Die App wartet aber auf {}. z nimmt den anderen Zug zurück.",
    ),
    "help": (
        "Type a move such as e4, Nf3, e2e4 or 0-0.\n"
        "Enter  makes the move of the app; if it is ahead by several, one after the other.\n"
        "       If the app has another position, Enter takes it over\n"
        "b      shows the board\n"
        "z      takes the last move back, or all that the app does not have\n"
        "n      sets up the starting position. Any other one can be typed as a FEN\n"
        "q      ends the program",
        "Einen Zug eingeben, zum Beispiel e4, Sf3, e2e4 oder 0-0.\n"
        "Enter  führt den Zug der App aus; ist sie mehrere voraus, einen nach dem anderen.\n"
        "       Hat die App eine andere Stellung, übernimmt Enter sie\n"
        "b      zeigt das Brett\n"
        "z      nimmt den letzten Zug zurück, oder alle, die die App nicht hat\n"
        "n      stellt die Grundstellung auf. Jede andere kann man als FEN eingeben\n"
        "q      beendet das Programm",
    ),
    "check": (
        "Showing each of the three boards for a moment ...",
        "Zeige jedes der drei Bretter für einen Moment ...",
    ),
    "seen": ('{}: visible as "{}"', '{}: sichtbar als "{}"'),
    "unseen": ("{}: that did not work: {}", "{}: das hat nicht geklappt: {}"),
    "log": ("What was said is written down in {}", "Das Protokoll steht in {}"),
    "bye": ("Bluetooth goes back to the system.", "Bluetooth geht an das System zurück."),
}


# What the arrow keys and some others send. The terminal does not know them while a line is typed.
KEY_CODES = re.compile(r"\x1b(\[[0-?]*[ -/]*[@-~]|O?[ -~])?")


def typed(line: bytes) -> str:
    """Return what somebody has typed, without the keys that mean nothing here."""
    text = KEY_CODES.sub("", line.decode(errors="replace"))
    return "".join(letter for letter in text if letter.isprintable()).strip()


def _spellings(text: str) -> Iterator[str]:
    """Return what may be meant by a move that somebody has typed, in English notation."""
    if text[1:2].isdigit():
        text = text.lower()  # it begins with a square
    for letters in ({}, GERMAN_PIECES):
        rest = text[1:]
        if len(rest) > 1 and rest[-1].isalpha():  # what a pawn becomes
            rest = rest[:-1] + letters.get(rest[-1].upper(), rest[-1].upper())
        for first in (text[0], letters.get(text[0].upper(), text[0].upper())):
            yield first + rest
            yield first + rest + "Q"


def read_move(board: chess.Board, text: str) -> chess.Move | None:
    """Return the legal move that somebody has typed, or None.

    It may be written in English or in German, in small letters ("sf6"), with both
    squares ("Sb8-c6") or with nothing else than them ("b8c6").
    """
    text = "".join(text.split()).rstrip("+#!?")
    if set(text) <= set("0oO-"):
        text = "-".join("O" * sum(letter != "-" for letter in text))
    for spelling in _spellings(text) if text else ():
        with contextlib.suppress(ValueError):
            return board.parse_san(spelling)
    return None


class Tryout:
    """The conversation on the terminal."""

    def __init__(self, german: bool, log_file: Path | None = None):
        self.german = german
        self.log_file = log_file
        self.app_board: AppBoard | None = None
        self._written = 0
        self._state = ""
        self._spoken = False
        self._refused = ""  # a move that was typed while the app waited for its own
        self._shown = Reading()  # the last move that the app has shown

    def text(self, key: str, *arguments: object) -> str:
        """Return a text in the language of the user."""
        return TEXTS[key][self.german].format(*arguments)

    def say(self, text: str) -> None:
        """Write on the terminal and into the file."""
        print(text, flush=True)
        self._write(text)

    def _write(self, text: str) -> None:
        self._write_line(f"{time.strftime('%H:%M:%S')} {text}")

    def _write_line(self, line: str) -> None:
        if self.log_file is not None:
            with self.log_file.open("a", encoding="utf-8") as file:
                file.write(line + "\n")

    def write_down(self) -> None:
        """Write what the app and the board have said to each other into the file."""
        if self.app_board is None:
            return
        while self.app_board.log:
            when, text = self.app_board.log.popleft()
            self._write_line(f"{time.strftime('%H:%M:%S', time.localtime(when))}.{int(when % 1 * 10)}   | {text}")

    # ------------------------------------------------------------ the news

    async def appboard_state(self) -> None:
        """The state has changed."""
        board = self.app_board
        assert board is not None
        self.write_down()
        if board.spoken and not self._spoken:
            self.say(self.text("spoken"))
        self._spoken = board.spoken
        if board.state == self._state:
            return
        before, self._state = self._state, board.state
        self._shown = Reading()
        if board.state == "waiting":
            if before == "connected":
                self.say(self.text("gone", detail_text(board.detail, self.german)))
            self.say(self.text("waiting", board.name, BOARDS[board.key].label))
        elif board.state == "error":
            detail = f" ({board.detail})" if board.detail else ""
            self.say(self.text("error", reason_text(board.reason, self.german) + detail))
        else:
            self.say(self.text(board.state))

    async def appboard_shows(self, reading: Reading) -> None:
        """The app has lit something."""
        assert self.app_board is not None
        self.write_down()
        if reading.move is not None and reading.board is not None:
            self._shown = reading
            self.say("\a" + self.text("app move", self.move_text(reading.board, reading.move)))
        elif self.app_board.reader.undone:
            self.say(self.text("undone", self.undone_text()))
        else:
            self.say_squares(reading.squares)

    def say_squares(self, squares: tuple[int, ...]) -> None:
        """Tell what the app has lit if nobody knows what it means, and what can be done."""
        assert self.app_board is not None
        if len(squares) > MOST_SQUARES:
            self.say(self.text("app differs", len(squares)))
            self.say(self.text("take over" if self.app_board.can_take_over else "set up"))
        else:
            self.say(self.text("app squares", " ".join(chess.square_name(square) for square in squares)))
            if self.app_board.can_take_over:
                self.say(self.text("take over"))

    async def appboard_moved(self, what: Pieces, move: chess.Move | None) -> None:
        """Something has happened on the board."""
        self.write_down()
        self._shown = Reading()
        if what is Pieces.NEW_GAME:
            self.say(self.text("new game"))
        elif what is Pieces.AGREED:
            self.say(self.text("agreed"))
            self.show_board()
        elif move is not None and self.app_board is not None:
            reader = self.app_board.reader
            before = reader.board.copy()
            if before.move_stack and before.pop() == move:
                self.say(self.text("moved", self.move_text(before, move)))
                if reader.passed_over is not None:
                    self.say(self.text("instead", self.move_text(before, reader.passed_over)))

    def move_text(self, board: chess.Board, move: chess.Move) -> str:
        """Return a move as "e2-e4 (e4)", with the letters of the language."""
        san = board.san(move)
        if self.german:
            letters = {english: german for german, english in GERMAN_PIECES.items()}
            san = "".join(letters.get(letter, letter) for letter in san)
        return f"{chess.square_name(move.from_square)}-{chess.square_name(move.to_square)} ({san})"

    def undone_text(self) -> str:
        """Return the moves that the app does not have, in the order in which they were made."""
        assert self.app_board is not None and self.app_board.reader.earlier is not None
        board, texts = self.app_board.reader.earlier.copy(), []
        for move in self.app_board.reader.undone:
            texts.append(self.move_text(board, move))
            board.push(move)
        return ", ".join(texts)

    # --------------------------------------------------------- the commands

    def show_board(self) -> None:
        """Draw the pieces."""
        assert self.app_board is not None
        pieces = self.app_board.reader.pieces
        letters = {"N": "S", "B": "L", "R": "T", "Q": "D", "P": "B"} if self.german else {}
        lines = []
        for rank in range(7, -1, -1):
            line = f" {rank + 1} "
            for file in range(8):
                piece = pieces.piece_at(chess.square(file, rank))
                letter = letters.get(piece.symbol().upper(), piece.symbol().upper()) if piece else "."
                line += " " + (letter if piece is None or piece.color else letter.lower())
            lines.append(line)
        self.say("\n".join(lines) + "\n    a b c d e f g h")

    async def do(self, line: str) -> bool:
        """Carry out what was typed. Returns False at the end."""
        app_board = self.app_board
        assert app_board is not None
        reader = app_board.reader
        refused, self._refused = self._refused, ""
        self._write("> " + line)
        if line in ("q", "quit", "exit"):
            return False
        if line == "?":
            self.say(self.text("help"))
        elif line == "b":
            self.show_board()
        elif line == "n":
            app_board.set_placement(chess.STARTING_BOARD_FEN)
        elif line == "z":
            app_board.take_back()
            self.show_board()
        elif line == "":
            await self.go_on()
        elif line.count("/") == 7 and self.set_up(line):
            self.show_board()
        else:
            board = reader.board.copy()
            move = read_move(board, line)
            if move is None and not reader.turn_known:  # after the pieces were set up
                board = with_turn(board, not board.turn)
                move = read_move(board, line)
            if reader.announced not in (None, move) and line != refused:
                self._refused = line
                self.say(self.text("app first", self.move_text(reader.board, reader.announced)))
            elif move is not None:
                await app_board.make_move(board, move)
            elif reader.turn_known:
                self.say(self.text("wrong", line, self.text(chess.COLOR_NAMES[reader.board.turn])))
            else:
                self.say(self.text("wrong for both", line))
        return True

    async def go_on(self) -> None:
        """Do what the app waits for."""
        app_board = self.app_board
        assert app_board is not None
        reader, shown = app_board.reader, self._shown
        move = await self.next_app_move()
        if move is not None:
            await app_board.make_move(reader.board.copy(), move)
        elif reader.undone:
            app_board.take_back()
            self.show_board()
        elif not app_board.lit and shown.move and shown.board and shown.board.board_fen() == reader.pieces.board_fen():
            self.say(self.text("gone dark", self.move_text(shown.board, shown.move)))
            await app_board.make_move(shown.board, shown.move)
        elif not app_board.lit:
            self.say(self.text("no move"))
        elif last_squares(reader.board) == frozenset(app_board.lit) and not reader.shows_all:
            self.say(self.text("no move"))
            self.say(self.text("last move"))
        elif app_board.can_take_over:
            self.say(self.text("asking"))
            if not await app_board.take_over():
                self.say(self.text("asked in vain"))
        else:
            self.say(self.text("no move"))
            self.say_squares(app_board.lit)

    def set_up(self, fen: str) -> bool:
        """Put the pieces like this. Returns whether it was a position."""
        assert self.app_board is not None
        try:
            pieces = chess.BaseBoard(fen.split()[0])
        except ValueError:
            return False
        self.app_board.set_placement(pieces.board_fen())
        return True

    async def next_app_move(self) -> chess.Move | None:
        """Return the move that the app has shown. An app that is ahead by several needs a moment for each."""
        assert self.app_board is not None
        reader = self.app_board.reader
        end = time.monotonic() + NEXT_MOVE_TIME
        while reader.announced is None and reader.wanted and time.monotonic() < end:
            await asyncio.sleep(0.05)
        return reader.announced

    async def run(self, key: str, path: str, name: str, classic: bool) -> None:
        """Show the board until the user ends the program."""
        self.app_board = AppBoard(self, path)
        lines = asyncio.StreamReader()
        await asyncio.get_running_loop().connect_read_pipe(lambda: asyncio.StreamReaderProtocol(lines), sys.stdin)
        self.say(self.text("help"))
        try:
            await self.app_board.start(key, chess.STARTING_BOARD_FEN, name, classic)
            while line := await lines.readline():
                if not await self.do(typed(line)):
                    break
        finally:
            await self.app_board.stop()
            self.write_down()
            self.say(self.text("bye"))
            self.say(self.text("log", self.log_file))


class _Unheard:
    """Stands in for a listener when only the state counts."""

    async def appboard_state(self) -> None:
        """Nobody listens."""

    async def appboard_shows(self, reading: Reading) -> None:
        """Nobody listens."""

    async def appboard_moved(self, what: Pieces, move: chess.Move | None) -> None:
        """Nobody listens."""


async def check(tryout: Tryout, path: str) -> bool:
    """Show each board for a moment. Returns whether all of them could be seen."""
    tryout.say(tryout.text("check"))
    fine = True
    for key, board_class in BOARDS.items():
        board = AppBoard(_Unheard(), path)
        await board.start(key, chess.STARTING_BOARD_FEN)
        try:
            with contextlib.suppress(TimeoutError):
                async with asyncio.timeout(CHECK_TIMEOUT):
                    while board.state not in ("waiting", "connected", "error"):
                        await asyncio.sleep(0.1)
            if board.state in ("waiting", "connected"):
                tryout.say(tryout.text("seen", board_class.label, board.name))
                await asyncio.sleep(CHECK_TIME)
            else:
                fine = False
                reason = reason_text(board.reason or "silent", tryout.german)
                tryout.say(tryout.text("unseen", board_class.label, f"{reason} {board.detail}".strip()))
        finally:
            await board.stop()
    return fine


def choose(tryout: Tryout) -> str:
    """Ask for the board."""
    print(tryout.text("choose"))
    keys = list(BOARDS)
    for number, key in enumerate(keys, 1):
        print(f"  {number}  {BOARDS[key].label}")
    while True:
        answer = input("> ").strip().lower()
        if answer in keys:
            return answer
        if answer.isdecimal() and 1 <= int(answer) <= len(keys):
            return keys[int(answer) - 1]


def make_log_file(path: str) -> Path:
    """Start the file, a new one for each run, and give it to the person behind sudo."""
    log_file = Path(path or time.strftime("appboard-tryout-%Y-%m-%d-%H%M%S.log")).absolute()
    log_file.touch()
    if os.environ.get("SUDO_UID") and os.geteuid() == 0:
        os.chown(log_file, int(os.environ["SUDO_UID"]), int(os.environ.get("SUDO_GID", -1)))
    return log_file


async def run(options: argparse.Namespace, tryout: Tryout, key: str) -> bool:
    """Run the conversation or the check, with the helper of the system or with one of its own."""

    async def do_it(path: str) -> bool:
        if options.check:
            return await check(tryout, path)
        await tryout.run(key, path, options.name, options.classic)
        return True

    if not options.direct:
        return await do_it(options.socket)
    from appboard import adapter, helper  # these need the package bumble

    with tempfile.TemporaryDirectory() as directory, adapter.unblocked(options.adapter) as was_blocked:
        if was_blocked:
            tryout.say(tryout.text("unblocked"))
        path = os.path.join(directory, "socket")
        server = asyncio.create_task(
            helper.serve(
                helper.Helper(helper.adapter_opener(options.adapter), helper.make_state_directory(options.state)), path
            )
        )
        while not os.path.exists(path) and not server.done():
            await asyncio.sleep(0.05)
        try:
            return await do_it(path)
        finally:
            server.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await server


def main() -> int:
    """Read the options and run the test. Returns 0 if everything worked."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--board", choices=list(BOARDS), help="the board to show; asked for when it is missing")
    parser.add_argument("--check", action="store_true", help="only show each board for a moment, without a phone")
    parser.add_argument("--direct", action="store_true", help="use Bluetooth itself instead of the installed service")
    parser.add_argument("--adapter", default="0", help="with --direct: number of the Bluetooth adapter")
    parser.add_argument("--state", default="", help="with --direct: directory for the keys of paired phones")
    parser.add_argument("--socket", default=SOCKET_PATH, help="the socket of the installed service")
    parser.add_argument("--name", default="", help="another name for the board")
    parser.add_argument("--no-classic", dest="classic", action="store_false", help="no serial port for Millennium")
    parser.add_argument("--language", choices=("de", "en"), help="the language of this program")
    parser.add_argument("--log", default="", help="the file that everything is written into, a new one if not given")
    options = parser.parse_args()
    language = options.language or (os.environ.get("LC_ALL") or os.environ.get("LANG") or "en")
    tryout = Tryout(language.startswith("de"), None if options.check else make_log_file(options.log))
    if not options.check:
        print(tryout.text("title"))
    with contextlib.suppress(KeyboardInterrupt, EOFError):
        key = options.board or ("" if options.check else choose(tryout))
        return 0 if asyncio.run(run(options, tryout, key)) else 1
    return 1


if __name__ == "__main__":
    sys.exit(main())
