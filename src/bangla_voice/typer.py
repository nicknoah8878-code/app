"""Types finalized Bengali text (Unicode or Bijoy ANSI) into the focused Windows app.

Unicode mode:
  Primary: Win32 SendInput with KEYEVENTF_UNICODE (no clipboard modification).
  Fallback: QClipboard + Ctrl+V paste + delayed clipboard restoration.

Bijoy (SutonnyMJ) mode:
  Places Rich Text Format (tagged with SutonnyMJ, ansicpg1252, fcharset0) alongside
  CF_UNICODETEXT and CF_TEXT (cp1252) on the Windows clipboard and sends Ctrl+V,
  then restores the previous clipboard. This prevents Microsoft Word Smart Quotes
  and font-fallback bugs from breaking SutonnyMJ Bengali glyphs.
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

from bangla_voice.bijoy import apply_output_encoding, build_sutonny_rtf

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

CF_TEXT = 1
CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002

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

    _user32.OpenClipboard.argtypes = (wintypes.HWND,)
    _user32.OpenClipboard.restype = wintypes.BOOL
    _user32.EmptyClipboard.argtypes = ()
    _user32.EmptyClipboard.restype = wintypes.BOOL
    _user32.CloseClipboard.argtypes = ()
    _user32.CloseClipboard.restype = wintypes.BOOL
    _user32.SetClipboardData.argtypes = (wintypes.UINT, wintypes.HANDLE)
    _user32.SetClipboardData.restype = wintypes.HANDLE
    _user32.RegisterClipboardFormatW.argtypes = (wintypes.LPCWSTR,)
    _user32.RegisterClipboardFormatW.restype = wintypes.UINT

    _kernel32.GlobalAlloc.argtypes = (wintypes.UINT, ctypes.c_size_t)
    _kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    _kernel32.GlobalLock.argtypes = (wintypes.HGLOBAL,)
    _kernel32.GlobalLock.restype = ctypes.c_void_p
    _kernel32.GlobalUnlock.argtypes = (wintypes.HGLOBAL,)
    _kernel32.GlobalUnlock.restype = wintypes.BOOL
    _kernel32.GlobalFree.argtypes = (wintypes.HGLOBAL,)
    _kernel32.GlobalFree.restype = wintypes.HGLOBAL

    _CF_RTF = _user32.RegisterClipboardFormatW("Rich Text Format")
else:
    _user32 = None
    _kernel32 = None
    _advapi32 = None
    _shell32 = None
    _CF_RTF = 0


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
    """Send each UTF-16 code unit via SendInput + KEYEVENTF_UNICODE."""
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
                events.append(INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=VK_RETURN, wScan=0, dwFlags=0, time=0, dwExtraInfo=0)))
                events.append(INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=VK_RETURN, wScan=0, dwFlags=KEYEVENTF_KEYUP, time=0, dwExtraInfo=0)))
            else:
                events.append(INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=0, wScan=unit, dwFlags=KEYEVENTF_UNICODE, time=0, dwExtraInfo=0)))
                events.append(INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=0, wScan=unit, dwFlags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, time=0, dwExtraInfo=0)))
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


def _set_win32_clipboard_bytes(fmt: int, raw: bytes) -> bool:
    """Allocate movable global memory and register a clipboard format payload."""
    if _kernel32 is None or _user32 is None or not fmt:
        return False
    h_mem = _kernel32.GlobalAlloc(GMEM_MOVEABLE, len(raw))
    if not h_mem:
        return False
    ptr = _kernel32.GlobalLock(h_mem)
    if not ptr:
        _kernel32.GlobalFree(h_mem)
        return False
    try:
        ctypes.memmove(ptr, raw, len(raw))
    finally:
        _kernel32.GlobalUnlock(h_mem)
    if not _user32.SetClipboardData(fmt, h_mem):
        _kernel32.GlobalFree(h_mem)
        return False
    return True


def _write_bijoy_clipboard_rtf_and_text(bijoy_text: str) -> bool:
    """Set SutonnyMJ RTF + CF_UNICODETEXT + CF_TEXT onto the Windows clipboard."""
    if sys.platform != "win32" or _user32 is None:
        return False

    opened = False
    for _ in range(4):
        if _user32.OpenClipboard(None):
            opened = True
            break
        time.sleep(0.015)
    if not opened:
        return False

    try:
        _user32.EmptyClipboard()
        rtf_bytes = build_sutonny_rtf(bijoy_text) + b"\x00"
        uni_bytes = bijoy_text.encode("utf-16-le") + b"\x00\x00"
        ansi_bytes = bijoy_text.encode("cp1252", errors="replace") + b"\x00"

        ok_rtf = _set_win32_clipboard_bytes(_CF_RTF, rtf_bytes) if _CF_RTF else False
        ok_uni = _set_win32_clipboard_bytes(CF_UNICODETEXT, uni_bytes)
        ok_ansi = _set_win32_clipboard_bytes(CF_TEXT, ansi_bytes)
        return ok_rtf or ok_uni or ok_ansi
    finally:
        _user32.CloseClipboard()


class TextTyper(QObject):
    """Types finalized text into the active window on the Qt main thread."""

    admin_required = Signal()
    typing_failed = Signal(str)

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._last_admin_warn = 0.0
        self._saved_clipboard_text: Optional[str] = None
        self._restore_timer = QTimer(self)
        self._restore_timer.setSingleShot(True)
        self._restore_timer.timeout.connect(self._restore_clipboard)

    def type_text(
        self,
        text: str,
        method: str = "unicode",
        trailing_space: bool = True,
        output_encoding: str = "unicode",
    ) -> None:
        if not text:
            return

        converted = apply_output_encoding(text, output_encoding=output_encoding)
        payload = f"{converted} " if trailing_space else converted

        if is_foreground_window_elevated():
            self._emit_admin_warning_once()
            return

        if output_encoding == "bijoy":
            ok = self._type_bijoy_via_rtf_clipboard(payload)
        elif method == "clipboard":
            ok = self._type_via_clipboard(payload)
        else:
            ok = _send_unicode_text(payload)

        if not ok:
            if is_foreground_window_elevated():
                self._emit_admin_warning_once()
            else:
                self.typing_failed.emit("SendInput failed")

    def _emit_admin_warning_once(self) -> None:
        now = time.monotonic()
        if now - self._last_admin_warn > 8.0:
            self._last_admin_warn = now
            self.admin_required.emit()

    def _save_clipboard_once(self) -> None:
        clipboard = QGuiApplication.clipboard()
        if clipboard is not None and not self._restore_timer.isActive():
            self._saved_clipboard_text = clipboard.text()

    def _type_bijoy_via_rtf_clipboard(self, payload: str) -> bool:
        self._save_clipboard_once()
        if not _write_bijoy_clipboard_rtf_and_text(payload):
            return self._type_via_clipboard(payload)
        ok = _send_ctrl_v()
        self._restore_timer.start(220)
        return ok

    def _type_via_clipboard(self, payload: str) -> bool:
        clipboard = QGuiApplication.clipboard()
        if clipboard is None:
            return False

        self._save_clipboard_once()
        clipboard.setText(payload)
        ok = _send_ctrl_v()
        self._restore_timer.start(180)
        return ok

    def _restore_clipboard(self) -> None:
        clipboard = QGuiApplication.clipboard()
        if clipboard is not None and self._saved_clipboard_text is not None:
            clipboard.setText(self._saved_clipboard_text)
        self._saved_clipboard_text = None
