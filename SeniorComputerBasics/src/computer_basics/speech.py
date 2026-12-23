"""Read-aloud with the voice built into Windows (SAPI). Works offline.

If the voice can't start (or COMPUTER_BASICS_NO_SPEECH is set, as in tests),
everything here quietly does nothing.
"""
from __future__ import annotations

import os
import re

SVSF_ASYNC = 1
SVSF_PURGE = 2


class Speaker:
    def __init__(self, enabled: bool = True, rate: int = -1):
        self.enabled = enabled
        self._voice = None
        if os.environ.get("COMPUTER_BASICS_NO_SPEECH"):
            return
        try:
            import comtypes.client
            self._voice = comtypes.client.CreateObject("SAPI.SpVoice")
            self._voice.Rate = rate
        except Exception:
            self._voice = None

    @property
    def available(self) -> bool:
        return self._voice is not None

    def set_rate(self, rate: int) -> None:
        if self._voice is not None:
            try:
                self._voice.Rate = max(-5, min(5, rate))
            except Exception:
                pass

    def say(self, text: str, force: bool = False) -> None:
        if self._voice is None or not (self.enabled or force) or not text:
            return
        text = re.sub(r"\s+", " ", text.replace("→", ",").replace("·", ","))
        try:
            self._voice.Speak(text, SVSF_ASYNC | SVSF_PURGE)
        except Exception:
            pass

    def stop(self) -> None:
        if self._voice is None:
            return
        try:
            self._voice.Speak("", SVSF_ASYNC | SVSF_PURGE)
        except Exception:
            pass
