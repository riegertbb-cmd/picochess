"""The result of a game that is over must not stay for the next one (fork).

Copyright (C) 2026 riegertbb-cmd and PicoChess contributors.
This file is part of PicoChess and is licensed under the GNU General Public
License, version 3 or (at your option) any later version. See LICENSE.
"""

import unittest
from unittest.mock import AsyncMock, MagicMock, patch

import chess
import chess.pgn

import mainloop
from dgt.api import Event, Message, MessageApi
from dgt.util import Mode, PlayMode
from move_policy import should_reject_user_move_after_game_end
from pgn import ModeInfo
from tests.test_retro_speed import SelectionHarness, StopHere


class TestNewGameAfterResultWithoutMoves(unittest.IsolatedAsyncioTestCase):
    """Nothing is on the board, but the game is over: New Game has to begin a new one."""

    def setUp(self):
        self.addCleanup(ModeInfo.set_game_ending, ModeInfo.get_game_ending())

    async def _new_game(self, ending: str, declared: bool):
        controller = object.__new__(mainloop.MainLoop)
        controller.shared = {}
        state = MagicMock()
        state.game = chess.Board()
        state.game_declared = declared
        state.game_generation = 0
        state.interaction_mode = Mode.NORMAL
        state.play_mode = PlayMode.USER_WHITE
        state.variant = "chess"
        state.best_move_posted = False
        state.done_computer_fen = None
        state.new_game_msg = lambda newgame: Message.START_NEW_GAME(game=state.game.copy(), newgame=newgame)
        state.stop_clock = AsyncMock()
        state.picotutor = None
        state.dgtmenu.get_enginename.return_value = False
        controller.state = state
        engine = MagicMock()
        engine.is_mame_engine.return_value = False
        engine.has_chess960.return_value = False
        engine.newgame = AsyncMock()
        controller.engine = engine
        for name in (
            "get_rid_of_engine_move",
            "stop_search_and_clock",
            "update_elo_display",
            "switch_online",
        ):
            setattr(controller, name, AsyncMock())
        set_wait_state = AsyncMock()
        setattr(controller, "set_wait_state", set_wait_state)
        for name in (
            "_clear_set_position_ack",
            "_clear_position_checkpoint",
            "_set_game_started",
            "_set_pgn_replay_autoplay",
            "_reset_loaded_pgn_lifecycle",
            "reset_setpieces_window_switch",
            "_update_variant_shared",
            "game_end_event",
        ):
            setattr(controller, name, MagicMock())
        for name in ("emulation_mode", "pgn_mode", "online_mode", "picotutor_mode"):
            setattr(controller, name, lambda: False)
        controller.opp_user = controller.own_user = ""
        ModeInfo.set_game_ending(result=ending)

        with patch.object(mainloop.DisplayMsg, "show", new_callable=AsyncMock) as show:
            await controller.process_main_events(Event.NEW_GAME(pos960=518))
        # START_NEW_GAME goes out directly or through set_wait_state()
        shown = [call.args[0] for call in show.call_args_list + set_wait_state.call_args_list]
        return controller, shown

    async def test_the_result_is_gone_and_moves_are_taken_again(self):
        for ending in ("1/2-1/2", "1-0", "0-1"):
            with self.subTest(ending=ending):
                controller, shown = await self._new_game(ending, declared=True)
                self.assertFalse(controller.state.game_declared)
                self.assertFalse(
                    should_reject_user_move_after_game_end(
                        Mode.NORMAL, controller.state.game_declared, ModeInfo.get_game_ending()
                    )
                )
                # the page drops the old result only for a real new game
                starts = [msg for msg in shown if repr(msg) == MessageApi.START_NEW_GAME]
                self.assertEqual([bool(msg.newgame) for msg in starts], [True])
                # the finished game is not announced a second time, as aborted
                self.assertNotIn(MessageApi.GAME_ENDS, [repr(msg) for msg in shown])
                controller.state.time_control.reset.assert_called_once_with()

    async def test_a_result_restored_without_its_text_is_over_too(self):
        # PONDER: draw, change the side to move, restore the checkpoint
        controller, shown = await self._new_game("*", declared=True)
        self.assertFalse(controller.state.game_declared)
        self.assertNotIn(MessageApi.GAME_ENDS, [repr(msg) for msg in shown])

    async def test_new_game_on_an_untouched_board_stays_as_it_was(self):
        controller, shown = await self._new_game("*", declared=False)
        starts = [msg for msg in shown if repr(msg) == MessageApi.START_NEW_GAME]
        self.assertEqual([bool(msg.newgame) for msg in starts], [False])
        controller.engine.newgame.assert_not_awaited()


def moves_are_refused(state):
    return should_reject_user_move_after_game_end(Mode.NORMAL, state.game_declared, ModeInfo.get_game_ending())


class TestResultAndEngineSwitch(SelectionHarness):
    """A retro or PGN engine starts a new game, so the result of the old one goes."""

    def setUp(self):
        super().setUp()
        self.addCleanup(ModeInfo.set_game_ending, ModeInfo.get_game_ending())
        ModeInfo.set_game_ending(result="1-0")
        state = self.controller.state
        state.game = chess.Board()
        state.game_declared = True
        state.variant = "chess"
        state.reset_variant_board = lambda: None
        state.get_variant_board = lambda: None
        state.searchmoves = MagicMock()
        state.new_game_msg = MagicMock(return_value="new game")
        self.controller.emulation_mode.return_value = True
        self.controller.stop_search_and_clock = AsyncMock()
        # the next step after the old game has been put away
        patch.object(mainloop, "compute_legal_fens", side_effect=StopHere).start()

    async def test_selecting_a_retro_engine_ends_the_old_result(self):
        self.engine_factory(True)
        patch.object(mainloop, "clear_preserved_mame_history").start()
        self.controller.engine_mode.side_effect = StopHere
        patch.object(mainloop, "compute_legal_fens", return_value=[]).start()
        with self.assertRaises(StopHere):
            await self.select(self.NEW_FILE)
        self.assertFalse(moves_are_refused(self.controller.state))
        # the board has not been touched, the page still has to drop the old result
        self.controller.state.new_game_msg.assert_called_once_with(newgame=True)

    async def test_restarting_the_retro_engine_ends_the_old_result(self):
        state = self.controller.state
        state.engine_level = None
        state.dgtmenu.get_engine_rsound = lambda: False
        state.dgtmenu.get_engine_rwindow = lambda: False
        self.controller.stop_search = AsyncMock()
        self.engine_factory(True)
        with self.assertRaises(StopHere):
            await self.controller.restart_retro_engine()
        self.assertEqual("*", ModeInfo.get_game_ending())
        state.new_game_msg.assert_called_once_with(newgame=True)


class TestResultAndLoadedGame(unittest.IsolatedAsyncioTestCase):
    """An unfinished game that is loaded after a finished one can be played on."""

    async def test_loading_a_game_ends_the_old_result(self):
        self.addCleanup(ModeInfo.set_game_ending, ModeInfo.get_game_ending())
        ModeInfo.set_game_ending(result="0-1")
        controller = MagicMock()
        controller.state.game_declared = True
        controller.state.pgn_replay_tutor_regeneration_override = None
        controller.shared = {}
        controller.board_type = None
        for name in ("stop_search_and_clock", "stop_search", "engine_mode", "set_picotutor_position", "user_move"):
            setattr(controller, name, AsyncMock())
        controller.state.stop_clock = AsyncMock()
        controller.state.transfer_time = AsyncMock(return_value=(MagicMock(), None))
        engine = controller._require_engine.return_value
        engine.is_mame_engine.return_value = False
        engine.newgame = AsyncMock()
        engine.stop_analysis = AsyncMock(return_value=True)
        picotutor = controller._require_picotutor.return_value
        for name in ("newgame", "stop", "set_analysis_enabled", "set_mode"):
            setattr(picotutor, name, AsyncMock())
        game = chess.pgn.Game()

        with (
            patch.object(mainloop.DisplayMsg, "show", new_callable=AsyncMock),
            patch.object(mainloop.Observable, "fire", new_callable=AsyncMock),
            patch.object(mainloop, "compute_legal_fens", side_effect=StopHere),
            self.assertRaises(StopHere),
        ):
            await mainloop.MainLoop.read_pgn_file(controller, "game.pgn", pgn_game=game)

        self.assertFalse(moves_are_refused(controller.state))


if __name__ == "__main__":
    unittest.main()
