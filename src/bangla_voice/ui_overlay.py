"""Modern Windows 11-styled draggable, non-focus-stealing floating mini Voice Typing widget."""

from __future__ import annotations

import ctypes
import sys
from typing import Optional

from PySide6.QtCore import QPoint, QRect, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QGuiApplication,
    QLinearGradient,
    QPainter,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from bangla_voice.strings_bn import tr

GWL_EXSTYLE = -20
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOOLWINDOW = 0x00000080


class _MiniMicButton(QPushButton):
    """Circular glowing blue/red microphone button matching the reference mini widget."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._state = "idle"
        self._level = 0.0
        self.setFixedSize(82, 82)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_visual_state(self, state: str, level: float = 0.0) -> None:
        self._state = state
        self._level = max(0.0, min(1.0, float(level)))
        self.update()

    def set_level(self, level: float) -> None:
        clamped = max(0.0, min(1.0, float(level)))
        self._level = max(clamped, self._level * 0.65)
        self.update()

    def paintEvent(self, event: object) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        cx, cy = w / 2.0, h / 2.0

        # Outer halo ring (reacts subtly to voice level when listening)
        if self._state == "listening":
            halo_r = 35.0 + self._level * 5.0
            halo_color = QColor(239, 68, 68, int(45 + self._level * 80))
        elif self._state == "processing":
            halo_r = 37.0
            halo_color = QColor(245, 158, 11, 65)
        elif self._state == "loading":
            halo_r = 36.0
            halo_color = QColor(59, 130, 246, 55)
        else:
            halo_r = 37.0
            halo_color = QColor(37, 99, 235, 36 if not self.underMouse() else 60)

        radial = QRadialGradient(cx, cy, halo_r)
        radial.setColorAt(0.65, halo_color)
        radial.setColorAt(1.0, QColor(halo_color.red(), halo_color.green(), halo_color.blue(), 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(radial)
        painter.drawEllipse(int(cx - halo_r), int(cy - halo_r), int(halo_r * 2), int(halo_r * 2))

        # Main button circle gradient
        btn_r = 30
        grad = QLinearGradient(cx, cy - btn_r, cx, cy + btn_r)
        if self._state == "listening":
            grad.setColorAt(0.0, QColor(248, 113, 113))
            grad.setColorAt(1.0, QColor(220, 38, 38))
        elif self._state == "processing":
            grad.setColorAt(0.0, QColor(251, 191, 36))
            grad.setColorAt(1.0, QColor(217, 119, 6))
        else:
            grad.setColorAt(0.0, QColor(41, 152, 255))
            grad.setColorAt(1.0, QColor(6, 92, 229))

        painter.setBrush(grad)
        painter.setPen(QPen(QColor(255, 255, 255, 190), 1.4))
        painter.drawEllipse(int(cx - btn_r), int(cy - btn_r), btn_r * 2, btn_r * 2)

        # Crisp white vector microphone glyph inside circle
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255))
        # Capsule
        painter.drawRoundedRect(int(cx - 5), int(cy - 14), 10, 17, 5, 5)
        # Cradle arc & stem
        arc_pen = QPen(QColor(255, 255, 255), 2.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(arc_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawArc(int(cx - 9), int(cy - 5), 18, 14, 180 * 16, 180 * 16)
        painter.drawLine(int(cx), int(cy + 9), int(cx), int(cy + 14))
        painter.drawLine(int(cx - 6), int(cy + 14), int(cx + 6), int(cy + 14))


class FloatingOverlay(QWidget):
    """Compact always-on-top frosty white-blue floating Voice Typing mini widget."""

    toggle_clicked = Signal()
    encoding_toggled = Signal()
    settings_clicked = Signal()
    hide_clicked = Signal()
    open_main_clicked = Signal()
    position_changed = Signal(int, int)

    def __init__(
        self,
        language: str = "en",
        hotkey: str = "Ctrl+Alt+B",
        output_encoding: str = "unicode",
        speech_language: str = "bn",
        saved_x: Optional[int] = None,
        saved_y: Optional[int] = None,
    ) -> None:
        super().__init__(None)
        self._language = language
        self._hotkey = hotkey
        self._output_encoding = output_encoding
        self._speech_language = speech_language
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

        self.setFixedSize(192, 158)

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 10)
        root.setSpacing(2)

        # Top row: subtle status pill (Bijoy/Lang) + gear + close
        top_row = QHBoxLayout()
        top_row.setContentsMargins(2, 0, 0, 0)
        top_row.setSpacing(4)

        self._btn_encoding = QPushButton(self)
        self._btn_encoding.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._btn_encoding.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_encoding.setFixedHeight(20)
        self._btn_encoding.clicked.connect(self.encoding_toggled.emit)
        top_row.addWidget(self._btn_encoding)

        top_row.addStretch()

        self._btn_settings = QPushButton("⚙", self)
        self._btn_settings.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._btn_settings.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_settings.setFixedSize(22, 22)
        self._btn_settings.clicked.connect(self.settings_clicked.emit)

        self._btn_hide = QPushButton("×", self)
        self._btn_hide.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._btn_hide.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_hide.setFixedSize(22, 22)
        self._btn_hide.clicked.connect(self.hide_clicked.emit)

        top_row.addWidget(self._btn_settings)
        top_row.addWidget(self._btn_hide)
        root.addLayout(top_row)

        # Center mic button
        mic_row = QHBoxLayout()
        mic_row.setContentsMargins(0, 0, 0, 0)
        mic_row.addStretch()
        self._btn_mic = _MiniMicButton(self)
        self._btn_mic.clicked.connect(self.toggle_clicked.emit)
        mic_row.addWidget(self._btn_mic)
        mic_row.addStretch()
        root.addLayout(mic_row)

        # Bottom title & sublabel card
        self._lbl_title = QLabel(tr(self._language, "overlay_title"), self)
        self._lbl_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_font = QFont()
        title_font.setFamilies(["Kalpurush", "Segoe UI", "Nirmala UI", "Tahoma"])
        title_font.setPointSize(10)
        title_font.setBold(True)
        self._lbl_title.setFont(title_font)
        self._lbl_title.setStyleSheet("color: #0F172A; background: transparent;")

        self._lbl_sub = QLabel(self)
        self._lbl_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub_font = QFont()
        sub_font.setFamilies(["Kalpurush", "Segoe UI", "Nirmala UI", "Tahoma"])
        sub_font.setPointSize(8)
        self._lbl_sub.setFont(sub_font)
        self._lbl_sub.setStyleSheet("color: #334155; background: transparent;")

        root.addWidget(self._lbl_title)
        root.addWidget(self._lbl_sub)

        self._apply_styles()
        self.set_idle()

    def _apply_styles(self) -> None:
        is_bn = self._speech_language == "bn"
        is_bijoy = is_bn and self._output_encoding == "bijoy"

        lang_badge = {
            "bn": "বাংলা",
            "en": "EN",
            "ar": "AR",
            "ur": "UR",
        }.get(self._speech_language, "বাংলা")

        if is_bn:
            self._btn_encoding.setText(f"{lang_badge} · {'Bijoy' if is_bijoy else 'Unicode'}")
            self._btn_encoding.setEnabled(True)
            self._btn_encoding.setToolTip(tr(self._language, "overlay_tip_encoding"))
        else:
            self._btn_encoding.setText(lang_badge)
            self._btn_encoding.setEnabled(False)
            self._btn_encoding.setToolTip("")

        if is_bijoy:
            self._btn_encoding.setStyleSheet(
                "QPushButton { background-color: #FEF3C7; color: #92400E; "
                "border: 1px solid #F59E0B; border-radius: 6px; padding: 0 6px; font-size: 9px; font-weight: 600; }"
                "QPushButton:hover { background-color: #FDE68A; }"
            )
        else:
            self._btn_encoding.setStyleSheet(
                "QPushButton { background-color: rgba(219, 234, 254, 190); color: #1E40AF; "
                "border: 1px solid #BFDBFE; border-radius: 6px; padding: 0 6px; font-size: 9px; font-weight: 600; }"
                "QPushButton:hover { background-color: #DBEAFE; }"
            )

        icon_btn_style = (
            "QPushButton { background: transparent; color: #334155; border: none; "
            "border-radius: 6px; font-size: 13px; font-weight: 600; }"
            "QPushButton:hover { background-color: rgba(148, 163, 184, 55); color: #0F172A; }"
        )
        self._btn_settings.setStyleSheet(icon_btn_style)
        self._btn_settings.setToolTip(tr(self._language, "overlay_tip_settings"))
        self._btn_hide.setStyleSheet(icon_btn_style)
        self._btn_hide.setToolTip(tr(self._language, "overlay_tip_hide"))

        self._lbl_title.setText(tr(self._language, "overlay_title"))

    def set_config_state(
        self,
        language: str,
        hotkey: str,
        output_encoding: str,
        speech_language: str = "bn",
    ) -> None:
        self._language = language
        self._hotkey = hotkey
        self._output_encoding = output_encoding
        self._speech_language = speech_language
        self._apply_styles()
        if not self._listening and self._state == "idle":
            self._lbl_sub.setText(tr(self._language, "overlay_sub_idle"))
        self.update()

    def set_idle(self) -> None:
        self._listening = False
        self._state = "idle"
        self._btn_mic.set_visual_state("idle", 0.0)
        self._apply_styles()
        self._lbl_sub.setText(tr(self._language, "overlay_sub_idle"))
        self.update()

    def set_loading(self) -> None:
        self._listening = True
        self._state = "loading"
        self._btn_mic.set_visual_state("loading", 0.0)
        self._apply_styles()
        self._lbl_sub.setText(tr(self._language, "overlay_loading"))
        self.update()

    def set_processing(self) -> None:
        if not self._listening:
            return
        self._state = "processing"
        self._btn_mic.set_visual_state("processing", 0.25)
        self._lbl_sub.setText(tr(self._language, "overlay_processing"))
        self.update()

    def set_engine_state(self, state: str) -> None:
        if state == "loading":
            self.set_loading()
        elif state == "processing":
            self.set_processing()
        elif state == "listening":
            if not self._listening:
                return
            self._state = "listening"
            self._btn_mic.set_visual_state("listening", 0.0)
            self._lbl_sub.setText(tr(self._language, "overlay_sub_listening"))
            self.update()
        elif state == "idle":
            self.set_idle()

    def set_partial_text(self, text: str) -> None:
        if not self._listening:
            return
        self._state = "listening"
        self._btn_mic.set_visual_state("listening")
        if text:
            display = text if len(text) <= 22 else "…" + text[-21:]
            self._lbl_sub.setText(display)
        else:
            self._lbl_sub.setText(tr(self._language, "overlay_sub_listening"))

    def set_final_text(self, unicode_text: str) -> None:
        if unicode_text:
            display = unicode_text if len(unicode_text) <= 22 else "…" + unicode_text[-21:]
            self._lbl_sub.setText(display)

    def set_audio_level(self, level: float) -> None:
        self._btn_mic.set_level(level)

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
        if self._saved_pos is not None:
            self.move(self._clamp_point(self._saved_pos))
            return
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        geo = screen.availableGeometry()
        # Default top-right corner like the reference widget
        x = geo.x() + geo.width() - self.width() - 28
        y = geo.y() + 28
        self.move(x, y)

    def mouseDoubleClickEvent(self, event: object) -> None:
        self.open_main_clicked.emit()
        super().mouseDoubleClickEvent(event)  # type: ignore[arg-type]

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
        grad = QLinearGradient(0, 0, 0, self.height())
        grad.setColorAt(0.0, QColor(246, 250, 255, 245))
        grad.setColorAt(1.0, QColor(229, 240, 255, 245))
        painter.setBrush(grad)
        if self._state == "processing":
            border_color = QColor(245, 158, 11, 210)
        elif self._listening:
            border_color = QColor(239, 68, 68, 210)
        else:
            border_color = QColor(179, 206, 246, 220)
        painter.setPen(QPen(border_color, 1.5))
        painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 18, 18)
