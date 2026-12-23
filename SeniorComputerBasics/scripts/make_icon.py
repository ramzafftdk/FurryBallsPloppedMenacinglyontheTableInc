"""Draw the app icon (a blue shield with a tick) as icon.png and icon.ico."""
import sys
from pathlib import Path

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPen

OUT = Path(__file__).resolve().parents[1] / "src" / "computer_basics" / "content"


def draw(size: int) -> QImage:
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = size / 256
    shield = QPainterPath()
    shield.moveTo(128 * s, 16 * s)
    shield.lineTo(224 * s, 52 * s)
    shield.cubicTo(224 * s, 150 * s, 190 * s, 210 * s, 128 * s, 242 * s)
    shield.cubicTo(66 * s, 210 * s, 32 * s, 150 * s, 32 * s, 52 * s)
    shield.closeSubpath()
    p.fillPath(shield, QColor("#1f5fa8"))
    pen = QPen(QColor("white"), 26 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.drawPolyline([QPointF(84 * s, 128 * s), QPointF(116 * s, 162 * s), QPointF(176 * s, 96 * s)])
    p.end()
    return img


if __name__ == "__main__":
    app = QGuiApplication(sys.argv)
    draw(256).save(str(OUT / "icon.png"))
    print("ico:", draw(256).save(str(OUT / "icon.ico"), "ICO"))
