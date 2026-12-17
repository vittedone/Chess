import tempfile
import unittest
from pathlib import Path

import chess

from chess_overlay.art import board_rgb, cells_from_board
from chess_overlay.reader import MIN_CONFIDENCE, Reader
from tests.test_recognition import MIDGAME, letter_board


class ReaderTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "settings" / "theme.npz"
        self.reader = Reader(self.path)
        self.start = chess.Board()
        self.played = chess.Board()
        self.played.push_uci("e2e4")
        self.midgame = chess.Board(MIDGAME)

    def assertReading(self, reading, board, flipped):
        self.assertEqual(reading.cells, cells_from_board(board))
        self.assertGreaterEqual(reading.confidence, MIN_CONFIDENCE)
        self.assertEqual(reading.flipped, flipped)

    def test_standard_start_detects_orientation_then_reads_move(self):
        for flipped in (False, True):
            image = board_rgb(self.start, 509, flipped)
            first = self.reader.read(image, not flipped, first=True)
            self.assertReading(first, self.start, flipped)
            self.assertIsNone(first.learned)
            moved = self.reader.read(board_rgb(self.played, 509, flipped), first.flipped)
            self.assertReading(moved, self.played, flipped)

    def test_custom_theme_auto_learn_save_and_reload(self):
        for flipped in (False, True):
            with self.subTest(flipped=flipped):
                path = self.path.with_name(f"custom-{flipped}.npz")
                fresh = Reader(path)
                image = letter_board(self.start, flipped)
                first = fresh.read(image, not flipped, first=True)
                self.assertReading(first, self.start, flipped)
                self.assertIsNotNone(first.learned)
                fresh.remember(first.learned)
                restored = Reader(path)
                self.assertIsNot(restored.model, restored.default)
                known = restored.read(image, not flipped, first=True)
                self.assertReading(known, self.start, flipped)
                self.assertIsNone(known.learned)
                moved = restored.read(letter_board(self.midgame, flipped), flipped, first=True)
                self.assertReading(moved, self.midgame, flipped)
                self.assertIsNone(moved.learned)

    def test_default_fallback_preserves_custom_theme_on_every_frame(self):
        learned = self.reader.read(letter_board(self.start, True), True, calibrate=True)
        self.reader.remember(learned.learned)
        saved = self.path.read_bytes()
        for board, first in [(self.midgame, True), (self.played, False), (self.start, True)]:
            reading = self.reader.read(board_rgb(board, 453, True), True, first=first)
            self.assertReading(reading, board, True)
            self.assertIsNone(reading.learned)
        custom = self.reader.read(letter_board(self.played, True), True)
        self.assertReading(custom, self.played, True)
        self.assertEqual(self.path.read_bytes(), saved)

    def test_unknown_theme_cannot_learn_from_nonstarting_position(self):
        for board in (self.played, self.midgame):
            image = letter_board(board, True)
            reading = self.reader.read(image, True, first=True)
            self.assertLess(reading.confidence, MIN_CONFIDENCE)
            self.assertIsNone(reading.learned)
            with self.assertRaises(ValueError):
                self.reader.read(image, True, calibrate=True)
        blank = self.reader.read(board_rgb(chess.Board.empty(), 432), False, first=True)
        self.assertLess(blank.confidence, MIN_CONFIDENCE)
        self.assertIsNone(blank.learned)
        self.assertFalse(self.path.exists())

    def test_practice_only_uses_default_theme(self):
        image = letter_board(self.start, False)
        unknown = self.reader.read(image, False, first=True, practice=True)
        self.assertIsNone(unknown.learned)
        learned = self.reader.read(image, False, first=True)
        self.reader.remember(learned.learned)
        practice = self.reader.read(board_rgb(self.midgame, 640), False, practice=True)
        self.assertReading(practice, self.midgame, False)
        self.assertIsNone(practice.learned)
