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

import time
from typing import List, Optional, Tuple

import chess  # type: ignore

from eboard.certabo.led_control import CertaboLedControl
from eboard.certabo.parser import to_square
from eboard.certabo.parser import ParserCallback
import eboard.certabo.command

_EXCHANGE_AFTER = 2.0  # seconds; longer than a hand normally holds a piece above the board
_ANSWER_WITHIN = 3.0  # seconds; PicoChess has answered a position of the board long before


class Sentio(object):
    """Sentio handles board states from e-boards, that do not feature piece recognition"""

    def __init__(self, callback: ParserCallback, led_control: CertaboLedControl):
        self.last_occupied_squares: Optional[List[int]] = None
        self.last_engine_move: Optional[chess.Move] = None
        self.capture_piece: Optional[CapturePiece] = None
        self.board = chess.Board()  # board with initial position
        self.callback = callback
        self.led_control = led_control
        self.is_reversed = False  # Black sits where the board has White
        self.expected_board: Optional[chess.Board] = None
        self.promotion_requested = False
        self.seen_since = 0.0  # when the board began to send these squares
        self.assumed_move: Optional[chess.Move] = None  # the last move, as long as it may still be taken for not made
        self.not_told: Optional[str] = None  # the position before that move, while PicoChess has the one after it
        self.reported: List[Tuple[float, str]] = []  # the last positions that PicoChess got, and when

    def expect_position(self, board: chess.Board):
        """
        PicoChess has set up a position by itself (a game that goes on after a restart, moves taken back).

        This board only knows occupied squares, so it cannot recognize such a position. As soon as
        the same squares are occupied, the position is taken for the expected one.
        """
        board_fen = board.board_fen()
        if board_fen != self.board.board_fen() and any(
            board_fen == fen and time.monotonic() - when < _ANSWER_WITHIN for when, fen in self.reported
        ):
            return  # PicoChess only answers what the board has reported, and the player has moved on already
        self.expected_board = board
        self.last_occupied_squares = None  # look again, the pieces may stand there already

    def uci_move(self, move: str):
        """Called from the protocol when an engine made a move"""
        try:
            chess_move = chess.Move.from_uci(move)
            if self.board.is_legal(chess_move):
                self.last_engine_move = chess_move
        except ValueError:
            pass

    def promotion_done(self, move: str):
        """Called from the protocol when the user selected a piece for promotion"""
        try:
            chess_move = chess.Move.from_uci(move)
            self._make_move(chess_move)
        except ValueError:
            pass

    def occupied_squares(self, occupied: List[int]):
        """Called when the board receives board data, consisting of the squares that are occupied marked with a 1"""
        if self.last_occupied_squares == occupied:
            self._exchanged_in_one_grip(occupied)
            return
        self.last_occupied_squares = occupied.copy()
        self.seen_since = time.monotonic()
        assumed_move, self.assumed_move = self.assumed_move, None
        expected_squares = self._fen_to_squares(self.board.fen())
        occupied_squares = self._occupied_to_squares(occupied)
        if not self.board.move_stack and expected_squares != occupied_squares:
            self._infer_side(expected_squares, occupied_squares)
        if self.is_reversed:
            occupied_squares = self._rotate(occupied_squares)
        if assumed_move is not None and assumed_move.from_square in occupied_squares:
            self._has_gone_back(assumed_move)
            expected_squares = chess.SquareSet(self.board.occupied)
        if self._is_expected_position(occupied_squares):
            self._call_board_update(self.board.board_fen())
            self._write_led_command(eboard.certabo.command.set_leds_off())
        elif expected_squares == occupied_squares:
            self.capture_piece = None  # whatever was lifted is back
            if self.board.board_fen() != self.not_told:
                self.callback.board_update(self.board.board_fen())
            self._write_led_command(eboard.certabo.command.set_leds_off())
        elif occupied_squares == self._fen_to_squares(chess.STARTING_FEN):
            self.board = chess.Board()
            self._call_board_update(self.board.board_fen())
            self._write_led_command(eboard.certabo.command.set_leds_off())
        elif not self._take_back_move(occupied_squares):
            wanted = self.expected_board or self.board  # the lamps show what is still to be set up
            self._leds_for_difference(chess.SquareSet(wanted.occupied), occupied_squares)
            if not self._quick_castling(occupied_squares) and not self._quick_answer(occupied_squares):
                if not self._check_valid_move(expected_squares, occupied_squares):
                    self._take_back_moves(occupied_squares)
                elif len(self.reported) > 1 and self.reported[-1][1] == self.reported[-2][1]:
                    # PicoChess has this move already, see _exchanged_in_one_grip(), and does not clear the lamps
                    self._write_led_command(eboard.certabo.command.set_leds_off())

    @staticmethod
    def _rotate(squares) -> chess.SquareSet:
        return chess.SquareSet(63 - square for square in squares)

    def _infer_side(self, expected_squares, occupied_squares):
        """The first move tells which side sits at the board: it fits from one side only."""
        if len(expected_squares.symmetric_difference(occupied_squares)) != 2:
            return
        for is_reversed in (self.is_reversed, not self.is_reversed):
            squares = self._rotate(occupied_squares) if is_reversed else occupied_squares
            missing = list(expected_squares.difference(squares))
            extra = list(squares.difference(expected_squares))
            if len(missing) != 1 or len(extra) != 1:
                continue
            move = chess.Move(missing[0], extra[0])
            if self.board.is_legal(move) and self.last_engine_move in (None, move):
                if is_reversed != self.is_reversed:
                    self.is_reversed = is_reversed
                    self.callback.reversed(is_reversed)
                return

    def _is_expected_position(self, occupied_squares) -> bool:
        if self.expected_board is None:
            return False
        expected_squares = chess.SquareSet(self.expected_board.occupied)
        if occupied_squares != expected_squares:
            # from the other side only as long as no move has told which side sits here
            if self.board.move_stack or self._rotate(occupied_squares) != expected_squares:
                return False
            self.is_reversed = not self.is_reversed
            self.callback.reversed(self.is_reversed)
        self.board = self.expected_board.copy()
        return True

    def _leds_for_difference(self, expected_squares, occupied_squares):
        difference = list(expected_squares.symmetric_difference(occupied_squares))
        self._write_led_command(self._led_squares(bytearray(8), difference))

    def _led_squares(self, cmd: bytearray, squares) -> bytearray:
        if self.is_reversed:
            squares = [63 - square for square in squares]
        return eboard.certabo.command.add_led_squares(cmd, squares)

    def _fen_to_squares(self, fen: str):
        return chess.SquareSet(chess.Board(fen).occupied)

    def _occupied_to_squares(self, occupied: List[int]):
        squares = chess.SquareSet()
        for index, is_occupied in enumerate(occupied):
            if is_occupied:
                squares.add(to_square(index))
        return squares

    def _check_valid_move(self, expected_squares, occupied_squares) -> bool:
        missing = list(expected_squares.difference(occupied_squares))
        extra = list(occupied_squares.difference(expected_squares))
        moves = len(self.board.move_stack)
        self.promotion_requested = False
        if not self._non_capture_move(missing, extra):
            self._capture_move(missing, extra)
        return self.promotion_requested or len(self.board.move_stack) != moves

    def _request_promotion_dialog(self, move: chess.Move):
        announced = self.last_engine_move
        if announced and (announced.from_square, announced.to_square) == (move.from_square, move.to_square):
            self._make_move(announced)  # nothing to choose: the opponent has chosen
            return
        self.promotion_requested = True
        self.callback.request_promotion_dialog(move.uci())

    def _non_capture_move(self, missing, extra) -> bool:
        if len(missing) == 1 and len(extra) == 1:
            move = chess.Move(missing[0], extra[0])
            if self._make_move(move):
                return True
            else:
                # try promotion move
                move = chess.Move(missing[0], extra[0], promotion=chess.QUEEN)
                if self.board.is_legal(move):
                    self._request_promotion_dialog(move)
                return True
        return False

    def _capture_move(self, missing, extra):
        if len(missing) == 2 and len(extra) == 0:
            if self.board.piece_at(missing[0]).color != self.board.piece_at(missing[1]).color:
                if self.board.piece_at(missing[0]).color == self.board.turn:
                    self.capture_piece = CapturePiece(self.board.piece_at(missing[0]), missing[0], missing[1])
                else:
                    self.capture_piece = CapturePiece(self.board.piece_at(missing[1]), missing[1], missing[0])
            else:
                self.capture_piece = None
        elif self.capture_piece is not None and self._is_possibly_capture(missing, extra):
            move = chess.Move(self.capture_piece.from_square, self.capture_piece.to_square)
            if not self._make_move(move):
                # try promotion move
                move = chess.Move(self.capture_piece.from_square, self.capture_piece.to_square, promotion=chess.QUEEN)
                if self.board.is_legal(move):
                    self._request_promotion_dialog(move)
            self.capture_piece = None
        elif self.capture_piece is not None and self._is_possibly_ep_capture(missing, extra):
            move = chess.Move(self.capture_piece.from_square, extra[0])
            self.capture_piece = None
            self._make_move(move)
        elif self.capture_piece is not None and missing == [self.capture_piece.to_square] and not extra:
            self.capture_piece = None  # the capturing piece has gone back

    def _is_possibly_capture(self, missing, extra):
        return missing == [self.capture_piece.from_square] and len(extra) == 0

    def _is_possibly_ep_capture(self, missing, extra):
        return len(missing) == 2 and len(extra) == 1 and self.capture_piece.piece.piece_type == chess.PAWN

    def _make_move(self, move: chess.Move) -> bool:
        if self.board.is_legal(move):
            self._do_board_move(move)
            return True
        else:
            # sliding piece?
            try:
                prev_move = self.board.pop()
                new_move = chess.Move(prev_move.from_square, move.to_square)
                # fork: only the piece that has just moved can slide on, or a promotion next to it was taken for that
                if prev_move.to_square == move.from_square and self.board.is_legal(new_move):
                    self._do_board_move(new_move)
                    return True
                else:
                    self.board.push(prev_move)
            except IndexError:
                pass
        return False

    def _do_board_move(self, move):
        if self.board.is_castling(move):
            brd = chess.Board(self.board.fen())
            king = brd.remove_piece_at(move.from_square)
            brd.set_piece_at(move.to_square, king)
            self._call_board_update(brd.board_fen())
            self.board.push(move)
        else:
            self.board.push(move)
            self._call_board_update(self.board.board_fen())

    def _take_back_move(self, occupied_squares) -> bool:
        try:
            prev_move = self.board.pop()
            if occupied_squares == self.board.occupied:
                self._call_board_update(self.board.board_fen())
                return True
            else:
                self.board.push(prev_move)
        except IndexError:
            pass
        return False

    def _quick_castling(self, occupied_squares) -> bool:
        """
        King and rook were moved so quickly that the board never saw the king alone on its new square,
        or the rook was moved first and taken for a move of its own.
        """
        starts = [self.board]
        if self.board.move_stack:
            starts.append(self.board.copy())
            starts[1].pop()
        for start in starts:
            for move in list(start.generate_castling_moves()):
                board = start.copy()
                board.push(move)
                if occupied_squares == chess.SquareSet(board.occupied) and board.move_stack != self.board.move_stack:
                    self.board = board
                    self._call_board_update(board.board_fen())
                    self._write_led_command(eboard.certabo.command.set_leds_off())
                    return True
        return False

    def _quick_answer(self, occupied_squares) -> bool:
        """The announced move was made, and the player's own piece was up again before the board has looked."""
        move = self.last_engine_move
        if move is None or not self.board.is_legal(move) or self.board.is_capture(move):
            return False
        board = self.board.copy()
        board.push(move)
        squares = chess.SquareSet(board.occupied)
        missing, extra = list(squares.difference(occupied_squares)), list(occupied_squares.difference(squares))
        if len(missing) != 1 or len(extra) > 1 or board.color_at(missing[0]) != board.turn:
            return False
        if extra:
            answer = chess.Move(missing[0], extra[0])
            if not board.is_legal(answer):
                return False
            board.push(answer)
        self.board = board
        self.capture_piece = None
        self._call_board_update(board.board_fen())
        self._write_led_command(eboard.certabo.command.set_leds_off())
        return True

    def _exchanged_in_one_grip(self, occupied: List[int]):
        """
        The announced capture was made, but the captured piece never left its square empty for the board to see.

        What remains is the empty square of the other piece. After a while that is taken for the move. The piece
        may be in the hand only: when it comes down on the other square, PicoChess has the move already, and
        _has_gone_back() is for the other one. This is for the announced move only. Which move the player wants
        to make must not be guessed, because Lichess takes nothing back.
        """
        move = self.last_engine_move
        if move is None or time.monotonic() - self.seen_since < _EXCHANGE_AFTER:
            return
        if not self.board.is_legal(move) or not self.board.is_capture(move) or self.board.is_en_passant(move):
            return
        occupied_squares = self._occupied_to_squares(occupied)
        if self.is_reversed:
            occupied_squares = self._rotate(occupied_squares)
        if occupied_squares == chess.SquareSet(self.board.occupied) - chess.SquareSet([move.from_square]):
            self.capture_piece = None
            self._do_board_move(move)
            self.assumed_move = move
            self._write_led_command(eboard.certabo.command.set_leds_off())

    def _has_gone_back(self, move: chess.Move):
        """
        The piece of a move that was only assumed stands where it was before: it was in the hand, and no move is
        taken back. PicoChess is not told, and the lamps ask for the move again.
        """
        self.board.pop()
        self.last_engine_move = move
        self.not_told = self.board.board_fen()

    def _take_back_moves(self, occupied_squares):
        """Several moves were taken back at once: look for the last position with these squares occupied."""
        board = self.board.copy()
        while board.move_stack:
            board.pop()
            if occupied_squares == chess.SquareSet(board.occupied):
                self.board = board
                self._call_board_update(board.board_fen())
                self._write_led_command(eboard.certabo.command.set_leds_off())
                return

    def _call_board_update(self, board_fen):
        self.last_engine_move = self.not_told = None
        self.reported = self.reported[-3:] + [(time.monotonic(), board_fen)]
        if self.expected_board is not None and self.expected_board.board_fen() == board_fen:
            self.board = self.expected_board.copy()
            self.expected_board = None
        self.callback.board_update(board_fen)

    def _write_led_command(self, cmd: bytearray):
        if self.last_engine_move is not None:
            cmd = self._led_squares(cmd, [self.last_engine_move.from_square, self.last_engine_move.to_square])
        self.led_control.write_led_command(cmd)


class CapturePiece(object):

    def __init__(self, piece: chess.Piece, from_square: int, to_square: int):
        self.piece = piece
        self.from_square = from_square
        self.to_square = to_square
