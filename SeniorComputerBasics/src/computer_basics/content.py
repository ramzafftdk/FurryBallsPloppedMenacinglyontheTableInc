"""Lessons: the doc's text (lessons.json) merged with hand-written extras (extras.json)."""
from __future__ import annotations

import json
import random
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import rules
from .state import State
from .system_info import SystemInfo

CONTENT = Path(__file__).resolve().parent / "content"

SAFETY_EXTRA = "Not sure — ask [Helper]"


@dataclass
class Lesson:
    id: str
    part: int
    part_title: str
    title: str
    tags: list[str]
    minutes: int
    steps: list[str]
    step_buttons: dict[int, dict]
    step_only_if: dict[int, str]
    try_it: str
    try_it_condition: str
    check: dict | None
    check_wrong: list[str]
    rule_line: str
    move: str
    note: str
    win: str
    icon: str
    requires: str
    activity: dict | None
    raw: dict = field(repr=False, default_factory=dict)

    @property
    def is_rule(self) -> bool:
        return "Rule" in self.tags

    @property
    def is_safety(self) -> bool:
        return self.part == 4 or self.is_rule

    @property
    def is_oops(self) -> bool:
        return "Oops" in self.tags

    @property
    def required(self) -> bool:
        return "Required" in self.tags

    @property
    def number(self) -> tuple[int, int]:
        a, b = self.id.split(".")
        return int(a), int(b)


class Curriculum:
    def __init__(self, lessons_path: Path | None = None, extras_path: Path | None = None):
        doc = json.loads((lessons_path or CONTENT / "lessons.json").read_text(encoding="utf-8"))
        extras = json.loads((extras_path or CONTENT / "extras.json").read_text(encoding="utf-8"))
        self.path = list(extras["path"])
        self.path_online_first = list(extras["path_online_first"])
        ex_lessons = extras["lessons"]
        self.lessons: dict[str, Lesson] = {}
        for d in doc:
            ex = ex_lessons.get(d["id"], {})
            steps = [s["text"] for s in d["steps"]]
            for k, v in ex.get("steps", {}).items():
                steps[int(k) - 1] = v
            check = d.get("check")
            if check and ex.get("check_answer"):
                check = dict(check, answer=ex["check_answer"])
            self.lessons[d["id"]] = Lesson(
                id=d["id"], part=d["part"], part_title=d["part_title"], title=d["title"],
                tags=d["tags"], minutes=d["minutes"], steps=steps,
                step_buttons={int(k): v for k, v in ex.get("step_buttons", {}).items()},
                step_only_if={int(k): v for k, v in ex.get("step_only_if", {}).items()},
                try_it=d["try_it"], try_it_condition=d["try_it_condition"],
                check=check, check_wrong=list(ex.get("check_wrong", [])),
                rule_line=ex["rule_line"] if "rule_line" in ex else d.get("rule", ""),
                move=ex.get("move", ""), note=d.get("note", ""), win=d.get("win", ""),
                icon=ex.get("icon", "📘"), requires=ex.get("requires", ""),
                activity=ex.get("activity"), raw=d,
            )
            if self.lessons[d["id"]].rule_line.strip().lower() == "the full card.":
                self.lessons[d["id"]].rule_line = ""

    # ---- lookups ---------------------------------------------------------
    def get(self, lesson_id: str) -> Lesson:
        return self.lessons[lesson_id]

    def ordered(self) -> list[Lesson]:
        return sorted(self.lessons.values(), key=lambda les: les.number)

    def by_part(self, part: int) -> list[Lesson]:
        return [les for les in self.ordered() if les.part == part]

    def visible(self, lesson: Lesson, info: SystemInfo, state: State) -> bool:
        if not lesson.requires:
            return True
        if state["show_all_needed"] and lesson.part == 5:
            return True
        return info.has(lesson.requires)

    def main_path(self, info: SystemInfo, state: State) -> list[Lesson]:
        ids = self.path_online_first if state["already_online"] else self.path
        return [self.lessons[i] for i in ids if self.visible(self.lessons[i], info, state)]

    def next_in_path(self, info: SystemInfo, state: State) -> Lesson | None:
        for les in self.main_path(info, state):
            if not state.is_done(les.id):
                return les
        return None

    def after(self, lesson_id: str, info: SystemInfo, state: State) -> Lesson | None:
        path = self.main_path(info, state)
        ids = [les.id for les in path]
        if lesson_id in ids:
            for les in path[ids.index(lesson_id) + 1:]:
                if not state.is_done(les.id):
                    return les
        return None

    def check_choices(self, lesson: Lesson, ctx: "Context") -> list[tuple[str, bool]]:
        """Answer buttons: the right answer, the wrong ones, and for safety lessons
        'Not sure — ask [Helper]', which always counts as right."""
        if not lesson.check:
            return []
        choices = [(ctx.fill(lesson.check["answer"]), True)]
        choices += [(ctx.fill(w), False) for w in lesson.check_wrong]
        rnd = random.Random(lesson.id)          # same order every time for a lesson
        rnd.shuffle(choices)
        if lesson.is_safety:
            choices.append((ctx.fill(SAFETY_EXTRA), True))
        return choices


class Context:
    """Everything a screen needs to personalise text."""

    def __init__(self, state: State, info: SystemInfo):
        self.state = state
        self.info = info
        self.speaker = None  # set by the app; activities read aloud through it

    @property
    def rule(self) -> rules.Rule:
        return rules.STOP

    @property
    def rule_headline(self) -> str:
        """'Weird or scary? STOP.  S = Stop · T = Tell Sam · ...' (always spelled out)."""
        return self.fill(rules.STOP.headline())

    def fill(self, text: str) -> str:
        st = self.state
        helper = st["helper_name"].strip()
        phone = st["helper_phone"].strip()
        values = {
            "rule_first": rules.STOP.first,
            "rule_spelled": rules.STOP.spelled(),
            "at_key": self.info.at_key,
            "browser": self.info.browser or "the one on your taskbar",
            "fraud_contact": st["fraud_contact"].strip() or "ask [Helper] where to report it.",
            "currency": _currency(),
            "windows": self.info.windows_name,
        }
        text = re.sub(r"\{(\w+)\}", lambda m: str(values.get(m.group(1), m.group(0))), text)
        text = text.replace("[phone number]", phone or "the number you already have")
        if helper:
            text = text.replace("[Helper]'s", f"{helper}'s").replace("[Helper]", helper)
        else:
            text = text.replace("Ask [Helper]", "Ask your helper").replace("ask [Helper]", "ask your helper")
            text = text.replace("Call [Helper]", "Call your helper").replace("Tell [Helper]", "Tell your helper")
            text = text.replace("[Helper]'s", "your helper's").replace("[Helper]", "your helper")
        return text


def _currency() -> str:
    try:
        from PySide6.QtCore import QLocale
        sym = QLocale.system().currencySymbol(QLocale.CurrencySymbolFormat.CurrencySymbol)
        return sym or "$"
    except Exception:
        return "$"
