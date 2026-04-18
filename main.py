# main.py - Application Entry Point
import sys
import os
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPalette, QColor, QFont
from ui.main_window import MainWindow


def setup_dark_theme(app: QApplication):
    """Apply premium dark palette."""
    palette = QPalette()

    bg      = QColor(10,  12,  18)
    bg2     = QColor(13,  17,  23)
    bg3     = QColor(22,  27,  34)
    text    = QColor(226, 232, 240)
    text_d  = QColor(139, 148, 158)
    accent  = QColor(59,  130, 246)
    accent2 = QColor(96,  165, 250)

    palette.setColor(QPalette.ColorRole.Window,          bg)
    palette.setColor(QPalette.ColorRole.WindowText,      text)
    palette.setColor(QPalette.ColorRole.Base,            bg2)
    palette.setColor(QPalette.ColorRole.AlternateBase,   bg3)
    palette.setColor(QPalette.ColorRole.ToolTipBase,     QColor(22, 27, 34))
    palette.setColor(QPalette.ColorRole.ToolTipText,     text)
    palette.setColor(QPalette.ColorRole.Text,            text)
    palette.setColor(QPalette.ColorRole.Button,          bg3)
    palette.setColor(QPalette.ColorRole.ButtonText,      text)
    palette.setColor(QPalette.ColorRole.BrightText,      QColor(239, 68, 68))
    palette.setColor(QPalette.ColorRole.Link,            accent)
    palette.setColor(QPalette.ColorRole.LinkVisited,     accent2)
    palette.setColor(QPalette.ColorRole.Highlight,       accent)
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(255, 255, 255))

    # Disabled
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText, text_d)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text,       text_d)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, text_d)

    app.setPalette(palette)


def main():
    # High-DPI
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QApplication(sys.argv)
    app.setApplicationName("CapPro")
    app.setApplicationDisplayName("CapPro — Professional Video Editor")
    app.setOrganizationName("CapPro")

    # Default font
    font = QFont("Inter", 10)
    font.setStyleHint(QFont.StyleHint.SansSerif)
    app.setFont(font)

    setup_dark_theme(app)

    # Global stylesheet (from ui/styles.qss relative to script location)
    qss_path = os.path.join(os.path.dirname(__file__), 'ui', 'styles.qss')
    try:
        with open(qss_path, 'r') as f:
            app.setStyleSheet(f.read())
    except FileNotFoundError:
        print(f"[warn] stylesheet not found at {qss_path}")

    window = MainWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == '__main__':
    main()