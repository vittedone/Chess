"""Rendering shared by the practice board, default templates and preview."""
from functools import lru_cache

import chess
import chess.svg
import numpy as np
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer


def square_index(square: int, flipped: bool) -> int:
    """Map between a python-chess square and a row-major screen index (involutive)."""
    return square ^ (7 if flipped else 56)


def cells_from_board(board: chess.Board) -> str:
    pieces = board.piece_map()
    return "".join(pieces[i ^ 56].symbol() if i ^ 56 in pieces else "." for i in range(64))


@lru_cache(maxsize=48)
def piece_image(symbol: str, side: int) -> QImage:
    svg = chess.svg.piece(chess.Piece.from_symbol(symbol))
    image = QImage(side, side, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    with QPainter(image) as painter:
        QSvgRenderer(svg.encode()).render(painter, QRectF(0, 0, side, side))
    return image


def board_image(cells: str, side: int, flipped: bool = False,
                highlights: tuple[int, ...] = ()) -> QImage:
    image = QImage(side, side, QImage.Format.Format_RGB888)
    with QPainter(image) as painter:
        for i, symbol in enumerate(cells[::-1] if flipped else cells):
            row, col = divmod(i, 8)
            x, y = round(col * side / 8), round(row * side / 8)
            w, h = round((col + 1) * side / 8) - x, round((row + 1) * side / 8) - y
            colors = ("#f0d9b5", "#b58863")
            if square_index(i, flipped) in highlights:
                colors = ("#f6ef9e", "#c5bf68")
            painter.fillRect(x, y, w, h, QColor(colors[(row + col) % 2]))
            if symbol != ".":
                painter.drawImage(x, y, piece_image(symbol, min(w, h)))
    return image


def board_rgb(board: chess.Board, side: int, flipped: bool = False) -> np.ndarray:
    image = board_image(cells_from_board(board), side, flipped)
    return np.frombuffer(image.constBits(), dtype=np.uint8).reshape(
        side, image.bytesPerLine())[:, :side * 3].reshape(side, side, 3).copy()
