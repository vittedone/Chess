"""Locate axis-aligned 8×8 boards in RGB screen captures."""

import cv2
import numpy as np


_MIN_SIDE = 128


def _grid_lines(rgb: np.ndarray, vertical: bool) -> np.ndarray:
    """Measure straight edges at every pixel boundary, ignoring short text strokes."""
    if vertical:
        delta = cv2.absdiff(rgb[:, 3:], rgb[:, :-3])
        axis, shape = 0, (8, 3)
    else:
        delta = cv2.absdiff(rgb[3:], rgb[:-3])
        axis, shape = 1, (3, 8)
    # Take differences before combining channels so equal-luminance tiles work too.
    strength = cv2.transform(delta, np.full((1, 3), 1 / 3, np.float32))
    # A true color boundary persists for all three comparisons across the edge.
    # Thin lines on a solid background (e.g. spreadsheets) do not.
    straight = cv2.erode(strength, np.ones(shape, np.uint8))
    straight = cv2.dilate(straight, np.ones((8, 1) if vertical else (1, 8), np.uint8))
    profile = cv2.reduce(np.minimum(straight, 48), axis, cv2.REDUCE_SUM, dtype=cv2.CV_32F)
    profile = profile.ravel() / 48
    # Subtract the local baseline when there is wallpaper or a picture behind the board.
    return np.pad(np.maximum(profile - cv2.blur(profile, (1, 15)).ravel(), 0), (2, 1))


def _grids(lines: np.ndarray, max_side: int) -> np.ndarray:
    """Return center, side, and evidence for seven evenly spaced interior edges."""
    nearby = cv2.dilate(lines, np.ones((5, 1), np.uint8)).ravel()
    peaks = np.flatnonzero((lines == nearby) & (lines >= 8))
    # Cap the search in busy windows such as spreadsheets.
    if len(peaks) > 160:
        peaks = np.sort(peaks[np.argsort(lines[peaks])[-160:]])
    i, j = np.triu_indices(len(peaks), 1)
    first, last = peaks[i], peaks[j]
    cell = (last - first) / 6
    valid = (
        (cell * 8 >= _MIN_SIDE - 2)
        & (cell * 8 <= max_side + 2)
        & (first - cell >= -2)
        & (last + cell <= len(lines) + 2)
    )
    first, last, cell = first[valid], last[valid], cell[valid]
    samples = np.rint(first[:, None] + cell[:, None] * np.arange(7)).astype(int)
    weights = nearby[samples]
    # Allow one obscured edge and limit the effect of long unrelated UI rules.
    keep = (weights >= 0.4 * cell[:, None]).sum(axis=1) >= 6
    score = np.minimum(weights, 6 * cell[:, None]).mean(axis=1) / np.sqrt(cell)
    candidates = np.column_stack(((last + first) / 2, cell * 8, score))[keep]
    return candidates[np.argsort(candidates[:, 2])[-256:]]


def _checker_scores(rgb: np.ndarray, boxes: np.ndarray) -> np.ndarray:
    """Check alternating colors at tile corners, away from the pieces."""
    index = np.arange(16)
    offsets = (index // 2 + np.where(index % 2, 0.89, 0.11)) / 8
    delta = (boxes[:, 2, None] * offsets).astype(int)
    xs = boxes[:, 0, None] + delta
    ys = boxes[:, 1, None] + delta
    pixels = rgb[ys[:, :, None], xs[:, None, :]]
    odd = ((index[:, None] // 2 + index // 2) % 2).astype(bool)
    a = np.median(pixels[:, ~odd], axis=1).astype(np.float32)
    b = np.median(pixels[:, odd], axis=1).astype(np.float32)
    contrast = np.max(np.abs(a - b), axis=1)
    expected = np.where(odd[:, :, None], b[:, None, None], a[:, None, None])
    error = np.max(np.abs(pixels - expected), axis=-1)
    tolerance = np.minimum(0.45 * contrast, 0.2 * contrast + 12)
    matches = (error <= tolerance[:, None, None]).reshape(-1, 8, 2, 8, 2)
    tiles = matches.mean(axis=(2, 4))
    support = tiles.mean(axis=(1, 2))
    # A grid shifted by one tile may still have 7/8 matching rows.
    weakest = np.minimum(tiles.mean(axis=1), tiles.mean(axis=2)).min(axis=1)
    good = (contrast >= 12) & (support >= 0.72) & (weakest >= 0.18)
    return np.where(good, 0.8 * support + 0.2 * weakest, 0)


def find_boards(rgb: np.ndarray) -> list[tuple[int, int, int]]:
    """Find boards of at least 128 px, best first. Return (left, top, side) in pixels."""
    height, width = rgb.shape[:2]
    limit = min(height, width)
    if limit < _MIN_SIDE:
        return []
    x = _grids(_grid_lines(rgb, True), limit)
    y = _grids(_grid_lines(rgb, False), limit)
    i, j = np.nonzero(np.abs(x[:, 1, None] - y[:, 1]) <= 3)
    if not len(i):
        return []
    rank = np.argsort(x[i, 2] * y[j, 2])[-512:]
    col, row = x[i[rank]], y[j[rank]]
    size = np.rint((col[:, 1] + row[:, 1]) / 2).clip(_MIN_SIDE, limit)
    left = np.rint(col[:, 0] - size / 2).clip(0, width - size)
    top = np.rint(row[:, 0] - size / 2).clip(0, height - size)
    boxes = np.column_stack((left, top, size)).astype(int)
    scores = _checker_scores(rgb, boxes)
    found = []
    for k in np.argsort(scores * (col[:, 2] * row[:, 2]) ** 0.3)[::-1]:
        if not scores[k]:
            continue
        x0, y0, side = map(int, boxes[k])
        if any(abs(x0 - px) < side / 2 and abs(y0 - py) < side / 2 for px, py, _ in found):
            continue
        found.append((x0, y0, side))
    return found
