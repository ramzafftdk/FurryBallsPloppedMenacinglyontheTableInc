"""Shared widgets: big buttons, labels, the rule card, mock screens for scenes."""
from __future__ import annotations

import html
import os
from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QFont, QPainter, QPixmap
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
                               QVBoxLayout, QWidget)

from . import rules, theme
from .content import Context
from .system_info import user_folder


def label(text: str = "", name: str = "", wrap: bool = True, align=None, rich: bool = False) -> QLabel:
    lab = QLabel()
    lab.setTextFormat(Qt.TextFormat.RichText if rich else Qt.TextFormat.PlainText)
    lab.setText(text)
    if name:
        lab.setObjectName(name)
    lab.setWordWrap(wrap)
    if align is not None:
        lab.setAlignment(align)
    lab.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
    return lab


def esc(text: str) -> str:
    return html.escape(text, quote=False)


class WrapButton(QPushButton):
    """A big button whose words wrap onto more lines instead of widening the page."""

    def __init__(self, text: str):
        super().__init__()
        self._lab = QLabel(text)
        self._lab.setWordWrap(True)
        self._lab.setTextFormat(Qt.TextFormat.PlainText)
        self._lab.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._lab.setStyleSheet("background: transparent; border: none; padding: 0;")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(22, 14, 22, 14)
        lay.addWidget(self._lab)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)

    def text(self) -> str:  # noqa: D401 - mirror QPushButton
        return self._lab.text()

    def setText(self, text: str) -> None:
        self._lab.setText(text)

    def sizeHint(self) -> QSize:
        return self.layout().sizeHint()

    def minimumSizeHint(self) -> QSize:
        return QSize(160, self.layout().minimumSize().height())

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, w: int) -> int:
        return self.layout().totalHeightForWidth(w)


WRAPPING = {"choice"}


def button(text: str, name: str = "", on_click=None, min_width: int = 0) -> QPushButton:
    b = WrapButton(text) if name in WRAPPING else QPushButton(text)
    if name:
        b.setObjectName(name)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    if not isinstance(b, WrapButton):
        b.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
    if min_width:
        b.setMinimumWidth(min_width)
    if on_click is not None:
        b.clicked.connect(on_click)
    return b


def set_style(widget: QWidget, name: str) -> None:
    """Change objectName and refresh the stylesheet look."""
    widget.setObjectName(name)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def open_target(target: str) -> None:
    """Open a Settings page (ms-settings:...), an app URI, or a user folder (folder:pictures)."""
    if target.startswith("folder:"):
        name = target.split(":", 1)[1]
        path = user_folder(name)
        path.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
    elif target.startswith("drive:"):
        QDesktopServices.openUrl(QUrl.fromLocalFile(target.split(":", 1)[1]))
    else:
        if os.environ.get("COMPUTER_BASICS_NO_OPEN"):
            return
        os.startfile(target)  # ms-settings:, ms-photos: and similar


def clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.setParent(None)
            w.deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())


# --- mock screens used by scenes ----------------------------------------------

KIND_STYLE = {
    "warning": ("#b3261e", "white", "⚠"),
    "email": ("#ffffff", theme.INK, "✉"),
    "text": ("#ffffff", theme.INK, "💬"),
    "call": ("#1b2733", "white", "📞"),
    "page": ("#ffffff", theme.INK, "🌐"),
    "dialog": ("#f3f3f3", theme.INK, "🪪"),
    "settings": ("#f3f6fb", theme.INK, "⚙"),
    "note": ("#fffbea", theme.INK, "📝"),
}


class MockScreen(QFrame):
    """A pretend email, text, phone call, web page or warning, drawn with widgets."""

    def __init__(self, scene: dict, ctx: Context, compact: bool = False):
        super().__init__()
        kind = scene.get("kind", "note")
        bg, fg, icon = KIND_STYLE.get(kind, KIND_STYLE["note"])
        self.setObjectName("mock")
        self.setStyleSheet(f"QFrame#mock {{ background: {bg}; border: 2px solid {theme.LINE}; border-radius: 16px; }}"
                           f" QFrame#mock QLabel {{ color: {fg}; background: transparent; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 18)
        lay.setSpacing(8)
        fill = ctx.fill
        if kind == "page":
            addr = label(f"🔒  {fill(scene.get('from', ''))}", wrap=False)
            addr.setStyleSheet(f"background: #eef2f6; border-radius: 8px; padding: 6px 12px; color: {theme.MUTED};")
            lay.addWidget(addr)
        elif scene.get("from"):
            prefix = {"email": "From: ", "text": "From: ", "call": "Caller: "}.get(kind, "")
            lay.addWidget(label(f"{icon}  {prefix}{fill(scene['from'])}", name="muted"))
        if scene.get("title"):
            t = label(fill(scene["title"]), name="subtitle")
            if kind == "warning":
                t.setStyleSheet("font-size: 26pt; font-weight: 700; color: white;")
            lay.addWidget(t)
        if scene.get("body"):
            lay.addWidget(label(fill(scene["body"])))
        if compact:
            lay.addStretch(1)


class Photo(QLabel):
    """A round photo (or the first letter of the name when there is no photo)."""

    def __init__(self, path: str, name: str, size: int = 96):
        super().__init__()
        self.setFixedSize(size, size)
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        src = QPixmap(path) if path and Path(path).exists() else QPixmap()
        from PySide6.QtGui import QBrush, QColor, QPainterPath
        clip = QPainterPath()
        clip.addEllipse(QRectF(0, 0, size, size))
        p.setClipPath(clip)
        if not src.isNull():
            src = src.scaled(QSize(size, size), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                             Qt.TransformationMode.SmoothTransformation)
            p.drawPixmap(0, 0, src)
        else:
            p.fillRect(0, 0, size, size, QBrush(QColor(theme.BLUE)))
            p.setPen(QColor("white"))
            f = QFont("Segoe UI", int(size / 2.6))
            f.setBold(True)
            p.setFont(f)
            p.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, (name.strip()[:1] or "?").upper())
        p.end()
        self.setPixmap(pm)


class RuleCard(QFrame):
    """The STOP card, spelled out letter by letter, with the helper's photo and number."""

    def __init__(self, ctx: Context, show_helper: bool = True):
        super().__init__()
        self.setObjectName("rulecard")
        r = rules.STOP
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 22, 28, 22)
        lay.setSpacing(10)
        lay.addWidget(label(ctx.fill(r.short), name="title"))
        for s in r.steps:
            row = QHBoxLayout()
            letter = QLabel(s.letter)
            letter.setFixedWidth(64)
            letter.setAlignment(Qt.AlignmentFlag.AlignCenter)
            letter.setStyleSheet(f"font-size: 30pt; font-weight: 800; color: {theme.RED};")
            row.addWidget(letter, 0, Qt.AlignmentFlag.AlignTop)
            text = label(f"<b>{esc(ctx.fill(s.head))}</b> {esc(ctx.fill(s.rest))}", rich=True)
            row.addWidget(text, 1)
            lay.addLayout(row)
        if show_helper:
            st = ctx.state
            row = QHBoxLayout()
            row.addWidget(Photo(st["helper_photo"], st["helper_name"] or "?", 84))
            call = label(f"<b>{esc(ctx.fill('Call [Helper] first: [phone number]'))}</b><br>"
                         f"{esc(ctx.fill('Nothing is too urgent to wait for [Helper].'))}", rich=True)
            row.addWidget(call, 1)
            lay.addSpacing(6)
            lay.addLayout(row)


class NavKey(QFrame):
    """'How to get around': the buttons on the current screen and what each one does.
    Sits along the bottom of every screen."""

    def __init__(self):
        super().__init__()
        self.setObjectName("navkey")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(28, 8, 28, 8)
        self.text = QLabel()
        self.text.setObjectName("navkeytext")
        self.text.setTextFormat(Qt.TextFormat.RichText)
        self.text.setWordWrap(True)
        lay.addWidget(self.text, 1)
        self.items: list[tuple[str, str]] = []

    def set_items(self, items: list[tuple[str, str]]) -> None:
        self.items = items
        def keep(s: str) -> str:  # each item wraps as one piece, never mid-phrase
            return esc(s).replace(" ", "&nbsp;")
        chips = [f"<span style='background-color:#ffffff; color:{theme.BLUE_DARK}; font-weight:600;'>"
                 f"&nbsp;{keep(chip)}&nbsp;</span>&nbsp;=&nbsp;{keep(meaning)}" for chip, meaning in items]
        self.text.setText("<b>How&nbsp;to&nbsp;get&nbsp;around:</b>&nbsp;&nbsp; " + "&nbsp;&nbsp;&nbsp;&nbsp; ".join(chips))
        self.setVisible(bool(items))

    def plain(self) -> str:
        return "How to get around: " + "   ".join(f"{c} = {m}" for c, m in self.items)


def print_rule_card(printer, ctx: Context) -> None:
    """Draw a one-page rule card in very large print."""
    from PySide6.QtGui import QPageLayout
    p = QPainter(printer)
    page = printer.pageLayout().paintRectPixels(printer.resolution())
    dpi = printer.resolution()
    margin = dpi * 0.4
    x, y = page.x() + margin, page.y() + margin
    w = page.width() - 2 * margin

    def text(s: str, pt: int, bold: bool = False, gap: float = 0.25):
        nonlocal y
        f = QFont("Segoe UI", pt)
        f.setBold(bold)
        p.setFont(f)
        rect = p.boundingRect(QRectF(x, y, w, page.height()), Qt.TextFlag.TextWordWrap, s)
        p.drawText(rect, Qt.TextFlag.TextWordWrap, s)
        y += rect.height() + dpi * gap

    r = rules.STOP
    text(ctx.fill(r.short), 34, True, 0.35)
    for s in r.steps:
        text(f"{s.letter}  —  {ctx.fill(s.line())}", 24, False, 0.2)
    y += dpi * 0.2
    text(ctx.fill("Call [Helper] first: [phone number]"), 28, True, 0.15)
    text(ctx.fill("Nothing is too urgent to wait for [Helper]."), 22)
    text(ctx.fill("If anyone tells you not to tell your family, it is a scam."), 20)
    p.end()
    _ = QPageLayout  # imported for type clarity on some Qt builds
