"""Compact Russian-language controls for the desktop assistant."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QPushButton, QVBoxLayout, QWidget)

from .art import board_image, piece_image
from .reader import START

STYLE = """
QWidget { background: #111a24; color: #eef4fa; font-family: "Segoe UI"; font-size: 13px; }
QLabel { background: transparent; }
QLabel#heading { font-size: 18px; font-weight: 650; }
QLabel#kicker { color: #93a6b9; font-size: 11px; font-weight: 650; letter-spacing: 1px; }
QLabel#sub { color: #a4b7ca; font-size: 12px; }
QFrame#card { background: #1b2938; border: 1px solid #2b3b4b; border-radius: 12px; }
QFrame#line { background: #2b3948; max-height: 1px; }
QPushButton, QComboBox, QLineEdit {
    background: #202f40; border: 1px solid #354658; border-radius: 7px;
    font-weight: 550; min-height: 30px; padding: 1px 9px;
}
QPushButton:hover, QComboBox:hover { background: #2b4056; border-color: #52718e; }
QPushButton:pressed { background: #344f65; }
QPushButton:disabled { color: #748497; background: #182431; border-color: #263545; }
QPushButton#primary { color: #0c3028; background: #65e5b4; border: 1px solid #65e5b4; }
QPushButton#primary:hover { background: #95f2cf; }
QPushButton#primary:pressed { background: #46c599; }
QPushButton#side { background: #193b36; color: #87edcb; border: 1px solid #429e82; }
QComboBox { padding-right: 9px; }
QComboBox QAbstractItemView { background: #203042; selection-background-color: #34516a; }
QToolTip { color: #f0f7ff; background: #192735; border: 1px solid #34495c; padding: 5px; }
"""


def label(text, name):
    item = QLabel(text)
    item.setObjectName(name)
    return item


def button(text, tip=""):
    item = QPushButton(text)
    item.setCursor(Qt.CursorShape.PointingHandCursor)
    item.setToolTip(tip)
    return item


def row(*items):
    layout = QHBoxLayout()
    layout.setSpacing(8)
    for item in items:
        if item is None:
            layout.addStretch()
        else:
            layout.addWidget(item)
    return layout


class Panel(QWidget):
    def __init__(self):
        super().__init__(None, Qt.WindowType.WindowStaysOnTopHint |
                         Qt.WindowType.WindowMinimizeButtonHint | Qt.WindowType.WindowCloseButtonHint)
        self.setWindowTitle("Шахматный оверлей")
        icon = QPixmap.fromImage(piece_image("N", 64))
        self.setWindowIcon(QIcon(icon))
        self.setFixedWidth(376)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(17, 15, 17, 16)
        layout.setSpacing(10)
        knight = QLabel()
        knight.setPixmap(icon.scaled(32, 32, Qt.AspectRatioMode.KeepAspectRatio,
                                     Qt.TransformationMode.SmoothTransformation))
        self.pause = button("Пауза", "Остановить захват экрана и убрать стрелки")
        self.pause.setEnabled(False)
        layout.addLayout(row(knight, label("Анализ позиции", "heading"), None, self.pause))
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        self.status.setFixedSize(342, 43)
        layout.addWidget(self.status)
        self.message("Откройте 2D-доску и запустите поиск или попробуйте тренировку.")
        self.find = button("Найти доску", "Искать на всех мониторах")
        self.find.setObjectName("primary")
        self.select = button("Выделить", "Выделить квадрат вручную")
        self.demo = button("Тренировка", "Локальная доска для игры за обе стороны")
        layout.addLayout(row(self.find, self.select, self.demo))
        card = QFrame()
        card.setObjectName("card")
        body = QGridLayout(card)
        body.setContentsMargins(11, 12, 11, 10)
        body.setHorizontalSpacing(8)
        body.setVerticalSpacing(4)
        self.preview = QLabel()
        self.preview.setFixedSize(128, 128)
        self.preview.setToolTip("Так программа видит расстановку фигур")
        body.addWidget(self.preview, 0, 0, 4, 1)
        self.caption = label("ЛУЧШИЕ ХОДЫ", "kicker")
        body.addWidget(self.caption, 0, 1, 1, 2)
        self.moves = []
        self.scores = []
        for i, color in enumerate(("#65e5b4", "#76c5ff", "#ffcb5b")):
            move, score = QLabel(), QLabel()
            move.setStyleSheet(f"font-size: {18 if i == 0 else 15}px; font-weight: 600; color: {color}")
            score.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            score.setFixedWidth(60)
            score.setStyleSheet("font-size: 14px; font-weight: 600")
            body.addWidget(move, i + 1, 1)
            body.addWidget(score, i + 1, 2)
            self.moves.append(move)
            self.scores.append(score)
        body.setColumnStretch(1, 1)
        self.detail = label("", "sub")
        self.detail.setToolTip("Плюс означает преимущество ходящей стороны. М означает мат.")
        body.addWidget(self.detail, 4, 0, 1, 3)
        layout.addWidget(card)
        self.clear_moves()
        self.white = button("Белых", "Синхронизировать позицию. Сейчас ход белых.")
        self.black = button("Чёрных", "Синхронизировать позицию. Сейчас ход чёрных.")
        self.flip = button("Белые снизу  ↕", "Повернуть распознавание на 180°")
        self.show_board(None, False)
        layout.addLayout(row(QLabel("Ход"), self.white, self.black, None, self.flip))
        self.learn = button("Запомнить фигуры на старте",
                            "Поставьте все фигуры на исходные поля, выберите ориентацию и нажмите")
        self.learn.setEnabled(False)
        self.fen = button("FEN", "Указать точную позицию, рокировки и взятие на проходе")
        layout.addLayout(row(self.learn, self.fen))
        line = QFrame()
        line.setObjectName("line")
        layout.addWidget(line)
        self.speed = QComboBox()
        self.speed.setFixedWidth(77)
        for value, seconds in (("0,3 с", 0.3), ("1 с", 1.0), ("3 с", 3.0)):
            self.speed.addItem(value, seconds)
        self.speed.setCurrentIndex(1)
        self.arrows = QComboBox()
        self.arrows.setFixedWidth(101)
        for name, count in (("Лучшая", 1), ("Все три", 3), ("Скрыть", 0)):
            self.arrows.addItem(name, count)
        layout.addLayout(row(QLabel("Анализ"), self.speed, None, QLabel("Стрелки"), self.arrows))
        self.footer = label("Stockfish 19    •    Локальный анализ", "sub")
        layout.addWidget(self.footer)
        self.mark_turn(None)
        self.setFixedHeight(self.sizeHint().height())

    def message(self, text: str, kind="normal"):
        color = {"good": "#6ce9ba", "warn": "#ffce85"}.get(kind, "#c2d0df")
        self.status.setStyleSheet(f"color: {color}; font-size: 13px")
        self.status.setText(text)
        self.status.setToolTip(text)

    def mark_turn(self, turn):
        for widget, color in ((self.white, True), (self.black, False)):
            widget.setObjectName("side" if turn == color else "")
            widget.style().unpolish(widget)
            widget.style().polish(widget)

    def show_board(self, cells, flipped):
        image = board_image(cells or START, 256, flipped)
        pixmap = QPixmap.fromImage(image).scaled(128, 128, Qt.AspectRatioMode.KeepAspectRatio,
                                                  Qt.TransformationMode.SmoothTransformation)
        self.preview.setPixmap(pixmap)
        self.preview.setEnabled(cells is not None)
        self.flip.setText("Чёрные снизу  ↕" if flipped else "Белые снизу  ↕")

    def clear_moves(self):
        for move, score in zip(self.moves, self.scores):
            move.setText("—")
            move.setToolTip("")
            score.clear()
        self.detail.setText("Оценка даётся со стороны того, кто ходит.")

    def show_moves(self, suggestions, turn):
        self.clear_moves()
        for i, item in enumerate(suggestions[:3]):
            self.moves[i].setText(item.coordinates)
            self.moves[i].setToolTip(item.san)
            self.scores[i].setText(item.score)
        side = "белых" if turn else "чёрных"
        best = suggestions[0]
        self.detail.setText(f"{best.san}   •   Оценка за {side}   •   Глубина {best.depth}")
