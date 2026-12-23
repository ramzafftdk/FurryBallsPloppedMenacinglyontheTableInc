"""The safety rule, STOP, and the five safety moves it covers.

STOP is always shown spelled out: wherever the word appears, its four steps appear too.
"""
from __future__ import annotations

from dataclasses import dataclass

MOVES = ("stop", "ask", "login", "send", "wait")

ENDING = "Call [Helper] first: [phone number]. Nothing is too urgent to wait for [Helper]."


@dataclass(frozen=True)
class RuleStep:
    letter: str
    word: str      # what the letter stands for, e.g. "Tell [Helper]"
    head: str      # bold words on the card, e.g. "Tell [Helper],"
    rest: str      # the rest of the line
    moves: tuple[str, ...]

    def line(self) -> str:
        return f"{self.head} {self.rest}".strip()


@dataclass(frozen=True)
class Rule:
    name: str
    short: str
    steps: tuple[RuleStep, ...]
    first: str

    def letters_for(self, move: str) -> list[RuleStep]:
        return [s for s in self.steps if move in s.moves]

    def covers(self, move: str) -> bool:
        return bool(self.letters_for(move))

    def spelled(self, sep: str = " · ") -> str:
        """'S = Stop · T = Tell [Helper] · O = Only after [Helper] checks · P = Patience'"""
        return sep.join(f"{s.letter} = {s.word}" for s in self.steps)

    def headline(self) -> str:
        """The rule with its meaning, for one-line places such as the home screen."""
        return f"{self.short}  {self.spelled()}"

    def spoken(self) -> str:
        parts = [self.short]
        for s in self.steps:
            parts.append(f"{s.letter} is for {s.line()}")
        parts.append(ENDING)
        return " ".join(parts)


STOP = Rule(
    "STOP", "Weird or scary? STOP.",
    (
        RuleStep("S", "Stop", "Stop.", "Don't click, call back or reply.", ("stop",)),
        RuleStep("T", "Tell [Helper]", "Tell [Helper],",
                 "on the number you already have, never one from the message.", ("ask",)),
        RuleStep("O", "Only after [Helper] checks", "Only after [Helper] checks",
                 "do you log in, pay, or send mail or email.", ("login", "send")),
        RuleStep("P", "Patience", "Patience.", "Nothing real is too urgent.", ("wait",)),
    ),
    "Stop",
)


def move_reminder(move: str) -> str:
    """'That's the T in STOP: Tell [Helper], on the number you already have, ...'"""
    if not move:
        return ""
    steps = STOP.letters_for(move)
    if not steps:
        return ""
    letters = " and ".join(s.letter for s in steps)
    return f"That's the {letters} in STOP: " + " ".join(s.line() for s in steps)
