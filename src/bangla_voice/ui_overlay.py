"""Modern draggable, always-on-top, non-focus-stealing Windows floating control bar."""

from __future__ import annotations

import ctypes
import sys
from typing import Optional

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from bangla_voice.strings_bn import tr

GWL_EXSTYLE = -20
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOOLWINDOW = 0x00000080


class _DragGrip(QWidget):
    """Subtle 6-dot drag handle indicating the floating bar can be moved anywhere."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedSize(14, 24)
        self.setCursor(Qt.CursorShape.SizeAllCursor)

    def paintEvent(self, event: object) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(148, 163, 184, 150))
        for row in range(3):
            for col in range(2):
                painter.drawEllipse(3 + col * 5, 4 + row * 6, 3, 3)


class _StatusDot(QWidget):
    """Status indicator dot (emerald idle, pulsing red listening, amber processing)."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._state = "idle"
        self.setFixedSize(12, 12)

    def set_state(self, state: str) -> None:
        self._state = state
        self.update()

    def paintEvent(self, event: object) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        if self._state in ("listening", "loading"):
            painter.setBrush(QColor(239, 68, 68, 80))
            painter.drawEllipse(0, 0, 12, 12)
            painter.setBrush(QColor(239, 68, 68))
            painter.drawEllipse(2, 2, 8, 8)
        elif self._state == "processing":
            painter.setBrush(QColor(245, 158, 11, 90))
            painter.drawEllipse(0, 0, 12, 12)
            painter.setBrush(QColor(245, 158, 11))
            painter.drawEllipse(2, 2, 8, 8)
        else:
            painter.setBrush(QColor(16, 185, 129))
            painter.drawEllipse(2, 2, 8, 8)


class _LevelMeter(QWidget):
    """Compact animated audio level meter."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._level = 0.0
        self._listening = False
        self.setFixedSize(56, 18)

    def set_listening(self, listening: bool) -> None:
        self._listening = listening
        if not listening:
            self._level = 0.0
        self.update()

    def set_level(self, level: float) -> None:
        clamped = max(0.0, min(1.0, float(level)))
        self._level = max(clamped, self._level * 0.65)
        self.update()

    def paintEvent(self, event: object) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        bars = 7
        gap = 3
        bar_w = (self.width() - (bars - 1) * gap) / bars
        active_bars = int(round(self._level * bars)) if self._listening else 0

        for i in range(bars):
            x = int(i * (bar_w + gap))
            max_h = self.height() - 2
            bar_h = max(4, int(max_h * (0.35 + 0.65 * ((i + 1) / bars))))
            y = (self.height() - bar_h) // 2
            if i < active_bars:
                color = QColor(52, 211, 153)
            elif self._listening:
                color = QColor(148, 163, 184, 95)
            else:
                color = QColor(100, 116, 139, 65)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawRoundedRect(x, y, int(bar_w), bar_h, 2, 2)


class FloatingOverlay(QWidget):
    """Draggable, always-on-top native-style Windows floating control bar."""

    toggle_clicked = Signal()
    encoding_toggled = Signal()
    settings_clicked = Signal()
    hide_clicked = Signal()
    position_changed = Signal(int, int)

    def __init__(
        self,
        language: str = "bn",
        hotkey: str = "Ctrl+Alt+B",
        output_encoding: str = "unicode",
        saved_x: Optional[int] = None,
        saved_y: Optional[int] = None,
    ) -> None:
        super().__init__(None)
        self._language = language
        self._hotkey = hotkey
        self._output_encoding = output_encoding
        self._listening = False
        self._state = "idle"  # "idle" | "loading" | "listening" | "processing"
        self._saved_pos: Optional[QPoint] = (
            QPoint(saved_x, saved_y) if saved_x is not None and saved_y is not None else None
        )
        self._drag_offset: Optional[QPoint] = None

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        self.setFixedHeight(56)
        self.setMinimumWidth(480)
        self.setMaximumWidth(760)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(8)

        self._grip = _DragGrip(self)
        self._dot = _StatusDot(self)

        self._btn_toggle = QPushButton(self)
        self._btn_toggle.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._btn_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_toggle.setFixedHeight(34)
        self._btn_toggle.clicked.connect(self.toggle_clicked.emit)

        self._meter = _LevelMeter(self)

        self._label = QLabel(self)
        self._label.setStyleSheet("color: #F8FAFC; background: transparent;")
        font = QFont()
        font.setPointSize(10)
        self._label.setFont(font)

        self._btn_encoding = QPushButton(self)
        self._btn_encoding.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._btn_encoding.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_encoding.setFixedHeight(30)
        self._btn_encoding.clicked.connect(self.encoding_toggled.emit)

        self._btn_settings = QPushButton("⚙", self)
        self._btn_settings.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._btn_settings.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_settings.setFixedSize(30, 30)
        self._btn_settings.clicked.connect(self.settings_clicked.emit)

        self._btn_hide = QPushButton("—", self)
        self._btn_hide.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._btn_hide.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_hide.setFixedSize(30, 30)
        self._btn_hide.clicked.connect(self.hide_clicked.emit)

        layout.addWidget(self._grip)
        layout.addWidget(self._dot)
        layout.addWidget(self._btn_toggle)
        layout.addWidget(self._meter)
        layout.addWidget(self._label, stretch=1)
        layout.addWidget(self._btn_encoding)
        layout.addWidget(self._btn_settings)
        layout.addWidget(self._btn_hide)

        self._apply_styles()
        self.set_idle()

    def _apply_styles(self) -> None:
        if self._listening:
            self._btn_toggle.setText(f"■  {tr(self._language, 'overlay_btn_stop')}")
            self._btn_toggle.setStyleSheet(
                "QPushButton { background-color: #DC2626; color: #FFFFFF; border: none; "
                "border-radius: 17px; padding: 0 14px; font-weight: 600; }"
                "QPushButton:hover { background-color: #B91C1C; }"
            )
        else:
            self._btn_toggle.setText(f"●  {tr(self._language, 'overlay_btn_start')}")
            self._btn_toggle.setStyleSheet(
                "QPushButton { background-color: #10B981; color: #FFFFFF; border: none; "
                "border-radius: 17px; padding: 0 14px; font-weight: 600; }"
                "QPushButton:hover { background-color: #059669; }"
            )

        is_bijoy = self._output_encoding == "bijoy"
        self._btn_encoding.setText(tr(self._language, "mode_bijoy" if is_bijoy else "mode_unicode"))
        self._btn_encoding.setToolTip(tr(self._language, "overlay_tip_encoding"))
        if is_bijoy:
            self._btn_encoding.setStyleSheet(
                "QPushButton { background-color: rgba(245, 158, 11, 45); color: #FCD34D; "
                "border: 1px solid rgba(245, 158, 11, 140); border-radius: 8px; padding: 0 10px; font-weight: 600; }"
                "QPushButton:hover { background-color: rgba(245, 158, 11, 75); }"
            )
        else:
            self._btn_encoding.setStyleSheet(
                "QPushButton { background-color: rgba(51, 65, 85, 190); color: #E2E8F0; "
                "border: 1px solid rgba(148, 163, 184, 80); border-radius: 8px; padding: 0 10px; font-weight: 600; }"
                "QPushButton:hover { background-color: rgba(71, 85, 105, 220); }"
            )

        icon_btn_style = (
            "QPushButton { background-color: rgba(30, 41, 59, 180); color: #CBD5E1; "
            "border: 1px solid rgba(148, 163, 184, 65); border-radius: 8px; font-size: 13px; }"
            "QPushButton:hover { background-color: rgba(51, 65, 85, 220); color: #FFFFFF; }"
        )
        self._btn_settings.setStyleSheet(icon_btn_style)
        self._btn_settings.setToolTip(tr(self._language, "overlay_tip_settings"))
        self._btn_hide.setStyleSheet(icon_btn_style)
        self._btn_hide.setToolTip(tr(self._language, "overlay_tip_hide"))

    def set_config_state(self, language: str, hotkey: str, output_encoding: str) -> None:
        self._language = language
        self._hotkey = hotkey
        self._output_encoding = output_encoding
        self._apply_styles()
        if not self._listening and self._state == "idle":
            self._label.setText(tr(self._language, "overlay_idle", hotkey=self._hotkey))
            self._reposition()

    def set_idle(self) -> None:
        self._listening = False
        self._state = "idle"
        self._dot.set_state("idle")
        self._meter.set_listening(False)
        self._apply_styles()
        self._label.setText(tr(self._language, "overlay_idle", hotkey=self._hotkey))
        self._reposition()

    def set_loading(self) -> None:
        self._listening = True
        self._state = "loading"
        self._dot.set_state("loading")
        self._meter.set_listening(True)
        self._meter.set_level(0.0)
        self._apply_styles()
        self._label.setText(tr(self._language, "overlay_loading"))
        self._reposition()

    def set_processing(self) -> None:
        if not self._listening:
            return
        self._state = "processing"
        self._dot.set_state("processing")
        self._label.setText(tr(self._language, "overlay_processing"))
        self._reposition()

    def set_engine_state(self, state: str) -> None:
        if state == "loading":
            self.set_loading()
        elif state == "processing":
            self.set_processing()
        elif state == "listening":
            if not self._listening:
                return
            self._state = "listening"
            self._dot.set_state("listening")
            if self._label.text() in (
                tr(self._language, "overlay_loading"),
                tr(self._language, "overlay_idle", hotkey=self._hotkey),
            ):
                self._label.setText(tr(self._language, "overlay_listening"))
                self._reposition()
        elif state == "idle":
            self.set_idle()

    def set_partial_text(self, text: str) -> None:
        if not self._listening:
            return
        self._state = "listening"
        self._dot.set_state("listening")
        if text:
            display = text if len(text) <= 44 else "…" + text[-43:]
            self._label.setText(display)
        else:
            self._label.setText(tr(self._language, "overlay_listening"))
        self._reposition()

    def set_final_text(self, unicode_text: str) -> None:
        """Always show readable Unicode Bengali text in the bar (even in Bijoy mode)."""
        if unicode_text:
            display = unicode_text if len(unicode_text) <= 44 else "…" + unicode_text[-43:]
            self._label.setText(display)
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

    def _virtual_bounds(self) -> QRect:
        screens = QGuiApplication.screens()
        if not screens:
            return QRect(0, 0, 1280, 720)
        bounds = screens[0].availableGeometry()
        for scr in screens[1:]:
            bounds = bounds.united(scr.availableGeometry())
        return bounds

    def _clamp_point(self, pt: QPoint) -> QPoint:
        bounds = self._virtual_bounds()
        max_x = max(bounds.x(), bounds.right() - self.width() + 1)
        max_y = max(bounds.y(), bounds.bottom() - self.height() + 1)
        x = max(bounds.x(), min(pt.x(), max_x))
        y = max(bounds.y(), min(pt.y(), max_y))
        return QPoint(x, y)

    def _reposition(self) -> None:
        self.adjustSize()
        if self._saved_pos is not None:
            self.move(self._clamp_point(self._saved_pos))
            return
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        geo = screen.availableGeometry()
        x = geo.x() + (geo.width() - self.width()) // 2
        y = geo.y() + geo.height() - self.height() - 28
        self.move(x, y)

    def mousePressEvent(self, event: object) -> None:
        if hasattr(event, "button") and event.button() == Qt.MouseButton.LeftButton:  # type: ignore[attr-defined]
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()  # type: ignore[attr-defined]
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        super().mousePressEvent(event)  # type: ignore[arg-type]

    def mouseMoveEvent(self, event: object) -> None:
        if self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):  # type: ignore[attr-defined]
            new_pos = self._clamp_point(event.globalPosition().toPoint() - self._drag_offset)  # type: ignore[attr-defined]
            self._saved_pos = new_pos
            self.move(new_pos)
        super().mouseMoveEvent(event)  # type: ignore[arg-type]

    def mouseReleaseEvent(self, event: object) -> None:
        if self._drag_offset is not None:
            self._drag_offset = None
            self.setCursor(Qt.CursorShape.ArrowCursor)
            pos = self.pos()
            self._saved_pos = pos
            self.position_changed.emit(pos.x(), pos.y())
        super().mouseReleaseEvent(event)  # type: ignore[arg-type]

    def paintEvent(self, event: object) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QColor(15, 23, 42, 236))
        if self._state == "processing":
            border_color = QColor(245, 158, 11, 185)
        elif self._listening:
            border_color = QColor(239, 68, 68, 175)
        else:
            border_color = QColor(148, 163, 184, 110)
        painter.setPen(QPen(border_color, 1.4))
        painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 16, 16)
