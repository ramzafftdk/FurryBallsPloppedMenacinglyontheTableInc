"""A pretend web browser: address bar, search with a Sponsored advert, tabs and Back."""
from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QTabBar, QTextBrowser, QVBoxLayout, QWidget

from .. import theme
from ..widgets import button, label
from .base import Activity

PAGES = {
    "start": ("New tab", "<h2>Practice browser</h2><p>This is a pretend browser for practice. "
                         "Type in the long box at the top, then press Enter.</p>"),
    "wikipedia.org": ("Wikipedia", "<h2>Wikipedia</h2><p><i>The free encyclopedia.</i></p>"
                                   "<p>(A practice page. You typed the address yourself, well done!)</p>"),
    "citylibrary.example/hours": ("City Library: opening hours",
                                  "<h2>City Library</h2><p><b>Opening hours</b><br>Monday to Friday: 9am to 6pm<br>"
                                  "Saturday: 10am to 4pm<br>Sunday: closed</p>"
                                  "<p><a href='go:citylibrary.example/visit'>Visiting the library</a></p>"
                                  "<p><a href='newtab:citylibrary.example/events'>Events this month</a> "
                                  "<i>(opens in a new tab)</i></p>"),
    "citylibrary.example/visit": ("Visiting the library",
                                  "<h2>Visiting the library</h2><p>Free to visit. Large-print books are by the door.</p>"),
    "citylibrary.example/events": ("Library events",
                                   "<h2>Events this month</h2><p>Tuesday: computer help club, 2pm.<br>"
                                   "Thursday: book club, 11am.</p>"),
    "weather.example": ("Weather", "<h2>Weather tomorrow</h2><p>Sunny spells, light breeze.</p>"),
    "library-hours-online.example": ("Library Hours Online",
                                 f"<div style='background:{theme.AMBER_SOFT};padding:12px'><b>This was the Sponsored advert.</b> "
                                 "It wants your card details to 'book' a visit. Real library hours are free to see. "
                                 "Press Back and choose a result below the advert.</div>"
                                 "<h2>Book your library visit now!</h2><p>Only 4.99 per visit. Enter your card number…</p>"),
}


def search_page(query: str) -> tuple[str, str]:
    q = query.strip() or "library opening hours"
    html = (f"<p style='color:{theme.MUTED}'>Results for: <b>{q}</b></p>"
            f"<div style='background:{theme.AMBER_SOFT};padding:10px'><small><b>Sponsored</b></small><br>"
            "<a href='ad:library-hours-online.example'>Official Library Hours: Book Now</a><br>"
            "<small>library-hours-online.example</small></div>"
            "<p><a href='go:citylibrary.example/hours'>City Library: opening hours</a><br>"
            "<small>citylibrary.example/hours</small></p>"
            "<p><a href='go:wikipedia.org'>Public library: Wikipedia</a><br><small>wikipedia.org</small></p>"
            "<p><a href='go:weather.example'>Weather tomorrow</a><br><small>weather.example</small></p>")
    return (f"{q}: Search", html)


class MiniBrowser(QWidget):
    def __init__(self, on_event, start: str = "start"):
        super().__init__()
        self.on_event = on_event
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.tabs = QTabBar()
        self.tabs.setTabsClosable(True)
        self.tabs.setExpanding(False)
        self.tabs.tabCloseRequested.connect(self._close_tab)
        self.tabs.currentChanged.connect(self._tab_changed)
        lay.addWidget(self.tabs)
        bar = QHBoxLayout()
        bar.setContentsMargins(8, 8, 8, 8)
        self.back = button("←", on_click=self._back)
        self.back.setToolTip("Back")
        self.addr = QLineEdit()
        self.addr.setPlaceholderText("Type an address or search")
        self.addr.returnPressed.connect(self._typed)
        star = button("☆", on_click=lambda: self.on_event("star"))
        bar.addWidget(self.back)
        bar.addWidget(self.addr, 1)
        bar.addWidget(star)
        frame = QWidget()
        frame.setLayout(bar)
        frame.setStyleSheet("background: #eef2f6;")
        lay.addWidget(frame)
        self.view = QTextBrowser()
        self.view.setOpenLinks(False)
        self.view.anchorClicked.connect(self._link)
        self.view.setMinimumHeight(300)
        lay.addWidget(self.view, 1)
        self.histories: list[dict] = []
        self._quiet = False
        self._new_tab(start)

    # tabs -------------------------------------------------------------------
    def _new_tab(self, key: str) -> None:
        self.histories.append({"pages": [key], "i": 0})
        self._quiet = True
        idx = self.tabs.addTab(self._title(key))
        self.tabs.setCurrentIndex(idx)
        self._quiet = False
        self._render()

    def _close_tab(self, idx: int) -> None:
        if self.tabs.count() <= 1:
            self.on_event("last_tab")
            return
        self._quiet = True
        self.histories.pop(idx)
        self.tabs.removeTab(idx)
        self._quiet = False
        self._render()
        self.on_event("closed_tab")

    def _tab_changed(self, _idx: int) -> None:
        if self._quiet:
            return
        self._render()
        self.on_event("switched")

    # navigation ---------------------------------------------------------------
    def _cur(self) -> dict:
        return self.histories[self.tabs.currentIndex()]

    def _title(self, key: str) -> str:
        if key.startswith("search:"):
            return search_page(key[7:])[0]
        return PAGES.get(key, ("Not found", ""))[0]

    def go(self, key: str) -> None:
        h = self._cur()
        h["pages"] = h["pages"][: h["i"] + 1] + [key]
        h["i"] += 1
        self._render()

    def _render(self) -> None:
        h = self._cur()
        key = h["pages"][h["i"]]
        if key.startswith("search:"):
            title, html = search_page(key[7:])
            self.addr.setText(key[7:])
        elif key in PAGES:
            title, html = PAGES[key]
            self.addr.setText("" if key == "start" else key)
        else:
            title, html = ("Not found", f"<h2>We couldn't find that practice page.</h2>"
                                        "<p>Try typing <b>wikipedia.org</b>, or type some words to search.</p>")
            self.addr.setText(key)
        self.tabs.setTabText(self.tabs.currentIndex(), title[:28])
        self.view.setHtml(f"<div style='font-size:{theme.base_size('large')}pt'>{html}</div>")
        self.back.setEnabled(h["i"] > 0)

    def _back(self) -> None:
        h = self._cur()
        if h["i"] > 0:
            h["i"] -= 1
            self._render()
            self.on_event("back")

    def _typed(self) -> None:
        text = self.addr.text().strip()
        if not text:
            return
        key = text.lower().removeprefix("https://").removeprefix("http://").removeprefix("www.").rstrip("/")
        if " " in key or "." not in key:
            self.go("search:" + text)
            self.on_event("searched")
        else:
            self.go(key)
            self.on_event("typed_address" if key in PAGES else "typed_unknown")

    def _link(self, url: QUrl) -> None:
        scheme, target = url.scheme(), url.path()
        if scheme == "go":
            self.go(target)
            self.on_event("result")
        elif scheme == "newtab":
            self._new_tab(target)
            self.on_event("new_tab")
        elif scheme == "ad":
            self.go(target)
            self.on_event("ad")


class Browser(Activity):
    TASKS = {
        "search": [("searched", "Click in the long box at the top, type library opening hours, then press Enter."),
                   ("result", "Skip the Sponsored advert. Click City Library: opening hours."),
                   ("typed_address", "Now type wikipedia.org in the long box and press Enter.")],
        "tabs": [("new_tab", "Click Events this month. It opens in a new tab."),
                 ("switched", "Click the first tab, at the top, to go back to it."),
                 ("back", "Click Visiting the library, then press the Back arrow (←)."),
                 ("closed_tab", "Close one tab with the small X on the tab.")],
    }

    def __init__(self, spec, ctx, lesson):
        super().__init__(spec, ctx, lesson)
        self.mode = spec.get("mode", "search")
        self.tasks = self.TASKS[self.mode]
        row = QHBoxLayout()
        side = QVBoxLayout()
        side.addWidget(label("Your jobs:", name="subtitle"))
        self.ticks = {}
        for key, text in self.tasks:
            r = QHBoxLayout()
            t = label("○", wrap=False)
            t.setFixedWidth(46)
            r.addWidget(t, 0, Qt.AlignmentFlag.AlignTop)
            r.addWidget(label(text), 1)
            side.addLayout(r)
            self.ticks[key] = t
        self.fb = self.feedback_label()
        side.addWidget(self.fb)
        side.addStretch(1)
        start = "citylibrary.example/hours" if self.mode == "tabs" else "start"
        self.browser = MiniBrowser(self._event, start)
        self.browser.setStyleSheet(f"MiniBrowser {{ border: 2px solid {theme.LINE}; }}")
        row.addWidget(self.browser, 3)
        row.addLayout(side, 2)
        self.lay.addLayout(row, 1)
        self.ok: set[str] = set()

    def _event(self, name: str) -> None:
        if name == "ad":
            self.show_feedback(self.fb, None, "That was the Sponsored advert. Press Back (←) and choose a result below it.")
            return
        if name == "star":
            self.show_feedback(self.fb, True, "Saved to your bookmarks.")
            return
        if name == "last_tab":
            self.show_feedback(self.fb, None, "That's the last tab, so it stays open here.")
            return
        if name == "typed_unknown":
            self.show_feedback(self.fb, None, "That page isn't in the practice browser. Try wikipedia.org.")
            return
        if self.mode == "tabs" and name == "switched" and "new_tab" not in self.ok:
            return
        if name in self.ticks and name not in self.ok:
            self.ok.add(name)
            self.ticks[name].setText("✅")
            if len(self.ok) == len(self.tasks):
                self.show_feedback(self.fb, True, "Well done! You've done every job.")
                self.finish()

    def read_aloud(self) -> str:
        return " ".join(t for _, t in self.tasks)
