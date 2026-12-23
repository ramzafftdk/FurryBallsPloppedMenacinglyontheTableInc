from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from ..widgets import label, set_style


class Activity(QWidget):
    """One hands-on practice. Calls finish() when the person has done it.

    The lesson player never blocks on an activity: its Next button reads
    "Skip for now" until finish() is called.
    """

    done_changed = Signal()

    def __init__(self, spec: dict, ctx, lesson):
        super().__init__()
        self.spec = spec
        self.ctx = ctx
        self.lesson = lesson
        self.done = False
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(16)

    # lifecycle ------------------------------------------------------------
    def start(self) -> None:
        """The page became visible."""

    def stop(self) -> None:
        """The page is being left: stop timers, sounds and extra windows."""

    def read_aloud(self) -> str:
        return ""

    # helpers -----------------------------------------------------------------
    def finish(self) -> None:
        if not self.done:
            self.done = True
            self.done_changed.emit()

    def fill(self, text: str) -> str:
        return self.ctx.fill(text)

    def say(self, text: str) -> None:
        sp = getattr(self.ctx, "speaker", None)
        if sp is not None:
            sp.say(self.fill(text))

    def intro(self, text: str) -> QLabel:
        lab = label(self.fill(text), name="subtitle")
        self.lay.addWidget(lab)
        return lab

    @staticmethod
    def feedback_label() -> QLabel:
        lab = label("", name="info")
        lab.hide()
        return lab

    def show_feedback(self, lab: QLabel, ok: bool | None, text: str) -> None:
        set_style(lab, "ok" if ok else ("info" if ok is None else "warn"))
        lab.setText(self.fill(text))
        lab.show()
        self.say(text)
