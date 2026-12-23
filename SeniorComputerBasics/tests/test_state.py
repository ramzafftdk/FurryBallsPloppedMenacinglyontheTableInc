from computer_basics.state import State


def test_roundtrip(tmp_path):
    p = tmp_path / "s.json"
    s = State(p)
    s["helper_name"] = "Sam"
    s.set_place("1.3", 2)
    again = State(p)
    assert again["helper_name"] == "Sam"
    assert again["current"] == {"lesson": "1.3", "page": 2}


def test_mark_done_clears_place(tmp_state):
    tmp_state.set_place("1.3", 4)
    tmp_state.mark_done("1.3")
    assert tmp_state.is_done("1.3")
    assert tmp_state["current"]["lesson"] == ""


def test_damaged_file_starts_fresh(tmp_path):
    p = tmp_path / "s.json"
    p.write_text("{not json", encoding="utf-8")
    s = State(p)
    assert s["completed"] == []
    s.save()
    assert State(p)["completed"] == []


def test_unknown_keys_are_ignored(tmp_path):
    p = tmp_path / "s.json"
    p.write_text('{"helper_name": "Sam", "weird": 1}', encoding="utf-8")
    s = State(p)
    assert s["helper_name"] == "Sam" and "weird" not in s.data


def test_reset_keeps_settings(tmp_state):
    tmp_state.data.update({"helper_name": "Sam", "completed": ["1.1"], "rule": "STOP"})
    tmp_state.reset_progress()
    assert tmp_state["completed"] == [] and tmp_state["helper_name"] == "Sam" and tmp_state["rule"] == "STOP"
