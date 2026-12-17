"""Check stale-result handling without reading a monitor or starting an engine."""
from concurrent.futures import Future
import unittest
from unittest.mock import patch

import chess
from PySide6.QtWidgets import QApplication

from chess_overlay.art import cells_from_board
from chess_overlay.controller import Overlay
from chess_overlay.engine import Suggestion
from chess_overlay.reader import Reading, START
from chess_overlay.screen import Area


class ControllerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.panel = Overlay()
        self.panel.timer.stop()
        self.addCleanup(self.panel.close)
        self.panel.area = Area(10, 10, 512)
        self.panel.next_read = float("inf")
        self.submit = self.enterContext(patch.object(self.panel.engine_pool, "submit"))
        self.display = self.enterContext(patch.object(self.panel.layer, "display", return_value=True))
        self.submit.side_effect = lambda *args: Future()
        self.board = chess.Board()

    def frame(self, confidence=1.0):
        self.panel.accept_frame(Reading(cells_from_board(self.board), confidence, False))

    def test_analysis_requires_two_matching_frames_and_stops_on_uncertainty(self):
        self.frame()
        self.assertIsNone(self.panel.current)
        self.frame()
        self.assertIsNotNone(self.panel.engine_job)
        self.assertEqual(self.panel.cells, START)
        item = Suggestion(chess.Move.from_uci("e2e4"), "e4", "+0.27", 16)
        self.panel.engine_job.set_result([item])
        self.panel.tick()
        self.display.assert_called_once_with(self.panel.area, False, [item.move])
        self.assertEqual(self.panel.moves[0].text(), "e2 → e4")
        self.assertEqual(self.panel.scores[0].text(), "+0.27")
        self.assertIn("White to move", self.panel.status.text())
        self.frame(0.31)
        self.assertIsNone(self.panel.current)
        self.assertFalse(self.panel.moves_now)
        self.assertEqual(self.panel.moves[0].text(), "—")

    def test_slow_engine_does_not_publish_a_stale_move(self):
        self.frame()
        self.frame()
        old = self.panel.engine_job
        old.set_running_or_notify_cancel()
        self.board.push_san("e4")
        self.frame()
        old.set_result([Suggestion(chess.Move.from_uci("e2e4"), "e4", "+0.10", 10)])
        self.panel.tick()
        self.assertFalse(self.panel.moves_now)
        self.display.assert_not_called()
        self.frame()
        self.assertEqual(self.panel.current.fen(), self.board.fen())
        self.assertIsNot(old, self.panel.engine_job)

    def test_pause_suspends_both_workers(self):
        self.frame()
        self.frame()
        vision = self.panel.vision_job = Future()
        analysis = self.panel.engine_job
        self.panel.toggle_pause()
        self.panel.tick()
        self.assertTrue(vision.cancelled() and analysis.cancelled())
        self.assertIsNone(self.panel.vision_job)
        self.assertIsNone(self.panel.engine_job)
        self.assertFalse(self.panel.white.isEnabled())
        self.assertEqual(self.panel.pause.text(), "Resume")

    def test_midgame_waits_for_side_and_can_receive_exact_fen(self):
        for san in ("e4", "e5", "Nf3"):
            self.board.push_san(san)
        self.frame()
        self.frame()
        self.assertIsNone(self.panel.current)
        self.panel.black.click()
        self.assertEqual(self.panel.current.turn, chess.BLACK)
        self.assertFalse(self.panel.current.castling_rights)
        with patch("chess_overlay.controller.QInputDialog") as dialog:
            dialog.return_value.exec.return_value = True
            dialog.return_value.textValue.return_value = self.board.fen()
            self.panel.set_fen()
        self.assertEqual(self.panel.current.fen(), self.board.fen())
