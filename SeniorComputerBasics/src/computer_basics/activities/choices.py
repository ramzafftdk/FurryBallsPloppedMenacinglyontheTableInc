"""Choice-based practice: the rule choice, scenes, sorting, spot-the-real/fake, chat story."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QGridLayout, QHBoxLayout, QStackedWidget, QVBoxLayout, QWidget

from .. import rules
from ..widgets import MockScreen, RuleCard, button, clear_layout, label, set_style
from .base import Activity


class _ChoiceRun(QWidget):
    """One mock screen, a question, and answer buttons with kind feedback."""

    def __init__(self, act: Activity, scene: dict, choices: list[dict], on_answered):
        super().__init__()
        self.act = act
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)
        lay.addWidget(MockScreen(scene, act.ctx))
        if scene.get("question"):
            lay.addWidget(label(act.fill(scene["question"]), name="subtitle"))
        self.buttons = []
        for c in choices:
            b = button(act.fill(c["text"]), "choice")
            b.clicked.connect(lambda _=False, ch=c, btn=b: self._pick(ch, btn, on_answered))
            lay.addWidget(b)
            self.buttons.append(b)
        self.fb = act.feedback_label()
        lay.addWidget(self.fb)
        self.answered = False

    def _pick(self, choice: dict, btn, on_answered) -> None:
        if self.answered:
            return
        set_style(btn, "good" if choice["ok"] else "bad")
        prefix = "That's right. " if choice["ok"] else "Good try. "
        self.act.show_feedback(self.fb, choice["ok"], prefix + choice.get("why", ""))
        if choice["ok"]:
            self.answered = True
            for b in self.buttons:
                b.setEnabled(b is btn)
            on_answered()


class Scenes(Activity):
    """A row of short scenes, one at a time."""

    def __init__(self, spec, ctx, lesson, scenes: list[dict] | None = None, choices_for=None):
        super().__init__(spec, ctx, lesson)
        self.scenes = scenes if scenes is not None else spec["scenes"]
        self.choices_for = choices_for or (lambda s: s["choices"])
        self.counter = label("", name="muted")
        self.lay.addWidget(self.counter)
        self.holder = QVBoxLayout()
        self.lay.addLayout(self.holder)
        self.next_btn = button("Next ›", "primary", self._next)
        self.next_btn.hide()
        self.lay.addWidget(self.next_btn, 0, Qt.AlignmentFlag.AlignLeft)
        self.lay.addStretch(1)
        self.i = 0
        self._show()

    def _show(self) -> None:
        clear_layout(self.holder)
        self.counter.setText(f"Practice {self.i + 1} of {len(self.scenes)}")
        scene = self.scenes[self.i]
        self.holder.addWidget(_ChoiceRun(self, scene, self.choices_for(scene), self._answered))
        self.next_btn.hide()

    def _answered(self) -> None:
        if self.i < len(self.scenes) - 1:
            self.next_btn.show()
        else:
            self.finish()

    def _next(self) -> None:
        self.i += 1
        self._show()
        self.say(self.read_aloud())

    def read_aloud(self) -> str:
        s = self.scenes[self.i]
        parts = [s.get("title", ""), s.get("body", "") if s.get("speak") or s.get("kind") != "page" else "",
                 s.get("question", "")]
        return " ".join(p for p in parts if p)

    def start(self) -> None:
        self.say(self.read_aloud())


class RulePractice(Activity):
    """Lesson 1.2: see the STOP card, then practise it on three short scenes."""

    def __init__(self, spec, ctx, lesson):
        super().__init__(spec, ctx, lesson)
        self.stack = QStackedWidget()
        self.lay.addWidget(self.stack, 1)
        self.card_page = QWidget()
        cv = QVBoxLayout(self.card_page)
        cv.setContentsMargins(0, 0, 0, 0)
        cv.addWidget(label("Here is your STOP card. Each letter is one step.", name="subtitle"))
        cv.addWidget(RuleCard(ctx))
        row = QHBoxLayout()
        row.addWidget(button("🔊 Hear it again", on_click=lambda: self.say(rules.STOP.spoken())))
        row.addWidget(button("Practise with it ›", "primary", self._practise))
        row.addStretch(1)
        cv.addLayout(row)
        cv.addStretch(1)
        self.stack.addWidget(self.card_page)
        self.scenes = None

    def _practise(self) -> None:
        for s in self.spec["scenes"]:
            s.setdefault("question", "What do you do?")

        def choices(scene):
            return [{"text": "Stop, then tell [Helper]", "ok": True,
                     "why": "Right. S is for Stop, and T is for Tell [Helper], on the number you already have."},
                    {"text": scene["wrong"], "ok": False,
                     "why": "That's what the scammer wants. Remember STOP: Stop, then Tell [Helper]."}]
        self.scenes = Scenes(self.spec, self.ctx, self.lesson, scenes=self.spec["scenes"], choices_for=choices)
        self.scenes.done_changed.connect(self.finish)
        self.stack.addWidget(self.scenes)
        self.stack.setCurrentWidget(self.scenes)
        self.scenes.start()

    def start(self) -> None:
        if self.stack.currentWidget() is self.card_page:
            self.say(rules.STOP.spoken())

    def read_aloud(self) -> str:
        if self.scenes is not None and self.stack.currentWidget() is self.scenes:
            return self.scenes.read_aloud()
        return rules.STOP.spoken()


class Sort(Activity):
    """One message at a time; the person sorts it with big buttons."""

    def __init__(self, spec, ctx, lesson):
        super().__init__(spec, ctx, lesson)
        self.items = spec["items"]
        self.btn_names = spec["buttons"]
        self.counter = label("", name="muted")
        self.lay.addWidget(self.counter)
        self.holder = QVBoxLayout()
        self.lay.addLayout(self.holder)
        self.row = QHBoxLayout()
        self.buttons = []
        for name in self.btn_names:
            b = button(self.fill(name), "choice")
            b.clicked.connect(lambda _=False, n=name, btn=b: self._pick(n, btn))
            self.row.addWidget(b)
            self.buttons.append(b)
        self.lay.addLayout(self.row)
        self.fb = self.feedback_label()
        self.lay.addWidget(self.fb)
        self.next_btn = button("Next ›", "primary", self._next)
        self.next_btn.hide()
        self.lay.addWidget(self.next_btn, 0, Qt.AlignmentFlag.AlignLeft)
        self.lay.addStretch(1)
        self.i = 0
        self.right = 0
        self._show()

    def _show(self) -> None:
        clear_layout(self.holder)
        self.counter.setText(f"Message {self.i + 1} of {len(self.items)}")
        self.holder.addWidget(MockScreen(self.items[self.i], self.ctx))
        for b in self.buttons:
            b.setEnabled(True)
            set_style(b, "choice")
        self.fb.hide()
        self.next_btn.hide()

    def _pick(self, name: str, btn) -> None:
        item = self.items[self.i]
        asked = name == self.btn_names[-1]
        ok = name == item["answer"] or asked
        if ok:
            self.right += 1
        for b in self.buttons:
            b.setEnabled(False)
        set_style(btn, "good" if ok else "bad")
        head = ("Asking [Helper] is always a good choice. " if asked else
                ("That's right. " if ok else f"This one is: {item['answer']}. "))
        self.show_feedback(self.fb, ok, head + item.get("why", ""))
        if self.i < len(self.items) - 1:
            self.next_btn.show()
        else:
            self.counter.setText(f"All done. You got {self.right} of {len(self.items)}. Asking [Helper] always counts.")
            self.counter.setText(self.fill(self.counter.text()))
            self.finish()

    def _next(self) -> None:
        self.i += 1
        self._show()
        self.say(self.read_aloud())

    def read_aloud(self) -> str:
        it = self.items[self.i]
        return f"{it.get('title', '')}. {it.get('body', '')}"

    def start(self) -> None:
        self.say(self.read_aloud())


class Pairs(Activity):
    """Two screens side by side: which one is real?"""

    def __init__(self, spec, ctx, lesson):
        super().__init__(spec, ctx, lesson)
        self.pairs = spec["pairs"]
        self.counter = label("", name="muted")
        self.lay.addWidget(self.counter)
        self.lay.addWidget(label("Which one is real?", name="subtitle"))
        self.grid = QGridLayout()
        self.lay.addLayout(self.grid)
        self.fb = self.feedback_label()
        self.lay.addWidget(self.fb)
        self.next_btn = button("Next ›", "primary", self._next)
        self.next_btn.hide()
        self.lay.addWidget(self.next_btn, 0, Qt.AlignmentFlag.AlignLeft)
        self.lay.addStretch(1)
        self.i = 0
        self._show()

    def _show(self) -> None:
        clear_layout(self.grid)
        pair = self.pairs[self.i]
        self.counter.setText(f"Pair {self.i + 1} of {len(self.pairs)}")
        self.btns = {}
        for col, side in enumerate(("left", "right")):
            self.grid.addWidget(MockScreen(pair[side], self.ctx, compact=True), 0, col)
            b = button("This one is real", "choice")
            b.clicked.connect(lambda _=False, s=side: self._pick(s))
            self.grid.addWidget(b, 1, col)
            self.btns[side] = b
        self.fb.hide()
        self.next_btn.hide()

    def _pick(self, side: str) -> None:
        pair = self.pairs[self.i]
        ok = side == pair["real"]
        set_style(self.btns[side], "good" if ok else "bad")
        self.show_feedback(self.fb, ok, ("That's right. " if ok else "Not quite. ") + pair["why"])
        if ok:
            for b in self.btns.values():
                b.setEnabled(False)
            if self.i < len(self.pairs) - 1:
                self.next_btn.show()
            else:
                self.finish()

    def _next(self) -> None:
        self.i += 1
        self._show()


class PickOne(Activity):
    """Several cards; find the fake one."""

    def __init__(self, spec, ctx, lesson):
        super().__init__(spec, ctx, lesson)
        self.intro(spec.get("question", "Which one is the fake?"))
        grid = QGridLayout()
        self.btns = []
        for col, card in enumerate(spec["cards"]):
            grid.addWidget(MockScreen(card, ctx, compact=True), 0, col)
            b = button("This is the fake", "choice")
            b.clicked.connect(lambda _=False, c=card, btn=b: self._pick(c, btn))
            grid.addWidget(b, 1, col)
            self.btns.append(b)
        self.lay.addLayout(grid)
        self.fb = self.feedback_label()
        self.lay.addWidget(self.fb)
        self.lay.addStretch(1)

    def _pick(self, card: dict, btn) -> None:
        set_style(btn, "good" if card["ok"] else "bad")
        self.show_feedback(self.fb, card["ok"], ("That's right. " if card["ok"] else "Not this one. ") + card["why"])
        if card["ok"]:
            for b in self.btns:
                b.setEnabled(False)
            self.finish()


class ChatStory(Activity):
    """Messages arrive one by one; press Stop when it turns into a scam."""

    def __init__(self, spec, ctx, lesson):
        super().__init__(spec, ctx, lesson)
        self.messages = spec["messages"]
        self.scam_at = int(spec["scam_at"])
        self.who = spec.get("from", "Friend")
        self.intro("Read the chat. Press Stop as soon as it turns into a scam.")
        self.chat = QVBoxLayout()
        self.lay.addLayout(self.chat)
        row = QHBoxLayout()
        self.more = button("Next message ›", "primary", self._more)
        self.stop_btn = button("✋ Stop", "danger", self._stop)
        row.addWidget(self.more)
        row.addWidget(self.stop_btn)
        row.addStretch(1)
        self.lay.addLayout(row)
        self.fb = self.feedback_label()
        self.lay.addWidget(self.fb)
        self.lay.addStretch(1)
        self.shown = 0
        self._more()

    def _more(self) -> None:
        if self.shown >= len(self.messages):
            return
        text = self.messages[self.shown]
        bubble = label(f"{self.who}:  {text}")
        bubble.setStyleSheet("background: #e9eef4; border-radius: 14px; padding: 12px 16px;")
        self.chat.addWidget(bubble)
        self.shown += 1
        self.say(text)
        if self.shown >= len(self.messages):
            self.more.setEnabled(False)
            if not self.done:
                self.show_feedback(self.fb, None, "Press Stop now. Asking for money is the moment it becomes a scam.")

    def _stop(self) -> None:
        if self.done:
            return
        self.more.setEnabled(False)
        if self.shown >= self.scam_at:
            msg = ("That's right. The moment someone you've never met asks for money, it is a scam. "
                   "Stop and tell [Helper]. You won't be in trouble.")
        else:
            msg = ("Good instinct. The warning signs were already there: never meeting and no video calls. "
                   "The scam shows itself when they ask for money. Stop and tell [Helper].")
        self.show_feedback(self.fb, True, msg)
        self.finish()


class Checklist(Activity):
    """Lesson steps as big tick boxes, saved on this computer."""

    def __init__(self, spec, ctx, lesson):
        super().__init__(spec, ctx, lesson)
        self.intro("Your checklist. Tick each step when it's done. Your ticks are saved.")
        saved = set(ctx.state["checklist"].get(lesson.id, []))
        for idx in spec.get("from_steps", []):
            cb = QCheckBox(self.fill(lesson.steps[idx - 1]))
            cb.setChecked(idx in saved)
            cb.toggled.connect(lambda on, i=idx: self._save(i, on))
            self.lay.addWidget(cb)
        self.lay.addStretch(1)
        self.finish()

    def _save(self, idx: int, on: bool) -> None:
        cl = dict(self.ctx.state["checklist"])
        items = set(cl.get(self.lesson.id, []))
        (items.add if on else items.discard)(idx)
        cl[self.lesson.id] = sorted(items)
        self.ctx.state["checklist"] = cl


class Sequence(Activity):
    """Several activities, one after another."""

    def __init__(self, spec, ctx, lesson):
        super().__init__(spec, ctx, lesson)
        from . import create
        self.stack = QStackedWidget()
        self.lay.addWidget(self.stack, 1)
        self.parts = [create(p, ctx, lesson) for p in spec["parts"]]
        for p in self.parts:
            self.stack.addWidget(p)
            p.done_changed.connect(self._part_done)
        self.cont = button("Continue ›", "primary", self._continue)
        self.cont.hide()
        self.lay.addWidget(self.cont, 0, Qt.AlignmentFlag.AlignLeft)

    def _part_done(self) -> None:
        if self.stack.currentIndex() < len(self.parts) - 1:
            self.cont.show()
        else:
            self.finish()

    def _continue(self) -> None:
        self.cont.hide()
        self.parts[self.stack.currentIndex()].stop()
        self.stack.setCurrentIndex(self.stack.currentIndex() + 1)
        self.parts[self.stack.currentIndex()].start()

    def start(self) -> None:
        self.parts[self.stack.currentIndex()].start()

    def stop(self) -> None:
        self.parts[self.stack.currentIndex()].stop()

    def read_aloud(self) -> str:
        return self.parts[self.stack.currentIndex()].read_aloud()
