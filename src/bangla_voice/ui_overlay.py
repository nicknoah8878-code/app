"""Frameless, always-on-top, non-focus-stealing floating bar shown while listening."""

from __future__ import annotations

import ctypes
import sys
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from bangla_voice.strings_bn import tr

GWL_EXSTYLE = -20
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOOLWINDOW = 0x00000080


class _MicIndicator(QWidget):
    """Draws a crisp red microphone circle icon."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedSize(26, 26)

    def paintEvent(self, event: object) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(220, 38, 38))
        painter.drawEllipse(1, 1, 24, 24)

        pen = QPen(QColor(255, 255, 255), 1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.setBrush(QColor(255, 255, 255))
        painter.drawRoundedRect(10, 6, 6, 9, 3, 3)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        path = QPainterPath()
        path.arcMoveTo(8, 9, 10, 8, 180)
        path.arcTo(8, 9, 10, 8, 180, 180)
        painter.drawPath(path)
        painter.drawLine(13, 17, 13, 20)
        painter.drawLine(10, 20, 16, 20)


class _LevelMeter(QWidget):
    """Animated audio level meter bar."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._level = 0.0
        self.setFixedSize(64, 14)

    def set_level(self, level: float) -> None:
        clamped = max(0.0, min(1.0, float(level)))
        self._level = max(clamped, self._level * 0.65)
        self.update()

    def paintEvent(self, event: object) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        bars = 8
        gap = 3
        bar_w = (self.width() - (bars - 1) * gap) / bars
        active_bars = int(round(self._level * bars))

        for i in range(bars):
            x = int(i * (bar_w + gap))
            max_h = self.height() - 2
            bar_h = max(4, int(max_h * (0.35 + 0.65 * ((i + 1) / bars))))
            y = (self.height() - bar_h) // 2
            color = QColor(52, 211, 153) if i < active_bars else QColor(148, 163, 184, 90)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawRoundedRect(x, y, int(bar_w), bar_h, 2, 2)


class FloatingOverlay(QWidget):
    """Semi-transparent bottom pill showing mic status, level meter, and live partial text."""

    def __init__(self, language: str = "bn") -> None:
        super().__init__(None)
        self._language = language

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        self.setFixedHeight(48)
        self.setMinimumWidth(340)
        self.setMaximumWidth(680)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 8, 16, 8)
        layout.setSpacing(10)

        self._mic_icon = _MicIndicator(self)
        self._meter = _LevelMeter(self)
        self._label = QLabel(tr(self._language, "overlay_listening"), self)
        self._label.setStyleSheet("color: #F8FAFC; background: transparent;")
        font = QFont()
        font.setPointSize(11)
        self._label.setFont(font)

        layout.addWidget(self._mic_icon)
        layout.addWidget(self._meter)
        layout.addWidget(self._label, stretch=1)

    def set_language(self, language: str) -> None:
        self._language = language

    def set_loading(self) -> None:
        self._label.setText(tr(self._language, "overlay_loading"))
        self._meter.set_level(0.0)
        self._reposition()

    def set_partial_text(self, text: str) -> None:
        if text:
            display = text if len(text) <= 55 else "…" + text[-54:]
            self._label.setText(display)
        else:
            self._label.setText(tr(self._language, "overlay_listening"))
        self._reposition()

    def set_audio_level(self, level: float) -> None:
        self._meter.set_level(level)

    def showEvent(self, event: object) -> None:
        super().showEvent(event)
        self._apply_win32_noactivate()
        self._reposition()

    def _apply_win32_noactivate(self) -> None:
        if sys.platform != "win32":
            return
        try:
            hwnd = int(self.winId())
            user32 = ctypes.windll.user32
            get_long = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
            set_long = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
            style = get_long(hwnd, GWL_EXSTYLE)
            set_long(hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)
        except Exception:
            pass

    def _reposition(self) -> None:
        self.adjustSize()
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        geo = screen.availableGeometry()
        x = geo.x() + (geo.width() - self.width()) // 2
        y = geo.y() + geo.height() - self.height() - 28
        self.move(x, y)

    def paintEvent(self, event: object) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QColor(15, 23, 42, 222))
        painter.setPen(QPen(QColor(148, 163, 184, 90), 1))
        painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 22, 22)
