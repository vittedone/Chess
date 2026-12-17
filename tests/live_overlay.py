"""Opt-in Windows desktop smoke test. Run python -m tests.live_overlay on an unlocked desktop."""
import ctypes
from ctypes import wintypes
import time
import unittest

import chess
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from chess_overlay.controller import Overlay
from chess_overlay.panel import STYLE
from chess_overlay.windows import centre


class LiveTest(unittest.TestCase):
    def wait_for(self, condition):
        until = time.monotonic() + 8
        while not condition() and time.monotonic() < until:
            self.app.processEvents()
            time.sleep(0.02)
        self.assertTrue(condition(), self.panel.status.text())

    def test_full_game(self):
        self.app = QApplication.instance() or QApplication([])
        self.app.setStyle("Fusion")
        self.app.setStyleSheet(STYLE)
        panel = self.panel = Overlay()
        self.addCleanup(panel.close)
        panel.show()
        panel.speed.setCurrentIndex(0)
        panel.demo.click()
        self.wait_for(panel.layer.isVisible)
        view = panel.practice.view
        self.assertEqual(panel.area, view.area())
        self.assertEqual(len(panel.moves_now), 3)
        arrow = panel.moves_now[0].move
        start = centre(arrow.from_square, panel.flipped, panel.area.size)
        pixel = wintypes.POINT(panel.area.left + round(start.x()), panel.area.top + round(start.y()))
        hit_test = ctypes.windll.user32.WindowFromPoint
        hit_test.restype = wintypes.HWND
        self.assertEqual(hit_test(pixel), int(panel.practice.winId()))
        for uci in ("f2f3", "e7e5", "g2g4", "d8h4"):
            if uci == "g2g4":
                panel.flip.click()
                self.wait_for(panel.layer.isVisible)
            if uci == "d8h4":
                self.assertEqual(panel.moves_now[0].san, "Qh4#")
                self.assertEqual(panel.scores[0].text(), "M+1")
            move = chess.Move.from_uci(uci)
            for square in (move.from_square, move.to_square):
                point = centre(square, panel.flipped, view.width()).toPoint()
                QTest.mouseClick(view, Qt.MouseButton.LeftButton, pos=point)
            self.wait_for(lambda: panel.current and panel.current.fen() == view.board.fen()
                          and (panel.moves_now or panel.current.is_game_over()))
        self.assertTrue(panel.current.is_checkmate())
        self.assertEqual(panel.practice.status.text(), "Checkmate")
        self.assertEqual(panel.status.text(), "Checkmate. Black wins.")
        self.assertFalse(panel.layer.isVisible())
        panel.practice.undo.click()
        self.wait_for(panel.layer.isVisible)
        panel.pause.click()
        self.assertFalse(panel.layer.isVisible())
        panel.practice.restart()
        self.assertTrue(panel.paused)
        self.assertIsNone(panel.vision_job)
        panel.pause.click()
        self.wait_for(panel.layer.isVisible)
        self.assertEqual(panel.current.fen(), chess.STARTING_FEN)


if __name__ == "__main__":
    unittest.main()
