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

"""The level in picochess.ini belongs to the engine in picochess.ini.

A queen is put on the board (dgt/display.py) and the main loop takes the events.
"""

import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock, Mock, patch

import chess
import mainloop
from dgt.api import Event, Message
from dgt.display import DgtDisplay
from dgt.util import Mode
from tests.test_retro_speed import SelectionHarness
from timecontrol import TimeControl

SAVED = "/opt/picochess/engines/x86_64/saved"
STAND_IN = "/opt/picochess/engines/x86_64/stand_in"
CHOSEN = "/opt/picochess/engines/x86_64/chosen"
PGN = "/opt/picochess/engines/x86_64/pgn_engine/pgn_engine"
LEVELS = {"Level@1": {"Level": "1"}, "Level@2": {"Level": "2"}}

QUEEN_LEVEL = "rnbqkbnr/pppppppp/8/q7/8/8/PPPPPPPP/RNBQKBNR"  # the first level
QUEEN_ENGINE = "rnbqkbnr/pppppppp/q7/8/8/8/PPPPPPPP/RNBQKBNR"  # the first engine


class QueenOnTheBoardTest(SelectionHarness):
    def setUp(self):
        super().setUp()
        self.ini = {"engine": SAVED, "engine-level": "Level@9"}
        self.write_ini.side_effect = self.ini.__setitem__
        state = self.controller.state
        state.engine_file = SAVED
        state.old_engine_level = state.new_engine_level = state.engine_level = "Level@9"
        state.dgttranslate = MagicMock()
        state.searchmoves = Mock()
        state.interaction_mode = Mode.ANALYSIS
        state.stop_clock = AsyncMock()
        state.flag_last_engine_pgn = state.flag_last_engine_emu = False
        self.controller.args = Mock(engine_level=None, language="en")
        self.controller.stop_search_and_clock = AsyncMock()
        state.is_not_user_turn = Mock(return_value=False)
        state.picotutor = AsyncMock()
        state.picotutor.init_comments = Mock()
        self.controller.get_comment_file = Mock()
        self.controller.update_elo_display = AsyncMock()
        self.controller._start_or_stop_analysis_as_needed = AsyncMock()
        self.controller.analyse = AsyncMock()
        self.controller.need_engine_analyser = Mock(return_value=False)
        self.controller.eng_plays = Mock(return_value=False)
        state.reset_variant_board = Mock()
        state.variant = "chess"
        state.set_position_ack_mame_start = False
        state.time_control = MagicMock()
        state.flag_pgn_game_over = False
        self.controller.shared = {}
        self.controller._load_pgn_engine_games = AsyncMock()
        self.controller._advance_pgn_engine_game = Mock()
        state.get_variant_board = Mock(return_value=None)
        state.game = chess.Board()
        self.controller.engine.startup = AsyncMock(return_value=True)
        self.controller.engine.is_thinking = Mock(return_value=False)
        self.controller.engine.is_waiting = Mock(return_value=True)
        self.controller.engine.option = Mock()
        self.controller.engine.send = AsyncMock()
        self.controller.set_wait_state = AsyncMock()
        self.controller.show_loaded_mame_capabilities = AsyncMock()
        self.dgtmenu.exit_menu = Mock()
        self.dgtmenu.set_state_current_engine = Mock()
        self.dgtmenu.get_current_engine_name = Mock(return_value="name")

    def stand_in(self, level="Level@9"):
        """Another engine plays for the saved one, which could not start."""
        self.controller.state.engine_file = STAND_IN
        self.controller.state.old_engine_level = self.controller.state.engine_level = None
        self.controller.state.new_engine_level = None
        self.controller._engine_stands_in = True
        self.ini["engine-level"] = level

    async def queen(self, fen, engine, level_dict):
        """Put a queen on the board for this engine; return what the board display asks for."""
        menu = MagicMock()
        menu.get_dgt_fen.side_effect = lambda: menu.set_dgt_fen.call_args.args[0] if menu.set_dgt_fen.called else ""
        menu.get_flip_board.return_value = False
        menu.get_engine.return_value = {"file": engine, "name": "x", "text": MagicMock(), "level_dict": level_dict}
        menu.get_engine_level.return_value = 0
        menu.remote_engine = False
        menu.installed_engines = [menu.get_engine.return_value]
        display = DgtDisplay(MagicMock(), menu, TimeControl(), asyncio.get_running_loop())
        display._exit_menu = AsyncMock(return_value=False)
        with patch("dgt.display.Observable.fire", new_callable=AsyncMock) as fire:
            await display._process_fen(Message.DGT_FEN(fen=fen, raw=False))
        return [call.args[0] for call in fire.await_args_list]

    async def play(self, events, *loaded):
        self.engine_factory(*loaded)
        for event in events:
            if isinstance(event, Event.NEW_ENGINE):
                make = mainloop.UciEngine.side_effect

                def complete(**kwargs):
                    engine = make(**kwargs)
                    for name in ("is_thinking", "is_waiting", "get_name", "has_levels", "has_chess960", "has_ponder", "is_mame_engine"):
                        setattr(engine, name, Mock(return_value=False))
                    engine.send, engine.option = AsyncMock(), Mock()
                    engine.get_pgn_options = Mock(return_value={})
                    engine.get_mame_capabilities.return_value.as_dict = Mock(return_value={})
                    return engine

                mainloop.UciEngine.side_effect = complete
            await self.controller.process_main_events(event)

    async def test_a_level_is_saved(self):
        await self.play(await self.queen(QUEEN_LEVEL, SAVED, LEVELS))
        self.assertEqual("Level@1", self.ini["engine-level"])

    async def test_a_level_of_a_stand_in_is_not_saved(self):
        self.stand_in()
        await self.play(await self.queen(QUEEN_LEVEL, STAND_IN, LEVELS))
        self.assertEqual("Level@9", self.ini["engine-level"])
        self.assertEqual("Level@1", self.controller.state.engine_level)  # but it plays with it

    async def test_a_level_of_a_stand_in_and_then_a_failed_selection(self):
        self.stand_in()
        await self.play(await self.queen(QUEEN_LEVEL, STAND_IN, LEVELS))
        await self.play(await self.queen(QUEEN_ENGINE, CHOSEN, LEVELS), False, True)
        self.assertEqual({"engine": SAVED, "engine-level": "Level@9"}, self.ini)

    async def test_after_a_selection_nothing_stands_in_any_more(self):
        self.stand_in()
        await self.play(await self.queen(QUEEN_ENGINE, CHOSEN, LEVELS), True)
        self.assertEqual({"engine": CHOSEN, "engine-level": "Level@1"}, self.ini)
        await self.play(await self.queen(QUEEN_LEVEL, CHOSEN, {"Level@5": {"Level": "5"}}))
        self.assertEqual("Level@5", self.ini["engine-level"])

    async def test_a_failed_selection_while_the_pgn_engine_runs(self):
        self.controller.state.engine_file = PGN
        self.controller.pgn_mode = lambda: "pgn_" in self.controller.state.engine_file
        await self.play(await self.queen(QUEEN_ENGINE, CHOSEN, LEVELS), False, True)
        self.assertEqual({"engine": SAVED, "engine-level": "Level@9"}, self.ini)

    async def test_an_engine_without_levels_takes_the_old_level_away(self):
        await self.play(await self.queen(QUEEN_ENGINE, CHOSEN, {}), True)
        self.assertEqual({"engine": CHOSEN, "engine-level": ""}, self.ini)

    async def test_a_level_is_saved_while_lichess_is_on(self):
        del self.controller.online_mode  # the real one, which is true for Lichess
        self.controller.lichess = Mock(enabled=True)
        del self.controller.legacy_online_engine  # the real one too
        self.controller.engine.get_name = Mock(return_value="Stockfish")
        await self.play(await self.queen(QUEEN_LEVEL, SAVED, LEVELS))
        self.assertEqual("Level@1", self.ini["engine-level"])

    async def test_a_level_for_an_engine_that_then_fails_is_dropped(self):
        # the queen comes while the new engine is loading; its level waits in the main loop until that is over
        level = await self.queen(QUEEN_LEVEL, CHOSEN, LEVELS)
        await self.play(await self.queen(QUEEN_ENGINE, CHOSEN, LEVELS), False, True)
        self.controller.engine.startup = AsyncMock(return_value=True)
        before = (self.controller.state.engine_level, self.controller.state.new_engine_level)
        await self.play(level)
        self.controller.engine.startup.assert_not_awaited()
        self.assertEqual(before, (self.controller.state.engine_level, self.controller.state.new_engine_level))
        self.assertEqual({"engine": SAVED, "engine-level": "Level@9"}, self.ini)

    async def test_a_level_for_an_engine_that_has_started_meanwhile_counts(self):
        level = await self.queen(QUEEN_LEVEL, CHOSEN, {"Level@5": {"Level": "5"}})
        await self.play(await self.queen(QUEEN_ENGINE, CHOSEN, LEVELS), True)
        await self.play(level)
        self.assertEqual({"engine": CHOSEN, "engine-level": "Level@5"}, self.ini)

    async def test_a_level_of_an_old_online_engine_is_not_saved(self):
        del self.controller.online_mode, self.controller.legacy_online_engine
        self.controller.engine.get_name = Mock(return_value="OnlineFICS")
        await self.play(await self.queen(QUEEN_LEVEL, SAVED, LEVELS))
        self.assertEqual("Level@9", self.ini["engine-level"])

    async def test_a_failed_selection_without_any_level_sends_an_empty_name(self):
        self.stand_in(level="Level@9")
        await self.play(await self.queen(QUEEN_ENGINE, CHOSEN, LEVELS), False, True)
        sent = [c.args[0] for c in mainloop.DisplayMsg.show.await_args_list]
        self.assertEqual(["Level@1", ""], [m.level_name for m in sent if isinstance(m, Message.LEVEL)])


if __name__ == "__main__":
    unittest.main()
