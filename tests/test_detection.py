import unittest

import chess
import cv2
import numpy as np

from chess_overlay.art import board_rgb
from chess_overlay.detection import find_boards


def _position(side, light, dark):
    position = chess.Board()
    position.push_san("e4")
    image = board_rgb(position, side, flipped=True)
    white = (image == (240, 217, 181)).all(axis=2)
    black = (image == (181, 136, 99)).all(axis=2)
    image[white] = light
    image[black] = dark
    for row in (1, 3):
        tile = image[round(row * side / 8):round((row + 1) * side / 8),
                     round(3 * side / 8):round(4 * side / 8)]
        cv2.addWeighted(tile, 0.6, np.full_like(tile, (247, 255, 24)), 0.4, 0, tile)
    for i in range(8):
        cv2.putText(image, str(1 + i), (2, int((i + 0.2) * side / 8)),
                    cv2.FONT_HERSHEY_SIMPLEX, side / 1280, (123, 123, 123), 1)
    return image


class DetectionTests(unittest.TestCase):
    def test_exact_bounds_on_a_board_without_margins(self):
        for side in (128, 320, 648):
            with self.subTest(side=side):
                image = board_rgb(chess.Board(), side)
                self.assertEqual(find_boards(image), [(0, 0, side)])

    def test_styled_board_surrounded_by_ui(self):
        for side, light, dark in (
            (481, (84, 89, 92), (55, 60, 63)),
            (590, (234, 237, 208), (121, 152, 86)),
            # Nearly equal luminance, different hues.
            (403, (165, 90, 90), (50, 150, 90)),
        ):
            with self.subTest(side=side):
                screen = np.full((768, 1366, 3), 34, np.uint8)
                screen[:42] = 241
                screen[95:720, 1070:1340] = 70
                screen[117:700:36, 1070:1340] = 114
                screen[80:80 + side, 323:323 + side] = _position(side, light, dark)
                boxes = find_boards(screen)
                self.assertEqual(len(boxes), 1)
                x, y, found = boxes[0]
                np.testing.assert_allclose(
                    [x, y, x + found, y + found],
                    [323, 80, 323 + side, 80 + side], atol=2,
                )

    def test_multiple_boards_larger_first(self):
        screen = np.zeros((720, 1280, 3), np.uint8)
        screen[240:496, 34:290] = board_rgb(chess.Board(), 256)
        screen[80:, 640:] = board_rgb(chess.Board(), 640)
        self.assertEqual(find_boards(screen), [(640, 80, 640), (34, 240, 256)])

    def test_non_boards(self):
        self.assertEqual(find_boards(np.zeros((12, 12, 3), np.uint8)), [])
        screen = np.zeros((540, 960, 3), np.uint8)
        self.assertEqual(find_boards(screen), [])
        screen[:, ::32] = 240
        screen[::32] = 240
        self.assertEqual(find_boards(screen), [])
        screen[::64] = 145
        screen[:, ::64] = 145
        screen[221:301, 100:510] = 235
        self.assertEqual(find_boards(screen), [])


if __name__ == "__main__":
    unittest.main()
