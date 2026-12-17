"""Classify a crop using the active theme, or learn a standard opening layout."""
from dataclasses import dataclass
from pathlib import Path

import chess
import cv2
import numpy as np

from .art import board_rgb, cells_from_board
from .recognition import PieceRecognizer

START = cells_from_board(chess.Board())
MIN_CONFIDENCE = 0.65


@dataclass(frozen=True)
class Reading:
    cells: str
    confidence: float
    flipped: bool
    learned: PieceRecognizer | None = None


def guess_flipped(rgb: np.ndarray) -> bool:
    # In a standard start compare the ink in the centres of opposing pawns.
    mono = cv2.cvtColor(cv2.resize(rgb, (256, 256)), cv2.COLOR_RGB2GRAY)
    tiles = mono.reshape(8, 32, 8, 32)
    return bool(tiles[1, 10:26, :, 12:20].mean() > tiles[6, 10:26, :, 12:20].mean())


def _read_theme(model: PieceRecognizer, rgb: np.ndarray, flipped: bool) -> Reading:
    cells, scores = model.read(rgb, flipped)
    # A theme with smaller pieces can look like 64 confidently empty squares.
    # Both kings must be present before trusting this theme.
    kings = cells.count("k") == cells.count("K") == 1
    return Reading(cells, min(scores) if kings else 0.0, flipped)


class Reader:
    def __init__(self, path: Path):
        self.path = path
        self.default = PieceRecognizer.calibrate(board_rgb(chess.Board(), 640))
        try:
            self.model = PieceRecognizer.load(path)
        except (ValueError, OSError):
            self.model = self.default

    def remember(self, model: PieceRecognizer):
        self.model = model
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        model.save(tmp)
        tmp.replace(self.path)

    def read(self, rgb: np.ndarray, flipped: bool, *, first=False,
             calibrate=False, practice=False) -> Reading:
        if calibrate:
            learned = PieceRecognizer.calibrate(rgb, flipped)
            return Reading(START, 1.0, flipped, learned)
        model = self.default if practice else self.model
        reading = _read_theme(model, rgb, flipped)
        if model is not self.default and reading.confidence < MIN_CONFIDENCE:
            # Switching to the built-in set must not erase a saved custom theme.
            fallback = _read_theme(self.default, rgb, flipped)
            if fallback.confidence >= MIN_CONFIDENCE:
                reading = fallback
        if first and reading.confidence >= MIN_CONFIDENCE and reading.cells[::-1] == START:
            return Reading(START, reading.confidence, not flipped)
        if first and not practice and reading.confidence < MIN_CONFIDENCE:
            # Unknown art is learnable only from a full starting layout.
            flipped_guess = guess_flipped(rgb)
            try:
                learned = PieceRecognizer.calibrate(rgb, flipped_guess)
            except ValueError:
                pass
            else:
                return Reading(START, 1.0, flipped_guess, learned)
        return reading
