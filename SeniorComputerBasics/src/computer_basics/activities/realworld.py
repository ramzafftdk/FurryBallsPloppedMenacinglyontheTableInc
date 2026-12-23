"""Practice on the real computer, only where it is harmless."""
from __future__ import annotations

import os
import shutil
import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QCheckBox, QHBoxLayout

from .. import assets
from ..system_info import (lock_workstation, newest_file_since, process_running,
                           removable_drives, user_folder)
from ..widgets import RuleCard, button, label, open_target, print_rule_card
from .base import Activity


def _buttons_row(act: Activity, specs: list[dict]) -> QHBoxLayout:
    row = QHBoxLayout()
    for b in specs:
        row.addWidget(button(act.fill(b["label"]), on_click=lambda _=False, t=b["open"]: open_target(t)))
    row.addStretch(1)
    return row


class RealTask(Activity):
    """Numbered steps to do on the real computer, an "I did it" button, and,
    where the app can see it, a friendly message when it notices the result."""

    def __init__(self, spec, ctx, lesson):
        super().__init__(spec, ctx, lesson)
        self.intro("Try it on your computer. Take your time.")
        for i, t in enumerate(spec.get("tasks", []), 1):
            self.lay.addWidget(label(f"{i}.  {self.fill(t)}"))
        if spec.get("show") == "screens":
            n = ctx.info.screens
            self.lay.addWidget(label(f"This computer has {n} screen{'s' if n != 1 else ''} connected right now.", name="info"))
        if spec.get("buttons"):
            self.lay.addLayout(_buttons_row(self, spec["buttons"]))
        self.status = self.feedback_label()
        self.lay.addWidget(self.status)
        self.did = button("✔  I did it", "primary", self._did)
        self.lay.addWidget(self.did, 0, Qt.AlignmentFlag.AlignLeft)
        self.lay.addStretch(1)
        self.timer = QTimer(self)
        self.timer.setInterval(1500)
        self.timer.timeout.connect(self._poll)
        self._seen = False
        self._since = 0.0

    def start(self) -> None:
        assets.prepare(self.spec.get("prepare", []))
        self._since = time.time() - 2
        if self.spec.get("detect") and not self.done:
            self.timer.start()

    def stop(self) -> None:
        self.timer.stop()

    def _did(self) -> None:
        self.show_feedback(self.status, True, "Well done!")
        self.timer.stop()
        self.finish()

    def _poll(self) -> None:
        d = self.spec["detect"]
        if "process" in d:
            running = process_running(d["process"])
            if running and not self._seen:
                self._seen = True
                self.show_feedback(self.status, None, d["message"])
            elif self._seen and not running:
                self.timer.stop()
                self.show_feedback(self.status, True, "And now it's closed. Perfect!")
                self.finish()
        elif "file" in d:
            folder, _, pattern = d["file"].partition("/")
            base = user_folder(folder)
            sub, _, glob = pattern.rpartition("/")
            if list((base / sub).glob(glob)) if (base / sub).is_dir() else []:
                self.timer.stop()
                self.show_feedback(self.status, True, d["message"])
                self.finish()
        elif d.get("screenshot"):
            if newest_file_since(user_folder("screenshots"), self._since, "*.png"):
                self.timer.stop()
                self.show_feedback(self.status, True, d["message"])
                self.finish()

    def read_aloud(self) -> str:
        return " ".join(self.spec.get("tasks", []))


class LockPractice(Activity):
    """Lock the computer and sign back in, only if the helper allowed it."""

    def __init__(self, spec, ctx, lesson):
        super().__init__(spec, ctx, lesson)
        if not ctx.state["allow_lock"]:
            self.intro("[Helper] will show you this one, together.")
            self.lay.addWidget(label("Locking is safe, but you'll need your PIN to get back in, so we practise it with [Helper] beside you."
                                     .replace("[Helper]", ctx.state.helper)))
            self.lay.addStretch(1)
            self.finish()
            return
        self.intro("Let's lock the computer, then sign back in with your PIN.")
        self.lay.addWidget(label("When you press the button, the screen changes to the lock screen. "
                                 "Click, type your PIN, and press Enter. This app will be waiting for you."))
        row = QHBoxLayout()
        row.addWidget(button("🔒  Lock the computer now", "primary", self._lock))
        row.addWidget(button("I'll press Windows and L myself", on_click=self._self))
        row.addStretch(1)
        self.lay.addLayout(row)
        self.fb = self.feedback_label()
        self.lay.addWidget(self.fb)
        self.back_btn = button("I'm back", "primary", self._back)
        self.back_btn.hide()
        self.lay.addWidget(self.back_btn, 0, Qt.AlignmentFlag.AlignLeft)
        self.lay.addStretch(1)

    def _lock(self) -> None:
        self.fb.setText(self.fill("Welcome back! You locked the computer and signed back in. 🎉"))
        self.fb.setObjectName("ok")
        self.fb.style().unpolish(self.fb)
        self.fb.style().polish(self.fb)
        self.fb.show()
        self.finish()
        QTimer.singleShot(300, lock_workstation)

    def _self(self) -> None:
        self.show_feedback(self.fb, None, "Hold the Windows key and press L now. When you've signed back in, press I'm back.")
        self.back_btn.show()

    def _back(self) -> None:
        self.show_feedback(self.fb, True, "Welcome back! You did it.")
        self.finish()


class ShutdownPractice(Activity):
    """A real shutdown. The app remembers its place and carries on next time."""

    def __init__(self, spec, ctx, lesson):
        super().__init__(spec, ctx, lesson)
        self.intro("Let's practise a real shutdown.")
        for t in ("1.  Press I'm ready below. This app saves your place.",
                  "2.  Click Start, then the power symbol, then Shut down.",
                  "3.  Wait until the screen is dark. Then press the power button to turn it on again.",
                  "4.  Sign in and open Computer Basics. We'll carry on from here."):
            self.lay.addWidget(label(t))
        row = QHBoxLayout()
        row.addWidget(button("I'm ready", "primary", self._ready))
        row.addWidget(button("Not now", on_click=self._skip))
        row.addStretch(1)
        self.lay.addLayout(row)
        self.fb = self.feedback_label()
        self.lay.addWidget(self.fb)
        self.lay.addStretch(1)

    def _ready(self) -> None:
        self.ctx.state["resume_after_shutdown"] = self.lesson.id
        self.show_feedback(self.fb, True, "Your place is saved. Now click Start, then the power symbol, then Shut down. See you soon!")

    def _skip(self) -> None:
        self.show_feedback(self.fb, None, "That's fine. You can practise it another time.")
        self.finish()


class UsbPractice(Activity):
    """Watch for a flash drive: plugged in, photo copied, ejected."""

    def __init__(self, spec, ctx, lesson):
        super().__init__(spec, ctx, lesson)
        self.mode = spec.get("mode", "copy")
        self.title = self.intro("Plug in your flash drive now.")
        self.body = label("This app is watching for it. No flash drive? That's fine: press Skip for now.")
        self.lay.addWidget(self.body)
        self.btns = QHBoxLayout()
        self.lay.addLayout(self.btns)
        self.fb = self.feedback_label()
        self.lay.addWidget(self.fb)
        self.lay.addStretch(1)
        self.drive = ""
        self.phase = 0
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._poll)
        self._before: set[str] = set()

    def start(self) -> None:
        assets.prepare(self.spec.get("prepare", []))
        self._before = set(removable_drives())
        if not self.done:
            self.timer.start()

    def stop(self) -> None:
        self.timer.stop()

    def _set_buttons(self, specs: list[tuple[str, object]]) -> None:
        while self.btns.count():
            w = self.btns.takeAt(0).widget()
            if w:
                w.deleteLater()
        for text, fn in specs:
            self.btns.addWidget(button(text, on_click=fn))
        self.btns.addStretch(1)

    def _poll(self) -> None:
        drives = removable_drives()
        if self.phase == 0 and drives:
            self.drive = drives[0]
            self.phase = 1
            self.title.setText(f"I see your flash drive! It is drive {self.drive[:2]}")
            if self.mode == "copy":
                self.body.setText("Now open File Explorer, click Pictures, and drag Practice photo - sunflower "
                                  "onto the flash drive. You'll find the flash drive on the left, under This PC.")
                self._set_buttons([("Show me the Pictures folder", lambda: open_target("folder:pictures"))])
            else:
                self.body.setText(self._backup_text())
                self._set_buttons([("Show me the Pictures folder", lambda: open_target("folder:pictures")),
                                   ("I've copied my photos", self._copied)])
            self.say(self.title.text() + ". " + self.body.text())
        elif self.phase == 1 and self.mode == "copy":
            if self.drive not in drives:
                self._lost()
            elif self._has_sunflower():
                self._copied()
        elif self.phase == 1 and self.drive not in drives:
            self._lost()
        elif self.phase == 2 and self.drive not in drives:
            self.phase = 3
            self.timer.stop()
            self.title.setText("Well done!")
            self.body.setText("You copied to the flash drive and ejected it safely.")
            self._set_buttons([])
            self.show_feedback(self.fb, True, "Keep the flash drive somewhere safe.")
            self.finish()

    def _lost(self) -> None:
        self.phase = 0
        self.title.setText("The flash drive was taken out. Plug it in again when you're ready.")
        self._set_buttons([])

    def _has_sunflower(self) -> bool:
        try:
            return any("sunflower" in p.name.lower() for p in Path(self.drive).iterdir())
        except OSError:
            return False

    def _copied(self) -> None:
        self.phase = 2
        self.title.setText("The photos are on the flash drive.")
        self.body.setText("Now eject it: in File Explorer, right-click the flash drive and choose Eject. "
                          "When Windows says it is safe, pull it out.")
        self._set_buttons([])
        self.say(self.title.text() + " " + self.body.text())

    def _backup_text(self) -> str:
        pics = user_folder("pictures")
        size, deadline = 0, time.time() + 2.0
        for root, _dirs, files in os.walk(pics):
            for f in files:
                try:
                    size += os.path.getsize(os.path.join(root, f))
                except OSError:
                    pass
            if time.time() > deadline:
                break
        try:
            free = shutil.disk_usage(self.drive).free
        except OSError:
            free = 0
        gb = lambda n: f"{n / 1e9:.1f} GB" if n >= 1e8 else f"{max(1, round(n / 1e6))} MB"
        text = f"Your Pictures folder holds about {gb(size)}. The flash drive has {gb(free)} free. "
        if free and size > free:
            text += "That's not enough room for everything, so pick your most important folders. "
        return text + ("Open Pictures, select the folders you want (or press Ctrl and A for everything), "
                       "and drag them onto the flash drive. Wait until the copying finishes.")


class SoundPractice(Activity):
    def __init__(self, spec, ctx, lesson):
        super().__init__(spec, ctx, lesson)
        self.intro("A gentle tune is playing. Use the speaker symbol by the clock.")
        self.boxes = []
        for t in ("I made it louder", "I turned the sound off (muted it)", "I turned the sound back on"):
            cb = QCheckBox(t)
            cb.toggled.connect(self._check)
            self.lay.addWidget(cb)
            self.boxes.append(cb)
        self.lay.addStretch(1)

    def start(self) -> None:
        assets.play_loop(assets.tune_wav())

    def stop(self) -> None:
        assets.stop_sound()

    def _check(self) -> None:
        if all(b.isChecked() for b in self.boxes):
            self.finish()


class PrintCard(Activity):
    def __init__(self, spec, ctx, lesson):
        super().__init__(spec, ctx, lesson)
        self.intro("Print your safety rule card to keep beside the computer.")
        self.lay.addWidget(RuleCard(ctx))
        row = QHBoxLayout()
        row.addWidget(button("🖨️  Print my card", "primary", self._print))
        row.addStretch(1)
        self.lay.addLayout(row)
        self.fb = self.feedback_label()
        self.lay.addWidget(self.fb)
        self.lay.addStretch(1)

    def _print(self) -> None:
        from PySide6.QtPrintSupport import QPrintDialog, QPrinter
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        dlg = QPrintDialog(printer, self)
        if dlg.exec():
            print_rule_card(printer, self.ctx)
            self.show_feedback(self.fb, True, "Sent to the printer. Keep the card beside your computer.")
            self.finish()


