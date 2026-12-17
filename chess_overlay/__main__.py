"""Start the Windows desktop overlay."""
import os
import sys
import traceback

os.environ["OPENBLAS_NUM_THREADS"] = "1"

from PySide6.QtWidgets import QApplication, QMessageBox


def report(error_type, error, tb):
    traceback.print_exception(error_type, error, tb)
    QMessageBox.critical(None, "Шахматный оверлей", f"Ошибка приложения. {error}")


def main():
    app = QApplication(sys.argv)
    sys.excepthook = report
    from .controller import Overlay
    from .panel import STYLE

    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    panel = Overlay()
    panel.show()
    screen = panel.screen().availableGeometry()
    panel.move(screen.right() - panel.width() - 42, screen.top() + 56)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
