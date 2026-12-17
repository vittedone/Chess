import unittest

import chess
from chess.engine import Cp, Mate

from chess_overlay.engine import Analyst, STOCKFISH, Suggestion, format_score


class EngineTest(unittest.TestCase):
    def test_move_labels(self):
        self.assertEqual(format_score(Cp(-31)), "-0.31")
        self.assertEqual(format_score(Cp(12)), "+0.12")
        self.assertEqual(format_score(Mate(2)), "M+2")
        self.assertEqual(format_score(Mate(-3)), "M-3")
        hint = Suggestion(chess.Move.from_uci("a7a8n"), "a8=N", "+0.12", 8)
        self.assertEqual(hint.coordinates, "a7 → a8=N")

    @unittest.skipUnless(STOCKFISH.exists(), "Run install.py to enable the UCI smoke test")
    def test_actual_stockfish(self):
        engine = Analyst()
        try:
            board = chess.Board()
            self.assertEqual(len(engine.analyse(board, 0.25)), 3)
            for san in ("f3", "e5", "g4"):
                board.push_san(san)
            best = engine.analyse(board, 0.25)[0]
            self.assertEqual((best.san, best.score), ("Qh4#", "M+1"))
            board.push(best.move)
            self.assertEqual(engine.analyse(board, 0.25), [])
        finally:
            engine.close()
