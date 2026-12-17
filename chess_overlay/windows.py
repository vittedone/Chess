"""Click-through recommendations and per-monitor selection in Qt logical units."""
import ctypes
from math import hypot

import chess
from PySide6.QtCore import QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from .art import square_index
from .screen import Area

FLAGS = Qt.WindowType
FLOATING = FLAGS.FramelessWindowHint | FLAGS.WindowStaysOnTopHint | FLAGS.Tool


def exclude_from_capture(widget: QWidget) -> bool:
    # Without this flag the arrow itself can be mistaken for a moving piece.
    handle = ctypes.c_void_p(int(widget.winId()))
    return bool(ctypes.windll.user32.SetWindowDisplayAffinity(handle, 0x11))


def logical_rect(area: Area):
    for screen in QGuiApplication.screens():
        bounds = screen.geometry()
        ratio = screen.devicePixelRatio()
        dx, dy = area.left - bounds.x(), area.top - bounds.y()
        if 0 <= dx < bounds.width() * ratio and 0 <= dy < bounds.height() * ratio:
            side = round(area.size / ratio)
            return screen, QRect(bounds.x() + round(dx / ratio), bounds.y() + round(dy / ratio),
                                 side, side)
    raise ValueError("Display disconnected. Click Find board again.")


def from_logical(screen, rect: QRect) -> Area:
    ratio = screen.devicePixelRatio()
    origin = screen.geometry().topLeft()
    return Area(origin.x() + round(rect.x() * ratio), origin.y() + round(rect.y() * ratio),
                round(rect.width() * ratio))


def centre(square: int, flipped: bool, side: int) -> QPointF:
    row, col = divmod(square_index(square, flipped), 8)
    return QPointF((col + 0.5) * side / 8, (row + 0.5) * side / 8)


class Arrows(QWidget):
    def __init__(self):
        super().__init__(None, FLOATING | FLAGS.WindowTransparentForInput |
                         FLAGS.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.moves = []
        self.flipped = False

    def display(self, area: Area, flipped: bool, moves: list[chess.Move]) -> bool:
        if not moves:
            self.hide()
            return True
        screen, rect = logical_rect(area)
        self.setScreen(screen)
        self.setGeometry(rect)
        self.moves, self.flipped = moves, flipped
        self.show()
        if not exclude_from_capture(self):
            self.hide()
            return False
        self.update()
        return True

    def paintEvent(self, _event):
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            unit = self.width() / 8
            for i in reversed(range(len(self.moves))):
                move = self.moves[i]
                a = centre(move.from_square, self.flipped, self.width())
                b = centre(move.to_square, self.flipped, self.width())
                direction = (b - a) / hypot(b.x() - a.x(), b.y() - a.y())
                normal = QPointF(-direction.y(), direction.x())
                scale = unit * (1 if i == 0 else 0.77)
                base = b - direction * (0.39 * scale)
                radius = normal * (0.084 * scale)
                wings = normal * (0.23 * scale)
                polygon = QPolygonF([a + radius, base + radius, base + wings,
                                     b, base - wings, base - radius, a - radius])
                color = QColor(("#25e699", "#56b5ff", "#ffcb5b")[i])
                color.setAlpha(222 if not i else 174)
                painter.setPen(QPen(QColor(13, 30, 43, 175), max(1.0, unit * 0.025)))
                painter.setBrush(color)
                painter.drawPolygon(polygon)
                painter.drawEllipse(a, scale * 0.115, scale * 0.115)


class Selector(QWidget):
    picked = Signal(object)
    cancelled = Signal()

    def __init__(self, screen):
        super().__init__(None, FLOATING)
        self.setScreen(screen)
        self.setGeometry(screen.geometry())
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.origin = None
        self.box = QRect()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.cancelled.emit()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            self.cancelled.emit()
        else:
            self.origin = event.position().toPoint()
            self.activateWindow()

    def mouseMoveEvent(self, event):
        if self.origin is None:
            return
        pos = event.position().toPoint()
        x0, y0 = self.origin.x(), self.origin.y()
        dx, dy = pos.x() - x0, pos.y() - y0
        side = min(max(abs(dx), abs(dy)), self.width() - x0 if dx >= 0 else x0,
                   self.height() - y0 if dy >= 0 else y0)
        self.box = QRect(x0 - (side if dx < 0 else 0), y0 - (side if dy < 0 else 0), side, side)
        self.update()

    def mouseReleaseEvent(self, event):
        if self.origin is None:
            return
        self.mouseMoveEvent(event)
        area = from_logical(self.screen(), self.box)
        if area.size >= 128:
            self.picked.emit(area)
        else:
            self.cancelled.emit()

    def paintEvent(self, _event):
        with QPainter(self) as painter:
            painter.fillRect(self.rect(), QColor(3, 10, 18, 105))
            if self.box.width() > 0:
                painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
                painter.fillRect(self.box, QColor(0, 0, 0, 1))
                painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
                painter.setPen(QPen(QColor("#42edab"), 2))
                painter.drawRect(self.box)
                painter.setPen(QPen(QColor(255, 255, 255, 110), 1))
                for i in range(1, 8):
                    step = round(self.box.width() * i / 8)
                    x, y = self.box.x() + step, self.box.y() + step
                    painter.drawLine(x, self.box.top(), x, self.box.bottom())
                    painter.drawLine(self.box.left(), y, self.box.right(), y)
            else:
                bar = QRectF(self.width() / 2 - 252, 32, 504, 48)
                painter.fillRect(bar, QColor("#172535"))
                painter.setPen(QColor("white"))
                painter.drawText(bar, Qt.AlignmentFlag.AlignCenter,
                                 "Drag from corner to corner, excluding the border    •    Esc to cancel")
