"""Computer Basics: start-up, the main window, and screen-to-screen navigation."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PySide6.QtCore import QEvent, QTimer
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QMainWindow, QStackedWidget, QVBoxLayout, QWidget

from . import system_info, theme
from .widgets import NavKey
from .content import Context, Curriculum
from .helper_setup import SetupWizard
from .screens import HelpScreen, HomeScreen, LessonListScreen, LessonPlayer, ReminderScreen, WelcomeBack
from .speech import Speaker
from .state import State

APP_NAME = "Computer Basics"


class MainWindow(QMainWindow):
    def __init__(self, ctx: Context, cur: Curriculum):
        super().__init__()
        self.ctx, self.cur = ctx, cur
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(1000, 700)
        self.stack = QStackedWidget()
        self.navkey = NavKey()
        central = QWidget()
        col = QVBoxLayout(central)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        col.addWidget(self.stack, 1)
        col.addWidget(self.navkey)
        self.setCentralWidget(central)
        self.home = HomeScreen(ctx, cur)
        self.lists = LessonListScreen(ctx, cur)
        self.player = LessonPlayer(ctx, cur)
        self.help = HelpScreen(ctx, cur)
        self.helper = SetupWizard(ctx)
        self.welcome = WelcomeBack(ctx)
        self.reminder = ReminderScreen(ctx, cur)
        for s in (self.home, self.lists, self.player, self.help, self.helper, self.welcome, self.reminder):
            self.stack.addWidget(s)
            s.key_changed.connect(lambda scr=s: self._update_key(scr))
        self.home.go_continue.connect(self.continue_lessons)
        self.home.go_basics.connect(lambda: self.show_list("basics"))
        self.home.go_safety.connect(lambda: self.show_list("safety"))
        self.home.go_help.connect(self.show_help)
        self.home.go_helper.connect(self.show_helper_gate)
        for s in (self.lists, self.player, self.help, self.helper, self.reminder):
            s.go_home.connect(self.show_home)
        for s in (self.lists, self.player, self.help):
            s.open_lesson.connect(self.open_lesson)
        self.helper.saved.connect(self._settings_saved)
        self.welcome.carry_on.connect(self._after_shutdown)
        QShortcut(QKeySequence("Ctrl+Shift+H"), self, activated=lambda: (self.helper.open_summary(), self._show(self.helper)))

    # navigation ---------------------------------------------------------------------
    def _show(self, screen) -> None:
        if self.ctx.speaker:
            self.ctx.speaker.stop()
        self.stack.setCurrentWidget(screen)
        self._update_key(screen)

    def _update_key(self, screen) -> None:
        """The 'How to get around' key always describes the screen that is showing."""
        if self.stack.currentWidget() is screen:
            self.navkey.set_items([(self.ctx.fill(c), self.ctx.fill(m)) for c, m in screen.key])

    def start(self) -> None:
        st = self.ctx.state
        st["launches"] = st["launches"] + 1
        if not st["setup_done"]:
            self.helper.start_first_run()
            self._show(self.helper)
        elif st["resume_after_shutdown"]:
            self._show(self.welcome)
            if self.ctx.speaker:
                self.ctx.speaker.say(self.welcome.read_aloud())
        elif (les := self.reminder.due_lesson()) is not None:
            self.reminder.show_for(les)
            self._show(self.reminder)
            if self.ctx.speaker:
                self.ctx.speaker.say(self.reminder.read_aloud())
        else:
            self.show_home()

    def show_home(self) -> None:
        self.home.refresh()
        self._show(self.home)
        if self.ctx.speaker and self.ctx.state["setup_done"]:
            self.ctx.speaker.say(self.home.read_aloud())

    def show_list(self, mode: str) -> None:
        self.lists.show_mode(mode)
        self._show(self.lists)

    def show_help(self) -> None:
        self._show(self.help)
        self.help.start()

    def show_helper_gate(self) -> None:
        self.helper.gate()
        self._show(self.helper)

    def open_lesson(self, lesson_id: str, page: int = 0) -> None:
        self._show(self.player)
        self.player.open(lesson_id, page)

    def continue_lessons(self) -> None:
        place = self.ctx.state["current"]
        if place.get("lesson") in self.cur.lessons:
            self.open_lesson(place["lesson"], int(place.get("page", 0)))
            return
        nxt = self.cur.next_in_path(self.ctx.info, self.ctx.state)
        if nxt is None:
            self.show_list("basics")
        else:
            self.open_lesson(nxt.id)

    def _after_shutdown(self) -> None:
        lesson_id = self.ctx.state["resume_after_shutdown"]
        self.ctx.state["resume_after_shutdown"] = ""
        if lesson_id in self.cur.lessons:
            self._show(self.player)
            self.player.open(lesson_id)
            if self.player.activity is not None:
                self.player.activity.finish()
            self.player.show_page(self.player.page_index("check") or self.player.page_index("done"))
        else:
            self.show_home()

    def _settings_saved(self) -> None:
        st = self.ctx.state
        theme.apply(QApplication.instance(), st["text_size"])
        if self.ctx.speaker:
            self.ctx.speaker.enabled = st["voice"]
            self.ctx.speaker.set_rate(st["voice_rate"])
        self.show_home()

    def closeEvent(self, e) -> None:
        if self.player.activity is not None:
            self.player.activity.stop()
        if self.ctx.speaker:
            self.ctx.speaker.stop()
        super().closeEvent(e)


def build(argv: list[str] | None = None):
    app = QApplication.instance() or QApplication(argv or sys.argv)
    app.setApplicationName(APP_NAME)
    state = State()
    theme.apply(app, state["text_size"])
    info = system_info.detect()
    ctx = Context(state, info)
    ctx.speaker = Speaker(state["voice"], state["voice_rate"])
    cur = Curriculum()
    win = MainWindow(ctx, cur)
    icon = Path(__file__).resolve().parent / "content" / "icon.png"
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))
    return app, win


def screenshots(out_dir: str) -> int:
    """Render every lesson page and the main screens to PNG files (for checking the layout)."""
    app, win = build([sys.argv[0]])
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    win.resize(1400, 900)
    win.show()
    st = win.ctx.state
    if not st["setup_done"]:
        st.data.update({"setup_done": True, "helper_name": "Sam", "helper_phone": "555 0123", "person_name": "Rose"})
        st.save()

    def snap(name: str) -> None:
        for _ in range(4):          # let scroll areas finish laying out
            app.processEvents()
        win.grab().save(str(out / f"{name}.png"))

    win.helper.start_first_run()
    win._show(win.helper)
    snap("00a-setup-welcome")
    from .helper_setup import QUESTIONS
    for n in range(len(QUESTIONS)):
        win.helper._go(n)
        snap(f"00b-setup-q{n + 1:02d}")
    win.helper._summary()
    snap("00c-setup-summary")
    win.show_home()
    snap("01-home")
    win.show_list("basics")
    snap("02a-topics")
    win.lists.show_part(1)
    snap("02b-first-steps-page1")
    pager = win.lists.pager
    pager.page = 1
    pager._sync()
    pager._fit()
    snap("02c-first-steps-page2")
    win.lists.show_part(5)
    snap("02d-when-you-need-it")
    win.show_list("safety")
    snap("03-safety")
    win.show_help()
    snap("04a-help")
    win.help._page("screen")
    snap("04b-help-screen")
    win.help._page("oops")
    snap("04c-help-oops")
    for les in win.cur.ordered():
        win.open_lesson(les.id)
        for i, page in enumerate(win.player.pages):
            win.player.show_page(i)
            snap(f"L{les.id}-{i:02d}-{page[0]}")
        if win.player.activity is not None:
            win.player.activity.stop()
    teardown(app, win)
    return 0


def teardown(app: QApplication, win: MainWindow) -> None:
    """Delete every window while Qt is still running, so closing the app never crashes."""
    for w in QApplication.topLevelWidgets():
        w.close()
        w.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()


def main() -> int:
    parser = argparse.ArgumentParser(prog="computer-basics")
    parser.add_argument("--screenshots", metavar="DIR", help="render every screen to PNG files and exit")
    args, _ = parser.parse_known_args()
    if args.screenshots:
        return screenshots(args.screenshots)
    app, win = build()
    win.showMaximized()
    QTimer.singleShot(0, win.start)
    code = app.exec()
    teardown(app, win)
    del win
    return code


if __name__ == "__main__":
    raise SystemExit(main())
