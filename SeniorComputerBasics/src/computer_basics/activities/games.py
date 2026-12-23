"""Mouse and keyboard practice: balloons, mouse skills, typing, a practice form, password tiles."""
from __future__ import annotations

import math
import random

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QKeySequence, QPainter, QPen
from PySide6.QtWidgets import (QFormLayout, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMenu,
                               QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget)

from .. import theme
from ..widgets import button, label, set_style
from .base import Activity

PASTELS = ["#f28b82", "#fbbc04", "#a7d676", "#7cc6fe", "#d7aefb", "#fdcfe8", "#ffb570", "#81d4c8"]


# --- 1.3 balloons -----------------------------------------------------------------

class BalloonField(QWidget):
    popped = Signal(int)

    def __init__(self, count: int):
        super().__init__()
        self.count = count
        self.hits = 0
        self.balloons: list[dict] = []
        self.setMinimumSize(640, 380)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._step)

    def begin(self) -> None:
        if not self.balloons:
            rnd = random.Random(7)
            w, h = max(self.width(), 640), max(self.height(), 380)
            for i in range(self.count):
                self.balloons.append({"x": rnd.uniform(70, w - 70), "y": h + 60 + i * (h / self.count),
                                      "r": 58, "v": rnd.uniform(0.7, 1.2), "c": PASTELS[i % len(PASTELS)],
                                      "alive": True})
        self.timer.start(30)

    def end(self) -> None:
        self.timer.stop()

    def _step(self) -> None:
        h = self.height()
        for b in self.balloons:
            if b["alive"]:
                b["y"] -= b["v"]
                if b["y"] < -b["r"] * 2:
                    b["y"] = h + b["r"]
        self.update()

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#eaf5ff"))
        for b in self.balloons:
            if not b["alive"]:
                continue
            c = QPointF(b["x"], b["y"])
            p.setPen(QPen(QColor("#8a9aa9"), 2))
            p.drawLine(c + QPointF(0, b["r"]), c + QPointF(0, b["r"] * 2.2))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(b["c"]))
            p.drawEllipse(c, b["r"] * 0.85, b["r"])
            p.setBrush(QColor(255, 255, 255, 120))
            p.drawEllipse(c + QPointF(-b["r"] * 0.3, -b["r"] * 0.4), b["r"] * 0.18, b["r"] * 0.25)

    def mousePressEvent(self, e) -> None:
        pos = e.position()
        for b in self.balloons:
            if b["alive"] and math.hypot(pos.x() - b["x"], (pos.y() - b["y"]) * 0.85) <= b["r"]:
                b["alive"] = False
                self.hits += 1
                self.popped.emit(self.hits)
                self.update()
                return


class Balloons(Activity):
    def __init__(self, spec, ctx, lesson):
        super().__init__(spec, ctx, lesson)
        n = int(spec.get("count", 8))
        self.intro("Click each balloon to pop it. Take your time.")
        self.score = label(f"Popped: 0 of {n}", name="muted")
        self.lay.addWidget(self.score)
        self.field = BalloonField(n)
        self.field.popped.connect(lambda k: self._popped(k, n))
        self.lay.addWidget(self.field, 1)
        self.fb = self.feedback_label()
        self.lay.addWidget(self.fb)

    def _popped(self, k: int, n: int) -> None:
        self.score.setText(f"Popped: {k} of {n}")
        if k >= n:
            self.show_feedback(self.fb, True, "Well done! You popped every balloon.")
            self.finish()

    def start(self) -> None:
        self.field.begin()

    def stop(self) -> None:
        self.field.end()

    def read_aloud(self) -> str:
        return "Click each balloon to pop it. Take your time."


# --- 1.4 mouse skills ---------------------------------------------------------------

class GiftBox(QLabel):
    opened = Signal()

    def __init__(self):
        super().__init__("🎁")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet("font-size: 90pt; border: 3px dashed transparent; border-radius: 16px;")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFixedSize(220, 200)

    def mousePressEvent(self, _e) -> None:
        self.setFocus()
        self.setStyleSheet(f"font-size: 90pt; border: 3px dashed {theme.BLUE}; border-radius: 16px; background: {theme.BLUE_SOFT};")

    def mouseDoubleClickEvent(self, _e) -> None:
        self.opened.emit()

    def keyPressEvent(self, e) -> None:
        if e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.hasFocus():
            self.opened.emit()


class MenuPhoto(QLabel):
    menu_closed = Signal()

    def __init__(self):
        super().__init__("🌄")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet("font-size: 90pt;")
        self.setFixedSize(220, 200)

    def contextMenuEvent(self, e) -> None:
        menu = QMenu(self)
        menu.addAction("What a lovely view")
        menu.addAction("This is a right-click menu")
        menu.addAction("Press Esc to close it")
        menu.exec(e.globalPos())
        self.menu_closed.emit()


class DragAlbum(QWidget):
    all_placed = Signal()

    def __init__(self):
        super().__init__()
        self.setMinimumSize(640, 300)
        self.photos = [{"rect": QRectF(30, 30 + i * 85, 110, 75), "home": QRectF(30, 30 + i * 85, 110, 75),
                        "c": PASTELS[i * 2], "e": e, "in": False} for i, e in enumerate(["🌻", "🐈", "🏖️"])]
        self.drag = None
        self.off = QPointF()

    def album(self) -> QRectF:
        return QRectF(self.width() - 330, 30, 300, 250)

    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor("#f4f7fb"))
        a = self.album()
        p.setPen(QPen(QColor(theme.BLUE), 3, Qt.PenStyle.DashLine))
        p.setBrush(QColor("#ffffff"))
        p.drawRoundedRect(a, 16, 16)
        p.setPen(QColor(theme.MUTED))
        p.setFont(QFont("Segoe UI", 16))
        p.drawText(a.adjusted(0, 8, 0, 0), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, "Photo album")
        for ph in self.photos:
            p.setPen(QPen(QColor("#ffffff"), 4))
            p.setBrush(QColor(ph["c"]))
            p.drawRoundedRect(ph["rect"], 10, 10)
            p.setFont(QFont("Segoe UI Emoji", 28))
            p.drawText(ph["rect"], Qt.AlignmentFlag.AlignCenter, ph["e"])

    def mousePressEvent(self, e) -> None:
        for ph in reversed(self.photos):
            if not ph["in"] and ph["rect"].contains(e.position()):
                self.drag = ph
                self.off = e.position() - ph["rect"].topLeft()
                return

    def mouseMoveEvent(self, e) -> None:
        if self.drag is not None:
            self.drag["rect"].moveTopLeft(e.position() - self.off)
            self.update()

    def mouseReleaseEvent(self, _e) -> None:
        ph, self.drag = self.drag, None
        if ph is None:
            return
        a = self.album()
        if a.contains(ph["rect"].center()):
            slot = sum(1 for x in self.photos if x["in"])
            ph["in"] = True
            ph["rect"].moveTopLeft(QPointF(a.x() + 20 + (slot % 2) * 140, a.y() + 50 + (slot // 2) * 95))
        else:
            ph["rect"] = QRectF(ph["home"])
        self.update()
        if all(x["in"] for x in self.photos):
            self.all_placed.emit()


class MouseSkills(Activity):
    TASKS = [
        "Open the gift: double-click it. Or click it once, then press Enter.",
        "Right-click the photo to see its menu. Then press Esc to close the menu.",
        "Scroll down to find the cat at the bottom.",
        "Drag the three photos into the album: press, hold, move, then let go.",
    ]

    def __init__(self, spec, ctx, lesson):
        super().__init__(spec, ctx, lesson)
        self.head = label("", name="muted")
        self.task = label("", name="subtitle")
        self.lay.addWidget(self.head)
        self.lay.addWidget(self.task)
        self.stack = QStackedWidget()
        self.lay.addWidget(self.stack, 1)
        self.fb = self.feedback_label()
        self.lay.addWidget(self.fb)
        self.next_btn = button("Next task ›", "primary", self._advance)
        self.next_btn.hide()
        self.lay.addWidget(self.next_btn, 0, Qt.AlignmentFlag.AlignLeft)

        gift = GiftBox()
        gift.opened.connect(lambda: self._task_done("You opened it! 🎉"))
        photo = MenuPhoto()
        photo.menu_closed.connect(lambda: self._task_done("That was a right-click menu."))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        col = QVBoxLayout(inner)
        for i, e in enumerate(["🌷", "🌳", "🏡", "☕", "🍰", "🚲", "🎈", "🌈", "🍎", "🌼"]):
            col.addWidget(label(f"{e}   Keep scrolling…", wrap=False))
        col.addWidget(label("🐈   You found the cat!", name="subtitle"))
        scroll.setWidget(inner)
        scroll.setMinimumHeight(260)
        scroll.verticalScrollBar().valueChanged.connect(self._scrolled)
        self.scroll = scroll
        album = DragAlbum()
        album.all_placed.connect(lambda: self._task_done("All three photos are in the album."))
        for w in (self._centered(gift), self._centered(photo), scroll, album):
            self.stack.addWidget(w)
        self.i = 0
        self._show()

    @staticmethod
    def _centered(w: QWidget) -> QWidget:
        box = QWidget()
        h = QHBoxLayout(box)
        h.addStretch(1)
        h.addWidget(w)
        h.addStretch(1)
        return box

    def _scrolled(self, value: int) -> None:
        bar = self.scroll.verticalScrollBar()
        if self.i == 2 and bar.maximum() > 0 and value >= bar.maximum() - 4:
            self._task_done("You scrolled all the way down.")

    def _show(self) -> None:
        self.head.setText(f"Task {self.i + 1} of {len(self.TASKS)}")
        self.task.setText(self.TASKS[self.i])
        self.stack.setCurrentIndex(self.i)
        self.fb.hide()
        self.next_btn.hide()

    def _task_done(self, msg: str) -> None:
        if self.fb.isVisible():
            return
        last = self.i == len(self.TASKS) - 1
        self.show_feedback(self.fb, True, msg + (" Well done, that's all four!" if last else ""))
        if last:
            self.finish()
        else:
            self.next_btn.show()

    def _advance(self) -> None:
        self.i += 1
        self._show()
        self.say(self.TASKS[self.i])

    def read_aloud(self) -> str:
        return self.TASKS[self.i]


# --- 1.5 typing ------------------------------------------------------------------------

class Typing(Activity):
    def __init__(self, spec, ctx, lesson):
        super().__init__(spec, ctx, lesson)
        self.intro("Four small typing jobs. A tick appears when each one is right.")
        grid = QGridLayout()
        grid.setVerticalSpacing(14)
        self.ticks: list[QLabel] = []
        self.ok = [False] * 4
        rows = [
            ("1. Type your first name, then press Enter.", ""),
            ("2. Fix the mistake so it says: Good morning", "Goood morning"),
            (f"3. Type this email address: rose@example.com   (For @, {ctx.info.at_key}.)", ""),
            ("4. Delete the word rose. Then hold Ctrl and press Z to bring it back.", "My favourite flower is a rose"),
        ]
        self.fields: list[QLineEdit] = []
        for r, (text, pre) in enumerate(rows):
            grid.addWidget(label(text), r * 2, 0, 1, 2)
            f = QLineEdit(pre)
            f.setMinimumWidth(460)
            tick = label("", wrap=False)
            tick.setFixedWidth(60)
            grid.addWidget(f, r * 2 + 1, 0)
            grid.addWidget(tick, r * 2 + 1, 1)
            self.fields.append(f)
            self.ticks.append(tick)
        self.lay.addLayout(grid)
        self.lay.addStretch(1)
        self._rose_gone = False
        self.fields[0].returnPressed.connect(lambda: self._set(0, bool(self.fields[0].text().strip())))
        self.fields[1].textChanged.connect(lambda t: self._set(1, " ".join(t.split()).lower() == "good morning"))
        self.fields[2].textChanged.connect(lambda t: self._set(2, t.strip().lower() == "rose@example.com"))
        self.fields[3].textChanged.connect(self._undo_check)

    def _undo_check(self, t: str) -> None:
        if "rose" not in t.lower():
            self._rose_gone = True
        elif self._rose_gone:
            self._set(3, True)

    def _set(self, i: int, ok: bool) -> None:
        if self.ok[i]:
            return
        self.ok[i] = ok
        self.ticks[i].setText("✅" if ok else "")
        if ok and all(self.ok):
            self.finish()

    def start(self) -> None:
        self.fields[0].setFocus()


# --- 2.9 practice form -----------------------------------------------------------------

class PracticeForm(Activity):
    def __init__(self, spec, ctx, lesson):
        super().__init__(spec, ctx, lesson)
        self.intro("A practice form. Try each key. A tick appears when you've done it.")
        form = QFormLayout()
        form.setVerticalSpacing(12)
        self.name, self.town, self.colour, self.copy = (QLineEdit() for _ in range(4))
        for w in (self.name, self.town, self.colour, self.copy):
            w.setMinimumWidth(380)
            w.installEventFilter(self)
        form.addRow("Name:", self.name)
        form.addRow("Town:", self.town)
        form.addRow("Favourite colour:", self.colour)
        form.addRow("Copy of your name:", self.copy)
        self.lay.addLayout(form)
        menu_btn = button("Open a practice menu", on_click=self._menu)
        self.lay.addWidget(menu_btn, 0, Qt.AlignmentFlag.AlignLeft)
        self.items = [
            "Type your name, then press Tab to jump to Town. Press Tab again for Favourite colour.",
            "Select your name, press Ctrl and C, click in Copy of your name, then press Ctrl and V.",
            "Press Ctrl and Z to undo something you typed.",
            "Open the practice menu, then press Esc to close it.",
        ]
        self.ticks = []
        for t in self.items:
            row = QHBoxLayout()
            tick = label("○", wrap=False)
            tick.setFixedWidth(50)
            row.addWidget(tick)
            row.addWidget(label(t), 1)
            self.lay.addLayout(row)
            self.ticks.append(tick)
        self.ok = [False] * 4
        self._tabs = 0
        self._pasted = False
        self.copy.textChanged.connect(self._copy_check)
        self.lay.addStretch(1)

    def eventFilter(self, obj, ev) -> bool:
        if ev.type() == QEvent.Type.KeyPress:
            if ev.key() == Qt.Key.Key_Tab and obj in (self.name, self.town):
                self._tabs += 1
                if self._tabs >= 2:
                    self._set(0)
            elif ev.matches(QKeySequence.StandardKey.Paste) and obj is self.copy:
                self._pasted = True
                QTimer.singleShot(0, lambda: self._copy_check(self.copy.text()))
            elif ev.matches(QKeySequence.StandardKey.Undo):
                self._set(2)
        return False

    def _copy_check(self, t: str) -> None:
        n = self.name.text().strip()
        if self._pasted and n and t.strip() == n:
            self._set(1)

    def _menu(self) -> None:
        m = QMenu(self)
        m.addAction("Print")
        m.addAction("Save")
        m.addAction("Press Esc to close this menu")
        chosen = m.exec(self.mapToGlobal(self.rect().center()))
        if chosen is None:
            self._set(3)

    def _set(self, i: int) -> None:
        if not self.ok[i]:
            self.ok[i] = True
            self.ticks[i].setText("✅")
            if all(self.ok):
                self.finish()

    def start(self) -> None:
        self.name.setFocus()


# --- 4.5 password tiles -------------------------------------------------------------------

class PasswordBuilder(Activity):
    WORDS = ["Teapot", "Garden", "Blue", "Bicycle", "Moon", "River", "Pickle", "Lantern", "Owl"]

    def __init__(self, spec, ctx, lesson):
        super().__init__(spec, ctx, lesson)
        self.intro("Make a practice password: pick three or four words that don't belong together.")
        grid = QGridLayout()
        self.chosen: list[str] = []
        for i, w in enumerate(self.WORDS):
            b = button(w)
            b.setCheckable(True)
            b.toggled.connect(lambda on, word=w, btn=b: self._toggle(word, on, btn))
            grid.addWidget(b, i // 3, i % 3)
        self.lay.addLayout(grid)
        self.result = label("", name="subtitle")
        self.lay.addWidget(self.result)
        self.fb = self.feedback_label()
        self.lay.addWidget(self.fb)
        self.lay.addStretch(1)

    def _toggle(self, word: str, on: bool, btn: QPushButton) -> None:
        if on and len(self.chosen) >= 4:
            btn.setChecked(False)
            return
        if on:
            self.chosen.append(word)
        elif word in self.chosen:
            self.chosen.remove(word)
        set_style(btn, "good" if on else "")
        self.result.setText("".join(self.chosen))
        if len(self.chosen) >= 3:
            self.show_feedback(self.fb, True, "That's a strong password: easy for you to remember, hard to guess. "
                                              "It's only practice, so it is not saved anywhere.")
            self.finish()
