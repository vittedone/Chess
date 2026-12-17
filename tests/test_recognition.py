import tempfile
import unittest
from pathlib import Path

import chess
import cv2
import numpy as np

from chess_overlay.art import board_rgb, cells_from_board
from chess_overlay.recognition import PieceRecognizer


MIDGAME = "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1"


def annotated_board(board: chess.Board, side: int, flipped: bool) -> np.ndarray:
    """Simulate a different board palette, last move highlights and in-cell labels."""
    rgb = board_rgb(board, side, flipped)
    background = board_rgb(chess.Board.empty(), side, flipped)
    empty = (rgb == background).all(axis=2)
    rgb[empty & (background[:, :, 0] > 200)] = (236, 237, 208)
    rgb[empty & (background[:, :, 0] <= 200)] = (119, 149, 86)
    for square in (chess.E2, chess.E4):
        y, x = divmod(square ^ (7 if flipped else 56), 8)
        region = np.s_[y * side // 8 : (y + 1) * side // 8, x * side // 8 : (x + 1) * side // 8]
        rgb[region][empty[region]] = (199, 215, 72)
    for i in range(8):
        for label, x, y in [(str(i + 1), 0.02, i + 0.2), ("abcdefgh"[i], i + 0.84, 7.96)]:
            origin = (round(x * side / 8), round(y * side / 8))
            cv2.putText(rgb, label, origin, cv2.FONT_HERSHEY_SIMPLEX, side / 2600,
                        (10, 10, 10), 1, cv2.LINE_AA)
    return rgb


def letter_board(board: chess.Board, flipped: bool) -> np.ndarray:
    """A second piece set unrelated to the built-in SVG artwork."""
    image = board_rgb(chess.Board.empty(), 640)
    for square, piece in board.piece_map().items():
        y, x = divmod(square ^ (7 if flipped else 56), 8)
        glyph = (piece.symbol().upper(), (x * 80 + 20, y * 80 + 60), cv2.FONT_HERSHEY_DUPLEX, 1.8)
        cv2.putText(image, *glyph, (20, 20, 20), 9, cv2.LINE_AA)
        if piece.color:
            cv2.putText(image, *glyph, (254, 254, 254), 4, cv2.LINE_AA)
    return image


class RecognitionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.start = board_rgb(chess.Board(), 640)
        cls.model = PieceRecognizer.calibrate(cls.start)

    def test_scale_shift_highlights_and_coordinates(self):
        board = chess.Board(MIDGAME)
        for side, flipped, shift in [(448, False, 2), (720, True, 3), (575, False, -1)]:
            with self.subTest(side=side):
                image = annotated_board(board, side, flipped)
                image = np.roll(image, (shift, -shift), axis=(0, 1))
                pieces, scores = self.model.read(image, flipped)
                self.assertEqual(pieces, cells_from_board(board))
                self.assertEqual(len(scores), 64)
                self.assertTrue(all(0.65 <= value <= 1 for value in scores), min(scores))

    def test_black_at_bottom_calibration_survives_reload(self):
        model = PieceRecognizer.calibrate(letter_board(chess.Board(), True), True)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "pièces.dat"
            model.save(path)
            restored = PieceRecognizer.load(path)
        board = chess.Board("k7/2Q1Q3/8/8/8/8/2p5/4K3 b - - 0 1")
        for flipped in (True, False):
            image = cv2.resize(letter_board(board, flipped), (512, 512))
            pieces, scores = restored.read(image, flipped)
            self.assertEqual(pieces, cells_from_board(board))
            self.assertGreater(min(scores), 0.65)

    def test_wrong_calibration(self):
        moved = chess.Board()
        moved.push_uci("e2e4")
        for invalid in [np.zeros_like(self.start), self.start[:, :100], self.start[:, :, 0],
                        board_rgb(moved, 640), board_rgb(chess.Board(MIDGAME), 640)]:
            with self.assertRaises(ValueError):
                PieceRecognizer.calibrate(invalid)

    def test_empty_and_unrecognizable_squares(self):
        blank = board_rgb(chess.Board.empty(), 640)
        self.assertEqual(self.model.read(blank)[0], "." * 64)
        blank[80:160, 80:160] = np.random.default_rng(1).integers(
            0, 256, (80, 80, 3), dtype=np.uint8
        )
        _, scores = self.model.read(blank)
        self.assertLess(scores[9], 0.65)

    def test_reject_damaged_model(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.npz"
            path.write_bytes(b"malformed")
            with self.assertRaises(ValueError):
                PieceRecognizer.load(path)
            self.model.save(path)
            with np.load(path, allow_pickle=False) as data:
                version = data["version"]
            np.savez(path, version=version, templates=np.array([None], dtype=object), levels=[0, 120])
            with self.assertRaises(ValueError):
                PieceRecognizer.load(path)
