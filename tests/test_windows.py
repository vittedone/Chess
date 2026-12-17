"""Exercise display transforms and capture without opening windows or reading the desktop."""
import unittest
from unittest.mock import Mock, call, patch

import chess
import cv2
import numpy as np
from PySide6.QtCore import QPoint, QPointF, QRect, QSize

from chess_overlay import screen, windows
from chess_overlay.art import board_rgb
from chess_overlay.practice import BoardView
from chess_overlay.screen import Area


def _display(bounds, scale):
    display = Mock()
    display.geometry.return_value = bounds
    display.devicePixelRatio.return_value = scale
    return display


class GeometryTests(unittest.TestCase):
    def setUp(self):
        primary = _display(QRect(0, 0, 1920, 1080), 1.0)
        # A 1920×1080 display at 150%, to the left and above the primary.
        self.secondary = _display(QRect(-1920, -180, 1280, 720), 1.5)
        app = self.enterContext(patch.object(windows, "QGuiApplication"))
        app.screens.return_value = [primary, self.secondary]

    def test_arrow_centres(self):
        for square, white, black in (
            (chess.A8, (40, 40), (600, 600)),
            (chess.E2, (360, 520), (280, 120)),
            (chess.E4, (360, 360), (280, 280)),
            (chess.H1, (600, 600), (40, 40)),
        ):
            self.assertEqual(windows.centre(square, False, 640), QPointF(*white))
            self.assertEqual(windows.centre(square, True, 640), QPointF(*black))
        for square in chess.SQUARES:
            normal = windows.centre(square, False, 513)
            flipped = windows.centre(square, True, 513)
            self.assertEqual(normal + flipped, QPointF(513, 513))

    def test_local_selection_to_physical_capture_to_global_overlay(self):
        # The physical board starts beyond the logical width of the monitor.
        local = QRect(1000, 100, 240, 240)
        area = windows.from_logical(self.secondary, local)
        self.assertEqual(area, Area(-420, -30, 360))
        monitor, rect = windows.logical_rect(area)
        self.assertIs(monitor, self.secondary)
        self.assertEqual(rect, QRect(-920, -80, 240, 240))
        tip = windows.centre(chess.E4, False, rect.width())
        local_origin = rect.topLeft() - monitor.geometry().topLeft()
        physical_tip = (local_origin.toPointF() + tip) * 1.5
        physical_tip += monitor.geometry().topLeft()
        self.assertEqual(physical_tip, QPointF(-217.5, 172.5))

    def test_practice_board_origin_counted_once(self):
        view = Mock()
        view.screen.return_value = self.secondary
        view.mapToGlobal.return_value = QPoint(-1720, -100)
        view.size.return_value = QSize(512, 512)
        self.assertEqual(BoardView.area(view), Area(-1620, -60, 768))

    def test_unavailable_screen(self):
        with self.assertRaises(ValueError):
            windows.logical_rect(Area(-3000, 0, 480))

    def test_hide_arrows_when_capture_exclusion_fails(self):
        widget = Mock()
        with patch.object(windows, "exclude_from_capture", return_value=False):
            visible = windows.Arrows.display(
                widget, Area(-1620, -60, 768), False, [chess.Move.from_uci("e2e4")]
            )
        self.assertFalse(visible)
        widget.hide.assert_called_once_with()


class CaptureTests(unittest.TestCase):
    def setUp(self):
        factory = self.enterContext(patch.object(screen.mss, "mss"))
        self.desktop = factory.return_value.__enter__.return_value

    def test_grab_selected_rectangle_only_and_convert_bgra_to_rgb(self):
        frame = np.full((2, 2, 4), (19, 51, 237, 0), dtype=np.uint8)
        self.desktop.grab.return_value = frame
        rgb = screen.capture(Area(-15, 23, 2))
        self.desktop.grab.assert_called_once_with((-15, 23, -13, 25))
        np.testing.assert_array_equal(rgb, np.full((2, 2, 3), (237, 51, 19), np.uint8))

    def test_locate_largest_board_across_monitors(self):
        primary = dict(left=0, top=0, width=320, height=240)
        secondary = dict(left=-420, top=-120, width=420, height=360)
        self.desktop.monitors = [dict(), primary, secondary]
        first = np.zeros((240, 320, 3), np.uint8)
        second = np.zeros((360, 420, 3), np.uint8)
        first[40:200, 40:200] = board_rgb(chess.Board(), 160)
        second[16:336, 60:380] = board_rgb(chess.Board(), 320)
        self.desktop.grab.side_effect = [
            cv2.cvtColor(image, cv2.COLOR_RGB2BGRA) for image in (first, second)
        ]
        self.assertEqual(screen.locate(), Area(-360, -104, 320))
        self.assertEqual(self.desktop.grab.call_args_list, [call(primary), call(secondary)])

    def test_no_boards(self):
        self.desktop.monitors = [dict(), dict(left=0, top=0, width=320, height=240)]
        self.desktop.grab.return_value = np.zeros((240, 320, 4), np.uint8)
        with self.assertRaises(ValueError):
            screen.locate()
