"""One local UCI process. All engine calls run on a single worker thread."""
from dataclasses import dataclass
from pathlib import Path
import subprocess

import chess
import chess.engine


LOCAL = Path(__file__).resolve().parents[1] / ".local"
STOCKFISH = LOCAL / "stockfish.exe"


@dataclass(frozen=True)
class Suggestion:
    move: chess.Move
    san: str
    score: str
    depth: int

    @property
    def coordinates(self) -> str:
        uci = self.move.uci()
        promotion = "=" + uci[4].upper() if len(uci) > 4 else ""
        return f"{uci[:2]} → {uci[2:4]}{promotion}"


def format_score(score: chess.engine.Score) -> str:
    """Positive means an advantage for the side choosing the move."""
    if score.is_mate():
        return f"М{score.mate():+d}"
    return f"{score.score() / 100:+.2f}".replace(".", ",")


class Analyst:
    def __init__(self, path: Path = STOCKFISH):
        self.path = path
        self.engine = None

    def analyse(self, board: chess.Board, seconds: float) -> list[Suggestion]:
        if not board.is_valid():
            raise ValueError("Некорректная позиция.")
        if board.is_game_over():
            return []
        try:
            if self.engine is None:
                self.engine = chess.engine.SimpleEngine.popen_uci(
                    str(self.path), timeout=6,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                self.engine.configure({"Threads": 2, "Hash": 64})
            lines = self.engine.analyse(board, chess.engine.Limit(time=seconds), multipv=3)
            return [
                Suggestion(line["pv"][0], board.san(line["pv"][0]),
                           format_score(line["score"].pov(board.turn)), line.get("depth", 0))
                for line in lines if line.get("pv") and "score" in line
            ]
        except (chess.engine.EngineError, OSError, TimeoutError):
            self.close()
            raise

    def close(self):
        if self.engine is not None:
            self.engine.close()
            self.engine = None
