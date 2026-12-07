"""Types finalized Bengali text (Unicode or Bijoy Windows-1252 str) into the focused app.

Both Unicode and Bijoy modes send characters as UTF-16 code units via Win32
SendInput (KEYEVENTF_UNICODE) without modifying the clipboard, and fall back
to CF_UNICODETEXT-only clipboard paste (Ctrl+V) when selected in Settings.
"""

from __future__ import annotations

import ctypes
import logging
import os
import struct
import sys
import time
from ctypes import wintypes
from typing import Optional

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QGuiApplication

from bangla_voice.bijoy_converter import (
    apply_output_encoding,
    contains_c1_controls,
    format_codepoints_hex,
)

logger = logging.getLogger(__name__)

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
VK_CONTROL = 0x11
VK_V = 0x56
VK_RETURN = 0x0D
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
TOKEN_QUERY = 0x0008
TOKEN_ELEVATION_CLASS = 20
ERROR_ACCESS_DENIED = 5

ULONG_PTR = ctypes.c_size_t


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("ki", KEYBDINPUT),
        ("mi", MOUSEINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [
        ("type", wintypes.DWORD),
        ("u", _INPUT_UNION),
    ]


class TOKEN_ELEVATION(ctypes.Structure):
    _fields_ = [("TokenIsElevated", wintypes.DWORD)]


if sys.platform == "win32":
    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    _shell32 = ctypes.WinDLL("shell32", use_last_error=True)

    _user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
    _user32.SendInput.restype = wintypes.UINT
else:
    _user32 = None
    _kernel32 = None
    _advapi32 = None
    _shell32 = None


def is_current_process_elevated() -> bool:
    """Return True if Bangla Voice Typing itself is running as Administrator."""
    if sys.platform != "win32" or _shell32 is None:
        return False
    try:
        return bool(_shell32.IsUserAnAdmin())
    except Exception:
        return False


def is_foreground_window_elevated() -> bool:
    """Best-effort check whether the active target window runs as Administrator."""
    if sys.platform != "win32" or _user32 is None or _kernel32 is None or _advapi32 is None:
        return False
    if is_current_process_elevated():
        return False

    hwnd = _user32.GetForegroundWindow()
    if not hwnd:
        return False

    pid = wintypes.DWORD(0)
    _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value or pid.value == os.getpid():
        return False

    h_proc = _kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not h_proc:
        return ctypes.get_last_error() == ERROR_ACCESS_DENIED

    try:
        h_token = wintypes.HANDLE()
        if not _advapi32.OpenProcessToken(h_proc, TOKEN_QUERY, ctypes.byref(h_token)):
            err = ctypes.get_last_error()
            return err == ERROR_ACCESS_DENIED
        try:
            elevation = TOKEN_ELEVATION()
            ret_len = wintypes.DWORD(0)
            ok = _advapi32.GetTokenInformation(
                h_token,
                TOKEN_ELEVATION_CLASS,
                ctypes.byref(elevation),
                ctypes.sizeof(elevation),
                ctypes.byref(ret_len),
            )
            if ok:
                return bool(elevation.TokenIsElevated)
            return False
        finally:
            _kernel32.CloseHandle(h_token)
    finally:
        _kernel32.CloseHandle(h_proc)


def _send_inputs(inputs: list[INPUT]) -> bool:
    if sys.platform != "win32" or _user32 is None or not inputs:
        return False
    arr = (INPUT * len(inputs))(*inputs)
    sent = _user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))
    if sent != len(inputs):
        err = ctypes.get_last_error()
        logger.warning("SendInput sent %d/%d events (last_error=%d)", sent, len(inputs), err)
        return False
    return True


def _send_unicode_text(text: str) -> bool:
    """Send each UTF-16 code unit via SendInput + KEYEVENTF_UNICODE (never alters layout)."""
    if not text:
        return True

    utf16_bytes = text.encode("utf-16-le")
    code_units = [
        struct.unpack("<H", utf16_bytes[i : i + 2])[0]
        for i in range(0, len(utf16_bytes), 2)
    ]

    batch_size = 16
    for start in range(0, len(code_units), batch_size):
        chunk = code_units[start : start + batch_size]
        events: list[INPUT] = []
        for unit in chunk:
            if unit == 0x000A:
                events.append(
                    INPUT(
                        type=INPUT_KEYBOARD,
                        ki=KEYBDINPUT(wVk=VK_RETURN, wScan=0, dwFlags=0, time=0, dwExtraInfo=0),
                    )
                )
                events.append(
                    INPUT(
                        type=INPUT_KEYBOARD,
                        ki=KEYBDINPUT(
                            wVk=VK_RETURN, wScan=0, dwFlags=KEYEVENTF_KEYUP, time=0, dwExtraInfo=0
                        ),
                    )
                )
            else:
                events.append(
                    INPUT(
                        type=INPUT_KEYBOARD,
                        ki=KEYBDINPUT(
                            wVk=0, wScan=unit, dwFlags=KEYEVENTF_UNICODE, time=0, dwExtraInfo=0
                        ),
                    )
                )
                events.append(
                    INPUT(
                        type=INPUT_KEYBOARD,
                        ki=KEYBDINPUT(
                            wVk=0,
                            wScan=unit,
                            dwFlags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP,
                            time=0,
                            dwExtraInfo=0,
                        ),
                    )
                )
        if not _send_inputs(events):
            return False
        if start + batch_size < len(code_units):
            time.sleep(0.005)
    return True


def _send_ctrl_v() -> bool:
    events = [
        INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=VK_CONTROL, wScan=0, dwFlags=0, time=0, dwExtraInfo=0)),
        INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=VK_V, wScan=0, dwFlags=0, time=0, dwExtraInfo=0)),
        INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=VK_V, wScan=0, dwFlags=KEYEVENTF_KEYUP, time=0, dwExtraInfo=0)),
        INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=VK_CONTROL, wScan=0, dwFlags=KEYEVENTF_KEYUP, time=0, dwExtraInfo=0)),
    ]
    return _send_inputs(events)


class TextTyper(QObject):
    """Types finalized text into the active window on the Qt main thread."""

    admin_required = Signal()
    typing_failed = Signal(str)

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._last_admin_warn = 0.0
        self._saved_clipboard_text: Optional[str] = None
        self._last_converted_text: str = ""
        self._restore_timer = QTimer(self)
        self._restore_timer.setSingleShot(True)
        self._restore_timer.timeout.connect(self._restore_clipboard)

    @property
    def last_converted_text(self) -> str:
        return self._last_converted_text

    def type_text(
        self,
        text: str,
        method: str = "unicode",
        trailing_space: bool = True,
        output_encoding: str = "unicode",
    ) -> None:
        if not text:
            return

        try:
            converted = apply_output_encoding(text, output_encoding=output_encoding)
            if output_encoding == "bijoy":
                self._last_converted_text = converted
                logger.debug(
                    "Bijoy conversion | unicode=%r | bijoy=%r | hex=%s",
                    text,
                    converted,
                    format_codepoints_hex(converted),
                )
                if contains_c1_controls(converted):
                    raise ValueError("C1 control characters detected in Bijoy string")
        except Exception as exc:
            logger.exception("Bijoy conversion failed for %r", text)
            self.typing_failed.emit(f"Bijoy conversion failed: {exc}")
            return

        payload = f"{converted} " if trailing_space else converted

        if is_foreground_window_elevated():
            self._emit_admin_warning_once()
            return

        try:
            if method == "clipboard":
                ok = self._type_via_clipboard(payload)
            else:
                ok = _send_unicode_text(payload)
        except Exception as exc:
            logger.exception("Text typing raised exception")
            self.typing_failed.emit(str(exc))
            return

        if not ok:
            if is_foreground_window_elevated():
                self._emit_admin_warning_once()
            else:
                self.typing_failed.emit("SendInput failed")

    def copy_to_clipboard(self, text: str) -> bool:
        """Copy text using CF_UNICODETEXT via Qt clipboard."""
        clipboard = QGuiApplication.clipboard()
        if clipboard is None:
            return False
        clipboard.setText(text)
        return True

    def _emit_admin_warning_once(self) -> None:
        now = time.monotonic()
        if now - self._last_admin_warn > 8.0:
            self._last_admin_warn = now
            self.admin_required.emit()

    def _type_via_clipboard(self, payload: str) -> bool:
        clipboard = QGuiApplication.clipboard()
        if clipboard is None:
            return False

        if not self._restore_timer.isActive():
            self._saved_clipboard_text = clipboard.text()

        # Use CF_UNICODETEXT only via QClipboard.setText
        clipboard.setText(payload)
        ok = _send_ctrl_v()
        self._restore_timer.start(180)
        return ok

    def _restore_clipboard(self) -> None:
        clipboard = QGuiApplication.clipboard()
        if clipboard is not None and self._saved_clipboard_text is not None:
            clipboard.setText(self._saved_clipboard_text)
        self._saved_clipboard_text = None
