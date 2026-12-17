"""A small local practice board for testing through real screen capture."""
import chess
from PySide6.QtCore import QEvent, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QHBoxLayout, QInputDialog, QLabel, QPushButton,
                               QVBoxLayout, QWidget)

from .art import board_image, cells_from_board, square_index
from .windows import from_logical


class BoardView(QWidget):
    changed = Signal()

    def __init__(self, side: int):
        super().__init__()
        self.setFixedSize(side, side)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.board = chess.Board()
        self.flipped = False
        self.selected = None

    def area(self):
        screen = self.screen()
        point = self.mapToGlobal(QPoint()) - screen.geometry().topLeft()
        return from_logical(screen, QRect(point, self.size()))

    def paintEvent(self, _event):
        ratio = self.devicePixelRatioF()
        size = round(self.width() * ratio)
        last = self.board.peek() if self.board.move_stack else None
        highlights = (last.from_square, last.to_square) if last else ()
        image = board_image(cells_from_board(self.board), size, self.flipped, highlights)
        image.setDevicePixelRatio(ratio)
        with QPainter(self) as painter:
            painter.drawImage(0, 0, image)
            if self.selected is not None:
                row, col = divmod(square_index(self.selected, self.flipped), 8)
                unit = self.width() // 8
                painter.setPen(QPen(QColor("#00765b"), 4))
                painter.drawRect(col * unit + 2, row * unit + 2, unit - 4, unit - 4)

    def mousePressEvent(self, event):
        unit = self.width() // 8
        pos = event.position().toPoint()
        index = (pos.y() // unit) * 8 + pos.x() // unit
        target = square_index(index, self.flipped)
        moves = [m for m in self.board.legal_moves
                 if m.from_square == self.selected and m.to_square == target]
        if moves and not self.board.is_game_over():
            move = moves[0]
            if len(moves) > 1:
                names = {5: "Ферзь", 4: "Ладья", 3: "Слон", 2: "Конь"}
                options = [names[m.promotion] for m in moves]
                name, ok = QInputDialog.getItem(self, "Превращение", "Фигура", options, 0, False)
                if not ok:
                    return
                move = moves[options.index(name)]
            self.board.push(move)
            self.selected = None
            self.changed.emit()
        elif self.board.color_at(target) == self.board.turn and self.selected != target:
            self.selected = target
        else:
            self.selected = None
        self.update()


class Practice(QWidget):
    relocated = Signal()
    closed = Signal()
    restarted = Signal()

    def __init__(self, side: int):
        super().__init__(None, Qt.WindowType.WindowStaysOnTopHint)
        self.setWindowTitle("Тренировочная доска")
        self.view = BoardView(side)
        self.status = QLabel()
        self.undo = QPushButton("Отменить ход")
        self.undo.clicked.connect(self.take_back)
        start = QPushButton("Сначала")
        start.clicked.connect(self.restart)
        controls = QHBoxLayout()
        controls.addWidget(self.status, 1)
        controls.addWidget(self.undo)
        controls.addWidget(start)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.addWidget(self.view)
        layout.addLayout(controls)
        self.view.changed.connect(self.refresh)
        self.refresh()
        self.setFixedSize(self.sizeHint())
        self.moving = QTimer(self, interval=180, singleShot=True)
        self.moving.timeout.connect(self.relocated)

    def moveEvent(self, _event):
        if hasattr(self, "moving"):
            self.moving.start()

    def changeEvent(self, event):
        if event.type() == QEvent.Type.WindowStateChange and hasattr(self, "moving"):
            self.moving.start()

    def closeEvent(self, _event):
        self.moving.stop()
        self.closed.emit()

    def refresh(self):
        board = self.view.board
        self.undo.setEnabled(bool(board.move_stack))
        status = "Ход белых" if board.turn else "Ход чёрных"
        if board.is_game_over():
            status = "Мат" if board.is_checkmate() else "Ничья"
        self.status.setText(status)
        self.view.update()

    def take_back(self):
        if self.view.board.move_stack:
            self.view.board.pop()
            self.view.selected = None
            self.refresh()
            self.restarted.emit()

    def restart(self):
        self.view.board.reset()
        self.view.selected = None
        self.refresh()
        self.restarted.emit()
