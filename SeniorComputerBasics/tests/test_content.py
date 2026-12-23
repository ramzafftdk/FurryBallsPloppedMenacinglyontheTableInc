import json
import sys
from pathlib import Path

import pytest

from computer_basics import rules
from computer_basics.activities import registry
from computer_basics.content import CONTENT, Context, Curriculum
from computer_basics.system_info import SystemInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import import_curriculum  # noqa: E402


@pytest.fixture(scope="module")
def cur():
    return Curriculum()


def test_import_matches_doc_counts():
    lessons = import_curriculum.parse((ROOT / "docs" / "curriculum.md").read_text(encoding="utf-8"))
    per_part = {}
    for les in lessons:
        per_part[les["part"]] = per_part.get(les["part"], 0) + 1
    assert len(lessons) == 56
    assert per_part == {1: 8, 2: 9, 3: 5, 4: 10, 5: 14, 6: 10}


def test_generated_json_is_current():
    fresh = import_curriculum.parse((ROOT / "docs" / "curriculum.md").read_text(encoding="utf-8"))
    saved = json.loads((CONTENT / "lessons.json").read_text(encoding="utf-8"))
    assert fresh == saved, "re-run scripts/import_curriculum.py after editing docs/curriculum.md"


@pytest.mark.parametrize("raw,expected", [
    ('"Click it." Touchpad: tap once.', "Click it. Touchpad: tap once."),
    ('Shift: "Hold it." Caps Lock: "All capitals."', "Shift: Hold it. Caps Lock: All capitals."),
    ('Picture of the mouse or touchpad: "This moves the arrow."', "This moves the arrow."),
    ("Letters and the Space bar.", "Letters and the Space bar."),
    ('\\[Helper\\] set this up.', "[Helper] set this up."),
])
def test_step_text(raw, expected):
    assert import_curriculum.step_text(raw) == expected


def test_every_lesson_is_complete(cur):
    extras = json.loads((CONTENT / "extras.json").read_text(encoding="utf-8"))["lessons"]
    assert set(extras) == set(cur.lessons), "every lesson needs an extras entry and vice versa"
    for les in cur.ordered():
        assert les.steps, les.id
        assert all(s.strip() for s in les.steps), les.id
        if les.check:
            assert les.check_wrong, f"{les.id} needs wrong answers for its check"
            assert les.check["question"] and les.check["answer"], les.id
        if les.activity:
            assert les.activity["type"] in registry(), les.id
        for k in les.step_buttons:
            assert 1 <= k <= len(les.steps), les.id


def test_lessons_with_try_it_have_an_activity(cur):
    for les in cur.ordered():
        if les.try_it:
            assert les.activity, f"{les.id} has a Try it in the doc but no activity"


def test_paths_cover_parts_1_to_4_once(cur):
    expected = sorted(les.id for les in cur.ordered() if les.part in (1, 2, 3, 4))
    for path in (cur.path, cur.path_online_first):
        assert sorted(path) == expected
        assert len(path) == len(set(path)) == 32
        assert path[:2] == ["1.1", "1.2"], "welcome, then the safety rule"


def test_hardware_hides_lessons(cur, tmp_state):
    bare = SystemInfo(windows_build=22631)
    ids = [les.id for les in cur.main_path(bare, tmp_state)]
    assert "2.8" not in ids and "3.5" not in ids        # no printer, no camera
    full = SystemInfo(windows_build=22631, printers=["P"], has_camera=True)
    ids = [les.id for les in cur.main_path(full, tmp_state)]
    assert "2.8" in ids and "3.5" in ids
    assert not cur.visible(cur.get("5.10"), bare, tmp_state)
    tmp_state["show_all_needed"] = True
    assert cur.visible(cur.get("5.10"), bare, tmp_state)


def test_fill_uses_helper_and_rule(tmp_state):
    ctx = Context(tmp_state, SystemInfo(keyboard_layouts=["00000809"]))
    assert ctx.fill("Call [Helper].") == "Call your helper."
    assert "Shift" in ctx.fill("{at_key}") and "'" in ctx.fill("{at_key}")
    tmp_state.data.update({"helper_name": "Sam", "helper_phone": "555 0123"})
    assert ctx.fill("Ask [Helper] on [phone number].") == "Ask Sam on 555 0123."
    assert ctx.fill("{rule_first}, then tell [Helper].") == "Stop, then tell Sam."
    assert ctx.rule_headline == ("Weird or scary? STOP.  S = Stop · T = Tell Sam · "
                                 "O = Only after Sam checks · P = Patience")


def test_safety_checks_offer_ask_helper(cur, tmp_state):
    tmp_state.data["helper_name"] = "Sam"
    ctx = Context(tmp_state, SystemInfo())
    choices = cur.check_choices(cur.get("4.2"), ctx)
    assert ("Not sure — ask Sam", True) in choices
    assert sum(ok for _, ok in choices) == 2
    plain = cur.check_choices(cur.get("1.3"), ctx)
    assert sum(ok for _, ok in plain) == 1
    assert choices == cur.check_choices(cur.get("4.2"), ctx), "answer order is stable"


def test_stop_covers_every_move_and_is_spelled_out():
    r = rules.STOP
    for move in rules.MOVES:
        assert r.covers(move), move
    assert r.name == "".join(s.letter for s in r.steps) == "STOP"
    assert r.spelled() == "S = Stop · T = Tell [Helper] · O = Only after [Helper] checks · P = Patience"
    assert rules.move_reminder("ask").startswith("That's the T in STOP: Tell [Helper],")
    assert rules.move_reminder("login").startswith("That's the O in STOP")
    for s in r.steps:
        assert f"{s.letter} is for" in r.spoken()


def test_doc_no_longer_offers_other_rules():
    text = (ROOT / "docs" / "curriculum.md").read_text(encoding="utf-8")
    assert "CALM" not in text and "PAUSE" not in text
    les = Curriculum().get("1.2")
    assert les.title == "Your safety rule: STOP" and les.activity["type"] == "rule_practice"
    assert any("STOP: Stop, Tell [Helper], Only after [Helper] checks, Patience" in s for s in les.steps)


def test_rule_moves_in_extras_are_valid(cur):
    for les in cur.ordered():
        if les.move:
            assert les.move in rules.MOVES, les.id
