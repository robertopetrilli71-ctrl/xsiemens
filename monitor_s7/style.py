from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QToolButton, QWidget

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
EXAMPLE = ROOT / "esempi" / "Linea di imbottigliamento.yaml"
INK, MUTED, LIME, LINE = "#101418", "#626a70", "#bccc02", "#dfe2dc"
PAPER, SOFT, GREEN = "#f5f6f3", "#f0f3cc", "#256948"

PATHS = {
    "server": "M3 3h18v7H3z M3 14h18v7H3z M6 6.5h2 M6 17.5h2",
    "db": "M3 6c0-5 18-5 18 0s-18 5-18 0z M3 6v12c0 5 18 5 18 0V6 M3 12c0 5 18 5 18 0",
    "network": "M6 3h12v7H6z M12 10v5 M3 21v-6h18v6",
    "plus": "M12 5v14 M5 12h14", "search": "M15.5 15.5l5 5 M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0z",
    "pen": "M4 16L16 4l4 4L8 20l-5 1z M13 7l4 4",
    "check": "M4 12l5 5L20 6", "close": "M5 5l14 14 M19 5L5 19",
    "play": "M6 3l14 9-14 9z", "stop": "M5 5h14v14H5z",
    "down": "M5 9l7 7 7-7",
    "document": "M5 2h10l4 4v16H5z M14 2v6h5 M8 13h8 M8 17h6",
}

@lru_cache(maxsize=80)
def icon(kind, color=INK):
    fill = color if kind in {"play", "stop"} else "none"
    data = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
            f'<path d="{PATHS[kind]}" fill="{fill}" stroke="{color}" stroke-width="1.7" '
            'stroke-linecap="round" stroke-linejoin="round"/></svg>').encode()
    px = QPixmap(48, 48)
    px.fill(Qt.GlobalColor.transparent)
    painter = QPainter(px)
    QSvgRenderer(QByteArray(data)).render(painter)
    painter.end()
    px.setDevicePixelRatio(2)
    return QIcon(px)


def label(text="", name=""):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    if name:
        widget.setObjectName(name)
    return widget


def brand_logo(size: QSize, parent: QWidget):
    widget = QLabel(parent)
    widget.setAccessibleName("Logo Hicks")
    widget.setPixmap(QIcon(str(ASSETS / "xhicks.svg")).pixmap(size, widget.devicePixelRatioF()))
    return widget


def button(text, glyph=None, name=""):
    widget = QPushButton(text)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if name:
        widget.setObjectName(name)
    if glyph:
        widget.setIcon(icon(glyph))
        widget.setIconSize(QSize(16, 16))
    return widget


def tool_button(glyph, help_text, color=INK):
    widget = QToolButton()
    widget.setIcon(icon(glyph, color))
    widget.setIconSize(QSize(15, 15))
    widget.setToolTip(help_text)
    widget.setAccessibleName(help_text)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    return widget


def install_style(app: QApplication):
    app.setStyle("Fusion")
    palette = QPalette()
    roles = QPalette.ColorRole
    for role, value in {
        roles.Window: "#ffffff", roles.WindowText: INK, roles.Base: "#ffffff",
        roles.AlternateBase: PAPER, roles.Text: INK, roles.Button: "#ffffff",
        roles.ButtonText: INK, roles.Highlight: "#e9edc3", roles.HighlightedText: INK,
        roles.PlaceholderText: MUTED, roles.ToolTipBase: INK, roles.ToolTipText: "#ffffff",
        roles.Link: GREEN,
    }.items():
        palette.setColor(role, QColor(value))
    app.setPalette(palette)
    app.setFont(QFont("Segoe UI", 10))
    app.setStyleSheet((ASSETS / "monitor.qss").read_text(encoding="utf-8"))

