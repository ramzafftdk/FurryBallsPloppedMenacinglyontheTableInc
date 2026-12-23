"""The app's screens: home, reminder, lesson lists, the lesson player, help flow."""
from __future__ import annotations

import random
import time

from PySide6.QtCore import QEasingCurve, QEvent, QPropertyAnimation, Qt, QTimer, Signal
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QPushButton, QScrollArea, QSizePolicy,
                               QVBoxLayout, QWidget)

from . import activities, rules
from .content import Context, Curriculum, Lesson
from .widgets import Photo, RuleCard, button, clear_layout, label, open_target, set_style


def _scroll(inner: QWidget) -> QScrollArea:
    if not inner.objectName():
        inner.setObjectName("screen")
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    sa.setWidget(inner)
    sa.setFrameShape(QFrame.Shape.NoFrame)
    return sa


HOME_KEY = ("⌂  Home", "back to the start screen")


class Screen(QWidget):
    """A full-window screen. Each one says which buttons it has, for the key along the bottom."""

    key_changed = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("screen")
        self.key: list[tuple[str, str]] = []

    def set_key(self, items: list[tuple[str, str]]) -> None:
        self.key = items
        self.key_changed.emit()

    def read_aloud(self) -> str:
        return ""


def _top_bar(on_home, title: str) -> QHBoxLayout:
    row = QHBoxLayout()
    row.addWidget(button("⌂  Home", on_click=on_home))
    t = label(title, name="subtitle")
    row.addWidget(t, 1)
    return row


# --- home ---------------------------------------------------------------------------

class HomeScreen(Screen):
    go_continue = Signal()
    go_basics = Signal()
    go_safety = Signal()
    go_help = Signal()
    go_helper = Signal()

    def __init__(self, ctx: Context, cur: Curriculum):
        super().__init__()
        self.ctx, self.cur = ctx, cur
        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(40, 28, 40, 20)
        self.outer.setSpacing(16)
        self.tiles: list[Tile] = []

    def refresh(self) -> None:
        """Four big squares, one in each corner, and the STOP card along the bottom."""
        clear_layout(self.outer)
        st = self.ctx.state
        name = st["person_name"].strip()
        top = QHBoxLayout()
        top.addWidget(label(f"Hello{', ' + name if name else ''}! What would you like to do?", name="title"), 1)
        top.addWidget(button("For helpers", "link", self.go_helper.emit), 0, Qt.AlignmentFlag.AlignTop)
        self.outer.addLayout(top)
        grid = QGridLayout()
        grid.setSpacing(18)
        self.tiles = [
            Tile("▶️", "Continue", self._next_text(), "quadBlue", self.go_continue.emit),
            Tile("📘", "Learn the basics", "Mouse, keyboard, Windows, internet", "quadWhite", self.go_basics.emit),
            Tile("🛡️", "Stay safe", "Scams, passwords, what to do", "quadGreen", self.go_safety.emit),
            Tile("🆘", "Something looks wrong", "Help me now", "quadAmber", self.go_help.emit),
        ]
        for i, t in enumerate(self.tiles):
            grid.addWidget(t, i // 2, i % 2)
        grid.setRowStretch(0, 1)
        grid.setRowStretch(1, 1)
        self.outer.addLayout(grid, 1)
        self.outer.addWidget(StopBar(self.ctx))
        self.set_key([("A big square", "opens it"), ("⌂  Home", "always brings you back here"),
                      ("For helpers", "only for [Helper]")])

    def _next_text(self) -> str:
        st = self.ctx.state
        place = st["current"]
        if place.get("lesson") in self.cur.lessons:
            return f"Carry on with: {self.cur.get(place['lesson']).title}"
        nxt = self.cur.next_in_path(self.ctx.info, st)
        if nxt is None:
            return "You've finished the main lessons!"
        return f"Next: {nxt.title}"

    def read_aloud(self) -> str:
        return ("What would you like to do? Continue. Learn the basics. Stay safe. Or, something looks wrong. "
                + self.ctx.fill(rules.STOP.spoken()))


class Tile(QPushButton):
    """A big square: a picture, a name, and a short line. Used on the home screen and every menu."""

    COLOURS = {"quadBlue": ("#1f5fa8", "#174a84", "white", "#dbe8f8"),
               "quadWhite": ("#ffffff", "#e3eefa", "#1b2733", "#4a5a6a"),
               "quadGreen": ("#e2f4e7", "#cbead3", "#14532d", "#2f6b44"),
               "quadAmber": ("#fdf1d8", "#f9e3b4", "#6b4500", "#8a5a00")}
    SIZES = {"big": (54, 28, 17, 170), "lesson": (40, 22, 16, 150)}

    def __init__(self, icon: str, title: str, sub: str, style: str, on_click, size: str = "big"):
        super().__init__()
        bg, hover, ink, soft = self.COLOURS[style]
        icon_pt, title_pt, sub_pt, min_h = self.SIZES[size]
        self.setObjectName(style)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(min_h)
        self.setStyleSheet(f"QPushButton#{style} {{ background: {bg}; border: 3px solid {hover}; border-radius: 24px; }}"
                           f" QPushButton#{style}:hover {{ background: {hover}; border-color: {ink}; }}"
                           f" QPushButton#{style}:focus {{ border-color: {ink}; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 14, 24, 14)
        lay.addStretch(1)
        for text, css in ((icon, f"font-size: {icon_pt}pt;"),
                          (title, f"font-size: {title_pt}pt; font-weight: 700; color: {ink};"),
                          (sub, f"font-size: {sub_pt}pt; color: {soft};")):
            lab = label(text, align=Qt.AlignmentFlag.AlignCenter)
            lab.setStyleSheet(css + " background: transparent;")
            lab.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            lay.addWidget(lab)
        lay.addStretch(1)
        self.title = title
        self.clicked.connect(on_click)


class StopBar(QFrame):
    """STOP along the bottom of the home screen, always spelled out, with the helper's number."""

    def __init__(self, ctx: Context):
        super().__init__()
        st = ctx.state
        self.setObjectName("rulecard")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(20, 12, 20, 12)
        lay.addWidget(Photo(st["helper_photo"], st["helper_name"] or "?", 72))
        col = QVBoxLayout()
        head = label(ctx.fill(rules.STOP.short), name="subtitle")
        head.setStyleSheet("color: #b3261e;")
        col.addWidget(head)
        col.addWidget(label(ctx.fill(rules.STOP.spelled())))
        col.addWidget(label(ctx.fill("Call [Helper] first: [phone number]"), name="subtitle"))
        lay.addLayout(col, 1)


class ReminderScreen(Screen):
    """Every third time the app opens: one question from a finished safety lesson."""

    go_home = Signal()

    def __init__(self, ctx: Context, cur: Curriculum):
        super().__init__()
        self.ctx, self.cur = ctx, cur
        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(48, 40, 48, 32)
        self._speech = ""

    def due_lesson(self) -> Lesson | None:
        st = self.ctx.state
        done = [self.cur.get(i) for i in st["completed"] if i in self.cur.lessons]
        done = [les for les in done if les.part == 4 and les.check]
        if not done or st["launches"] % 3 != 0:
            return None
        return random.Random(st["launches"]).choice(done)

    def show_for(self, les: Lesson) -> None:
        clear_layout(self.outer)
        self.outer.addWidget(label("Quick reminder", name="muted"))
        q = self.ctx.fill(les.check["question"])
        self.outer.addWidget(label(q, name="title"))
        fb = label("", name="info")
        fb.hide()
        choices = self.cur.check_choices(les, self.ctx)
        right = next(t for t, ok in choices if ok)
        btns = []

        def pick(ok: bool, btn) -> None:
            for b in btns:
                b.setEnabled(False)
            set_style(btn, "good" if ok else "bad")
            fb.setText("That's right!" if ok else f"Good try. The answer is: {right}")
            set_style(fb, "ok" if ok else "warn")
            fb.show()
            if self.ctx.speaker:
                self.ctx.speaker.say(fb.text())

        for text, ok in choices:
            b = button(text, "choice")
            b.clicked.connect(lambda _=False, o=ok, bb=b: pick(o, bb))
            self.outer.addWidget(b)
            btns.append(b)
        self.outer.addWidget(fb)
        self.outer.addStretch(1)
        self.outer.addWidget(button("Go to the home screen  ›", "primary", self.go_home.emit), 0, Qt.AlignmentFlag.AlignRight)
        self._speech = "Quick reminder. " + q + " " + ". ".join(t for t, _ in choices)
        self.set_key([("An answer", "press the one you think is right"),
                      ("Go to the home screen  ›", "carry on to the start screen")])

    def read_aloud(self) -> str:
        return self._speech


# --- lesson lists -----------------------------------------------------------------------

class PagedTiles(QWidget):
    """Big squares four to a page, two by two, like the home screen.

    The pages sit side by side and slide left and right with the big ◀ ▶ buttons,
    the mouse wheel, a touchpad swipe, or the left and right arrow keys.
    """

    page_changed = Signal(int)
    PER_PAGE = 4

    def __init__(self, tiles: list[QWidget]):
        super().__init__()
        self.tiles = tiles
        self.n_pages = max(1, -(-len(tiles) // self.PER_PAGE))
        self.page = 0
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        self.area = QScrollArea()
        self.area.setFrameShape(QFrame.Shape.NoFrame)
        self.area.setWidgetResizable(False)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.strip = QWidget()
        self.strip.setObjectName("screen")
        row = QHBoxLayout(self.strip)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.pages: list[QWidget] = []
        for p in range(self.n_pages):
            page = QWidget()
            page.setObjectName("screen")
            grid = QGridLayout(page)
            grid.setContentsMargins(4, 4, 4, 4)
            grid.setSpacing(18)
            chunk = tiles[p * self.PER_PAGE:(p + 1) * self.PER_PAGE]
            for i in range(self.PER_PAGE):
                grid.addWidget(chunk[i] if i < len(chunk) else QWidget(), i // 2, i % 2)
            for k in (0, 1):
                grid.setRowStretch(k, 1)
                grid.setColumnStretch(k, 1)
            row.addWidget(page)
            self.pages.append(page)
        self.area.setWidget(self.strip)
        self.area.viewport().installEventFilter(self)
        lay.addWidget(self.area, 1)
        self.nav = QWidget()
        nav = QHBoxLayout(self.nav)
        nav.setContentsMargins(0, 0, 0, 0)
        self.prev_btn = button("◀   Back page", on_click=self.prev, min_width=240)
        self.next_btn = button("Next page   ▶", "primary", self.next, min_width=240)
        self.where = label("", name="subtitle", align=Qt.AlignmentFlag.AlignCenter)
        nav.addWidget(self.prev_btn)
        nav.addWidget(self.where, 1)
        nav.addWidget(self.next_btn)
        lay.addWidget(self.nav)
        self.nav.setVisible(self.n_pages > 1)
        self.anim = QPropertyAnimation(self.area.horizontalScrollBar(), b"value", self)
        self.anim.setDuration(350)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._wheel_at = 0.0
        self._sync()

    def _fit(self) -> None:
        vp = self.area.viewport().size()
        w, h = max(vp.width(), 100), max(vp.height(), 100)
        for p in self.pages:
            p.setFixedSize(w, h)
        self.strip.setFixedSize(w * self.n_pages, h)
        self.anim.stop()
        self.area.horizontalScrollBar().setValue(self.page * w)

    def resizeEvent(self, e) -> None:
        super().resizeEvent(e)
        self._fit()

    def showEvent(self, e) -> None:
        super().showEvent(e)
        QTimer.singleShot(0, self._fit)

    def go(self, page: int) -> None:
        page = max(0, min(self.n_pages - 1, page))
        if page == self.page:
            return
        self.page = page
        bar = self.area.horizontalScrollBar()
        self.anim.stop()
        self.anim.setStartValue(bar.value())
        self.anim.setEndValue(page * self.area.viewport().width())
        self.anim.start()
        self._sync()
        self.page_changed.emit(page)

    def next(self) -> None:
        self.go(self.page + 1)

    def prev(self) -> None:
        self.go(self.page - 1)

    def _sync(self) -> None:
        self.prev_btn.setEnabled(self.page > 0)
        self.next_btn.setEnabled(self.page < self.n_pages - 1)
        dots = "  ".join("●" if i == self.page else "○" for i in range(self.n_pages))
        self.where.setText(f"Page {self.page + 1} of {self.n_pages}     {dots}")

    def eventFilter(self, obj, ev) -> bool:
        if ev.type() == QEvent.Type.Wheel:
            now = time.monotonic()
            if now - self._wheel_at > 0.45:
                d = ev.angleDelta()
                delta = d.x() if abs(d.x()) > abs(d.y()) else d.y()
                if delta < 0:
                    self.next()
                elif delta > 0:
                    self.prev()
                self._wheel_at = now
            return True
        return False

    def keyPressEvent(self, e) -> None:
        if e.key() == Qt.Key.Key_Right:
            self.next()
        elif e.key() == Qt.Key.Key_Left:
            self.prev()
        else:
            super().keyPressEvent(e)


class LessonListScreen(Screen):
    """Learn the basics: four topic squares, then each topic's lessons four to a page.
    Stay safe: its lessons four to a page, with the STOP card underneath."""

    go_home = Signal()
    open_lesson = Signal(str)

    TOPICS = [(1, "👣", "First steps", "Mouse, keyboard, on and off", "quadBlue"),
              (2, "🖥️", "Everyday Windows", "Start, windows, files, printing", "quadWhite"),
              (3, "🌐", "Internet and email", "Browser, logging in, email", "quadGreen"),
              (5, "🧰", "When you need it", "Photos, TV, Wi-Fi and more", "quadAmber")]

    def __init__(self, ctx: Context, cur: Curriculum):
        super().__init__()
        self.ctx, self.cur = ctx, cur
        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(40, 22, 40, 18)
        self.outer.setSpacing(14)
        self.mode = "basics"
        self.part = 0
        self.pager: PagedTiles | None = None

    def _lessons_in(self, part: int) -> list[Lesson]:
        return [les for les in self.cur.by_part(part) if self.cur.visible(les, self.ctx.info, self.ctx.state)]

    def _top(self, title: str, to_topics: bool = False) -> None:
        row = QHBoxLayout()
        row.addWidget(button("⌂  Home", on_click=self.go_home.emit))
        if to_topics:
            row.addWidget(button("‹  Topics", on_click=lambda: self.show_mode("basics")))
        row.addWidget(label(title, name="title"), 1)
        self.outer.addLayout(row)

    def show_mode(self, mode: str) -> None:
        self.mode = mode
        if mode == "safety":
            self.show_part(4)
            return
        clear_layout(self.outer)
        self.part = 0
        self.pager = None
        self._top("Learn the basics")
        self.outer.addWidget(label("Choose a topic.", name="subtitle"))
        grid = QGridLayout()
        grid.setSpacing(18)
        for i, (part, icon, name, sub, style) in enumerate(self.TOPICS):
            lessons = self._lessons_in(part)
            done = sum(self.ctx.state.is_done(les.id) for les in lessons)
            tile = Tile(icon, name, f"{sub}\n{len(lessons)} lessons · {done} done", style,
                        lambda _=False, p=part: self.show_part(p))
            grid.addWidget(tile, i // 2, i % 2)
        for k in (0, 1):
            grid.setRowStretch(k, 1)
        self.outer.addLayout(grid, 1)
        self.set_key([("A big square", "opens that topic"), HOME_KEY])

    def show_part(self, part: int) -> None:
        clear_layout(self.outer)
        self.part = part
        safety = part == 4
        name = "Stay safe" if safety else next(t[2] for t in self.TOPICS if t[0] == part)
        self._top(name, to_topics=not safety)
        tiles = []
        for les in self._lessons_in(part):
            done = self.ctx.state.is_done(les.id)
            sub = f"{les.minutes} min" + ("   ·   ✅ Done" if done else "")
            tiles.append(Tile(les.icon, les.title, sub, "quadGreen" if done else "quadWhite",
                              lambda _=False, i=les.id: self.open_lesson.emit(i), size="lesson"))
        self.pager = PagedTiles(tiles)
        self.outer.addWidget(self.pager, 1)
        if safety:
            self.outer.addWidget(StopBar(self.ctx))
        key = [("A big square", "starts that lesson")]
        if self.pager.n_pages > 1:
            key.append(("◀  ▶", "more lessons on the next page"))
        if not safety:
            key.append(("‹  Topics", "back to the four topics"))
        self.set_key(key + [HOME_KEY])
        self.pager.setFocus()


# --- the lesson player ----------------------------------------------------------------------

class LessonPlayer(Screen):
    go_home = Signal()
    open_lesson = Signal(str)

    def __init__(self, ctx: Context, cur: Curriculum):
        super().__init__()
        self.ctx, self.cur = ctx, cur
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        top = QHBoxLayout()
        top.setContentsMargins(32, 18, 32, 6)
        top.addWidget(button("⌂  Home", on_click=self._home))
        self.title = label("", name="subtitle")
        top.addWidget(self.title, 1)
        self.counter = label("", name="muted", wrap=False)
        top.addWidget(self.counter)
        outer.addLayout(top)
        self.body_w = QWidget()
        self.body = QVBoxLayout(self.body_w)
        self.body.setContentsMargins(48, 16, 48, 16)
        outer.addWidget(_scroll(self.body_w), 1)
        bar = QFrame()
        bar.setObjectName("bar")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(32, 14, 32, 14)
        self.back_btn = button("‹  Back", on_click=self.back, min_width=200)
        self.hear_btn = button("🔊  Hear it again", on_click=self.hear, min_width=240)
        self.next_btn = button("Next  ›", "primary", self.next, min_width=240)
        bl.addWidget(self.back_btn)
        bl.addStretch(1)
        bl.addWidget(self.hear_btn)
        bl.addStretch(1)
        bl.addWidget(self.next_btn)
        outer.addWidget(bar)
        self.lesson: Lesson | None = None
        self.pages: list[tuple] = []
        self.i = 0
        self.activity = None
        self._speech = ""

    # ---- opening -------------------------------------------------------------------
    def open(self, lesson_id: str, page: int = 0) -> None:
        self._stop_activity()
        les = self.cur.get(lesson_id)
        self.lesson = les
        self.activity = None
        pages: list[tuple] = []
        for n, _ in enumerate(les.steps, 1):
            cond = les.step_only_if.get(n)
            if cond and not self.ctx.info.has(cond):
                continue
            pages.append(("step", n))
        if les.activity:
            pages.append(("activity",))
            self.activity = activities.create(les.activity, self.ctx, les)
            self.activity.done_changed.connect(self._update_buttons)
        if les.check:
            pages.append(("check",))
        if les.is_rule:
            pages.append(("rule",))
        pages.append(("done",))
        self.pages = pages
        self.i = 0
        self.title.setText(f"{les.icon}  {les.title}")
        self.show_page(min(max(page, 0), len(pages) - 1))

    def page_index(self, kind: str) -> int:
        for i, p in enumerate(self.pages):
            if p[0] == kind:
                return i
        return 0

    def _stop_activity(self) -> None:
        if self.activity is not None:
            self.activity.stop()

    # ---- navigation ----------------------------------------------------------------------
    def back(self) -> None:
        if self.i > 0:
            self.show_page(self.i - 1)

    def next(self) -> None:
        if self.i < len(self.pages) - 1:
            self.show_page(self.i + 1)

    def hear(self) -> None:
        text = self.activity.read_aloud() if self.pages[self.i][0] == "activity" and self.activity else self._speech
        if self.ctx.speaker:
            self.ctx.speaker.say(self.ctx.fill(text), force=True)

    def _home(self) -> None:
        self._stop_activity()
        if self.ctx.speaker:
            self.ctx.speaker.stop()
        self.go_home.emit()

    def _update_buttons(self) -> None:
        kind = self.pages[self.i][0]
        self.back_btn.setEnabled(self.i > 0 and kind != "done")
        self.next_btn.setVisible(kind != "done")
        skip = kind == "activity" and self.activity is not None and not self.activity.done
        if skip:
            self.next_btn.setText("Skip for now  ›")
            set_style(self.next_btn, "")
        else:
            self.next_btn.setText("Next  ›")
            set_style(self.next_btn, "primary")
        if kind == "done":
            self.set_key([("Next lesson  ›", "starts the next lesson"), HOME_KEY])
        else:
            self.set_key([("Skip for now  ›", "move on, practise later") if skip else ("Next  ›", "keep going"),
                          ("‹  Back", "go back one screen"), ("🔊  Hear it again", "reads the screen out loud"),
                          ("⌂  Home", "start screen (your place is saved)")])

    def show_page(self, i: int) -> None:
        if self.pages and self.pages[self.i][0] == "activity" and i != self.i:
            self._stop_activity()
        if self.activity is not None and self.activity.parent() is self.body_w:
            self.body.removeWidget(self.activity)
            self.activity.setParent(None)
        clear_layout(self.body)
        self.i = i
        les = self.lesson
        kind = self.pages[i][0]
        steps_total = sum(1 for p in self.pages if p[0] == "step")
        fill = self.ctx.fill
        self._speech = ""
        if kind == "step":
            n = self.pages[i][1]
            pos = [p for p in self.pages if p[0] == "step"].index(self.pages[i]) + 1
            self.counter.setText(f"Step {pos} of {steps_total}")
            icon = label(les.icon, name="icon", wrap=False)
            self.body.addWidget(icon)
            text = fill(les.steps[n - 1])
            self.body.addWidget(label(text, name="step"))
            if n in les.step_buttons:
                sb = les.step_buttons[n]
                self.body.addWidget(button(fill(sb["label"]), on_click=lambda _=False, t=sb["open"]: open_target(t)),
                                    0, Qt.AlignmentFlag.AlignLeft)
            self._speech = text
        elif kind == "activity":
            self.counter.setText("Try it")
            self.body.addWidget(self.activity, 1)
            self.activity.show()
            self.activity.start()
        elif kind == "check":
            self.counter.setText("Quick question")
            self._check_page()
        elif kind == "rule":
            self.counter.setText("Remember")
            self.body.addWidget(label("Remember STOP", name="title"))
            if les.rule_line:
                self.body.addWidget(label(fill(les.rule_line), name="subtitle"))
            reminder = rules.move_reminder(les.move)
            if reminder:
                self.body.addWidget(label(fill(reminder), name="info"))
            self.body.addWidget(RuleCard(self.ctx))
            self._speech = " ".join(x for x in (fill(les.rule_line), fill(reminder), fill(rules.STOP.spoken())) if x)
        else:
            self._done_page()
        if kind != "activity":
            self.body.addStretch(1)
        if kind != "done":
            self.ctx.state.set_place(les.id, i)
        self._update_buttons()
        if self.ctx.speaker:
            if kind == "activity":
                self.ctx.speaker.stop()
            else:
                self.ctx.speaker.say(self._speech)

    def _check_page(self) -> None:
        les = self.lesson
        q = self.ctx.fill(les.check["question"])
        self.body.addWidget(label(q, name="title"))
        fb = label("", name="info")
        fb.hide()
        btns = []
        choices = self.cur.check_choices(les, self.ctx)
        right = next(t for t, ok in choices if ok)

        def pick(text: str, ok: bool, btn) -> None:
            for b, (_, o) in zip(btns, choices):
                b.setEnabled(False)
                if o and not ok and b is not btn and _ == right:
                    set_style(b, "good")
            set_style(btn, "good" if ok else "bad")
            msg = "That's right!" if ok else f"Good try. The answer is: {right}"
            fb.setText(msg)
            set_style(fb, "ok" if ok else "warn")
            fb.show()
            if self.ctx.speaker:
                self.ctx.speaker.say(msg)

        for text, ok in choices:
            b = button(text, "choice")
            b.clicked.connect(lambda _=False, t=text, o=ok, bb=b: pick(t, o, bb))
            self.body.addWidget(b)
            btns.append(b)
        self.body.addWidget(fb)
        self._speech = q + " " + ". ".join(t for t, _ in choices)

    def _done_page(self) -> None:
        les = self.lesson
        self.ctx.state.mark_done(les.id)
        self.counter.setText("Finished")
        self.body.addWidget(label("🎉", name="icon", wrap=False))
        self.body.addWidget(label("Well done!", name="title"))
        self.body.addWidget(label(f"You finished: {les.title}", name="subtitle"))
        nxt = self.cur.after(les.id, self.ctx.info, self.ctx.state) if not les.is_oops else None
        row = QHBoxLayout()
        if nxt is not None:
            row.addWidget(button(f"Next lesson: {nxt.title}  ›", "primary",
                                 lambda _=False, i=nxt.id: self.open_lesson.emit(i)))
        row.addWidget(button("⌂  Home", on_click=self._home))
        row.addStretch(1)
        self.body.addLayout(row)
        self._speech = f"Well done! You finished {les.title}."


# --- something looks wrong ----------------------------------------------------------------------

class HelpScreen(Screen):
    go_home = Signal()
    open_lesson = Signal(str)

    SCREEN_STEPS = ["Don't call the number, and don't type anything.",
                    "Close it: hold the Alt key and press F4.",
                    "If it won't close, hold the power button until the computer turns off. That is safe.",
                    "Call [Helper] and say what happened."]
    PERSON_STEPS = ["Hang up, or stop replying.",
                    "Don't send money, codes or gift cards. Don't log in anywhere.",
                    "Don't let anyone into your computer.",
                    "Call [Helper] on the number you already have."]

    def __init__(self, ctx: Context, cur: Curriculum):
        super().__init__()
        self.ctx, self.cur = ctx, cur
        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(40, 24, 40, 24)
        self._speech = ""

    def start(self) -> None:
        self._page("ask")

    def read_aloud(self) -> str:
        return self._speech

    ASK = [("💻", "A message on the screen", "says to call, pay or log in", "quadAmber", "screen"),
           ("📞", "Someone wants money", "a code, or to get into my computer", "quadAmber", "person"),
           ("😟", "I think I've been scammed", "what to do now", "quadGreen", "scammed"),
           ("🔧", "My computer is acting odd", "quick fixes", "quadWhite", "oops")]

    def _page(self, which: str) -> None:
        clear_layout(self.outer)
        fill = self.ctx.fill
        self.which = which
        row = QHBoxLayout()
        row.addWidget(button("⌂  Home", on_click=self.go_home.emit))
        if which != "ask":
            row.addWidget(button("‹  Back", on_click=lambda: self._page("ask")))
        row.addWidget(label("Something looks wrong", name="subtitle"), 1)
        self.outer.addLayout(row)
        if which == "ask":
            q = "It's going to be all right. What's happening?"
            self.outer.addWidget(label(q, name="title"))
            grid = QGridLayout()
            grid.setSpacing(18)
            for i, (icon, title, sub, style, target) in enumerate(self.ASK):
                fn = (lambda: self.open_lesson.emit("4.10")) if target == "scammed" else (lambda t=target: self._page(t))
                grid.addWidget(Tile(icon, title, sub, style, lambda _=False, f=fn: f(), size="lesson"), i // 2, i % 2)
            for k in (0, 1):
                grid.setRowStretch(k, 1)
            self.outer.addLayout(grid, 1)
            self._speech = q + " " + ". ".join(f"{t}, {s}" for _, t, s, _, _ in self.ASK)
            self.set_key([("A big square", "pick the one that fits"), HOME_KEY])
        elif which in ("screen", "person"):
            inner = QWidget()
            lay = QVBoxLayout(inner)
            head = ("That is very likely a scam. Your computer is fine." if which == "screen"
                    else "That is a scam. Real banks, police and family don't ask like this.")
            lay.addWidget(label(head, name="title"))
            steps = self.SCREEN_STEPS if which == "screen" else self.PERSON_STEPS
            for n, s in enumerate(steps, 1):
                lay.addWidget(label(f"{n}.  {fill(s)}", name="subtitle"))
            lay.addSpacing(10)
            lay.addWidget(RuleCard(self.ctx))
            lay.addStretch(1)
            self.outer.addWidget(_scroll(inner), 1)
            self._speech = head + " " + " ".join(fill(s) for s in steps)
            self.set_key([("‹  Back", "the four choices again"), HOME_KEY])
        else:
            q = "Which one is it?"
            self.outer.addWidget(label(q, name="title"))
            tiles = [Tile(les.icon, les.title, f"{les.minutes} min fix", "quadWhite",
                          lambda _=False, i=les.id: self.open_lesson.emit(i), size="lesson")
                     for les in self.cur.by_part(6) if self.cur.visible(les, self.ctx.info, self.ctx.state)]
            pager = PagedTiles(tiles)
            self.outer.addWidget(pager, 1)
            self._speech = q
            key = [("A big square", "opens that fix")]
            if pager.n_pages > 1:
                key.append(("◀  ▶", "more fixes on the next page"))
            self.set_key(key + [("‹  Back", "the four choices again"), HOME_KEY])
        if self.ctx.speaker:
            self.ctx.speaker.say(self._speech)


class WelcomeBack(Screen):
    carry_on = Signal()

    def __init__(self, ctx: Context):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(60, 60, 60, 60)
        lay.addWidget(label("🎉", name="icon", wrap=False))
        lay.addWidget(label("Welcome back!", name="title"))
        lay.addWidget(label("You shut the computer down, turned it on again and opened this app. That's exactly right.",
                            name="subtitle"))
        lay.addWidget(button("Carry on  ›", "primary", self.carry_on.emit), 0, Qt.AlignmentFlag.AlignLeft)
        lay.addStretch(1)
        self.key = [("Carry on  ›", "back to your lesson")]

    def read_aloud(self) -> str:
        return "Welcome back! You shut the computer down, turned it on again and opened this app. That's exactly right."
