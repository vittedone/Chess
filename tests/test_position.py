import unittest

import chess

from chess_overlay.art import cells_from_board
from chess_overlay.position import PositionTracker


CASTLING = "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 12 33"


def played(*moves):
    board = chess.Board()
    for san in moves:
        board.push_san(san)
    return board


class PositionTest(unittest.TestCase):
    def setUp(self):
        self.tracker = PositionTracker()

    def assert_tracks(self, expected):
        actual = self.tracker.update(cells_from_board(expected))
        self.assertEqual(actual.fen(en_passant="fen"), expected.fen(en_passant="fen"))
        self.assertEqual(actual.move_stack, expected.move_stack)

    def test_opening_recovery_and_repeated_frames(self):
        for moves in ((), ("e4",), ("d4", "d5"), ("Nf3", "Nc6")):
            with self.subTest(moves=moves):
                self.tracker.reset()
                board = played(*moves)
                self.assert_tracks(board)
                self.assert_tracks(board)

    def test_two_ply_updates_and_en_passant(self):
        board = chess.Board()
        self.assert_tracks(board)
        for first, second in (("e4", "a6"), ("e5", "d5"), ("exd6", "cxd6")):
            board.push_san(first)
            board.push_san(second)
            self.assert_tracks(board)

    def test_castling_both_sides_preserves_counters(self):
        board = chess.Board(CASTLING)
        self.tracker.set_fen(CASTLING)
        self.assert_tracks(board)
        board.push_san("O-O")
        board.push_san("O-O-O")
        self.assert_tracks(board)

    def test_underpromotion(self):
        board = chess.Board("4k3/P7/8/8/8/8/8/4K3 w - - 0 1")
        self.tracker.set_fen(board.fen())
        board.push_uci("a7a8n")
        self.assert_tracks(board)

    def test_check_decides_initial_turn(self):
        cells = cells_from_board(played("f3", "e5", "g4", "Qh4#"))
        self.assertTrue(self.tracker.update(cells).is_checkmate())
        with self.assertRaises(ValueError):
            self.tracker.update(cells, chess.BLACK)
        self.assertEqual(self.tracker.board.turn, chess.WHITE)

    def test_unspecified_history_needs_turn_and_has_no_rights(self):
        cells = cells_from_board(chess.Board(CASTLING))
        with self.assertRaisesRegex(ValueError, "side to move"):
            self.tracker.update(cells)
        self.assertIsNone(self.tracker.board)
        actual = self.tracker.update(cells, chess.BLACK)
        self.assertEqual(actual.turn, chess.BLACK)
        self.assertEqual(actual.castling_rights, 0)
        self.assertIsNone(actual.ep_square)
        self.assertEqual(self.tracker.update(cells, chess.WHITE).turn, chess.WHITE)

    def test_missed_three_plies_require_resync(self):
        before = played("e4")
        self.assert_tracks(before)
        cells = cells_from_board(played("e4", "e5", "Nf3", "Nc6"))
        with self.assertRaisesRegex(ValueError, "side to move"):
            self.tracker.update(cells)
        self.assertEqual(self.tracker.board.fen(), before.fen())
        self.assertEqual(self.tracker.update(cells, chess.WHITE).turn, chess.WHITE)

    def test_bad_input_leaves_game_unchanged(self):
        before = played("e4")
        self.assert_tracks(before)
        cells = cells_from_board(before)
        for bad in (cells[:-1], cells + ".", "?" + cells[1:], "." * 64, cells.replace("k", ".")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.tracker.update(bad, chess.BLACK)
        for fen in ("", "bad w - -", "8/8/8/8/8/8/8/8 w - -", before.board_fen()):
            with self.subTest(fen=fen), self.assertRaises(ValueError):
                self.tracker.set_fen(fen)
        self.assertEqual(self.tracker.board.fen(), before.fen())
        self.assertEqual(self.tracker.board.move_stack, before.move_stack)
        self.tracker.reset()
        self.assertIsNone(self.tracker.board)
