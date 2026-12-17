"""Controller. Only the GUI thread mutates the selected area and game history."""
from concurrent.futures import ThreadPoolExecutor
from time import monotonic

import chess
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox

from .art import cells_from_board
from .engine import Analyst, LOCAL
from .panel import Panel
from .position import PositionTracker
from .practice import Practice
from .reader import MIN_CONFIDENCE, Reader, Reading, START
from .screen import Area, capture, locate
from .windows import Arrows, Selector, exclude_from_capture, logical_rect


class Overlay(Panel):
    def __init__(self):
        super().__init__()
        self.reader = Reader(LOCAL / "theme.npz")
        self.tracker = PositionTracker()
        self.engine = Analyst()
        self.layer = Arrows()
        self.vision_pool = ThreadPoolExecutor(1, thread_name_prefix="capture")
        self.engine_pool = ThreadPoolExecutor(1, thread_name_prefix="analysis")
        self.vision_job = self.engine_job = None
        self.area = self.pending = self.cells = self.current = None
        self.moves_now = []
        self.selectors = []
        self.practice = None
        self.training = self.paused = self.flipped = False
        self.next_read = 0
        self.mode = "scan"
        self.timer = QTimer(self, interval=40)
        self.timer.timeout.connect(self.tick)
        self.timer.start()
        self.find.clicked.connect(self.search)
        self.select.clicked.connect(self.select_area)
        self.demo.clicked.connect(self.open_practice)
        self.flip.clicked.connect(self.rotate)
        self.white.clicked.connect(lambda: self.synchronise(chess.WHITE))
        self.black.clicked.connect(lambda: self.synchronise(chess.BLACK))
        self.pause.clicked.connect(self.toggle_pause)
        self.learn.clicked.connect(self.calibrate)
        self.fen.clicked.connect(self.set_fen)
        self.speed.currentIndexChanged.connect(self.analyse)
        self.arrows.currentIndexChanged.connect(self.draw)
        self.controls()

    def controls(self):
        active = self.area is not None
        self.pause.setEnabled(active)
        self.pause.setText("Resume" if self.paused else "Pause")
        self.pause.setToolTip("Resume screen capture and analysis" if self.paused else
                              "Pause screen capture and hide the arrows")
        self.learn.setEnabled(active and not self.paused and not self.training)
        self.white.setEnabled(self.cells is not None and not self.paused)
        self.black.setEnabled(self.cells is not None and not self.paused)
        self.fen.setEnabled(not self.training and not self.paused)
        self.flip.setEnabled(not self.paused)
        self.footer.setText(f"Stockfish 19    •    {self.area.size} × {self.area.size} px"
                            if active else "Stockfish 19    •    Local analysis")

    def invalidate(self):
        self.layer.hide()
        if self.engine_job is not None:
            self.engine_job.cancel()
            self.engine_job = None
        self.moves_now = []
        self.current = None
        self.clear_moves()
        self.mark_turn(None)

    def suspend(self):
        # A detached future is never consumed, even if its native call finishes later.
        if self.vision_job is not None:
            self.vision_job.cancel()
            self.vision_job = None
        self.invalidate()
        self.cells = self.pending = None
        self.show_board(None, self.flipped)
        self.controls()

    def detach(self):
        self.area = None
        self.paused = self.training = False
        self.tracker.reset()
        self.suspend()

    def search(self):
        self.detach()
        self.message("Looking for a board on all monitors…")
        self.mode = "locate"
        self.vision_job = self.vision_pool.submit(locate)

    def select_area(self):
        self.suspend()
        self.hide()
        for screen in QApplication.screens():
            selector = Selector(screen)
            self.selectors.append(selector)
            selector.picked.connect(self.selection_done)
            selector.cancelled.connect(self.selection_done)
            selector.show()
        self.selectors[0].activateWindow()

    def selection_done(self, area=None):
        for window in self.selectors:
            window.hide()
            window.deleteLater()
        self.selectors.clear()
        self.show()
        if area is not None:
            self.detach()
            self.attach(area)
        elif self.area is not None and not self.paused:
            self.attach(self.area, self.training, first=False)
        else:
            self.message("Selection canceled.")

    def attach(self, area: Area, training=False, first=True):
        self.area = area
        self.training = training
        self.paused = False
        self.suspend()
        self.mode = "first" if first else "scan"
        self.next_read = monotonic() + 0.16
        self.message("Reading the pieces on the board…")
        self.move_aside()

    def move_aside(self):
        try:
            screen, rect = logical_rect(self.area)
        except ValueError as exc:
            self.detach()
            self.message(str(exc), "warn")
            return
        available = screen.availableGeometry()
        frame = self.frameGeometry()
        if not frame.intersects(rect):
            return
        top = max(available.y(), min(frame.y(), available.bottom() - frame.height()))
        if available.right() - rect.right() > frame.width() + 12:
            self.move(rect.right() + 12, top)
        elif rect.left() - available.left() > frame.width() + 12:
            self.move(rect.left() - frame.width() - 12, top)
        else:
            for other in QApplication.screens():
                if other != screen:
                    self.move(other.availableGeometry().topLeft())
                    break

    def toggle_pause(self):
        if self.paused:
            area = self.practice.view.area() if self.training else self.area
            self.attach(area, self.training, first=False)
        else:
            self.paused = True
            self.suspend()
            self.message("Screen capture is paused.")

    def calibrate(self):
        self.suspend()
        self.mode = "learn"
        self.next_read = monotonic() + 0.12
        self.message("Learning the pieces from the starting position…")

    def rotate(self):
        self.flipped = not self.flipped
        if self.training:
            self.practice.view.flipped = self.flipped
            self.practice.view.update()
        if self.area is not None:
            self.attach(self.area, self.training, first=False)
        else:
            self.show_board(self.cells, self.flipped)

    def open_practice(self):
        self.detach()
        if self.practice is None:
            bounds = self.screen().availableGeometry()
            side = max(352, min(672, bounds.height() - 178, bounds.width() - 454)) // 8 * 8
            self.practice = Practice(side)
            self.practice.closed.connect(self.close_practice)
            self.practice.relocated.connect(self.practice_moved)
            self.practice.restarted.connect(self.practice_reset)
            x = max(bounds.x(), bounds.center().x() - (self.practice.width() + self.width()) // 2)
            y = max(bounds.y(), bounds.center().y() - self.practice.height() // 2 - 18)
            self.practice.move(x, y)
            self.move(x + self.practice.width() + 26, y)
        self.practice.view.flipped = self.flipped
        self.practice.view.update()
        self.practice.showNormal()
        self.practice.raise_()
        self.practice.activateWindow()
        self.training = True
        self.practice_reset()

    def practice_reset(self):
        if self.training:
            # Undo and restart explicitly restore the history. Subsequent moves
            # still have to be observed and verified from screen pixels.
            self.tracker.board = self.practice.view.board.copy()
            if not self.paused:
                self.attach(self.practice.view.area(), training=True, first=False)

    def practice_moved(self):
        if self.training and not self.paused:
            if self.practice.isMinimized():
                self.suspend()
                self.message("Restore the practice board to continue.")
            elif self.area != self.practice.view.area() or self.cells is None:
                self.attach(self.practice.view.area(), training=True, first=False)

    def close_practice(self):
        if self.training:
            self.detach()
            self.message("Practice finished. You can now select a board on your screen.")
        self.practice.deleteLater()
        self.practice = None

    def set_fen(self):
        initial = self.current.fen(en_passant="fen") if self.current else ""
        dialog = QInputDialog(self)
        dialog.setWindowTitle("Set position from FEN")
        dialog.setLabelText("Enter a FEN with the side to move, castling rights and en passant target.")
        dialog.setTextValue(initial)
        dialog.resize(540, 130)
        dialog.setOkButtonText("Apply")
        dialog.setCancelButtonText("Cancel")
        # A modal dialog may partially cover the board. Do not feed it to vision.
        running = self.timer.isActive()
        self.timer.stop()
        try:
            accepted = dialog.exec()
        finally:
            if running:
                self.timer.start()
        if not accepted:
            return
        tracker = PositionTracker()
        try:
            board = tracker.set_fen(dialog.textValue().strip())
            placement = cells_from_board(board)
            if self.area and self.cells != placement:
                raise ValueError("The FEN does not match the board. Check the pieces and orientation.")
        except ValueError as exc:
            QMessageBox.warning(self, "Check the FEN", str(exc))
            return
        if self.area is None:
            self.suspend()
        self.tracker = tracker
        self.cells = self.pending = placement
        self.show_board(self.cells, self.flipped)
        self.controls()
        self.synchronise()

    def tick(self):
        if self.paused or self.selectors:
            return
        if self.training and self.practice.isMinimized():
            return
        if self.vision_job is not None and self.vision_job.done():
            job, mode = self.vision_job, self.mode
            self.vision_job = None
            self.mode = "scan"
            try:
                result = job.result()
                if mode == "locate":
                    self.attach(result)
                else:
                    self.accept_frame(result)
            except ValueError as exc:
                self.suspend()
                if mode == "learn":
                    self.paused = True
                    self.controls()
                self.message(str(exc), "warn")
            except Exception as exc:
                self.detach()
                self.message(f"Screen capture failed. {exc}", "warn")
        if self.engine_job is not None and self.engine_job.done():
            job = self.engine_job
            self.engine_job = None
            try:
                self.moves_now = job.result()
                if not self.moves_now:
                    raise RuntimeError("No moves found. Try a longer analysis time.")
                self.show_moves(self.moves_now, self.current.turn)
                side = "White" if self.current.turn else "Black"
                self.message(f"{side} to move. Stockfish recommends {self.moves_now[0].coordinates}.", "good")
                self.draw()
            except Exception as exc:
                self.message(f"Analysis failed. {exc}", "warn")
        if self.area and not self.paused and self.vision_job is None and monotonic() >= self.next_read:
            self.next_read = monotonic() + 0.20
            self.vision_job = self.vision_pool.submit(
                self.scan, self.area, self.flipped, self.mode, self.training)

    def scan(self, area, flipped, mode, training):
        return self.reader.read(capture(area), flipped, first=mode == "first",
                                calibrate=mode == "learn", practice=training)

    def accept_frame(self, reading: Reading):
        if reading.learned is not None:
            self.reader.remember(reading.learned)
            self.tracker.reset()
        if self.flipped != reading.flipped:
            self.flipped = reading.flipped
            self.show_board(None, self.flipped)
        if reading.confidence < MIN_CONFIDENCE or reading.cells == "." * 64:
            if self.cells is not None or self.pending is not None:
                self.suspend()
            self.message("Some pieces are unclear. Check the board edges or calibrate the pieces.", "warn")
            return
        # Reject animation frames and immediately remove recommendations for a
        # previous position. Two matching reads are needed before new analysis.
        if reading.cells != self.pending:
            self.suspend()
            self.pending = reading.cells
            self.message("Checking the position…")
        elif reading.cells != self.cells:
            self.cells = reading.cells
            self.show_board(self.cells, self.flipped)
            self.controls()
            if self.cells == START and self.tracker.board and self.tracker.board.board_fen() != chess.STARTING_BOARD_FEN:
                self.tracker.reset()
            self.synchronise()

    def synchronise(self, turn=None):
        self.invalidate()
        try:
            self.current = self.tracker.update(self.cells, turn)
        except ValueError as exc:
            self.message(str(exc), "warn")
            return
        self.mark_turn(self.current.turn)
        self.analyse()

    def analyse(self):
        if self.current is None:
            return
        if self.engine_job is not None:
            self.engine_job.cancel()
        self.layer.hide()
        self.moves_now = []
        self.clear_moves()
        if self.current.is_game_over():
            if self.current.is_checkmate():
                winner = "Black" if self.current.turn else "White"
                self.message(f"Checkmate. {winner} wins.", "good")
            else:
                self.message("Stalemate." if self.current.is_stalemate() else "Draw.", "good")
            return
        self.message("Stockfish is analyzing the position…")
        self.engine_job = self.engine_pool.submit(
            self.engine.analyse, self.current.copy(), self.speed.currentData())

    def draw(self):
        if self.area is None:
            return
        moves = [item.move for item in self.moves_now[:self.arrows.currentData()]]
        if not self.layer.display(self.area, self.flipped, moves):
            self.message("Windows can’t exclude arrows from capture. See the moves in the panel.", "warn")

    def showEvent(self, _event):
        exclude_from_capture(self)

    def closeEvent(self, event):
        self.timer.stop()
        self.suspend()
        self.layer.close()
        if self.practice is not None:
            self.practice.close()
        self.vision_pool.shutdown(wait=False, cancel_futures=True)
        self.engine_pool.submit(self.engine.close)
        self.engine_pool.shutdown(wait=False)
        event.accept()
