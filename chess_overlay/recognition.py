"""Learn a 2-D chess set from its starting position and classify screen crops."""

from __future__ import annotations

from pathlib import Path
from zipfile import BadZipFile

import cv2
import numpy as np


_START = "rnbqkbnrpppppppp" + "." * 32 + "PPPPPPPPRNBQKBNR"
# One example on each square colour where possible. Central pawns avoid rank labels.
_INDICES = [*range(8), 11, 12, 51, 52, *range(56, 64)]
_SYMBOLS = "".join(_START[i] for i in _INDICES)
_VERSION = 2
_SIZE = 40
_PAD = 3
_SIDE = _SIZE - 2 * _PAD
_Y, _X = np.ogrid[:_SIZE, :_SIZE]
_DX = np.minimum(_X, _SIZE - 1 - _X)
_DY = np.minimum(_Y, _SIZE - 1 - _Y)
# Exclude square boundaries and the corners where files and ranks are printed.
_MASK = (_DX >= _PAD) & (_DY >= _PAD) & (_DX + _DY >= 14)
_AREA = float(_MASK.sum())
_RIM = ((_DX >= 3) & (_DX <= 5) & (_DY >= 10)) | (
    (_Y >= 3) & (_Y <= 5) & (_DX >= 10)
)


def _max_channel(rgb: np.ndarray) -> np.ndarray:
    return np.maximum(rgb[..., 0], np.maximum(rgb[..., 1], rgb[..., 2]))


def _features(rgb: np.ndarray, flipped: bool) -> tuple[np.ndarray, np.ndarray]:
    if (
        not isinstance(rgb, np.ndarray)
        or rgb.dtype != np.uint8
        or rgb.ndim != 3
        or rgb.shape[2] != 3
        or min(rgb.shape[:2]) < 128
        or abs(rgb.shape[0] - rgb.shape[1]) > 0.05 * rgb.shape[0]
    ):
        raise ValueError("Use a square RGB image of the board, at least 128 × 128 pixels.")
    method = cv2.INTER_AREA if rgb.shape[0] >= 8 * _SIZE else cv2.INTER_LINEAR
    image = cv2.resize(rgb, (8 * _SIZE, 8 * _SIZE), interpolation=method)

    def split(array: np.ndarray) -> np.ndarray:
        cells = array.reshape(8, _SIZE, 8, _SIZE, 3).swapaxes(1, 2)
        cells = cells.reshape(64, _SIZE, _SIZE, 3)
        # A flipped board reverses the order of the squares, not the artwork.
        return cells[::-1] if flipped else cells

    # Local contrast survives a last-move highlight or a change of square colour.
    # Keep separate dark/light ink channels to tell solid silhouettes apart.
    gradient = cv2.morphologyEx(image, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8))
    edges = _max_channel(split(gradient)).astype(np.float32)
    edges = np.clip((edges - 12) / 90, 0, 1) * _MASK
    activity = edges.sum(axis=(1, 2))
    # Avoid mistaking uniformly noisy squares for intricately drawn pieces.
    edges -= _MASK * (activity[:, None, None] / _AREA)
    cells = split(image).astype(np.float32)
    background = np.median(cells[:, _RIM], axis=1)[:, None, None, :]
    delta = _max_channel(np.abs(cells - background))
    ink = 0.8 * np.clip((delta - 10) / 45, 0, 1) * _MASK
    gray = (cells[..., 0] + cells[..., 1] + cells[..., 2]) / 3
    light = np.clip((gray - 60) / 140, 0, 1)
    features = np.stack((edges, ink * light, ink * (1 - light)), axis=-1)
    return features, activity


class PieceRecognizer:
    """A model for one piece theme. All returned lists run from a8 to h1."""

    def __init__(self, templates: np.ndarray, empty: float, occupied: float):
        self._templates = templates
        flat = templates.reshape(len(_SYMBOLS), -1)
        self._unit = flat / np.maximum(np.linalg.norm(flat, axis=1, keepdims=True), 1e-6)
        self._empty = empty
        self._occupied = occupied

    @classmethod
    def calibrate(cls, rgb: np.ndarray, flipped: bool = False) -> PieceRecognizer:
        """Learn templates from a complete, unobstructed standard starting board."""
        features, activity = _features(rgb, flipped)
        empty = float(activity[16:48].max())
        occupied = float(min(activity[:16].min(), activity[48:].min()))
        if occupied < 30 or empty > 0.5 * occupied:
            raise ValueError(
                "Starting position not detected. Reset the pieces and select "
                "the board without its border."
            )
        templates = features[_INDICES, _PAD:-_PAD, _PAD:-_PAD].copy()
        model = cls(templates, empty, occupied)
        pieces, confidence = model._classify(features, activity)
        if pieces != _START or min(confidence) < 0.65:
            raise ValueError(
                "Could not tell the pieces apart. Enlarge the board and hide any hints."
            )
        return model

    def _scores(self, cells: np.ndarray) -> np.ndarray:
        # Normalized cross-correlation with +/-3 px tolerance. A single matrix
        # product per offset evaluates every occupied square against every piece.
        scores = np.zeros((len(cells), len(_SYMBOLS)), np.float32)
        for y in range(2 * _PAD + 1):
            for x in range(2 * _PAD + 1):
                samples = cells[:, y:y + _SIDE, x:x + _SIDE].reshape(len(cells), -1)
                norms = np.sqrt(np.einsum("ij,ij->i", samples, samples))
                similarity = (samples @ self._unit.T) / np.maximum(norms[:, None], 1e-6)
                np.maximum(scores, similarity, out=scores)
        return scores

    def _classify(
        self, features: np.ndarray, activity: np.ndarray
    ) -> tuple[str, list[float]]:
        presence = (activity - self._empty) / (self._occupied - self._empty)
        indices = np.flatnonzero(presence >= 0.5)
        pieces = ["."] * 64
        confidence = (1 - 2 * np.clip(presence, 0, 0.5) ** 2).tolist()
        if not len(indices):
            return "".join(pieces), confidence
        for i, row in zip(indices, self._scores(features[indices])):
            scores = {}
            for symbol, score in zip(_SYMBOLS, row):
                scores[symbol] = max(scores.get(symbol, 0.0), float(score))
            first, second = sorted(scores, key=scores.get, reverse=True)[:2]
            best = scores[first]
            # A close runner-up limits confidence, even for a plausible silhouette.
            margin = best - scores[second]
            pieces[i] = first
            certainty = 0.5 + 3 * margin + 0.4 * (best - 0.8)
            confidence[i] = min(1.0, best, float(presence[i]), certainty)
        return "".join(pieces), confidence

    def read(self, rgb: np.ndarray, flipped: bool = False) -> tuple[str, list[float]]:
        """Return 64 FEN symbols ('.' for empty) and corresponding confidence scores."""
        return self._classify(*_features(rgb, flipped))

    def save(self, path: Path) -> None:
        """Save only the learned features and empty/occupied reference levels."""
        with Path(path).open("wb") as stream:
            np.savez_compressed(
                stream, version=_VERSION, templates=self._templates,
                levels=[self._empty, self._occupied],
            )

    @classmethod
    def load(cls, path: Path) -> PieceRecognizer:
        """Read a saved theme without allowing Python object deserialization."""
        with Path(path).open("rb") as stream:
            try:
                with np.load(stream, allow_pickle=False) as data:
                    if data["version"].item() != _VERSION:
                        raise ValueError
                    templates = data["templates"]
                    empty, occupied = map(float, data["levels"])
                if (
                    templates.shape != (len(_INDICES), _SIDE, _SIDE, 3)
                    or templates.dtype != np.float32
                    or not (-1 <= templates.min() <= templates.max() <= 1)
                    or not (30 <= occupied <= _AREA and 0 <= empty <= 0.5 * occupied)
                ):
                    raise ValueError
                return cls(templates, empty, occupied)
            except (BadZipFile, EOFError, KeyError, TypeError, ValueError) as error:
                raise ValueError("Could not load the saved pieces. Calibrate again.") from error
