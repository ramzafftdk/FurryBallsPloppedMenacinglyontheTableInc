"""A pretend inbox: read, reply, open an expected photo, write a new email."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QPixmap
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QStackedWidget, QTextEdit, QVBoxLayout, QWidget)

from .. import assets, theme
from ..widgets import button, clear_layout, label
from .base import Activity

MESSAGES = [
    {"from": "[Helper]", "subject": "Photos from the weekend",
     "body": "Hi! Here's the sunflower photo I said I'd send. Love, [Helper]", "attachment": "sunflower.png", "expected": True},
    {"from": "Garden Club <club@gardenclub.example>", "subject": "Meeting next Thursday",
     "body": "We meet at 2pm in the church hall. Bring a friend!", "attachment": "", "expected": True},
    {"from": "Prize Team <win@prize-claims.example>", "subject": "You have won!",
     "body": "Open the attached form to claim your prize.", "attachment": "claim_form.zip", "expected": False},
]


class EmailPractice(Activity):
    TASKS = [("read", "Click the email from [Helper] to read it."),
             ("reply", "Press Reply, type Thank you!, then press Send."),
             ("photo", "Open the photo [Helper] sent: click the paper clip button."),
             ("new", "Press New email and write a short email to [Helper]. Then press Send.")]

    def __init__(self, spec, ctx, lesson):
        super().__init__(spec, ctx, lesson)
        outer = QHBoxLayout()
        self.lay.addLayout(outer, 1)
        left = QVBoxLayout()
        left.addWidget(button("✏️  New email", "primary", self._new))
        self.inbox = QListWidget()
        self.inbox.setMinimumWidth(320)
        self.inbox.setWordWrap(True)
        self.inbox.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        for m in MESSAGES:
            it = QListWidgetItem(f"{self.fill(m['from']).split('<')[0].strip()}\n{m['subject']}"
                                 + ("   📎" if m["attachment"] else ""))
            f = QFont()
            f.setBold(True)
            it.setFont(f)
            self.inbox.addItem(it)
        self.inbox.currentRowChanged.connect(self._open)
        left.addWidget(self.inbox, 1)
        outer.addLayout(left, 2)
        self.pane = QStackedWidget()
        self.read_w = QWidget()
        self.read_lay = QVBoxLayout(self.read_w)
        self.read_lay.addWidget(label("Click an email on the left to read it.", name="muted"))
        self.read_lay.addStretch(1)
        self.compose_w = QWidget()
        cl = QVBoxLayout(self.compose_w)
        self.to = QLineEdit()
        self.subject = QLineEdit()
        self.body = QTextEdit()
        self.body.setMinimumHeight(140)
        for lab_text, w in (("To:", self.to), ("Subject:", self.subject), ("Message:", self.body)):
            cl.addWidget(label(lab_text, name="muted"))
            cl.addWidget(w)
        row = QHBoxLayout()
        row.addWidget(button("Send", "primary", self._send))
        row.addWidget(button("Cancel", on_click=lambda: self.pane.setCurrentWidget(self.read_w)))
        row.addStretch(1)
        cl.addLayout(row)
        self.pane.addWidget(self.read_w)
        self.pane.addWidget(self.compose_w)
        outer.addWidget(self.pane, 3)
        side = QVBoxLayout()
        side.addWidget(label("Your jobs:", name="subtitle"))
        self.ticks = {}
        for key, text in self.TASKS:
            r = QHBoxLayout()
            t = label("○", wrap=False)
            t.setFixedWidth(46)
            r.addWidget(t, 0, Qt.AlignmentFlag.AlignTop)
            r.addWidget(label(self.fill(text)), 1)
            side.addLayout(r)
            self.ticks[key] = t
        self.fb = self.feedback_label()
        side.addWidget(self.fb)
        side.addStretch(1)
        outer.addLayout(side, 2)
        self.ok: set[str] = set()
        self.replying = False

    def _tick(self, key: str) -> None:
        if key not in self.ok:
            self.ok.add(key)
            self.ticks[key].setText("✅")
            if len(self.ok) == len(self.TASKS):
                self.show_feedback(self.fb, True, "Well done! You've done every job.")
                self.finish()

    def _open(self, row: int) -> None:
        if row < 0:
            return
        m = MESSAGES[row]
        it = self.inbox.item(row)
        f = it.font()
        f.setBold(False)
        it.setFont(f)
        clear_layout(self.read_lay)
        self.read_lay.addWidget(label(f"From: {self.fill(m['from'])}", name="muted"))
        self.read_lay.addWidget(label(m["subject"], name="subtitle"))
        self.read_lay.addWidget(label(self.fill(m["body"])))
        if m["attachment"]:
            self.read_lay.addWidget(button(f"📎  {m['attachment']}", on_click=lambda _=False, mm=m: self._attachment(mm)),
                                    0, Qt.AlignmentFlag.AlignLeft)
        self.photo = QLabel()
        self.read_lay.addWidget(self.photo)
        self.read_lay.addWidget(button("↩  Reply", on_click=lambda _=False, mm=m: self._reply(mm)), 0, Qt.AlignmentFlag.AlignLeft)
        self.read_lay.addStretch(1)
        self.pane.setCurrentWidget(self.read_w)
        if row == 0:
            self._tick("read")

    def _attachment(self, m: dict) -> None:
        if not m["expected"]:
            self.show_feedback(self.fb, False, "Careful! You didn't expect this attachment. Don't open it. Ask [Helper].")
            return
        pm = QPixmap()
        pm.loadFromData(assets.sunflower_png_bytes(260))
        self.photo.setPixmap(pm)
        self._tick("photo")

    def _reply(self, m: dict) -> None:
        if not m["expected"]:
            self.show_feedback(self.fb, False, "Don't reply to messages like this one. Just delete it, or show [Helper].")
            return
        self.replying = MESSAGES.index(m) == 0
        self.to.setText(self.fill(m["from"]))
        self.subject.setText("Re: " + m["subject"])
        self.body.clear()
        self.pane.setCurrentWidget(self.compose_w)
        self.body.setFocus()

    def _new(self) -> None:
        self.replying = False
        self.to.clear()
        self.subject.clear()
        self.body.clear()
        self.pane.setCurrentWidget(self.compose_w)
        self.to.setFocus()

    def _send(self) -> None:
        text = self.body.toPlainText().strip()
        helper = self.ctx.state["helper_name"].strip().lower()
        if not text:
            self.show_feedback(self.fb, None, "Type a message first, then press Send.")
            return
        if self.replying:
            if "thank" not in text.lower():
                self.show_feedback(self.fb, None, "Try typing Thank you! as your reply.")
                return
            self._tick("reply")
        else:
            to = self.to.text().strip().lower()
            if not to or (helper and helper not in to):
                self.show_feedback(self.fb, None, self.fill("In the To box, type [Helper]."))
                return
            self._tick("new")
        self.show_feedback(self.fb, True, "Sent! (It's practice, so it didn't really go anywhere.)")
        self.pane.setCurrentWidget(self.read_w)

    def read_aloud(self) -> str:
        return " ".join(self.fill(t) for _, t in self.TASKS)


_ = theme  # colours come from the global stylesheet
