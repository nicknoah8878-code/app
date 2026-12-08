"""System-wide global hotkey registration using Win32 RegisterHotKey + Qt native filter."""

from __future__ import annotations

import ctypes
import logging
import sys
from ctypes import wintypes
from typing import Optional

from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication, QObject, Signal

logger = logging.getLogger(__name__)

WM_HOTKEY = 0x0312
HOTKEY_ID = 0x4256  # 'BV'

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

SPECIAL_VKS: dict[str, int] = {
    "SPACE": 0x20,
    "TAB": 0x09,
    "RETURN": 0x0D,
    "ENTER": 0x0D,
    "ESCAPE": 0x1B,
    "ESC": 0x1B,
    "BACKSPACE": 0x08,
    "INSERT": 0x2D,
    "DELETE": 0x2E,
    "HOME": 0x24,
    "END": 0x23,
    "PAGEUP": 0x21,
    "PAGEDOWN": 0x22,
    **{f"F{i}": 0x6F + i for i in range(1, 13)},
}


def parse_hotkey(hotkey_str: str) -> tuple[int, int]:
    """Parse a string like 'Ctrl+Alt+B' into (win32_modifiers, virtual_key_code)."""
    parts = [p.strip().upper() for p in hotkey_str.split("+") if p.strip()]
    if not parts:
        raise ValueError("Empty hotkey")

    modifiers = 0
    vk: Optional[int] = None

    for part in parts:
        if part in ("CTRL", "CONTROL"):
            modifiers |= MOD_CONTROL
        elif part == "ALT":
            modifiers |= MOD_ALT
        elif part == "SHIFT":
            modifiers |= MOD_SHIFT
        elif part in ("WIN", "META", "SUPER"):
            modifiers |= MOD_WIN
        else:
            if vk is not None:
                raise ValueError(f"Multiple main keys in hotkey: {hotkey_str}")
            if len(part) == 1 and ("A" <= part <= "Z" or "0" <= part <= "9"):
                vk = ord(part)
            elif part in SPECIAL_VKS:
                vk = SPECIAL_VKS[part]
            else:
                raise ValueError(f"Unsupported key '{part}' in hotkey '{hotkey_str}'")

    if vk is None:
        raise ValueError(f"No main key specified in hotkey '{hotkey_str}'")
    if modifiers == 0 and not (0x70 <= vk <= 0x7B):
        raise ValueError("Hotkey must include Ctrl, Alt, or Shift (unless using F1-F12)")

    return modifiers, vk


class _HotkeyEventFilter(QAbstractNativeEventFilter):
    """Receives WM_HOTKEY messages from Qt's Windows message loop."""

    def __init__(self, on_triggered: object) -> None:
        super().__init__()
        self._on_triggered = on_triggered

    def nativeEventFilter(self, eventType: object, message: object) -> tuple[bool, int]:
        if sys.platform != "win32":
            return False, 0
        try:
            if eventType in (b"windows_generic_MSG", b"windows_dispatcher_MSG", "windows_generic_MSG", "windows_dispatcher_MSG"):
                msg = wintypes.MSG.from_address(int(message))
                if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                    if callable(self._on_triggered):
                        self._on_triggered()
                    return True, 0
        except Exception:
            logger.debug("nativeEventFilter ignored unexpected message", exc_info=True)
        return False, 0


class GlobalHotkey(QObject):
    """Registers and manages a system-wide toggle hotkey."""

    triggered = Signal()

    def __init__(self, app: QCoreApplication, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._app = app
        self._registered = False
        self._current_hotkey = ""
        self._filter = _HotkeyEventFilter(self.triggered.emit)
        self._app.installNativeEventFilter(self._filter)

    @property
    def current_hotkey(self) -> str:
        return self._current_hotkey

    def register(self, hotkey_str: str) -> tuple[bool, str]:
        """Unregister any existing hotkey and register the new one."""
        self.unregister()
        if sys.platform != "win32":
            self._current_hotkey = hotkey_str
            return True, ""

        try:
            modifiers, vk = parse_hotkey(hotkey_str)
        except ValueError as exc:
            return False, str(exc)

        ok = ctypes.windll.user32.RegisterHotKey(None, HOTKEY_ID, modifiers | MOD_NOREPEAT, vk)
        if not ok:
            err = ctypes.windll.kernel32.GetLastError()
            logger.warning("RegisterHotKey(%s) failed with Win32 error %d", hotkey_str, err)
            return False, f"Win32 error {err}"

        self._registered = True
        self._current_hotkey = hotkey_str
        logger.info("Registered global hotkey: %s", hotkey_str)
        return True, ""

    def unregister(self) -> None:
        """Unregister active global hotkey if any."""
        if sys.platform == "win32" and self._registered:
            ctypes.windll.user32.UnregisterHotKey(None, HOTKEY_ID)
            self._registered = False

    def cleanup(self) -> None:
        self.unregister()
        self._app.removeNativeEventFilter(self._filter)
