import os
import tempfile
from pathlib import Path

# Everything runs offscreen, silent, and in a throwaway folder: tests never touch
# the real Pictures/Downloads folders, never speak, never open Settings.
_TMP = Path(tempfile.mkdtemp(prefix="computer-basics-tests-"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
os.environ["COMPUTER_BASICS_NO_SPEECH"] = "1"
os.environ["COMPUTER_BASICS_NO_OPEN"] = "1"
os.environ["COMPUTER_BASICS_DATA"] = str(_TMP / "data")
os.environ["COMPUTER_BASICS_USERDIRS"] = str(_TMP / "user")
os.environ["COMPUTER_BASICS_FAKE_DRIVES"] = ""
os.environ["COMPUTER_BASICS_FAKE_HW"] = (
    '{"printers": ["Office printer"], "has_camera": false, "has_battery": true, '
    '"has_wifi": true, "has_bluetooth": true, "keyboard_layouts": ["00000409", "00000809"]}'
)

import pytest  # noqa: E402


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    yield app
    for w in QApplication.topLevelWidgets():
        w.close()
        w.deleteLater()
    app.processEvents()


@pytest.fixture()
def tmp_state(tmp_path):
    from computer_basics.state import State
    return State(tmp_path / "state.json")
