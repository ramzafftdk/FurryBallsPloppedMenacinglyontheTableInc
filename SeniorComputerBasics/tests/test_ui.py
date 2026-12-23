"""Offscreen walk-through of every screen, every lesson page and the practice activities."""
import pytest
from PySide6.QtCore import QUrl

from computer_basics import activities, assets
from computer_basics.app import build
from computer_basics.content import Context
from computer_basics.system_info import SystemInfo, user_folder


@pytest.fixture(scope="module")
def win(qapp):
    _app, w = build(["test"])
    st = w.ctx.state
    st.data.update({"setup_done": True, "helper_name": "Sam", "helper_phone": "555 0123", "person_name": "Rose"})
    st.save()
    w.resize(1300, 850)
    w.show()
    yield w
    w.close()


def test_first_run_setup_is_one_question_at_a_time(qapp, tmp_path, monkeypatch):
    from computer_basics.helper_setup import QUESTIONS
    monkeypatch.setenv("COMPUTER_BASICS_DATA", str(tmp_path))
    _app, w = build(["test"])
    w.start()
    wiz = w.helper
    assert w.stack.currentWidget() is wiz and wiz.i == -1          # the welcome page
    wiz.next_btn.click()                                          # Start
    seen = []
    while wiz.i >= 0:
        q = QUESTIONS[wiz.i]
        seen.append(q["key"])
        if q["kind"] == "text" and q["key"] in ("helper_name", "helper_phone"):
            wiz.field.setText({"helper_name": "Sam", "helper_phone": "555 0123"}[q["key"]])
        elif q["kind"] in ("choice", "size", "speed"):
            wiz._choose(q, q["options"][0][1], wiz.choice_btns[0])
            if q["key"] == "voice":
                wiz.answers["voice"] = False                        # skip the speed question
        wiz._next()
    assert seen[0] == "person_name" and "voice_rate" not in seen    # hidden when reading aloud is off
    assert len(seen) == len(QUESTIONS) - 1
    assert wiz.i == -2                                            # summary
    wiz.next_btn.click()                                          # Finish and start
    st = w.ctx.state
    assert st["setup_done"] and st["helper_name"] == "Sam" and st["fraud_contact"] == "ReportFraud.ftc.gov"
    assert w.stack.currentWidget() is w.home
    w.close()


def test_setup_requires_helper_name(qapp, tmp_path, monkeypatch):
    from computer_basics.helper_setup import QUESTIONS
    monkeypatch.setenv("COMPUTER_BASICS_DATA", str(tmp_path))
    _app, w = build(["test"])
    wiz = w.helper
    wiz.start_first_run()
    n = next(i for i, q in enumerate(QUESTIONS) if q["key"] == "helper_name")
    wiz._go(n)
    wiz.field.setText("  ")
    wiz._next()
    assert wiz.i == n and wiz.fb.isVisibleTo(wiz)
    wiz._summary()
    wiz._finish()
    assert not w.ctx.state["setup_done"] and wiz.i == n
    w.close()


def test_summary_change_returns_to_summary(win):
    from computer_basics.helper_setup import QUESTIONS
    wiz = win.helper
    wiz.open_summary()
    n = next(i for i, q in enumerate(QUESTIONS) if q["key"] == "helper_phone")
    wiz._change(n)
    wiz.field.setText("555 9999")
    wiz._next()
    assert wiz.i == -2 and wiz.answers["helper_phone"] == "555 9999"
    assert win.ctx.state["helper_phone"] == "555 0123", "nothing is saved until Save"
    wiz._cancel()


def test_home_is_four_squares_with_stop_spelled_out(win, qapp):
    from PySide6.QtWidgets import QLabel
    from computer_basics.screens import StopBar, Tile
    win.show_home()
    for _ in range(3):
        qapp.processEvents()
    tiles = win.home.findChildren(Tile)
    assert [t.title for t in tiles] == ["Continue", "Learn the basics", "Stay safe", "Something looks wrong"]
    pos = {t.title: (t.x(), t.y()) for t in tiles}
    assert pos["Continue"][1] == pos["Learn the basics"][1] < pos["Stay safe"][1] == pos["Something looks wrong"][1]
    assert pos["Continue"][0] == pos["Stay safe"][0] < pos["Learn the basics"][0]
    bar = win.home.findChild(StopBar)
    texts = " ".join(lab.text() for lab in bar.findChildren(QLabel))
    assert "S = Stop · T = Tell Sam · O = Only after Sam checks · P = Patience" in texts
    assert "Call Sam first: 555 0123" in texts


def test_reminder_every_third_launch(win):
    st = win.ctx.state
    st.data.update({"completed": ["4.2"], "launches": 2})
    win.start()                                     # launch 3
    assert win.stack.currentWidget() is win.reminder
    win.reminder.go_home.emit()
    assert win.stack.currentWidget() is win.home
    win.start()                                     # launch 4: straight home
    assert win.stack.currentWidget() is win.home


def test_home_and_lists(win):
    win.show_home()
    win.show_list("basics")
    win.show_list("safety")
    win.show_help()
    for page in ("screen", "person", "oops", "ask"):
        win.help._page(page)
    win.show_helper_gate()
    win.helper.open_summary()


def _tiles(widget):
    from computer_basics.screens import Tile
    return widget.findChildren(Tile)


def test_learn_the_basics_is_four_topics_on_one_page(win, qapp):
    win.show_list("basics")
    qapp.processEvents()
    topics = _tiles(win.lists)
    assert [t.title for t in topics] == ["First steps", "Everyday Windows", "Internet and email", "When you need it"]
    topics[0].click()
    assert win.lists.part == 1
    lessons = _tiles(win.lists)
    assert [t.title for t in lessons] == [les.title for les in win.cur.by_part(1)]


def test_lessons_page_four_at_a_time_left_and_right(win, qapp):
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    win.show_list("basics")
    win.lists.show_part(2)                                    # 9 lessons -> 3 pages
    pager = win.lists.pager
    assert pager.n_pages == 3 and pager.page == 0
    assert all(len([w for w in p.findChildren(type(pager.tiles[0]))]) <= 4 for p in pager.pages)
    assert not pager.prev_btn.isEnabled() and pager.next_btn.isEnabled()
    pager.next_btn.click()
    assert pager.page == 1 and "Page 2 of 3" in pager.where.text()
    pager.next()
    pager.next()                                              # can't go past the last page
    assert pager.page == 2 and not pager.next_btn.isEnabled()
    pager.prev()
    assert pager.page == 1
    wheel = QWheelEvent(QPointF(10, 10), QPointF(10, 10), QPoint(0, 0), QPoint(0, 120),
                        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
    pager._wheel_at = 0
    pager.eventFilter(pager.area.viewport(), wheel)          # wheel up = back a page
    assert pager.page == 0
    pager.tiles[1].click()
    assert win.player.lesson.id == win.cur.by_part(2)[1].id
    win.show_home()


def test_stay_safe_pages_and_stop_bar(win):
    from computer_basics.screens import StopBar
    win.show_list("safety")
    assert win.lists.part == 4 and win.lists.pager.n_pages == 3
    assert win.lists.findChild(StopBar) is not None
    assert not any(c == "‹  Topics" for c, _ in win.lists.key)


def test_every_screen_has_a_navigation_key(win, qapp):
    def key_text():
        qapp.processEvents()
        assert win.navkey.isVisibleTo(win), "the key must show on every screen"
        assert "How&nbsp;to&nbsp;get&nbsp;around" in win.navkey.text.text()
        return win.navkey.plain()
    win.show_home()
    assert "How to get around" in key_text() and "Home" in key_text()
    win.show_list("basics")
    assert "opens that topic" in key_text()
    win.lists.show_part(5)
    assert "more lessons" in key_text() and "Topics" in key_text()
    win.open_lesson("1.3")
    assert "Hear it again" in key_text() and "Next" in key_text()
    win.player.show_page(win.player.page_index("activity"))
    assert "Skip for now" in key_text()
    win.player.show_page(len(win.player.pages) - 1)
    assert "Next lesson" in key_text()
    win.show_help()
    assert "pick the one that fits" in key_text()
    win.help._page("oops")
    assert "opens that fix" in key_text()
    win.helper.start_first_run()
    win._show(win.helper)
    assert "Start" in key_text()
    win.helper._go(1)
    assert "the question before" in key_text()
    win.helper._summary()
    assert "Change" in key_text()
    win._show(win.welcome)
    assert "Carry on" in key_text()
    win.show_home()


def test_every_lesson_page_renders(win, qapp):
    for les in win.cur.ordered():
        win.open_lesson(les.id)
        assert win.player.pages[-1] == ("done",)
        for i in range(len(win.player.pages)):
            win.player.show_page(i)
            qapp.processEvents()
        if win.player.activity is not None:
            win.player.activity.stop()
        assert win.ctx.state.is_done(les.id)
    win.show_home()


def test_continue_follows_the_path(win):
    st = win.ctx.state
    st.reset_progress()
    win.continue_lessons()
    assert win.player.lesson.id == "1.1"
    win.player.show_page(len(win.player.pages) - 1)
    win.continue_lessons()
    assert win.player.lesson.id == "1.2"
    win.player.show_page(2)
    win.show_home()
    win.continue_lessons()
    assert (win.player.lesson.id, win.player.i) == ("1.2", 2), "resumes mid-lesson"


def test_shutdown_practice_resumes_at_check(win):
    win.ctx.state["resume_after_shutdown"] = "1.7"
    win._after_shutdown()
    assert win.player.lesson.id == "1.7"
    assert win.player.pages[win.player.i][0] == "check"
    assert win.ctx.state["resume_after_shutdown"] == ""


def _make(win, lesson_id):
    les = win.cur.get(lesson_id)
    return activities.create(les.activity, win.ctx, les)


def test_stop_practice(win):
    from computer_basics.widgets import RuleCard
    a = _make(win, "1.2")
    assert a.findChild(RuleCard) is not None, "the STOP card comes first, no choosing"
    a._practise()
    sc = a.stack.currentWidget()
    for _ in range(3):
        run = sc.holder.itemAt(0).widget()
        wrong = next(b for b in run.buttons if not b.text().startswith("Stop, then tell Sam"))
        wrong.click()
        assert not run.answered, "a wrong answer lets them try again"
        good = next(b for b in run.buttons if b.text().startswith("Stop, then tell Sam"))
        good.click()
        if not sc.done:
            sc._next()
    assert sc.done and a.done


def test_rule_page_spells_out_stop(win):
    from PySide6.QtWidgets import QLabel
    win.open_lesson("3.3")
    win.player.show_page(win.player.page_index("rule"))
    texts = [lab.text() for lab in win.player.body_w.findChildren(QLabel)]
    joined = " ".join(texts)
    assert "That's the O in STOP" in joined
    for word in ("Stop.", "Tell Sam,", "Only after Sam checks", "Patience."):
        assert word in joined, word


def test_typing(win):
    a = _make(win, "1.5")
    f = a.fields
    f[0].setText("Rose")
    f[0].returnPressed.emit()
    f[1].setText("Good morning")
    f[2].setText("rose@example.com")
    f[3].setText("My favourite flower is a ")
    f[3].setText("My favourite flower is a rose")
    assert a.done


def test_sort_counts_asking_as_right(win):
    a = _make(win, "4.2")
    for _ in range(len(a.items)):
        a.buttons[-1].click()          # "Not sure — ask Sam" every time
        if not a.done:
            a._next()
    assert a.done and a.right == len(a.items)


def test_pairs_pick_one_chat(win):
    p = _make(win, "4.7")
    for pair in p.pairs:
        p._pick(pair["real"])
        if not p.done:
            p._next()
    assert p.done
    k = _make(win, "4.8")
    k.btns[0].click()
    assert not k.done
    k.btns[1].click()
    assert k.done
    c = _make(win, "4.9")
    for _ in range(4):
        c._more()
    c._stop()
    assert c.done


def test_browser_search_and_tabs(win):
    a = _make(win, "3.1")
    b = a.browser
    b.addr.setText("library opening hours")
    b._typed()
    b._link(QUrl("ad:library-hours-online.example"))
    assert "result" not in a.ok
    b._back()
    b._link(QUrl("go:citylibrary.example/hours"))
    b.addr.setText("wikipedia.org")
    b._typed()
    assert a.done
    t = _make(win, "3.2")
    tb = t.browser
    tb._link(QUrl("newtab:citylibrary.example/events"))
    tb.tabs.setCurrentIndex(0)
    tb._link(QUrl("go:citylibrary.example/visit"))
    tb._back()
    tb._close_tab(1)
    assert t.done


def test_email(win):
    a = _make(win, "3.4")
    a.inbox.setCurrentRow(2)
    a._attachment({"expected": False})
    assert "photo" not in a.ok
    a.inbox.setCurrentRow(0)
    from computer_basics.activities.email_practice import MESSAGES
    a._attachment(MESSAGES[0])
    a._reply(MESSAGES[0])
    a.body.setPlainText("Thank you!")
    a._send()
    a._new()
    a.to.setText("Sam")
    a.body.setPlainText("Hello Sam")
    a._send()
    assert a.done


def test_practice_windows_buttons(win, qapp):
    a = _make(win, "2.2")
    a._open()
    w = a.windows[0]
    a._buttons_state("min")
    a._buttons_state("normal")
    a._buttons_state("max")
    w.close()
    qapp.processEvents()
    assert a.done
    a.stop()


def test_real_task_file_detection(win):
    a = _make(win, "5.3")
    a.start()
    assert (user_folder("pictures") / assets.SUNFLOWER_NAME).exists()
    target = user_folder("pictures") / "Garden photos"
    target.mkdir(exist_ok=True)
    (target / "My sunflower.png").write_bytes(b"x")
    a._poll()
    assert a.done
    a.stop()


def test_usb_practice_flow(win, monkeypatch):
    a = _make(win, "2.7")
    drive = user_folder("pictures").parent / "FAKE_USB"
    drive.mkdir(exist_ok=True)
    monkeypatch.setenv("COMPUTER_BASICS_FAKE_DRIVES", "")
    a.start()
    a._poll()
    assert a.phase == 0
    monkeypatch.setenv("COMPUTER_BASICS_FAKE_DRIVES", str(drive))
    a._poll()
    assert a.phase == 1
    (drive / "Practice photo - sunflower.png").write_bytes(b"x")
    a._poll()
    assert a.phase == 2
    monkeypatch.setenv("COMPUTER_BASICS_FAKE_DRIVES", "")
    a._poll()
    assert a.done
    a.stop()


def test_lock_practice_respects_helper_choice(win):
    win.ctx.state["allow_lock"] = False
    a = _make(win, "1.6")
    assert a.done                      # nothing to do; the helper shows it in person
    win.ctx.state["allow_lock"] = True
    b = _make(win, "1.8")
    assert not b.done
    b._self()
    b._back()
    assert b.done


def test_checklist_saves(win):
    a = _make(win, "4.10")
    from PySide6.QtWidgets import QCheckBox
    boxes = a.findChildren(QCheckBox)
    boxes[0].setChecked(True)
    assert win.ctx.state["checklist"]["4.10"] == [2]


def test_check_page_highlights_answer(win, qapp):
    win.open_lesson("1.3")
    win.player.show_page(win.player.page_index("check"))
    from PySide6.QtWidgets import QPushButton
    btns = [b for b in win.player.body_w.findChildren(QPushButton) if b.objectName() == "choice"]
    wrong = next(b for b in btns if b.text() != "The left one.")
    wrong.click()
    assert any(b.objectName() == "good" and b.text() == "The left one." for b in btns)


def test_step_only_if_hides_layout_step(qapp, tmp_state):
    from computer_basics.content import Curriculum
    from computer_basics.screens import LessonPlayer
    cur = Curriculum()
    one = LessonPlayer(Context(tmp_state, SystemInfo(keyboard_layouts=["00000409"])), cur)
    one.open("6.2")
    two = LessonPlayer(Context(tmp_state, SystemInfo(keyboard_layouts=["00000409", "00000407"])), cur)
    two.open("6.2")
    steps = lambda p: sum(1 for x in p.pages if x[0] == "step")
    assert steps(two) == steps(one) + 1
