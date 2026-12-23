"""Settings and progress, saved as one JSON file on this computer only."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

DEFAULTS: dict[str, Any] = {
    "setup_done": False,
    "person_name": "",
    "helper_name": "",
    "helper_phone": "",
    "helper_photo": "",
    "country": "",
    "fraud_contact": "",
    "pointer": "mouse",            # mouse | touchpad
    "already_online": False,
    "allow_lock": False,
    "text_size": "large",          # normal | large | xlarge
    "voice": True,
    "voice_rate": -1,
    "rule": "",                    # CALM | PAUSE | STOP, chosen in lesson 1.2
    "show_all_needed": False,
    "completed": [],
    "current": {"lesson": "", "page": 0},
    "resume_after_shutdown": "",
    "checklist": {},
    "launches": 0,
}

COUNTRY_CONTACTS = {
    "United States": "ReportFraud.ftc.gov",
    "Canada": "Canadian Anti-Fraud Centre: 1-888-495-8501",
    "Australia": "scamwatch.gov.au",
    "United Kingdom": "Call your bank on 159, then ask [Helper] where to report it.",
    "Other": "",
}


def data_dir() -> Path:
    override = os.environ.get("COMPUTER_BASICS_DATA")
    if override:
        p = Path(override)
    else:
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        p = Path(base) / "ComputerBasics"
    p.mkdir(parents=True, exist_ok=True)
    return p


class State:
    def __init__(self, path: Path | None = None):
        self.path = path or (data_dir() / "state.json")
        self.data: dict[str, Any] = json.loads(json.dumps(DEFAULTS))
        if self.path.exists():
            try:
                saved = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(saved, dict):
                    self.data.update({k: v for k, v in saved.items() if k in DEFAULTS})
            except (OSError, ValueError):
                pass  # a damaged file must never stop the app; start fresh

    def __getitem__(self, key: str) -> Any:
        return self.data[key]

    def __setitem__(self, key: str, value: Any) -> None:
        self.data[key] = value
        self.save()

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=1, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)

    # progress -----------------------------------------------------------
    def is_done(self, lesson_id: str) -> bool:
        return lesson_id in self.data["completed"]

    def mark_done(self, lesson_id: str) -> None:
        if lesson_id not in self.data["completed"]:
            self.data["completed"].append(lesson_id)
        if self.data["current"].get("lesson") == lesson_id:
            self.data["current"] = {"lesson": "", "page": 0}
        self.save()

    def set_place(self, lesson_id: str, page: int) -> None:
        self.data["current"] = {"lesson": lesson_id, "page": page}
        self.save()

    def reset_progress(self) -> None:
        self.data["completed"] = []
        self.data["current"] = {"lesson": "", "page": 0}
        self.data["checklist"] = {}
        self.data["resume_after_shutdown"] = ""
        self.save()

    @property
    def helper(self) -> str:
        return self.data["helper_name"].strip() or "your helper"
