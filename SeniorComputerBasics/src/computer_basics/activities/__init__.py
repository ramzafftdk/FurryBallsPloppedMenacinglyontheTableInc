"""Practice activities ("Try it"). Each lesson's extras.json entry names one type."""
from __future__ import annotations

from .base import Activity


def registry() -> dict[str, type[Activity]]:
    from . import browser, choices, email_practice, games, realworld, windows_practice
    return {
        "balloons": games.Balloons,
        "mouse_skills": games.MouseSkills,
        "typing": games.Typing,
        "practice_form": games.PracticeForm,
        "password_builder": games.PasswordBuilder,
        "rule_practice": choices.RulePractice,
        "scenes": choices.Scenes,
        "sort": choices.Sort,
        "pairs": choices.Pairs,
        "pick_one": choices.PickOne,
        "chat_story": choices.ChatStory,
        "checklist": choices.Checklist,
        "sequence": choices.Sequence,
        "real_task": realworld.RealTask,
        "lock_practice": realworld.LockPractice,
        "shutdown_practice": realworld.ShutdownPractice,
        "usb_practice": realworld.UsbPractice,
        "sound_practice": realworld.SoundPractice,
        "print_card": realworld.PrintCard,
        "practice_windows": windows_practice.PracticeWindows,
        "fake_warning": windows_practice.FakeWarning,
        "browser": browser.Browser,
        "email_practice": email_practice.EmailPractice,
    }


def create(spec: dict, ctx, lesson) -> Activity:
    cls = registry()[spec["type"]]
    return cls(spec, ctx, lesson)
