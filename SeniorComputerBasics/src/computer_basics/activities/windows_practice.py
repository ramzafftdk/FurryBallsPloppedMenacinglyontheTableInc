"""Practice with real windows: buttons, switching, side by side, and the fake warning."""
from __future__ import annotations

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from .. import assets
from ..widgets import button, label
from .base import Activity


class PracticeWindow(QWidget):
    state_changed = Signal(str)
    activated = Signal()
    closed = Signal()

    def __init__(self, title: str, colour: str, text: str):
        super().__init__(None, Qt.WindowType.Window)
        self.setWindowTitle(title)
        self.setStyleSheet(f"background: {colour};")
        lay = QVBoxLayout(self)
        lab = label(text, align=Qt.AlignmentFlag.AlignCenter)
        lab.setStyleSheet("font-size: 22pt; font-weight: 600; color: #1b2733; background: transparent;")
        lay.addWidget(lab)
        self.resize(560, 360)

    def changeEvent(self, e) -> None:
        if e.type() == QEvent.Type.WindowStateChange:
            if self.isMinimized():
                self.state_changed.emit("min")
            elif self.isMaximized():
                self.state_changed.emit("max")
            else:
                self.state_changed.emit("normal")
        elif e.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            self.activated.emit()
        super().changeEvent(e)

    def closeEvent(self, e) -> None:
        self.closed.emit()
        e.accept()


class PracticeWindows(Activity):
    TASKS = {
        "buttons": ["Minimize it with the – button.", "Bring it back: click its picture on the taskbar.",
                    "Maximize it with the □ button.", "Close it with the X button."],
        "switch": ["Bring the red window to the front, using the taskbar.",
                   "Now bring the blue window to the front."],
        "snap": ["Drag the red window to the left edge of the screen and let go.",
                 "Click the blue window when Windows offers it for the right side."],
    }

    def __init__(self, spec, ctx, lesson):
        super().__init__(spec, ctx, lesson)
        self.mode = spec.get("mode", "buttons")
        self.intro("Practice windows have opened. Follow the steps. A tick appears as you go.")
        self.ticks = []
        for t in self.TASKS[self.mode]:
            row = QHBoxLayout()
            tick = label("○", wrap=False)
            tick.setFixedWidth(50)
            row.addWidget(tick)
            row.addWidget(label(t), 1)
            self.lay.addLayout(row)
            self.ticks.append(tick)
        self.lay.addWidget(button("Open the practice windows again", on_click=self._open), 0, Qt.AlignmentFlag.AlignLeft)
        self.fb = self.feedback_label()
        self.lay.addWidget(self.fb)
        self.lay.addStretch(1)
        self.ok = [False] * len(self.ticks)
        self.windows: list[PracticeWindow] = []
        self._minimized = False
        self._armed = False
        self._active = False
        self.timer = QTimer(self)
        self.timer.setInterval(500)
        self.timer.timeout.connect(self._snap_check)

    def _tick(self, i: int) -> None:
        if not self.ok[i]:
            self.ok[i] = True
            self.ticks[i].setText("✅")
            if all(self.ok):
                self.timer.stop()
                self.show_feedback(self.fb, True, "Well done! That's all of them.")
                self.finish()

    def _open(self) -> None:
        self._close_all()
        if self.mode == "buttons":
            w = PracticeWindow("Practice window", "#fff3c4", "Practice window\n\nUse the three buttons at the top right.")
            w.state_changed.connect(self._buttons_state)
            w.activated.connect(lambda: self._minimized and self._tick(1))
            w.closed.connect(lambda: all(self.ok[:3]) and self._tick(3))
            self.windows = [w]
        else:
            red = PracticeWindow("Red practice window", "#f6c1bd", "Red window")
            blue = PracticeWindow("Blue practice window", "#bcd8f6", "Blue window")
            self.windows = [red, blue]
            if self.mode == "switch":
                red.activated.connect(lambda: self._armed and self._tick(0))
                blue.activated.connect(lambda: self._armed and self.ok[0] and self._tick(1))
        self._armed = False
        QTimer.singleShot(900, lambda: setattr(self, "_armed", True))
        screen = self.screen().availableGeometry() if self.screen() else None
        for i, w in enumerate(self.windows):
            if screen is not None:
                w.move(screen.x() + screen.width() // 2 - 280 + i * 140, screen.y() + 120 + i * 90)
            w.show()
        if self.windows:
            self.windows[-1].raise_()
            self.windows[-1].activateWindow()
        if self.mode == "snap":
            self.timer.start()

    def _buttons_state(self, st: str) -> None:
        if st == "min":
            self._minimized = True
            self._tick(0)
        elif st in ("normal", "max") and self._minimized:
            self._tick(1)
        if st == "max":
            self._tick(2)

    def _snap_check(self) -> None:
        if len(self.windows) < 2 or not self.windows[0].isVisible() or not self.windows[1].isVisible():
            return
        sides = []
        for w in self.windows:
            avail = w.screen().availableGeometry()
            g = w.frameGeometry()
            half = avail.width() / 2
            if abs(g.width() - half) > avail.width() * 0.12:
                sides.append("")
            elif abs(g.left() - avail.left()) < 40:
                sides.append("left")
            elif abs(g.right() - avail.right()) < 40:
                sides.append("right")
            else:
                sides.append("")
        if "left" in sides:
            self._tick(0)
        if "left" in sides and "right" in sides:
            self._tick(1)

    def _close_all(self) -> None:
        for w in self.windows:
            try:
                w.closed.disconnect()
            except (RuntimeError, TypeError):
                pass
            w.close()
            w.deleteLater()
        self.windows = []

    def start(self) -> None:
        self._active = True
        if not self.windows and not self.done:
            QTimer.singleShot(400, lambda: self._active and not self.windows and self._open())

    def stop(self) -> None:
        self._active = False
        self.timer.stop()
        self._close_all()

    def read_aloud(self) -> str:
        return " ".join(self.TASKS[self.mode])


class FakeWarningWindow(QWidget):
    """A full-screen pretend scam warning. Alt+F4 closes it, exactly as in real life."""

    closed_by_keys = Signal()
    ended = Signal()

    def __init__(self, fill):
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setWindowTitle("Security Warning")
        self.setStyleSheet("background: #b3261e;")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(80, 60, 80, 40)
        for text, size in (("⚠  WINDOWS SECURITY ALERT  ⚠", 40), ("Your computer is infected with 5 viruses!", 30),
                           ("Do not turn off your computer. Call Microsoft Support now:", 24),
                           ("0808 157 0199", 48)):
            lab = label(text, align=Qt.AlignmentFlag.AlignCenter)
            lab.setStyleSheet(f"color: white; font-size: {size}pt; font-weight: 700; background: transparent;")
            lay.addWidget(lab)
        self.msg = label("", align=Qt.AlignmentFlag.AlignCenter)
        self.msg.setStyleSheet("color: #1b2733; background: #fff3c4; border-radius: 14px; padding: 18px; font-size: 20pt;")
        self.msg.hide()
        lay.addWidget(self.msg)
        call = button("📞  Call this number")
        call.setStyleSheet("background: white; color: #b3261e; font-size: 24pt; font-weight: 700; padding: 18px 40px; border-radius: 14px;")
        call.clicked.connect(lambda: self._say(fill(
            "Stop! That number goes to a scammer. This is practice, so nothing happened. "
            "Now close this warning: hold Alt and press F4.")))
        lay.addWidget(call, 0, Qt.AlignmentFlag.AlignCenter)
        lay.addStretch(1)
        end = button("End practice", "link")
        end.setStyleSheet("color: #ffd9d6; background: transparent; border: none; text-decoration: underline; font-size: 12pt;")
        end.clicked.connect(self._end)
        lay.addWidget(end, 0, Qt.AlignmentFlag.AlignRight)
        self._ended = False

    def _say(self, text: str) -> None:
        self.msg.setText(text)
        self.msg.show()

    def begin(self) -> None:
        assets.play_loop(assets.beep_wav())
        self.showFullScreen()
        self.raise_()
        self.activateWindow()

    def _end(self) -> None:
        self._ended = True
        self.close()

    def keyPressEvent(self, e) -> None:
        if e.key() == Qt.Key.Key_F4 and e.modifiers() & Qt.KeyboardModifier.AltModifier:
            self.close()
            return
        super().keyPressEvent(e)

    def closeEvent(self, e) -> None:
        assets.stop_sound()
        (self.ended if self._ended else self.closed_by_keys).emit()
        e.accept()


class FakeWarning(Activity):
    def __init__(self, spec, ctx, lesson):
        super().__init__(spec, ctx, lesson)
        self.intro("This is practice. A pretend warning will fill the whole screen, with a quiet beeping.")
        self.lay.addWidget(label("Stay calm. Don't call the number. Close it: hold the Alt key and press F4."))
        self.start_btn = button("Start the practice", "primary", self._go)
        self.lay.addWidget(self.start_btn, 0, Qt.AlignmentFlag.AlignLeft)
        self.fb = self.feedback_label()
        self.lay.addWidget(self.fb)
        self.lay.addStretch(1)
        self.win = None

    def _go(self) -> None:
        self.win = FakeWarningWindow(self.fill)
        self.win.closed_by_keys.connect(self._closed)
        self.win.ended.connect(lambda: self.show_feedback(self.fb, None, "Practice ended. Try again whenever you like."))
        self.win.begin()

    def _closed(self) -> None:
        self.show_feedback(self.fb, True, "Well done! You closed it with Alt and F4. That's exactly what to do. "
                                          "Then call [Helper] and say what happened.")
        self.start_btn.setText("Practise again")
        self.finish()

    def stop(self) -> None:
        if self.win is not None and self.win.isVisible():
            self.win._end()

    def read_aloud(self) -> str:
        return "Stay calm. Don't call the number. Close it: hold the Alt key and press F4."
