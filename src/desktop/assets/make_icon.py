"""Rebuild offner.ico / offner_icon.png from offner_icon.svg.

Usage (from src/desktop):  python assets/make_icon.py
Requires PySide6 (QtSvg) and Pillow.
"""
from pathlib import Path
import io

from PIL import Image
from PySide6.QtCore import QBuffer, QIODevice, QRectF, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

HERE = Path(__file__).resolve().parent
SIZES = [16, 20, 24, 32, 40, 48, 64, 128, 256]


def render(renderer, size):
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return Image.open(io.BytesIO(bytes(buffer.data()))).convert("RGBA")


def main():
    app = QGuiApplication.instance() or QGuiApplication([])
    renderer = QSvgRenderer(str(HERE / "offner_icon.svg"))
    if not renderer.isValid():
        raise SystemExit("offner_icon.svg could not be parsed")
    images = [render(renderer, size) for size in SIZES]
    render(renderer, 512).save(HERE / "offner_icon.png")
    images[-1].save(HERE / "offner.ico", sizes=[(s, s) for s in SIZES], append_images=images[:-1])
    print("wrote", HERE / "offner.ico", "and", HERE / "offner_icon.png")
    del app


if __name__ == "__main__":
    main()
