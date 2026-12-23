"""Read-only checks of this computer: Windows version, hardware, user folders.

Nothing here changes a setting. Tests can fake the hardware with the
COMPUTER_BASICS_FAKE_HW environment variable (JSON) and the user folders with
COMPUTER_BASICS_USERDIRS (a folder that holds Pictures, Downloads, ...).
"""
from __future__ import annotations

import ctypes
import json
import os
import sys
import time
import uuid
from ctypes import wintypes
from dataclasses import dataclass, field
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"

# Where the @ key is, by keyboard layout id (KLID). Unknown layouts get a general hint.
AT_KEY = {
    "00000409": "hold Shift and press 2",                      # US
    "00004009": "hold Shift and press 2",                      # India
    "00001009": "hold Shift and press 2",                      # Canadian (US-style)
    "00000809": "hold Shift and press the ' key, next to Enter",  # United Kingdom
    "00001809": "hold Shift and press the ' key, next to Enter",  # Irish
    "00000407": "hold AltGr and press Q",                      # German
    "0000040C": "hold AltGr and press 0",                      # French
    "0000040A": "hold AltGr and press 2",                      # Spanish
    "0000080A": "hold AltGr and press Q",                      # Latin American
    "00000410": "hold AltGr and press the ò key",              # Italian
    "00020409": "hold Shift and press 2",                      # US International
}
AT_KEY_DEFAULT = "look for the @ symbol on a key; you may need to hold Shift or AltGr while you press it"

BROWSERS = {
    "msedge": "Microsoft Edge", "chrome": "Google Chrome", "firefox": "Firefox",
    "opera": "Opera", "brave": "Brave", "vivaldi": "Vivaldi",
}

VIRTUAL_PRINTERS = ("pdf", "xps", "onenote", "fax", "send to")


@dataclass
class SystemInfo:
    windows_build: int = 0
    has_battery: bool = False
    screens: int = 1
    printers: list[str] = field(default_factory=list)
    has_camera: bool = False
    has_wifi: bool = False
    has_bluetooth: bool = False
    keyboard_layouts: list[str] = field(default_factory=list)
    browser: str = ""

    @property
    def is_win11(self) -> bool:
        return self.windows_build >= 22000

    @property
    def windows_name(self) -> str:
        return "Windows 11" if self.is_win11 else "Windows 10"

    @property
    def multi_layout(self) -> bool:
        return len(self.keyboard_layouts) > 1

    @property
    def at_key(self) -> str:
        if self.keyboard_layouts:
            return AT_KEY.get(self.keyboard_layouts[0].upper(), AT_KEY_DEFAULT)
        return AT_KEY_DEFAULT

    def has(self, requirement: str) -> bool:
        return {
            "printer": bool(self.printers),
            "camera": self.has_camera,
            "laptop": self.has_battery,
            "wifi": self.has_wifi,
            "bluetooth": self.has_bluetooth,
            "multi_layout": self.multi_layout,
            "": True,
        }.get(requirement, True)


# --- detection -------------------------------------------------------------

def _build() -> int:
    try:
        return sys.getwindowsversion().build  # type: ignore[attr-defined]
    except AttributeError:
        return 0


class _PowerStatus(ctypes.Structure):
    _fields_ = [("ACLineStatus", ctypes.c_byte), ("BatteryFlag", ctypes.c_byte),
                ("BatteryLifePercent", ctypes.c_byte), ("SystemStatusFlag", ctypes.c_byte),
                ("BatteryLifeTime", wintypes.DWORD), ("BatteryFullLifeTime", wintypes.DWORD)]


def _battery() -> bool:
    if not IS_WINDOWS:
        return False
    st = _PowerStatus()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(st)):
        return False
    flag = st.BatteryFlag & 0xFF
    return flag not in (128, 255)  # 128 = no system battery, 255 = unknown


def _keyboard_layouts() -> list[str]:
    if not IS_WINDOWS:
        return []
    user32 = ctypes.windll.user32
    buf = ctypes.create_unicode_buffer(9)
    first = ""
    if user32.GetKeyboardLayoutNameW(buf):
        first = buf.value.upper()
    n = user32.GetKeyboardLayoutList(0, None)
    handles = (wintypes.HANDLE * max(n, 1))()
    n = user32.GetKeyboardLayoutList(n, handles)
    layouts = []
    for i in range(n):
        h = handles[i] or 0
        lang = h & 0xFFFF
        device = (h >> 16) & 0xFFFF
        klid = f"{(device if device & 0xF000 != 0xF000 else lang):08X}"
        layouts.append(klid)
    if first:
        layouts = [first] + [k for k in layouts if k != first]
    return layouts


def _wifi() -> bool:
    if not IS_WINDOWS:
        return False
    try:
        wlan = ctypes.windll.wlanapi
    except OSError:
        return False
    handle = wintypes.HANDLE()
    version = wintypes.DWORD()
    if wlan.WlanOpenHandle(2, None, ctypes.byref(version), ctypes.byref(handle)) != 0:
        return False
    try:
        plist = ctypes.c_void_p()
        if wlan.WlanEnumInterfaces(handle, None, ctypes.byref(plist)) != 0 or not plist.value:
            return False
        count = ctypes.cast(plist, ctypes.POINTER(wintypes.DWORD))[0]
        wlan.WlanFreeMemory(plist)
        return count > 0
    finally:
        wlan.WlanCloseHandle(handle, None)


class _BtFindRadioParams(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD)]


def _bluetooth() -> bool:
    if not IS_WINDOWS:
        return False
    try:
        bt = ctypes.WinDLL("bthprops.cpl")
    except OSError:
        return False
    params = _BtFindRadioParams(ctypes.sizeof(_BtFindRadioParams))
    radio = wintypes.HANDLE()
    bt.BluetoothFindFirstRadio.restype = wintypes.HANDLE
    find = bt.BluetoothFindFirstRadio(ctypes.byref(params), ctypes.byref(radio))
    if not find:
        return False
    ctypes.windll.kernel32.CloseHandle(radio)
    bt.BluetoothFindRadioClose(wintypes.HANDLE(find))
    return True


def _browser() -> str:
    if not IS_WINDOWS:
        return ""
    import winreg
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice")
        prog = winreg.QueryValueEx(key, "ProgId")[0].lower()
    except OSError:
        return ""
    for k, name in BROWSERS.items():
        if k in prog or (k == "msedge" and prog.startswith("msedgehtm")):
            return name
    if "chromehtml" in prog:
        return "Google Chrome"
    return ""


def _qt_bits(info: SystemInfo) -> None:
    """Screens, printers and cameras come from Qt (needs a QApplication)."""
    try:
        from PySide6.QtGui import QGuiApplication
        if QGuiApplication.instance() is not None:
            info.screens = max(1, len(QGuiApplication.screens()))
    except Exception:
        pass
    try:
        from PySide6.QtPrintSupport import QPrinterInfo
        info.printers = [p.printerName() for p in QPrinterInfo.availablePrinters()
                         if not any(v in p.printerName().lower() for v in VIRTUAL_PRINTERS)]
    except Exception:
        pass


class _SpDevinfoData(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("ClassGuid", ctypes.c_byte * 16),
                ("DevInst", wintypes.DWORD), ("Reserved", ctypes.c_void_p)]


# Device classes: "Camera" (current webcams) and "Image" (older webcams; some scanners too).
_CAMERA_CLASSES = ("{CA3E7AB9-B4C3-4AE6-8251-579EF933890F}", "{6BDD1FC6-810F-11D0-BEC7-08002BE2092F}")


def _camera() -> bool:
    if not IS_WINDOWS:
        return False
    sa = ctypes.windll.setupapi
    sa.SetupDiGetClassDevsW.restype = ctypes.c_void_p
    sa.SetupDiGetClassDevsW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_void_p, wintypes.DWORD]
    sa.SetupDiEnumDeviceInfo.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p]
    sa.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
    invalid = ctypes.c_void_p(-1).value
    for guid in _CAMERA_CLASSES:
        g = _guid(guid)
        h = sa.SetupDiGetClassDevsW(ctypes.byref(g), None, None, 0x2)  # DIGCF_PRESENT
        if not h or h == invalid:
            continue
        try:
            data = _SpDevinfoData()
            data.cbSize = ctypes.sizeof(_SpDevinfoData)
            if sa.SetupDiEnumDeviceInfo(h, 0, ctypes.byref(data)):
                return True
        finally:
            sa.SetupDiDestroyDeviceInfoList(h)
    return False


def detect() -> SystemInfo:
    info = SystemInfo(windows_build=_build())
    for name, fn in (("has_battery", _battery), ("keyboard_layouts", _keyboard_layouts),
                     ("has_wifi", _wifi), ("has_bluetooth", _bluetooth), ("browser", _browser),
                     ("has_camera", _camera)):
        try:
            setattr(info, name, fn())
        except Exception:
            pass
    _qt_bits(info)
    fake = os.environ.get("COMPUTER_BASICS_FAKE_HW")
    if fake:
        for k, v in json.loads(fake).items():
            setattr(info, k, v)
    return info


# --- user folders ----------------------------------------------------------

_FOLDER_IDS = {
    "pictures": "{33E28130-4E1E-4676-835A-98395C3BC3BB}",
    "downloads": "{374DE290-123F-4565-9164-39C4925E467C}",
    "screenshots": "{B7BEDE81-DF94-4682-A7D8-57A52620B86F}",
    "documents": "{FDD39AD0-238F-46AF-ADB4-6C85480369C7}",
}


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD),
                ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]


def _guid(text: str) -> _GUID:
    u = uuid.UUID(text)
    return _GUID(u.fields[0], u.fields[1], u.fields[2], (ctypes.c_ubyte * 8)(*u.bytes[8:]))


def _known_folder(guid: str) -> Path | None:
    if not IS_WINDOWS:
        return None
    g = _guid(guid)
    out = ctypes.c_wchar_p()
    if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(out)) != 0:
        return None
    try:
        return Path(out.value)
    finally:
        ctypes.windll.ole32.CoTaskMemFree(out)


def user_folder(name: str) -> Path:
    override = os.environ.get("COMPUTER_BASICS_USERDIRS")
    if override:
        p = Path(override) / name.capitalize()
        p.mkdir(parents=True, exist_ok=True)
        return p
    found = _known_folder(_FOLDER_IDS[name])
    if found is None:
        found = Path.home() / {"screenshots": "Pictures/Screenshots"}.get(name, name.capitalize())
    return found


# --- live checks used by practice activities ---------------------------------

def removable_drives() -> list[str]:
    """Drive roots like 'E:\\' for flash drives and SD cards."""
    fake = os.environ.get("COMPUTER_BASICS_FAKE_DRIVES")
    if fake is not None:
        return [d for d in fake.split(";") if d]
    if not IS_WINDOWS:
        return []
    k32 = ctypes.windll.kernel32
    mask = k32.GetLogicalDrives()
    drives = []
    for i in range(26):
        if mask & (1 << i):
            root = f"{chr(65 + i)}:\\"
            if k32.GetDriveTypeW(root) == 2:  # DRIVE_REMOVABLE
                drives.append(root)
    return drives


def process_running(names: list[str]) -> bool:
    try:
        import psutil
    except ImportError:
        return False
    wanted = {n.lower() for n in names}
    for p in psutil.process_iter(["name"]):
        try:
            if (p.info.get("name") or "").lower() in wanted:
                return True
        except Exception:
            continue
    return False


def newest_file_since(folder: Path, since: float, pattern: str = "*") -> Path | None:
    try:
        files = [f for f in folder.glob(pattern) if f.is_file() and f.stat().st_mtime >= since]
    except OSError:
        return None
    return max(files, key=lambda f: f.stat().st_mtime) if files else None


def lock_workstation() -> bool:
    if not IS_WINDOWS:
        return False
    return bool(ctypes.windll.user32.LockWorkStation())


def now() -> float:
    return time.time()
