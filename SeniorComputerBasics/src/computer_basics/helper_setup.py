"""Helper setup, one question at a time, with a summary page where any answer can be changed."""
from __future__ import annotations

import shutil
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QApplication, QCheckBox, QFileDialog, QFrame, QHBoxLayout, QLineEdit,
                               QMessageBox, QScrollArea, QVBoxLayout, QWidget)

from . import theme
from .content import Context
from .state import COUNTRY_CONTACTS, data_dir
from .widgets import Photo, button, clear_layout, label, print_rule_card, set_style

YES_NO = [("Yes", True), ("No", False)]

QUESTIONS = [
    {"key": "person_name", "kind": "text", "short": "Their first name",
     "q": "What is the first name of the person who'll be learning?",
     "help": "The app will greet them by name. You can leave this empty."},
    {"key": "helper_name", "kind": "text", "short": "Your name",
     "q": "What's your name?",
     "help": "You're the helper. Lessons tell them to call you when something looks wrong.",
     "required": "Please type your name, so lessons can say who to call."},
    {"key": "helper_phone", "kind": "text", "short": "Your phone number",
     "q": "What phone number should they call you on?",
     "help": "It goes on every STOP card."},
    {"key": "helper_photo", "kind": "photo", "short": "Your photo",
     "q": "Would you like to add a photo of yourself?",
     "help": "A familiar face on the STOP card helps. This is optional."},
    {"key": "country", "kind": "choice", "short": "Country",
     "q": "Which country are you in?",
     "help": "This fills in where to report fraud.",
     "options": [(c, c) for c in COUNTRY_CONTACTS]},
    {"key": "fraud_contact", "kind": "text", "short": "Where to report fraud",
     "q": "Where should they report fraud?",
     "help": "Check this is current for your area. You can change it."},
    {"key": "pointer", "kind": "choice", "short": "They use",
     "q": "Do they use a mouse or a laptop touchpad?",
     "options": [("🖱️  A mouse", "mouse"), ("💻  A laptop touchpad", "touchpad")]},
    {"key": "already_online", "kind": "choice", "short": "Already uses email and the internet",
     "q": "Do they already use email and the internet?",
     "help": "If yes, the safety lessons come first.", "options": YES_NO},
    {"key": "allow_lock", "kind": "choice", "short": "Lessons may lock the computer",
     "q": "Can lessons lock the computer, for practice?",
     "help": "They'll need their PIN or password to get back in. Choose No if they might not remember it.",
     "options": YES_NO},
    {"key": "text_size", "kind": "size", "short": "Word size",
     "q": "How big should the words be?", "help": "Press one to try it.",
     "options": [("Normal", "normal"), ("Large", "large"), ("Extra large", "xlarge")]},
    {"key": "voice", "kind": "choice", "short": "Read screens aloud",
     "q": "Should the app read each screen aloud?",
     "help": "It uses the voice built into Windows.", "options": YES_NO},
    {"key": "voice_rate", "kind": "speed", "short": "Reading speed",
     "q": "How fast should it talk?", "help": "Press one to hear it.",
     "options": [("Slower", -3), ("A little slower", -1), ("Normal", 0)], "only_if": "voice"},
]

SAMPLE = "Hello! This is how I will sound when I read each screen."


def shown_value(q: dict, value) -> str:
    if q["kind"] == "photo":
        return Path(value).name if value else "No photo"
    for text, v in q.get("options", []):
        if v == value:
            return text.strip()
    return str(value) if value not in ("", None) else "(empty)"


class SetupWizard(QWidget):
    saved = Signal()
    go_home = Signal()
    key_changed = Signal()

    def __init__(self, ctx: Context):
        super().__init__()
        self.setObjectName("screen")
        self.ctx = ctx
        self.key: list[tuple[str, str]] = []
        self.answers: dict = {}
        self.first_run = False
        self.from_summary = False
        self.i = -1
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.page_w = QWidget()
        self.page_w.setObjectName("screen")
        self.page = QVBoxLayout(self.page_w)
        self.page.setContentsMargins(56, 36, 56, 20)
        self.page.setSpacing(16)
        outer.addWidget(self.page_w, 1)
        self.bar = QFrame()
        self.bar.setObjectName("bar")
        bl = QHBoxLayout(self.bar)
        bl.setContentsMargins(32, 14, 32, 14)
        self._next_fn = None
        self._back_fn = None
        self.back_btn = button("‹  Back", on_click=lambda: self._back_fn and self._back_fn(), min_width=200)
        self.next_btn = button("Next  ›", "primary", lambda: self._next_fn and self._next_fn(), min_width=240)
        bl.addWidget(self.back_btn)
        bl.addStretch(1)
        bl.addWidget(self.next_btn)
        outer.addWidget(self.bar)
        self.field: QLineEdit | None = None
        self.choice_btns: list = []

    def set_key(self, items: list[tuple[str, str]]) -> None:
        self.key = items
        self.key_changed.emit()

    # ---- entry points --------------------------------------------------------------
    def _load(self) -> None:
        st = self.ctx.state
        self.answers = {q["key"]: st[q["key"]] for q in QUESTIONS}
        self.answers["show_all_needed"] = st["show_all_needed"]

    def start_first_run(self) -> None:
        self._load()
        self.first_run = True
        self.from_summary = False
        self._welcome()

    def open_summary(self) -> None:
        self._load()
        self.first_run = False
        self._summary()

    def gate(self) -> None:
        """Shown when someone taps 'For helpers' on the home screen."""
        self._clear()
        st = self.ctx.state
        self.page.addWidget(label(f"This part is for {st.helper}.", name="title"))
        self.page.addWidget(label(f"If you're not {st.helper}, press Go back. Nothing here needs changing.",
                                  name="subtitle"))
        self.page.addWidget(button("I'm the helper: continue", "link", self.open_summary), 0, Qt.AlignmentFlag.AlignLeft)
        self.page.addStretch(1)
        self._bar("", None, "‹  Go back", self.go_home.emit, primary_left=True)
        self.set_key([("‹  Go back", "back to the home screen"), ("I'm the helper", "only for [Helper]")])

    # ---- page plumbing -------------------------------------------------------------
    def _clear(self) -> None:
        clear_layout(self.page)
        self.field = None
        self.choice_btns = []

    def _bar(self, next_text: str, next_fn, back_text: str = "‹  Back", back_fn=None, primary_left=False) -> None:
        self._next_fn, self._back_fn = next_fn, back_fn
        self.next_btn.setVisible(bool(next_text))
        if next_text:
            self.next_btn.setText(next_text)
        self.back_btn.setVisible(back_fn is not None)
        if back_fn is not None:
            self.back_btn.setText(back_text)
        set_style(self.back_btn, "primary" if primary_left else "")

    def _visible(self) -> list[int]:
        return [n for n, q in enumerate(QUESTIONS) if not q.get("only_if") or self.answers.get(q["only_if"])]

    # ---- welcome -------------------------------------------------------------------
    def _welcome(self) -> None:
        self._clear()
        self.i = -1
        self.page.addStretch(1)
        self.page.addWidget(label("👋", name="icon", wrap=False))
        self.page.addWidget(label("Welcome! Let's set up Computer Basics.", name="title"))
        self.page.addWidget(label("It takes about two minutes. You'll answer one question at a time. "
                                  "Everything stays on this computer.", name="subtitle"))
        self.page.addStretch(2)
        self._bar("Start  ›", lambda: self._go(self._visible()[0]))
        self.set_key([("Start  ›", "begins the questions")])

    # ---- one question ----------------------------------------------------------------
    def _go(self, n: int) -> None:
        self.i = n
        q = QUESTIONS[n]
        self._clear()
        vis = self._visible()
        self.page.addWidget(label(f"Question {vis.index(n) + 1} of {len(vis)}", name="muted"))
        self.page.addWidget(label(q["q"], name="title"))
        if q.get("help"):
            self.page.addWidget(label(q["help"], name="subtitle"))
        self.page.addSpacing(10)
        value = self.answers.get(q["key"])
        kind = q["kind"]
        if kind == "text":
            self.field = QLineEdit(str(value or ""))
            self.field.setMinimumHeight(56)
            self.field.returnPressed.connect(self._next)
            self.page.addWidget(self.field)
            QTimer.singleShot(0, self.field.setFocus)
        elif kind == "photo":
            row = QHBoxLayout()
            row.addWidget(Photo(value, self.answers.get("helper_name") or "?", 120))
            col = QVBoxLayout()
            col.addWidget(button("Choose a photo…", on_click=self._pick_photo), 0, Qt.AlignmentFlag.AlignLeft)
            if value:
                col.addWidget(button("No photo", on_click=self._clear_photo), 0, Qt.AlignmentFlag.AlignLeft)
            row.addLayout(col, 1)
            self.page.addLayout(row)
        else:
            for text, v in q["options"]:
                b = button(text, "choice")
                if v == value:
                    set_style(b, "good")
                b.clicked.connect(lambda _=False, vv=v, bb=b: self._choose(q, vv, bb))
                self.page.addWidget(b)
                self.choice_btns.append(b)
        self.fb = label("", name="warn")
        self.fb.hide()
        self.page.addWidget(self.fb)
        self.page.addStretch(1)
        last = vis.index(n) == len(vis) - 1
        nxt = "Next  ›" if not (last or self.from_summary) else "Done  ›"
        self._bar(nxt, self._next, back_fn=self._back)
        key = [("A big button", "picks that answer")] if kind not in ("text", "photo") else []
        self.set_key(key + [(nxt, "the next question" if nxt.startswith("Next") else "back to the summary"),
                            ("‹  Back", "the question before")])

    def _choose(self, q: dict, value, btn) -> None:
        self.answers[q["key"]] = value
        for b in self.choice_btns:
            set_style(b, "choice")
        set_style(btn, "good")
        kind, key = q["kind"], q["key"]
        if key == "country":
            preset = set(COUNTRY_CONTACTS.values())
            if not self.answers.get("fraud_contact") or self.answers["fraud_contact"] in preset:
                self.answers["fraud_contact"] = COUNTRY_CONTACTS.get(value, "")
        if kind == "size":
            theme.apply(QApplication.instance(), value)
            return
        if kind == "speed" or (key == "voice" and value):
            sp = self.ctx.speaker
            if sp is not None:
                sp.set_rate(self.answers.get("voice_rate", -1) if kind != "speed" else value)
                sp.say(SAMPLE, force=True)
            if kind == "speed":
                return
        QTimer.singleShot(450, lambda: self.i == QUESTIONS.index(q) and self._next())

    def _store_field(self) -> bool:
        q = QUESTIONS[self.i]
        if self.field is not None:
            text = self.field.text().strip()
            if q.get("required") and not text:
                self.fb.setText(q["required"])
                self.fb.show()
                return False
            self.answers[q["key"]] = text
        return True

    def _next(self) -> None:
        if self.i < 0:
            return
        if not self._store_field():
            return
        vis = self._visible()
        if self.from_summary or self.i == vis[-1]:
            self._summary()
            return
        pos = vis.index(self.i) if self.i in vis else -1
        self._go(vis[pos + 1])

    def _back(self) -> None:
        if self.from_summary:
            self._summary()
            return
        vis = self._visible()
        pos = vis.index(self.i)
        if pos == 0:
            self._welcome()
        else:
            self._store_field()
            self._go(vis[pos - 1])

    # ---- photo ----------------------------------------------------------------------
    def _pick_photo(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose a photo", str(Path.home() / "Pictures"),
                                              "Pictures (*.png *.jpg *.jpeg *.bmp)")
        if path:
            dest = data_dir() / ("helper" + Path(path).suffix.lower())
            shutil.copyfile(path, dest)
            self.answers["helper_photo"] = str(dest)
            self._go(self.i)

    def _clear_photo(self) -> None:
        self.answers["helper_photo"] = ""
        self._go(self.i)

    # ---- summary ----------------------------------------------------------------------
    def _summary(self) -> None:
        self._clear()
        self.i = -2
        self.from_summary = False
        title = "All set! Here's what you chose." if self.first_run else "Helper settings"
        self.page.addWidget(label(title, name="title"))
        self.page.addWidget(label("Press Change next to anything you'd like to change.", name="muted"))
        inner = QWidget()
        inner.setObjectName("screen")
        rows = QVBoxLayout(inner)
        for n in self._visible():
            q = QUESTIONS[n]
            row = QHBoxLayout()
            row.addWidget(label(q["short"], name="muted"), 2)
            row.addWidget(label(shown_value(q, self.answers.get(q["key"]))), 3)
            row.addWidget(button("Change", on_click=lambda _=False, k=n: self._change(k)))
            rows.addLayout(row)
        extra = QCheckBox("Show every 'When you need it' lesson, even for things this computer doesn't have")
        extra.setChecked(bool(self.answers.get("show_all_needed")))
        extra.toggled.connect(lambda on: self.answers.__setitem__("show_all_needed", on))
        rows.addWidget(extra)
        info = self.ctx.info
        hw = [info.windows_name, "laptop" if info.has_battery else "desktop",
              f"{info.screens} screen{'s' if info.screens != 1 else ''}",
              "printer" if info.printers else "no printer", "camera" if info.has_camera else "no camera",
              "Wi-Fi" if info.has_wifi else "no Wi-Fi", "Bluetooth" if info.has_bluetooth else "no Bluetooth"]
        if info.browser:
            hw.append(info.browser)
        rows.addWidget(label("This computer: " + " · ".join(hw), name="muted"))
        tools = QHBoxLayout()
        tools.addWidget(button("🖨️  Print the STOP card", on_click=self._print))
        if not self.first_run:
            tools.addWidget(button("Start all lessons again", on_click=self._reset))
        tools.addStretch(1)
        rows.addLayout(tools)
        rows.addStretch(1)
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setFrameShape(QFrame.Shape.NoFrame)
        sa.setWidget(inner)
        self.page.addWidget(sa, 1)
        finish = "Finish and start  ›" if self.first_run else "Save  ›"
        self._bar(finish, self._finish, back_text="Cancel", back_fn=None if self.first_run else self._cancel)
        key = [("Change", "go back to that question"), (finish, "saves and opens the home screen")]
        if not self.first_run:
            key.append(("Cancel", "leave without changing anything"))
        self.set_key(key)

    def _change(self, n: int) -> None:
        self.from_summary = True
        self._go(n)

    def _finish(self) -> None:
        if not str(self.answers.get("helper_name", "")).strip():
            self.from_summary = True
            self._go(QUESTIONS.index(next(q for q in QUESTIONS if q["key"] == "helper_name")))
            self.fb.setText("Please type your name, so lessons can say who to call.")
            self.fb.show()
            return
        st = self.ctx.state
        st.data.update(self.answers)
        st.data["setup_done"] = True
        st.save()
        self.saved.emit()

    def _cancel(self) -> None:
        theme.apply(QApplication.instance(), self.ctx.state["text_size"])
        if self.ctx.speaker:
            self.ctx.speaker.set_rate(self.ctx.state["voice_rate"])
        self.go_home.emit()

    def _print(self) -> None:
        from PySide6.QtPrintSupport import QPrintDialog, QPrinter
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        if QPrintDialog(printer, self).exec():
            print_rule_card(printer, self.ctx)

    def _reset(self) -> None:
        if QMessageBox.question(self, "Start again",
                                "Start all lessons again from the beginning? Settings are kept.") == QMessageBox.StandardButton.Yes:
            self.ctx.state.reset_progress()

    def read_aloud(self) -> str:
        return ""
