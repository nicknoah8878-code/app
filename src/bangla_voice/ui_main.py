"""Universal Voice Typing modern Windows 11 main window (Welcome, Home, Language Manager, Settings, Hotkeys, About)."""

from __future__ import annotations

import copy
import math
from typing import Optional

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QFont,
    QFontDatabase,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    QComboBox,
)

from bangla_voice import __copyright__, __version__
from bangla_voice.audio import list_input_devices, test_microphone
from bangla_voice.bijoy_converter import is_sutonny_mj_installed
from bangla_voice.config import (
    AppConfig,
    get_app_data_dir,
    get_installed_ram_gb,
    resolve_resource_path,
)
from bangla_voice.corrections import CorrectionDictionary
from bangla_voice.engines import run_speed_test
from bangla_voice.hotkey import parse_hotkey
from bangla_voice.model_manager import (
    CatalogDownloadWorker,
    CatalogEntry,
    delete_entry_model,
    format_download_error_message,
    load_catalog,
    resolve_entry_dir,
    save_catalog,
)
from bangla_voice.sample_collector import SampleCollector
from bangla_voice.strings_bn import tr
from bangla_voice.typer import TextTyper
from bangla_voice.ui_settings import HOTKEY_KEYS


class _SpeedTestWorker(QThread):
    finished_result = Signal(bool, float, float, str, str)

    def __init__(
        self,
        cfg: AppConfig,
        cached_sherpa: Optional[object] = None,
        cached_whisper: Optional[object] = None,
    ) -> None:
        super().__init__()
        self._cfg = copy.deepcopy(cfg)
        self._cached_sherpa = cached_sherpa
        self._cached_whisper = cached_whisper

    def run(self) -> None:
        ok, elapsed, dur, text, err = run_speed_test(
            self._cfg,
            cached_sherpa=self._cached_sherpa,
            cached_whisper=self._cached_whisper,
        )
        self.finished_result.emit(ok, elapsed, dur, text, err)


class _AvatarWidget(QWidget):
    """Circular anti-aliased portrait loader for assets/images/creator.jpg with blue gradient halo ring."""

    def __init__(self, size: int = 128, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._size = size
        self.setFixedSize(size, size)
        self._pixmap = self._load_circular_pixmap(size)

    def _load_circular_pixmap(self, size: int) -> Optional[QPixmap]:
        img_path = resolve_resource_path("assets/images/creator.jpg")
        if not img_path.is_file():
            return None
        src = QPixmap(str(img_path))
        if src.isNull():
            return None
        side = min(src.width(), src.height())
        x0 = (src.width() - side) // 2
        y0 = (src.height() - side) // 2
        cropped = src.copy(x0, y0, side, side)
        inner = size - 10
        return cropped.scaled(
            inner,
            inner,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )

    def paintEvent(self, event: object) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        w, h = float(self.width()), float(self.height())

        # Outer gradient ring
        ring = QLinearGradient(0, 0, w, h)
        ring.setColorAt(0.0, QColor(56, 189, 248))
        ring.setColorAt(1.0, QColor(5, 96, 232))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(ring)
        p.drawEllipse(QRectF(1, 1, w - 2, h - 2))

        # White inner frame
        p.setBrush(QColor(255, 255, 255))
        p.drawEllipse(QRectF(3.5, 3.5, w - 7, h - 7))

        inner_rect = QRectF(5, 5, w - 10, h - 10)
        clip = QPainterPath()
        clip.addEllipse(inner_rect)
        p.setClipPath(clip)

        if self._pixmap is not None:
            p.drawPixmap(inner_rect.toRect(), self._pixmap)
        else:
            p.fillRect(inner_rect, QColor(219, 234, 254))
            p.setPen(QColor(30, 64, 175))
            f = QFont()
            f.setPointSize(max(12, int(w * 0.24)))
            f.setBold(True)
            p.setFont(f)
            p.drawText(inner_rect, Qt.AlignmentFlag.AlignCenter, "MA")


class _ToggleSwitch(QPushButton):
    """Windows 11 pill toggle switch preserving QCheckBox-like .isChecked()/.setChecked()/.toggled API."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedSize(46, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def paintEvent(self, event: object) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        checked = self.isChecked()
        hovered = self.underMouse()

        rect = QRectF(1, 1, self.width() - 2, self.height() - 2)
        radius = rect.height() / 2.0

        if checked:
            grad = QLinearGradient(0, 0, self.width(), 0)
            grad.setColorAt(0.0, QColor(41, 148, 255) if hovered else QColor(29, 135, 255))
            grad.setColorAt(1.0, QColor(5, 96, 232))
            p.setBrush(grad)
            p.setPen(QPen(QColor(5, 96, 232), 1.0))
        else:
            p.setBrush(QColor(226, 232, 240) if not hovered else QColor(203, 213, 225))
            p.setPen(QPen(QColor(148, 163, 184), 1.0))

        p.drawRoundedRect(rect, radius, radius)

        thumb_d = rect.height() - 6.0
        thumb_x = (rect.right() - thumb_d - 3.0) if checked else (rect.left() + 3.0)
        thumb_y = rect.top() + 3.0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255))
        p.drawEllipse(QRectF(thumb_x, thumb_y, thumb_d, thumb_d))


class _ModChip(QPushButton):
    """Styled toggle pill chip for Hotkey modifiers (Ctrl, Alt, Shift, Win)."""

    def __init__(self, text: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(text, parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setMinimumWidth(64)
        self.setFixedHeight(34)
        self.toggled.connect(lambda _: self._refresh_style())
        self._refresh_style()

    def _refresh_style(self) -> None:
        if self.isChecked():
            self.setStyleSheet(
                "QPushButton { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #2B95FF, stop:1 #0560E8); "
                "color: #FFFFFF; border: 1px solid #095CD3; border-radius: 8px; font-weight: 700; font-size: 12px; }"
            )
        else:
            self.setStyleSheet(
                "QPushButton { background-color: #F8FBFF; color: #334155; border: 1.5px solid #CBD5E1; "
                "border-radius: 8px; font-weight: 600; font-size: 12px; }"
                "QPushButton:hover { background-color: #EFF6FF; border-color: #93C5FD; color: #0F172A; }"
            )


class _VectorIcon(QWidget):
    """Crisp custom-painted vector badge/icon widget (no OS emoji font variance)."""

    def __init__(self, kind: str, size: int = 24, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._kind = kind
        self._active = False
        self.setFixedSize(size, size)

    def set_active(self, active: bool) -> None:
        if self._active != active:
            self._active = active
            self.update()

    def paintEvent(self, event: object) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        cx, cy = w / 2.0, h / 2.0

        if self._kind == "app_mic":
            grad = QLinearGradient(0, 0, w, h)
            grad.setColorAt(0.0, QColor(56, 189, 248))
            grad.setColorAt(1.0, QColor(10, 88, 226))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(grad)
            p.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), w * 0.28, h * 0.28)
            p.setBrush(QColor(255, 255, 255))
            p.drawRoundedRect(QRectF(cx - w * 0.10, cy - h * 0.27, w * 0.20, h * 0.33), w * 0.10, w * 0.10)
            pen = QPen(QColor(255, 255, 255), max(1.6, w * 0.055), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawArc(QRectF(cx - w * 0.18, cy - h * 0.10, w * 0.36, h * 0.28), 180 * 16, 180 * 16)
            p.drawLine(QPointF(cx, cy + h * 0.18), QPointF(cx, cy + h * 0.30))
            p.drawLine(QPointF(cx - w * 0.13, cy + h * 0.30), QPointF(cx + w * 0.13, cy + h * 0.30))
            # Subtle twin soundwaves
            wave_pen = QPen(QColor(255, 255, 255, 165), max(1.2, w * 0.042), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(wave_pen)
            p.drawArc(QRectF(cx - w * 0.34, cy - h * 0.24, w * 0.68, h * 0.38), 150 * 16, 60 * 16)
            p.drawArc(QRectF(cx - w * 0.34, cy - h * 0.24, w * 0.68, h * 0.38), -30 * 16, 60 * 16)
            return

        if self._kind == "globe":
            col = QColor(30, 58, 138)
            p.setPen(QPen(col, 1.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            r = min(w, h) * 0.38
            p.drawEllipse(QPointF(cx, cy), r, r)
            p.drawEllipse(QPointF(cx, cy), r * 0.48, r)
            p.drawLine(QPointF(cx - r, cy), QPointF(cx + r, cy))
            p.drawLine(QPointF(cx - r * 0.82, cy - r * 0.45), QPointF(cx + r * 0.82, cy - r * 0.45))
            p.drawLine(QPointF(cx - r * 0.82, cy + r * 0.45), QPointF(cx + r * 0.82, cy + r * 0.45))
            return

        if self._kind.startswith("nav_"):
            col = QColor(255, 255, 255) if self._active else QColor(51, 65, 85)
            p.setPen(QPen(col, 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.setBrush(Qt.BrushStyle.NoBrush)
            sub = self._kind[4:]
            if sub == "home":
                path = QPainterPath()
                path.moveTo(cx, cy - 6.5)
                path.lineTo(cx + 7, cy - 0.5)
                path.lineTo(cx + 5.2, cy - 0.5)
                path.lineTo(cx + 5.2, cy + 6.5)
                path.lineTo(cx + 1.8, cy + 6.5)
                path.lineTo(cx + 1.8, cy + 2.0)
                path.lineTo(cx - 1.8, cy + 2.0)
                path.lineTo(cx - 1.8, cy + 6.5)
                path.lineTo(cx - 5.2, cy + 6.5)
                path.lineTo(cx - 5.2, cy - 0.5)
                path.lineTo(cx - 7, cy - 0.5)
                path.closeSubpath()
                p.setBrush(col)
                p.drawPath(path)
            elif sub == "languages":
                r = 6.8
                p.drawEllipse(QPointF(cx, cy), r, r)
                p.drawEllipse(QPointF(cx, cy), r * 0.48, r)
                p.drawLine(QPointF(cx - r, cy), QPointF(cx + r, cy))
            elif sub == "settings":
                p.drawEllipse(QPointF(cx, cy), 3.0, 3.0)
                for i in range(8):
                    ang = i * math.pi / 4.0
                    p.drawLine(
                        QPointF(cx + math.cos(ang) * 4.7, cy + math.sin(ang) * 4.7),
                        QPointF(cx + math.cos(ang) * 6.8, cy + math.sin(ang) * 6.8),
                    )
            elif sub == "hotkeys":
                p.drawRoundedRect(QRectF(cx - 7.5, cy - 5.0, 15.0, 10.0), 2.0, 2.0)
                p.drawLine(QPointF(cx - 4.5, cy - 1.5), QPointF(cx - 3.0, cy - 1.5))
                p.drawLine(QPointF(cx - 0.8, cy - 1.5), QPointF(cx + 0.8, cy - 1.5))
                p.drawLine(QPointF(cx + 3.0, cy - 1.5), QPointF(cx + 4.5, cy - 1.5))
                p.drawLine(QPointF(cx - 4.0, cy + 2.0), QPointF(cx + 4.0, cy + 2.0))
            elif sub == "about":
                p.drawEllipse(QPointF(cx, cy), 6.8, 6.8)
                p.drawPoint(QPointF(cx, cy - 3.2))
                p.drawLine(QPointF(cx, cy - 0.5), QPointF(cx, cy + 3.6))
            return

        if self._kind.startswith("flag_"):
            lang = self._kind[5:]
            rect = QRectF(1, 3, w - 2, h - 6)
            clip = QPainterPath()
            clip.addRoundedRect(rect, 4, 4)
            p.setClipPath(clip)
            if lang == "bn":
                p.fillRect(rect, QColor(0, 106, 78))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(244, 42, 65))
                p.drawEllipse(QPointF(cx - w * 0.04, cy), h * 0.25, h * 0.25)
            elif lang == "ar":
                p.fillRect(rect, QColor(0, 108, 53))
                p.setPen(QPen(QColor(255, 255, 255), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawLine(QPointF(rect.left() + 6, cy - 2), QPointF(rect.right() - 6, cy - 2))
                p.drawLine(QPointF(rect.left() + 8, cy + 3), QPointF(rect.right() - 8, cy + 3))
            elif lang == "en":
                p.fillRect(rect, QColor(1, 33, 105))
                p.setPen(QPen(QColor(255, 255, 255), 3.4))
                p.drawLine(rect.topLeft(), rect.bottomRight())
                p.drawLine(rect.topRight(), rect.bottomLeft())
                p.setPen(QPen(QColor(200, 16, 46), 1.6))
                p.drawLine(rect.topLeft(), rect.bottomRight())
                p.drawLine(rect.topRight(), rect.bottomLeft())
                p.setPen(QPen(QColor(255, 255, 255), 5.0))
                p.drawLine(QPointF(cx, rect.top()), QPointF(cx, rect.bottom()))
                p.drawLine(QPointF(rect.left(), cy), QPointF(rect.right(), cy))
                p.setPen(QPen(QColor(200, 16, 46), 2.8))
                p.drawLine(QPointF(cx, rect.top()), QPointF(cx, rect.bottom()))
                p.drawLine(QPointF(rect.left(), cy), QPointF(rect.right(), cy))
            elif lang == "ur":
                p.fillRect(rect, QColor(1, 65, 28))
                p.fillRect(QRectF(rect.left(), rect.top(), rect.width() * 0.26, rect.height()), QColor(255, 255, 255))
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(255, 255, 255))
                mcx = rect.left() + rect.width() * 0.62
                p.drawEllipse(QPointF(mcx, cy), h * 0.23, h * 0.23)
                p.setBrush(QColor(1, 65, 28))
                p.drawEllipse(QPointF(mcx + 2.4, cy - 1.4), h * 0.19, h * 0.19)
            p.setClipping(False)
            p.setPen(QPen(QColor(203, 213, 225, 160), 1.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(rect, 4, 4)
            return

        if self._kind == "ready_check":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(34, 197, 94))
            p.drawEllipse(1, 1, int(w - 2), int(h - 2))
            p.setPen(QPen(QColor(255, 255, 255), 2.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.drawLine(QPointF(w * 0.28, h * 0.52), QPointF(w * 0.44, h * 0.68))
            p.drawLine(QPointF(w * 0.44, h * 0.68), QPointF(w * 0.74, h * 0.34))
            return

        if self._kind == "missing_info":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(245, 158, 11))
            p.drawEllipse(1, 1, int(w - 2), int(h - 2))
            p.setPen(QPen(QColor(255, 255, 255), 2.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(cx, h * 0.28), QPointF(cx, h * 0.56))
            p.drawPoint(QPointF(cx, h * 0.73))
            return

        if self._kind.startswith("feat_"):
            sub = self._kind[5:]
            p.setPen(Qt.PenStyle.NoPen)
            if sub == "offline":
                p.setBrush(QColor(219, 234, 254))
                p.drawEllipse(1, 1, int(w - 2), int(h - 2))
                bolt = QPainterPath()
                bolt.moveTo(cx + 2, cy - 9)
                bolt.lineTo(cx - 5, cy + 1)
                bolt.lineTo(cx, cy + 1)
                bolt.lineTo(cx - 2, cy + 9)
                bolt.lineTo(cx + 6, cy - 1)
                bolt.lineTo(cx + 1, cy - 1)
                bolt.closeSubpath()
                p.setBrush(QColor(37, 99, 235))
                p.drawPath(bolt)
            elif sub == "light":
                p.setBrush(QColor(224, 242, 254))
                p.drawEllipse(1, 1, int(w - 2), int(h - 2))
                leaf = QPainterPath()
                leaf.moveTo(cx - 7, cy + 7)
                leaf.quadTo(cx - 6, cy - 8, cx + 8, cy - 8)
                leaf.quadTo(cx + 7, cy + 6, cx - 7, cy + 7)
                p.setBrush(QColor(2, 132, 199))
                p.drawPath(leaf)
                p.setPen(QPen(QColor(255, 255, 255), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawLine(QPointF(cx - 5, cy + 5), QPointF(cx + 4, cy - 4))
            elif sub == "privacy":
                p.setBrush(QColor(220, 252, 231))
                p.drawEllipse(1, 1, int(w - 2), int(h - 2))
                shield = QPainterPath()
                shield.moveTo(cx, cy - 8.5)
                shield.lineTo(cx + 7.5, cy - 5.0)
                shield.quadTo(cx + 7.5, cy + 4.5, cx, cy + 9.0)
                shield.quadTo(cx - 7.5, cy + 4.5, cx - 7.5, cy - 5.0)
                shield.closeSubpath()
                p.setBrush(QColor(22, 163, 74))
                p.drawPath(shield)
                p.setPen(QPen(QColor(255, 255, 255), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
                p.drawLine(QPointF(cx - 3.2, cy + 0.5), QPointF(cx - 0.8, cy + 3.0))
                p.drawLine(QPointF(cx - 0.8, cy + 3.0), QPointF(cx + 3.8, cy - 2.2))
            elif sub == "onetime":
                p.setBrush(QColor(219, 234, 254))
                p.drawEllipse(1, 1, int(w - 2), int(h - 2))
                p.setPen(QPen(QColor(37, 99, 235), 2.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(QPointF(cx - 4.2, cy), 4.0, 3.8)
                p.drawEllipse(QPointF(cx + 4.2, cy), 4.0, 3.8)


class _HeroMicButton(QPushButton):
    """Large glowing circular Start/Stop Microphone button on the Home screen."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._state = "idle"
        self._level = 0.0
        self.setFixedSize(164, 164)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def set_state(self, state: str, level: float = 0.0) -> None:
        self._state = state
        self._level = max(0.0, min(1.0, float(level)))
        self.update()

    def set_level(self, level: float) -> None:
        clamped = max(0.0, min(1.0, float(level)))
        self._level = max(clamped, self._level * 0.65)
        self.update()

    def paintEvent(self, event: object) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width() / 2.0, self.height() / 2.0

        if self._state == "listening":
            base_rgb = (220, 38, 38)
            outer_r = 73.0 + self._level * 7.0
            halo_alpha = int(55 + self._level * 65)
        elif self._state == "processing":
            base_rgb = (217, 119, 6)
            outer_r = 74.0
            halo_alpha = 60
        elif self._state == "loading":
            base_rgb = (37, 99, 235)
            outer_r = 74.0
            halo_alpha = 55
        else:
            base_rgb = (29, 122, 252)
            outer_r = 75.0 if self.underMouse() else 72.0
            halo_alpha = 52 if self.underMouse() else 36

        halo = QRadialGradient(cx, cy, outer_r)
        halo.setColorAt(0.60, QColor(*base_rgb, halo_alpha))
        halo.setColorAt(0.84, QColor(*base_rgb, int(halo_alpha * 0.45)))
        halo.setColorAt(1.0, QColor(*base_rgb, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QPointF(cx, cy), outer_r, outer_r)

        p.setBrush(QColor(255, 255, 255, 195))
        p.drawEllipse(QPointF(cx, cy), 60.0, 60.0)

        btn_r = 56.0
        grad = QLinearGradient(cx, cy - btn_r, cx, cy + btn_r)
        if self._state == "listening":
            grad.setColorAt(0.0, QColor(248, 113, 113))
            grad.setColorAt(1.0, QColor(185, 28, 28))
        elif self._state == "processing":
            grad.setColorAt(0.0, QColor(251, 191, 36))
            grad.setColorAt(1.0, QColor(180, 83, 9))
        else:
            grad.setColorAt(0.0, QColor(45, 158, 255))
            grad.setColorAt(1.0, QColor(5, 86, 224))

        p.setBrush(grad)
        p.setPen(QPen(QColor(255, 255, 255, 180), 1.5))
        p.drawEllipse(QPointF(cx, cy), btn_r, btn_r)

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255))
        p.drawRoundedRect(QRectF(cx - 10, cy - 26, 20, 32), 10, 10)
        arc_pen = QPen(QColor(255, 255, 255), 4.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(arc_pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(cx - 18, cy - 11, 36, 28), 180 * 16, 180 * 16)
        p.drawLine(QPointF(cx, cy + 17), QPointF(cx, cy + 27))
        p.drawLine(QPointF(cx - 12, cy + 27), QPointF(cx + 12, cy + 27))


class _LanguageTile(QPushButton):
    """Selectable language card inside the 2x2 Select Language panel."""

    def __init__(self, lang_code: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.lang_code = lang_code
        self._selected = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setMinimumSize(148, 66)

        row = QHBoxLayout(self)
        row.setContentsMargins(12, 8, 12, 8)
        row.setSpacing(10)

        self._flag = _VectorIcon(f"flag_{lang_code}", size=30, parent=self)
        row.addWidget(self._flag)

        col = QVBoxLayout()
        col.setSpacing(1)
        col.setContentsMargins(0, 0, 0, 0)
        self._lbl_native = QLabel(self)
        nf = QFont()
        nf.setFamilies(["Kalpurush", "Segoe UI", "Nirmala UI", "Tahoma"])
        nf.setPointSize(11)
        nf.setBold(True)
        self._lbl_native.setFont(nf)
        self._lbl_sub = QLabel(self)
        sf = QFont()
        sf.setFamilies(["Kalpurush", "Segoe UI", "Nirmala UI", "Tahoma"])
        sf.setPointSize(9)
        self._lbl_sub.setFont(sf)
        col.addWidget(self._lbl_native)
        col.addWidget(self._lbl_sub)
        row.addLayout(col, stretch=1)

        self._apply_style()

    def set_texts(self, native: str, sub: str) -> None:
        self._lbl_native.setText(native)
        self._lbl_sub.setText(f"({sub})")

    def set_selected(self, selected: bool) -> None:
        if self._selected != selected:
            self._selected = selected
            self._apply_style()

    def _apply_style(self) -> None:
        if self._selected:
            self.setStyleSheet(
                """
                QPushButton {
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #2B95FF, stop:1 #0A68EC);
                    border: 1px solid #095CD3;
                    border-radius: 10px;
                }
                """
            )
            self._lbl_native.setStyleSheet("color: #FFFFFF; background: transparent;")
            self._lbl_sub.setStyleSheet("color: #DBEAFE; background: transparent;")
        else:
            self.setStyleSheet(
                """
                QPushButton {
                    background-color: #F8FBFF;
                    border: 1px solid #D5E2F5;
                    border-radius: 10px;
                }
                QPushButton:hover {
                    background-color: #EDF5FF;
                    border: 1px solid #93C5FD;
                }
                """
            )
            self._lbl_native.setStyleSheet("color: #0F172A; background: transparent;")
            self._lbl_sub.setStyleSheet("color: #475569; background: transparent;")


class _NavButton(QPushButton):
    """Left sidebar navigation item with custom vector icon and active gradient pill."""

    def __init__(self, icon_kind: str, label: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._active = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFixedHeight(42)

        row = QHBoxLayout(self)
        row.setContentsMargins(12, 0, 12, 0)
        row.setSpacing(10)
        self._icon = _VectorIcon(icon_kind, size=20, parent=self)
        self._lbl = QLabel(label, self)
        f = QFont()
        f.setPointSize(10)
        self._lbl.setFont(f)
        self._lbl.setWordWrap(True)
        row.addWidget(self._icon)
        row.addWidget(self._lbl, stretch=1)
        self._apply_style()

    def set_label(self, text: str) -> None:
        self._lbl.setText(text)

    def set_active(self, active: bool) -> None:
        self._active = active
        self._icon.set_active(active)
        self._apply_style()

    def _apply_style(self) -> None:
        if self._active:
            self.setStyleSheet(
                """
                QPushButton {
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #1D87FF, stop:1 #0560E8);
                    border: none;
                    border-radius: 9px;
                }
                """
            )
            self._lbl.setStyleSheet("color: #FFFFFF; font-weight: 600; background: transparent;")
        else:
            self.setStyleSheet(
                """
                QPushButton {
                    background-color: transparent;
                    border: none;
                    border-radius: 9px;
                }
                QPushButton:hover {
                    background-color: #DFECFC;
                }
                """
            )
            self._lbl.setStyleSheet("color: #1E293B; font-weight: 500; background: transparent;")


class MainWindow(QWidget):
    """Frameless-chrome modern Windows 11 desktop hub for Universal Voice Typing."""

    toggle_listening_requested = Signal()
    speech_language_selected = Signal(str)
    output_encoding_toggled = Signal()
    config_updated = Signal(object)  # emits AppConfig
    hotkey_apply_requested = Signal(str)
    open_review_requested = Signal()
    welcome_completed = Signal()
    quit_requested = Signal()

    def __init__(
        self,
        cfg: AppConfig,
        corrections: Optional[CorrectionDictionary] = None,
        collector: Optional[SampleCollector] = None,
        typer: Optional[TextTyper] = None,
        cached_sherpa: Optional[object] = None,
        cached_whisper: Optional[object] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._cfg = copy.deepcopy(cfg)
        self._corrections = corrections
        self._collector = collector
        self._typer = typer or TextTyper(self)
        self._cached_sherpa = cached_sherpa
        self._cached_whisper = cached_whisper
        self._listening = False
        self._engine_state = "idle"
        self._drag_offset: Optional[QPoint] = None
        self._dl_worker: Optional[CatalogDownloadWorker] = None
        self._speed_worker: Optional[_SpeedTestWorker] = None
        self._bijoy_countdown = 0
        self._bijoy_timer = QTimer(self)
        self._bijoy_timer.timeout.connect(self._on_bijoy_tick)
        self._lang_tiles: dict[str, _LanguageTile] = {}
        self._nav_buttons: list[_NavButton] = []

        try:
            self._catalog: list[CatalogEntry] = load_catalog()
        except Exception:
            self._catalog = []

        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowTitle(tr(self._cfg.language, "app_title"))

        ico_path = resolve_resource_path("assets/icons/app.ico")
        if ico_path.is_file():
            self.setWindowIcon(QIcon(str(ico_path)))

        self.resize(920, 620)
        self.setMinimumSize(800, 540)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 6, 6, 6)

        self._shell = QFrame(self)
        self._shell.setObjectName("MainShell")
        self._shell.setStyleSheet(
            """
            QWidget, QLabel, QPushButton, QLineEdit, QComboBox, QSpinBox, QTableWidget {
                font-family: "Kalpurush", "Segoe UI", "Nirmala UI", "Tahoma", sans-serif;
            }
            QFrame#MainShell {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #F6FAFF, stop:1 #EAF2FF);
                border: 1px solid #C6DAF5;
                border-radius: 15px;
            }
            QLabel { color: #0F172A; background: transparent; border: none; }
            QFrame#FluentCard {
                background-color: #FFFFFF;
                border: 1px solid #D5E3F5;
                border-radius: 14px;
            }
            QFrame#RowDivider {
                background-color: #EEF3FA;
                border: none;
                max-height: 1px;
                min-height: 1px;
            }
            QLineEdit, QComboBox, QSpinBox {
                border: 1.5px solid #D5E2F5;
                border-radius: 8px;
                padding: 5px 10px;
                background-color: #F8FBFF;
                color: #0F172A;
                min-height: 24px;
                font-size: 12.5px;
            }
            QLineEdit:focus, QComboBox:focus, QSpinBox:focus {
                border: 1.5px solid #2B95FF;
                background-color: #FFFFFF;
            }
            QComboBox::drop-down {
                border: none;
                width: 24px;
            }
            QComboBox QAbstractItemView {
                background-color: #FFFFFF;
                border: 1px solid #CBD5E1;
                border-radius: 8px;
                selection-background-color: #EBF4FF;
                selection-color: #0F172A;
                padding: 4px;
                outline: 0;
            }
            QPushButton {
                border: 1px solid #CBD5E1;
                border-radius: 8px;
                padding: 7px 14px;
                background-color: #F8FAFC;
                color: #0F172A;
                font-weight: 600;
                font-size: 12px;
            }
            QPushButton:hover { background-color: #EFF6FF; border-color: #93C5FD; }
            QPushButton#PrimaryBtn {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #1D87FF, stop:1 #0560E8);
                color: #FFFFFF;
                border: none;
                border-radius: 9px;
                padding: 8px 18px;
                font-weight: 700;
            }
            QPushButton#PrimaryBtn:hover {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #3898FF, stop:1 #0854CC);
            }
            QPushButton#PrimaryBtn:disabled {
                background: #94A3B8;
            }
            QProgressBar {
                background-color: #E2E8F0;
                border: none;
                border-radius: 6px;
                min-height: 11px;
                max-height: 11px;
                text-align: center;
                color: transparent;
            }
            QProgressBar::chunk {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #38BDF8, stop:1 #0560E8);
                border-radius: 6px;
            }
            QScrollBar:vertical {
                border: none;
                background: transparent;
                width: 8px;
                margin: 4px 0 4px 0;
            }
            QScrollBar::handle:vertical {
                background: #CBD5E1;
                min-height: 28px;
                border-radius: 4px;
            }
            QScrollBar::handle:vertical:hover {
                background: #94A3B8;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
            QTableWidget {
                background-color: #FFFFFF;
                border: none;
                gridline-color: transparent;
                outline: 0;
                selection-background-color: #EFF6FF;
                selection-color: #0F172A;
            }
            QTableWidget::item {
                padding: 6px 10px;
                border-bottom: 1px solid #F1F5F9;
            }
            QHeaderView::section {
                background-color: #F1F6FE;
                color: #334155;
                font-weight: 700;
                font-size: 12px;
                padding: 10px 10px;
                border: none;
                border-bottom: 1px solid #DCE7F7;
            }
            """
        )
        outer.addWidget(self._shell)

        shell_layout = QVBoxLayout(self._shell)
        shell_layout.setContentsMargins(0, 0, 0, 0)
        shell_layout.setSpacing(0)

        self._build_header(shell_layout)

        # Root stack: index 0 = First-Run Welcome Screen, index 1 = Main Hub (Sidebar + Pages)
        self._root_stack = QStackedWidget(self._shell)
        self._root_stack.setStyleSheet("QStackedWidget { background: transparent; }")
        shell_layout.addWidget(self._root_stack, stretch=1)

        self._build_welcome_page()

        hub_widget = QWidget(self._root_stack)
        body_row = QHBoxLayout(hub_widget)
        body_row.setContentsMargins(0, 0, 0, 0)
        body_row.setSpacing(0)
        self._build_sidebar(body_row)

        self._stack = QStackedWidget(hub_widget)
        self._stack.setStyleSheet("QStackedWidget { background: transparent; }")
        body_row.addWidget(self._stack, stretch=1)
        self._root_stack.addWidget(hub_widget)

        self._build_home_page()
        self._build_language_manager_page()
        self._build_settings_page()
        self._build_hotkeys_page()
        self._build_about_page()

        self.set_active_page(0)
        show_welcome = not bool(self._cfg.welcome_seen)
        self.set_welcome_mode(show_welcome)
        self.refresh_state(self._cfg, self._listening, self._engine_state)

    # ------------------------------------------------------------------ Helpers
    @staticmethod
    def _make_divider(parent: QWidget) -> QFrame:
        line = QFrame(parent)
        line.setObjectName("RowDivider")
        line.setFrameShape(QFrame.Shape.HLine)
        return line

    def _make_page_header(self, parent: QWidget) -> tuple[QLabel, QLabel, QVBoxLayout]:
        box = QVBoxLayout()
        box.setContentsMargins(0, 0, 0, 4)
        box.setSpacing(2)
        title = QLabel(parent)
        tf = QFont()
        tf.setPointSize(16)
        tf.setBold(True)
        title.setFont(tf)
        title.setStyleSheet("color: #0F172A;")
        sub = QLabel(parent)
        sub.setWordWrap(True)
        sub.setStyleSheet("color: #475569; font-size: 12.5px;")
        box.addWidget(title)
        box.addWidget(sub)
        return title, sub, box

    def _make_setting_row(self, card: QWidget, control: QWidget) -> tuple[QLabel, QHBoxLayout]:
        row = QHBoxLayout()
        row.setContentsMargins(0, 6, 0, 6)
        row.setSpacing(14)
        lbl = QLabel(card)
        lbl.setWordWrap(True)
        lbl.setMinimumWidth(220)
        lbl.setStyleSheet("color: #1E293B; font-size: 13px; font-weight: 600;")
        row.addWidget(lbl, stretch=4)
        row.addWidget(control, stretch=5)
        return lbl, row

    # ------------------------------------------------------------------ Header & Sidebar
    def _build_header(self, parent_layout: QVBoxLayout) -> None:
        self._header = QFrame(self._shell)
        self._header.setFixedHeight(66)
        self._header.setStyleSheet(
            "QFrame { background: rgba(255,255,255,0.74); "
            "border-bottom: 1px solid #D7E3F5; border-top-left-radius: 15px; border-top-right-radius: 15px; }"
        )
        row = QHBoxLayout(self._header)
        row.setContentsMargins(16, 8, 12, 8)
        row.setSpacing(10)

        self._hdr_icon = _VectorIcon("app_mic", size=40, parent=self._header)
        row.addWidget(self._hdr_icon)

        title_col = QVBoxLayout()
        title_col.setSpacing(0)
        self._lbl_app_title = QLabel(self._header)
        tf = QFont()
        tf.setPointSize(14)
        tf.setBold(True)
        self._lbl_app_title.setFont(tf)
        self._lbl_app_title.setStyleSheet("color: #0F172A; background: transparent; border: none;")

        self._lbl_app_sub = QLabel(self._header)
        sf = QFont()
        sf.setPointSize(9)
        self._lbl_app_sub.setFont(sf)
        self._lbl_app_sub.setStyleSheet("color: #1E40AF; background: transparent; border: none;")

        title_col.addWidget(self._lbl_app_title)
        title_col.addWidget(self._lbl_app_sub)
        row.addLayout(title_col)
        row.addStretch()

        quick_btn_style = (
            "QPushButton { background: transparent; border: none; border-radius: 7px; "
            "padding: 5px 10px; color: #334155; font-size: 12px; font-weight: 600; }"
            "QPushButton:hover { background: #E2EDFC; color: #0F172A; }"
        )
        self._btn_hdr_settings = QPushButton(self._header)
        self._btn_hdr_settings.setStyleSheet(quick_btn_style)
        self._btn_hdr_settings.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_hdr_settings.clicked.connect(lambda: self.set_active_page(2))

        self._btn_hdr_about = QPushButton(self._header)
        self._btn_hdr_about.setStyleSheet(quick_btn_style)
        self._btn_hdr_about.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_hdr_about.clicked.connect(lambda: self.set_active_page(4))

        row.addWidget(self._btn_hdr_settings)
        row.addWidget(self._btn_hdr_about)

        win_btn_style = (
            "QPushButton { background: transparent; border: none; border-radius: 6px; "
            "color: #334155; font-size: 14px; font-weight: 600; padding: 0; }"
            "QPushButton:hover { background: #DCE8F9; color: #0F172A; }"
        )
        btn_min = QPushButton("—", self._header)
        btn_min.setFixedSize(32, 28)
        btn_min.setStyleSheet(win_btn_style)
        btn_min.clicked.connect(self.showMinimized)

        btn_max = QPushButton("□", self._header)
        btn_max.setFixedSize(32, 28)
        btn_max.setStyleSheet(win_btn_style)
        btn_max.clicked.connect(self._toggle_maximize)

        btn_close = QPushButton("×", self._header)
        btn_close.setFixedSize(32, 28)
        btn_close.setStyleSheet(
            "QPushButton { background: transparent; border: none; border-radius: 6px; "
            "color: #334155; font-size: 16px; font-weight: 600; padding: 0; }"
            "QPushButton:hover { background: #FEE2E2; color: #DC2626; }"
        )
        btn_close.clicked.connect(self.hide)

        row.addWidget(btn_min)
        row.addWidget(btn_max)
        row.addWidget(btn_close)
        parent_layout.addWidget(self._header)

    def _build_sidebar(self, parent_layout: QHBoxLayout) -> None:
        sidebar = QFrame(self._shell)
        sidebar.setFixedWidth(202)
        sidebar.setStyleSheet(
            "QFrame { background-color: rgba(236, 243, 253, 0.94); "
            "border-right: 1px solid #D7E3F5; border-bottom-left-radius: 15px; }"
        )
        col = QVBoxLayout(sidebar)
        col.setContentsMargins(12, 16, 12, 14)
        col.setSpacing(6)

        for idx, (icon_kind, key) in enumerate(
            (
                ("nav_home", "nav_home"),
                ("nav_languages", "nav_languages"),
                ("nav_settings", "nav_settings"),
                ("nav_hotkeys", "nav_hotkeys"),
                ("nav_about", "nav_about"),
            )
        ):
            btn = _NavButton(icon_kind, tr(self._cfg.language, key), sidebar)
            btn.clicked.connect(lambda _=False, i=idx: self.set_active_page(i))
            self._nav_buttons.append(btn)
            col.addWidget(btn)

        col.addStretch()

        self._lbl_sidebar_copy = QLabel(sidebar)
        self._lbl_sidebar_copy.setWordWrap(True)
        self._lbl_sidebar_copy.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl_sidebar_copy.setStyleSheet(
            "color: #64748B; font-size: 10px; line-height: 1.35; "
            "background: transparent; border: none; padding-top: 8px;"
        )
        col.addWidget(self._lbl_sidebar_copy)
        parent_layout.addWidget(sidebar)

    # ------------------------------------------------------------------ Welcome Screen
    def _build_welcome_page(self) -> None:
        page = QWidget(self._root_stack)
        outer = QVBoxLayout(page)
        outer.setContentsMargins(28, 22, 28, 24)
        outer.setAlignment(Qt.AlignmentFlag.AlignCenter)

        card = QFrame(page)
        card.setObjectName("FluentCard")
        card.setMaximumWidth(620)
        card.setMinimumWidth(520)
        cv = QVBoxLayout(card)
        cv.setContentsMargins(36, 28, 36, 26)
        cv.setSpacing(10)
        cv.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._lbl_welcome_badge = QLabel(card)
        self._lbl_welcome_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl_welcome_badge.setStyleSheet(
            "background-color: #EFF6FF; color: #1D4ED8; border: 1px solid #BFDBFE; "
            "border-radius: 12px; padding: 4px 14px; font-size: 11px; font-weight: 700;"
        )
        badge_wrap = QHBoxLayout()
        badge_wrap.addStretch()
        badge_wrap.addWidget(self._lbl_welcome_badge)
        badge_wrap.addStretch()
        cv.addLayout(badge_wrap)
        cv.addSpacing(4)

        avatar_wrap = QHBoxLayout()
        avatar_wrap.addStretch()
        self._welcome_avatar = _AvatarWidget(size=128, parent=card)
        avatar_wrap.addWidget(self._welcome_avatar)
        avatar_wrap.addStretch()
        cv.addLayout(avatar_wrap)

        self._lbl_welcome_title = QLabel(card)
        self._lbl_welcome_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        wtf = QFont()
        wtf.setPointSize(19)
        wtf.setBold(True)
        self._lbl_welcome_title.setFont(wtf)
        self._lbl_welcome_title.setStyleSheet("color: #0F172A; margin-top: 4px;")
        cv.addWidget(self._lbl_welcome_title)

        self._lbl_welcome_name = QLabel(card)
        self._lbl_welcome_name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl_welcome_name.setWordWrap(True)
        wnf = QFont()
        wnf.setPointSize(15)
        wnf.setBold(True)
        self._lbl_welcome_name.setFont(wnf)
        self._lbl_welcome_name.setStyleSheet("color: #0560E8;")
        cv.addWidget(self._lbl_welcome_name)

        self._lbl_welcome_role = QLabel(card)
        self._lbl_welcome_role.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl_welcome_role.setStyleSheet("color: #64748B; font-size: 12px; font-weight: 600;")
        cv.addWidget(self._lbl_welcome_role)

        cv.addSpacing(2)
        self._lbl_welcome_summary = QLabel(card)
        self._lbl_welcome_summary.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl_welcome_summary.setWordWrap(True)
        self._lbl_welcome_summary.setStyleSheet(
            "color: #334155; font-size: 13px; line-height: 1.5; padding: 2px 8px;"
        )
        cv.addWidget(self._lbl_welcome_summary)

        cv.addSpacing(6)
        self._btn_welcome_next = QPushButton(card)
        self._btn_welcome_next.setObjectName("PrimaryBtn")
        self._btn_welcome_next.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_welcome_next.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._btn_welcome_next.setMinimumSize(210, 44)
        nf = QFont()
        nf.setPointSize(12)
        nf.setBold(True)
        self._btn_welcome_next.setFont(nf)
        self._btn_welcome_next.clicked.connect(self._on_welcome_next)

        btn_wrap = QHBoxLayout()
        btn_wrap.addStretch()
        btn_wrap.addWidget(self._btn_welcome_next)
        btn_wrap.addStretch()
        cv.addLayout(btn_wrap)

        cv.addSpacing(4)
        self._lbl_welcome_copy = QLabel(card)
        self._lbl_welcome_copy.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl_welcome_copy.setWordWrap(True)
        self._lbl_welcome_copy.setStyleSheet("color: #64748B; font-size: 11px;")
        cv.addWidget(self._lbl_welcome_copy)

        outer.addWidget(card)
        self._root_stack.addWidget(page)

    def set_welcome_mode(self, show_welcome: bool) -> None:
        self._root_stack.setCurrentIndex(0 if show_welcome else 1)
        self._btn_hdr_settings.setVisible(not show_welcome)
        self._btn_hdr_about.setVisible(not show_welcome)

    def _on_welcome_next(self) -> None:
        self.set_welcome_mode(False)
        self.set_active_page(0)
        self.welcome_completed.emit()

    def set_active_page(self, index: int) -> None:
        self.set_welcome_mode(False)
        self._stack.setCurrentIndex(index)
        for i, btn in enumerate(self._nav_buttons):
            btn.set_active(i == index)
        if index == 1:
            self._populate_catalog_table()

    # ------------------------------------------------------------------ Page 0: Home
    def _build_home_page(self) -> None:
        page = QWidget(self._stack)
        root = QVBoxLayout(page)
        root.setContentsMargins(20, 18, 20, 16)
        root.setSpacing(14)

        top_row = QHBoxLayout()
        top_row.setSpacing(18)

        hero_col = QVBoxLayout()
        hero_col.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hero_col.setSpacing(10)
        hero_col.addStretch()

        self._hero_mic = _HeroMicButton(page)
        self._hero_mic.clicked.connect(self.toggle_listening_requested.emit)
        mic_wrap = QHBoxLayout()
        mic_wrap.addStretch()
        mic_wrap.addWidget(self._hero_mic)
        mic_wrap.addStretch()
        hero_col.addLayout(mic_wrap)

        self._lbl_hero_title = QLabel(page)
        self._lbl_hero_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hf = QFont()
        hf.setPointSize(14)
        hf.setBold(True)
        self._lbl_hero_title.setFont(hf)
        self._lbl_hero_title.setStyleSheet("color: #0F172A;")
        hero_col.addWidget(self._lbl_hero_title)

        hotkey_row = QHBoxLayout()
        hotkey_row.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hotkey_row.setSpacing(6)
        self._lbl_or_press = QLabel(page)
        self._lbl_or_press.setStyleSheet("color: #1E40AF; font-size: 12px; font-weight: 500;")
        self._lbl_hotkey_pill = QLabel(page)
        self._lbl_hotkey_pill.setStyleSheet(
            "background-color: #FFFFFF; color: #0F172A; border: 1px solid #CBD5E1; "
            "border-radius: 6px; padding: 3px 9px; font-weight: 600; font-size: 12px;"
        )
        hotkey_row.addWidget(self._lbl_or_press)
        hotkey_row.addWidget(self._lbl_hotkey_pill)
        hero_col.addLayout(hotkey_row)

        self._btn_home_encoding = QPushButton(page)
        self._btn_home_encoding.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_home_encoding.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._btn_home_encoding.clicked.connect(self.output_encoding_toggled.emit)
        enc_wrap = QHBoxLayout()
        enc_wrap.addStretch()
        enc_wrap.addWidget(self._btn_home_encoding)
        enc_wrap.addStretch()
        hero_col.addLayout(enc_wrap)

        self._lbl_live_preview = QLabel(page)
        self._lbl_live_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl_live_preview.setWordWrap(True)
        self._lbl_live_preview.setStyleSheet("color: #1D4ED8; font-size: 11px; min-height: 18px;")
        hero_col.addWidget(self._lbl_live_preview)
        hero_col.addStretch()

        top_row.addLayout(hero_col, stretch=5)

        lang_card = QFrame(page)
        lang_card.setObjectName("FluentCard")
        lc_col = QVBoxLayout(lang_card)
        lc_col.setContentsMargins(18, 16, 18, 16)
        lc_col.setSpacing(14)

        lc_hdr = QHBoxLayout()
        lc_hdr.setSpacing(8)
        lc_hdr.addWidget(_VectorIcon("globe", size=24, parent=lang_card))
        self._lbl_select_lang = QLabel(lang_card)
        slf = QFont()
        slf.setPointSize(13)
        slf.setBold(True)
        self._lbl_select_lang.setFont(slf)
        self._lbl_select_lang.setStyleSheet("color: #0F172A;")
        lc_hdr.addWidget(self._lbl_select_lang)
        lc_hdr.addStretch()
        lc_col.addLayout(lc_hdr)

        grid = QGridLayout()
        grid.setSpacing(10)
        for idx, code in enumerate(("bn", "ar", "en", "ur")):
            tile = _LanguageTile(code, lang_card)
            tile.clicked.connect(lambda _=False, c=code: self.speech_language_selected.emit(c))
            self._lang_tiles[code] = tile
            grid.addWidget(tile, idx // 2, idx % 2)
        lc_col.addLayout(grid)

        status_row = QHBoxLayout()
        status_row.setSpacing(8)
        self._home_ready_icon = _VectorIcon("ready_check", size=22, parent=lang_card)
        self._home_missing_icon = _VectorIcon("missing_info", size=22, parent=lang_card)
        self._lbl_home_lang_status = QLabel(lang_card)
        self._lbl_home_lang_status.setWordWrap(True)
        self._lbl_home_lang_status.setStyleSheet("font-size: 12px;")
        status_row.addWidget(self._home_ready_icon)
        status_row.addWidget(self._home_missing_icon)
        status_row.addWidget(self._lbl_home_lang_status, stretch=1)
        lc_col.addLayout(status_row)

        self._btn_home_download_lang = QPushButton(lang_card)
        self._btn_home_download_lang.setObjectName("PrimaryBtn")
        self._btn_home_download_lang.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_home_download_lang.clicked.connect(lambda: self.set_active_page(1))
        lc_col.addWidget(self._btn_home_download_lang)
        lc_col.addStretch()

        top_row.addWidget(lang_card, stretch=6)
        root.addLayout(top_row, stretch=1)

        feat_row = QHBoxLayout()
        feat_row.setSpacing(10)
        self._feat_labels: list[tuple[QLabel, QLabel, str, str]] = []
        for kind, t_key, s_key in (
            ("feat_offline", "feat_offline_title", "feat_offline_sub"),
            ("feat_light", "feat_light_title", "feat_light_sub"),
            ("feat_privacy", "feat_privacy_title", "feat_privacy_sub"),
            ("feat_onetime", "feat_onetime_title", "feat_onetime_sub"),
        ):
            card = QFrame(page)
            card.setStyleSheet(
                "QFrame { background-color: rgba(255, 255, 255, 0.94); "
                "border: 1px solid #D5E3F5; border-radius: 12px; }"
            )
            crow = QHBoxLayout(card)
            crow.setContentsMargins(10, 10, 10, 10)
            crow.setSpacing(9)
            crow.addWidget(_VectorIcon(kind, size=34, parent=card))
            tcol = QVBoxLayout()
            tcol.setSpacing(1)
            lbl_t = QLabel(card)
            lbl_t.setStyleSheet("color: #0F172A; font-weight: 600; font-size: 12px;")
            lbl_s = QLabel(card)
            lbl_s.setStyleSheet("color: #475569; font-size: 10.5px;")
            tcol.addWidget(lbl_t)
            tcol.addWidget(lbl_s)
            crow.addLayout(tcol, stretch=1)
            feat_row.addWidget(card, stretch=1)
            self._feat_labels.append((lbl_t, lbl_s, t_key, s_key))
        root.addLayout(feat_row)

        self._stack.addWidget(page)

    # ------------------------------------------------------------------ Page 1: Language Manager
    def _build_language_manager_page(self) -> None:
        page = QWidget(self._stack)
        outer = QVBoxLayout(page)
        outer.setContentsMargins(24, 18, 24, 18)
        outer.setSpacing(12)

        self._lbl_lm_title, self._lbl_lm_sub, hdr_box = self._make_page_header(page)
        outer.addLayout(hdr_box)

        self._lbl_lm_guide = QLabel(page)
        self._lbl_lm_guide.setWordWrap(True)
        self._lbl_lm_guide.setStyleSheet(
            "background-color: #EFF6FF; color: #1E3A8A; border: 1px solid #BFDBFE; "
            "border-left: 4px solid #0E7DFD; border-radius: 9px; padding: 9px 12px; font-size: 12.5px;"
        )
        outer.addWidget(self._lbl_lm_guide)

        tbl_card = QFrame(page)
        tbl_card.setObjectName("FluentCard")
        tc_lay = QVBoxLayout(tbl_card)
        tc_lay.setContentsMargins(2, 2, 2, 2)

        self.tbl_catalog = QTableWidget(tbl_card)
        self.tbl_catalog.setColumnCount(4)
        self.tbl_catalog.setShowGrid(False)
        self.tbl_catalog.verticalHeader().setVisible(False)
        self.tbl_catalog.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tbl_catalog.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.tbl_catalog.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.tbl_catalog.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.tbl_catalog.verticalHeader().setDefaultSectionSize(48)
        self.tbl_catalog.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl_catalog.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.tbl_catalog.currentCellChanged.connect(self._on_catalog_row_selected)
        tc_lay.addWidget(self.tbl_catalog)
        outer.addWidget(tbl_card, stretch=1)

        dl_row = QHBoxLayout()
        dl_row.setSpacing(10)
        self.progress_dl = QProgressBar(page)
        self.progress_dl.setRange(0, 100)
        self.progress_dl.setValue(0)
        self.progress_dl.setVisible(False)
        self.btn_cancel_dl = QPushButton(tr(self._cfg.language, "btn_cancel"), page)
        self.btn_cancel_dl.setVisible(False)
        self.btn_cancel_dl.clicked.connect(self._cancel_catalog_download)
        dl_row.addWidget(self.progress_dl, stretch=1)
        dl_row.addWidget(self.btn_cancel_dl)
        outer.addLayout(dl_row)

        self.lbl_dl_status = QLabel("", page)
        self.lbl_dl_status.setWordWrap(True)
        self.lbl_dl_status.setStyleSheet("color: #334155; font-size: 12px; font-weight: 500;")
        outer.addWidget(self.lbl_dl_status)

        tools_card = QFrame(page)
        tools_card.setObjectName("FluentCard")
        tv = QVBoxLayout(tools_card)
        tv.setContentsMargins(16, 12, 16, 12)
        tv.setSpacing(8)

        url_box = QWidget(tools_card)
        url_row = QHBoxLayout(url_box)
        url_row.setContentsMargins(0, 0, 0, 0)
        url_row.setSpacing(8)
        self.edit_cat_url = QLineEdit(url_box)
        self.btn_cat_dl = QPushButton(tr(self._cfg.language, "btn_download_model"), url_box)
        self.btn_cat_dl.setObjectName("PrimaryBtn")
        self.btn_cat_dl.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_cat_dl.clicked.connect(self._download_selected_row)
        url_row.addWidget(self.edit_cat_url, stretch=1)
        url_row.addWidget(self.btn_cat_dl)
        self._lbl_lm_url_row, row1 = self._make_setting_row(tools_card, url_box)
        tv.addLayout(row1)

        tv.addWidget(self._make_divider(tools_card))

        perf_box = QWidget(tools_card)
        perf_row = QHBoxLayout(perf_box)
        perf_row.setContentsMargins(0, 0, 0, 0)
        perf_row.setSpacing(10)
        self.spin_threads = QSpinBox(perf_box)
        self.spin_threads.setRange(1, 16)
        self.spin_threads.setFixedWidth(84)
        self.spin_threads.setValue(self._cfg.effective_num_threads())
        self.spin_threads.valueChanged.connect(self._on_settings_live_changed)
        self.btn_speed_test = QPushButton(tr(self._cfg.language, "btn_speed_test"), perf_box)
        self.btn_speed_test.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_speed_test.clicked.connect(self._run_speed_test)
        self.lbl_speed_result = QLabel("", perf_box)
        self.lbl_speed_result.setWordWrap(True)
        self.lbl_speed_result.setStyleSheet("color: #334155; font-size: 12px;")
        perf_row.addWidget(self.spin_threads)
        perf_row.addWidget(self.btn_speed_test)
        perf_row.addWidget(self.lbl_speed_result, stretch=1)
        self._lbl_lm_threads_row, row2 = self._make_setting_row(tools_card, perf_box)
        tv.addLayout(row2)

        outer.addWidget(tools_card)
        self._stack.addWidget(page)

    # ------------------------------------------------------------------ Page 2: Settings
    def _build_settings_page(self) -> None:
        page = QWidget(self._stack)
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea(page)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")

        container = QWidget()
        v = QVBoxLayout(container)
        v.setContentsMargins(24, 18, 24, 22)
        v.setSpacing(14)

        self._lbl_set_title, self._lbl_set_sub, hdr_box = self._make_page_header(container)
        v.addLayout(hdr_box)

        # Card 1: Voice, Engine, Mic & UI
        card_voice = QFrame(container)
        card_voice.setObjectName("FluentCard")
        cv1 = QVBoxLayout(card_voice)
        cv1.setContentsMargins(18, 14, 18, 14)
        cv1.setSpacing(6)

        self._lbl_sec_voice = QLabel(card_voice)
        self._lbl_sec_voice.setStyleSheet("color: #0560E8; font-size: 13px; font-weight: 700; padding-bottom: 4px;")
        cv1.addWidget(self._lbl_sec_voice)
        cv1.addWidget(self._make_divider(card_voice))

        self.combo_ui_lang = QComboBox(card_voice)
        self.combo_ui_lang.addItem("English", "en")
        self.combo_ui_lang.addItem("বাংলা", "bn")
        self.combo_ui_lang.setCurrentIndex(1 if self._cfg.language == "bn" else 0)
        self.combo_ui_lang.currentIndexChanged.connect(self._on_settings_live_changed)
        self._lbl_ui_lang, r = self._make_setting_row(card_voice, self.combo_ui_lang)
        cv1.addLayout(r)
        cv1.addWidget(self._make_divider(card_voice))

        self.combo_mode = QComboBox(card_voice)
        self.combo_mode.addItem(tr(self._cfg.language, "mode_fast_label"), "fast")
        self.combo_mode.addItem(tr(self._cfg.language, "mode_accurate_label"), "accurate")
        self.combo_mode.setCurrentIndex(1 if self._cfg.recognition_mode == "accurate" else 0)
        self.combo_mode.currentIndexChanged.connect(self._on_settings_live_changed)
        self._lbl_rec_mode, r = self._make_setting_row(card_voice, self.combo_mode)
        cv1.addLayout(r)
        cv1.addWidget(self._make_divider(card_voice))

        mic_box = QWidget(card_voice)
        mic_v = QVBoxLayout(mic_box)
        mic_v.setContentsMargins(0, 0, 0, 0)
        mic_v.setSpacing(4)
        mic_row = QHBoxLayout()
        mic_row.setSpacing(8)
        self.combo_mic = QComboBox(mic_box)
        self.btn_mic_test = QPushButton(tr(self._cfg.language, "btn_mic_test"), mic_box)
        self.btn_mic_test.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_mic_test.clicked.connect(self._on_test_mic)
        mic_row.addWidget(self.combo_mic, stretch=1)
        mic_row.addWidget(self.btn_mic_test)
        self.lbl_mic_status = QLabel("", mic_box)
        self.lbl_mic_status.setWordWrap(True)
        self.lbl_mic_status.setStyleSheet("color: #475569; font-size: 11.5px;")
        mic_v.addLayout(mic_row)
        mic_v.addWidget(self.lbl_mic_status)
        self._lbl_mic_row, r = self._make_setting_row(card_voice, mic_box)
        cv1.addLayout(r)
        cv1.addWidget(self._make_divider(card_voice))

        self.combo_endpoint = QComboBox(card_voice)
        for key, label_key in (
            ("realtime", "ep_realtime"),
            ("fast", "ep_fast"),
            ("normal", "ep_normal"),
            ("patient", "ep_patient"),
        ):
            self.combo_endpoint.addItem(tr(self._cfg.language, label_key), key)
        ep_idx = self.combo_endpoint.findData(self._cfg.endpoint_sensitivity)
        if ep_idx >= 0:
            self.combo_endpoint.setCurrentIndex(ep_idx)
        self.combo_endpoint.currentIndexChanged.connect(self._on_settings_live_changed)
        self._lbl_ep_row, r = self._make_setting_row(card_voice, self.combo_endpoint)
        cv1.addLayout(r)
        cv1.addWidget(self._make_divider(card_voice))

        self.chk_start_win = _ToggleSwitch(card_voice)
        self.chk_start_win.setChecked(self._cfg.start_with_windows)
        self.chk_start_win.toggled.connect(self._on_settings_live_changed)
        sw_wrap = QWidget(card_voice)
        sw_l = QHBoxLayout(sw_wrap)
        sw_l.setContentsMargins(0, 0, 0, 0)
        sw_l.addWidget(self.chk_start_win)
        sw_l.addStretch()
        self._lbl_start_win_row, r = self._make_setting_row(card_voice, sw_wrap)
        cv1.addLayout(r)

        v.addWidget(card_voice)

        # Card 2: Typing & Bijoy (SutonnyMJ)
        card_typing = QFrame(container)
        card_typing.setObjectName("FluentCard")
        cv2 = QVBoxLayout(card_typing)
        cv2.setContentsMargins(18, 14, 18, 14)
        cv2.setSpacing(6)

        self._lbl_sec_typing = QLabel(card_typing)
        self._lbl_sec_typing.setStyleSheet("color: #0560E8; font-size: 13px; font-weight: 700; padding-bottom: 4px;")
        cv2.addWidget(self._lbl_sec_typing)
        cv2.addWidget(self._make_divider(card_typing))

        enc_box = QWidget(card_typing)
        enc_v = QVBoxLayout(enc_box)
        enc_v.setContentsMargins(0, 0, 0, 0)
        enc_v.setSpacing(6)
        self.combo_encoding = QComboBox(enc_box)
        self.combo_encoding.addItem(tr(self._cfg.language, "enc_unicode"), "unicode")
        self.combo_encoding.addItem(tr(self._cfg.language, "enc_bijoy"), "bijoy")
        self.combo_encoding.setCurrentIndex(1 if self._cfg.output_encoding == "bijoy" else 0)
        self.combo_encoding.currentIndexChanged.connect(self._on_settings_live_changed)
        self.lbl_bijoy_font = QLabel("", enc_box)
        self.lbl_bijoy_font.setWordWrap(True)

        bijoy_row = QHBoxLayout()
        bijoy_row.setSpacing(8)
        self.btn_bijoy_test = QPushButton(tr(self._cfg.language, "btn_bijoy_test"), enc_box)
        self.btn_bijoy_test.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_bijoy_test.clicked.connect(self._on_bijoy_test)
        self.btn_copy_last = QPushButton(tr(self._cfg.language, "btn_copy_last_converted"), enc_box)
        self.btn_copy_last.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_copy_last.clicked.connect(self._on_copy_last_bijoy)
        bijoy_row.addWidget(self.btn_bijoy_test)
        bijoy_row.addWidget(self.btn_copy_last)
        bijoy_row.addStretch()

        self.lbl_bijoy_status = QLabel("", enc_box)
        self.lbl_bijoy_status.setWordWrap(True)
        self.lbl_bijoy_status.setStyleSheet("color: #1D4ED8; font-size: 11.5px; font-weight: 500;")

        enc_v.addWidget(self.combo_encoding)
        enc_v.addWidget(self.lbl_bijoy_font)
        enc_v.addLayout(bijoy_row)
        enc_v.addWidget(self.lbl_bijoy_status)
        self._lbl_enc_row, r = self._make_setting_row(card_typing, enc_box)
        cv2.addLayout(r)
        cv2.addWidget(self._make_divider(card_typing))

        self.combo_method = QComboBox(card_typing)
        self.combo_method.addItem(tr(self._cfg.language, "method_unicode"), "unicode")
        self.combo_method.addItem(tr(self._cfg.language, "method_clipboard"), "clipboard")
        self.combo_method.setCurrentIndex(1 if self._cfg.typing_method == "clipboard" else 0)
        self.combo_method.currentIndexChanged.connect(self._on_settings_live_changed)
        self._lbl_method_row, r = self._make_setting_row(card_typing, self.combo_method)
        cv2.addLayout(r)
        cv2.addWidget(self._make_divider(card_typing))

        self.chk_live_word = _ToggleSwitch(card_typing)
        self.chk_live_word.setChecked(self._cfg.live_word_typing)
        self.chk_live_word.toggled.connect(self._on_settings_live_changed)
        lw_wrap = QWidget(card_typing)
        lw_l = QHBoxLayout(lw_wrap)
        lw_l.setContentsMargins(0, 0, 0, 0)
        lw_l.addWidget(self.chk_live_word)
        lw_l.addStretch()
        self._lbl_live_word_row, r = self._make_setting_row(card_typing, lw_wrap)
        cv2.addLayout(r)
        cv2.addWidget(self._make_divider(card_typing))

        self.chk_trailing = _ToggleSwitch(card_typing)
        self.chk_trailing.setChecked(self._cfg.trailing_space)
        self.chk_trailing.toggled.connect(self._on_settings_live_changed)
        tr_wrap = QWidget(card_typing)
        tr_l = QHBoxLayout(tr_wrap)
        tr_l.setContentsMargins(0, 0, 0, 0)
        tr_l.addWidget(self.chk_trailing)
        tr_l.addStretch()
        self._lbl_trailing_row, r = self._make_setting_row(card_typing, tr_wrap)
        cv2.addLayout(r)

        v.addWidget(card_typing)
        v.addStretch()

        scroll.setWidget(container)
        outer.addWidget(scroll)
        self._stack.addWidget(page)

        self._populate_microphones()
        self._sync_bijoy_font_label()

    # ------------------------------------------------------------------ Page 3: Hotkeys
    def _build_hotkeys_page(self) -> None:
        page = QWidget(self._stack)
        v = QVBoxLayout(page)
        v.setContentsMargins(24, 18, 24, 20)
        v.setSpacing(14)

        self._lbl_hk_title, self._lbl_hk_sub, hdr_box = self._make_page_header(page)
        v.addLayout(hdr_box)

        card = QFrame(page)
        card.setObjectName("FluentCard")
        gv = QVBoxLayout(card)
        gv.setContentsMargins(22, 18, 22, 18)
        gv.setSpacing(14)

        self._lbl_hk_hint = QLabel(card)
        self._lbl_hk_hint.setWordWrap(True)
        self._lbl_hk_hint.setStyleSheet("color: #334155; font-size: 13px;")
        gv.addWidget(self._lbl_hk_hint)

        # Live 3D keycap preview box
        preview_box = QFrame(card)
        preview_box.setStyleSheet(
            "QFrame { background-color: #F4F8FF; border: 1px solid #D5E3F5; border-radius: 11px; }"
        )
        pv_row = QHBoxLayout(preview_box)
        pv_row.setContentsMargins(16, 12, 16, 12)
        pv_row.setSpacing(10)
        self._lbl_hk_preview_cap = QLabel(preview_box)
        self._lbl_hk_preview_cap.setStyleSheet("color: #475569; font-weight: 600; font-size: 12.5px;")
        self._hk_keycap_container = QHBoxLayout()
        self._hk_keycap_container.setSpacing(6)
        pv_row.addWidget(self._lbl_hk_preview_cap)
        pv_row.addLayout(self._hk_keycap_container)
        pv_row.addStretch()
        gv.addWidget(preview_box)

        hk_row = QHBoxLayout()
        hk_row.setSpacing(8)
        self.chk_ctrl = _ModChip("Ctrl", card)
        self.chk_alt = _ModChip("Alt", card)
        self.chk_shift = _ModChip("Shift", card)
        self.chk_win = _ModChip("Win", card)
        for chip in (self.chk_ctrl, self.chk_alt, self.chk_shift, self.chk_win):
            chip.toggled.connect(self._update_hotkey_preview_caps)

        self._lbl_hk_key = QLabel(card)
        self._lbl_hk_key.setStyleSheet("color: #1E293B; font-weight: 600; padding-left: 8px;")
        self.combo_hk_key = QComboBox(card)
        self.combo_hk_key.addItems(HOTKEY_KEYS)
        self.combo_hk_key.setMinimumWidth(110)
        self.combo_hk_key.currentIndexChanged.connect(self._update_hotkey_preview_caps)

        hk_row.addWidget(self.chk_ctrl)
        hk_row.addWidget(self.chk_alt)
        hk_row.addWidget(self.chk_shift)
        hk_row.addWidget(self.chk_win)
        hk_row.addWidget(self._lbl_hk_key)
        hk_row.addWidget(self.combo_hk_key)
        hk_row.addStretch()
        gv.addLayout(hk_row)

        gv.addWidget(self._make_divider(card))

        preset_row = QHBoxLayout()
        preset_row.setSpacing(8)
        self._lbl_hk_presets = QLabel(card)
        self._lbl_hk_presets.setStyleSheet("color: #475569; font-weight: 600;")
        preset_row.addWidget(self._lbl_hk_presets)
        for preset in ("Ctrl+Alt+B", "Ctrl+Shift+V", "F9"):
            b = QPushButton(preset, card)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, p=preset: self._set_hotkey_widgets(p))
            preset_row.addWidget(b)
        preset_row.addStretch()
        gv.addLayout(preset_row)

        apply_row = QHBoxLayout()
        apply_row.setSpacing(12)
        self.btn_apply_hotkey = QPushButton(tr(self._cfg.language, "hotkey_apply"), card)
        self.btn_apply_hotkey.setObjectName("PrimaryBtn")
        self.btn_apply_hotkey.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_apply_hotkey.clicked.connect(self._on_apply_hotkey)
        self.lbl_hk_feedback = QLabel("", card)
        apply_row.addWidget(self.btn_apply_hotkey)
        apply_row.addWidget(self.lbl_hk_feedback, stretch=1)
        gv.addLayout(apply_row)

        v.addWidget(card)
        v.addStretch()
        self._stack.addWidget(page)
        self._set_hotkey_widgets(self._cfg.hotkey)

    # ------------------------------------------------------------------ Page 4: About
    def _build_about_page(self) -> None:
        page = QWidget(self._stack)
        v = QVBoxLayout(page)
        v.setContentsMargins(24, 18, 24, 20)
        v.setSpacing(14)

        self._lbl_about_title, self._lbl_about_sub, hdr_box = self._make_page_header(page)
        v.addLayout(hdr_box)

        # Creator & Copyright Card
        creator_card = QFrame(page)
        creator_card.setObjectName("FluentCard")
        cr_row = QHBoxLayout(creator_card)
        cr_row.setContentsMargins(20, 16, 20, 16)
        cr_row.setSpacing(16)

        self._about_avatar = _AvatarWidget(size=78, parent=creator_card)
        cr_row.addWidget(self._about_avatar)

        cr_col = QVBoxLayout()
        cr_col.setSpacing(3)
        self._lbl_about_creator_name = QLabel(creator_card)
        cnf = QFont()
        cnf.setPointSize(13)
        cnf.setBold(True)
        self._lbl_about_creator_name.setFont(cnf)
        self._lbl_about_creator_name.setStyleSheet("color: #0560E8;")

        self._lbl_about_creator_role = QLabel(creator_card)
        self._lbl_about_creator_role.setStyleSheet("color: #475569; font-size: 12px; font-weight: 600;")

        self._lbl_about_copyright = QLabel(creator_card)
        self._lbl_about_copyright.setWordWrap(True)
        self._lbl_about_copyright.setStyleSheet("color: #1E293B; font-size: 12px;")

        cr_col.addWidget(self._lbl_about_creator_name)
        cr_col.addWidget(self._lbl_about_creator_role)
        cr_col.addWidget(self._lbl_about_copyright)
        cr_row.addLayout(cr_col, stretch=1)

        v.addWidget(creator_card)

        # App Details Card
        card = QFrame(page)
        card.setObjectName("FluentCard")
        cv = QVBoxLayout(card)
        cv.setContentsMargins(20, 18, 20, 18)
        cv.setSpacing(14)

        self._lbl_about_body = QLabel(card)
        self._lbl_about_body.setWordWrap(True)
        self._lbl_about_body.setStyleSheet("color: #1E293B; line-height: 1.55; font-size: 13px;")
        cv.addWidget(self._lbl_about_body)

        cv.addWidget(self._make_divider(card))

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        self._btn_open_data = QPushButton(card)
        self._btn_open_data.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_open_data.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(get_app_data_dir())))
        )
        self._btn_show_welcome = QPushButton(card)
        self._btn_show_welcome.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_show_welcome.clicked.connect(lambda: self.set_welcome_mode(True))

        self._btn_about_quit = QPushButton(card)
        self._btn_about_quit.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_about_quit.setStyleSheet(
            "QPushButton { background-color: #FEF2F2; color: #DC2626; border: 1px solid #FECACA; "
            "border-radius: 8px; padding: 7px 14px; font-weight: 600; }"
            "QPushButton:hover { background-color: #FEE2E2; border-color: #FCA5A5; }"
        )
        self._btn_about_quit.clicked.connect(self.quit_requested.emit)

        btn_row.addWidget(self._btn_open_data)
        btn_row.addWidget(self._btn_show_welcome)
        btn_row.addStretch()
        btn_row.addWidget(self._btn_about_quit)
        cv.addLayout(btn_row)

        v.addWidget(card)
        v.addStretch()
        self._stack.addWidget(page)

    # ------------------------------------------------------------------ Helpers & Events
    def refresh_state(self, cfg: AppConfig, listening: bool, engine_state: str) -> None:
        self._cfg = copy.deepcopy(cfg)
        self._listening = listening
        self._engine_state = engine_state
        lang = self._cfg.language
        slang = self._cfg.speech_language

        self._lbl_app_title.setText(tr(lang, "app_title"))
        self._lbl_app_sub.setText(tr(lang, "app_subtitle"))
        self._btn_hdr_settings.setText(tr(lang, "nav_settings"))
        self._btn_hdr_about.setText(tr(lang, "nav_about"))
        self._lbl_sidebar_copy.setText(tr(lang, "welcome_copyright"))

        # Welcome screen localization
        self._lbl_welcome_badge.setText(tr(lang, "welcome_badge"))
        self._lbl_welcome_title.setText(tr(lang, "welcome_title"))
        self._lbl_welcome_name.setText(tr(lang, "welcome_creator_name"))
        self._lbl_welcome_role.setText(tr(lang, "welcome_creator_role"))
        self._lbl_welcome_summary.setText(tr(lang, "welcome_summary"))
        self._lbl_welcome_copy.setText(tr(lang, "welcome_copyright"))
        self._btn_welcome_next.setText(tr(lang, "welcome_btn_next"))

        for btn, key in zip(
            self._nav_buttons, ("nav_home", "nav_languages", "nav_settings", "nav_hotkeys", "nav_about")
        ):
            btn.set_label(tr(lang, key))

        # Hero Mic & Status
        self._hero_mic.set_state(engine_state if listening else "idle")
        lang_sub = tr(lang, f"speech_lang_sub_{slang}")
        lang_native = tr(lang, f"speech_lang_{slang}")
        if not listening:
            self._lbl_hero_title.setText(tr(lang, "home_click_start"))
        elif engine_state == "loading":
            self._lbl_hero_title.setText(tr(lang, "home_loading"))
        else:
            self._lbl_hero_title.setText(tr(lang, "home_listening_stop", speech_lang=lang_native))

        self._lbl_or_press.setText(tr(lang, "home_or_press"))
        self._lbl_hotkey_pill.setText(" + ".join(p.strip() for p in self._cfg.hotkey.split("+")))

        if slang == "bn":
            self._btn_home_encoding.setVisible(True)
            is_bijoy = self._cfg.output_encoding == "bijoy"
            self._btn_home_encoding.setText(
                tr(lang, "menu_encoding_bijoy" if is_bijoy else "menu_encoding_unicode")
            )
            if is_bijoy:
                self._btn_home_encoding.setStyleSheet(
                    "QPushButton { background-color: #FEF3C7; color: #92400E; "
                    "border: 1px solid #F59E0B; border-radius: 8px; padding: 4px 12px; font-size: 11.5px; font-weight: 600; }"
                    "QPushButton:hover { background-color: #FDE68A; }"
                )
            else:
                self._btn_home_encoding.setStyleSheet(
                    "QPushButton { background-color: #EFF6FF; color: #1D4ED8; "
                    "border: 1px solid #BFDBFE; border-radius: 8px; padding: 4px 12px; font-size: 11.5px; font-weight: 600; }"
                    "QPushButton:hover { background-color: #DBEAFE; }"
                )
        else:
            self._btn_home_encoding.setVisible(False)

        # Select Language Card
        self._lbl_select_lang.setText(tr(lang, "home_select_lang"))
        for code, tile in self._lang_tiles.items():
            tile.set_texts(tr(lang, f"speech_lang_{code}"), tr(lang, f"speech_lang_sub_{code}"))
            tile.set_selected(code == slang)

        ready = self._cfg.is_speech_language_ready(slang)
        self._home_ready_icon.setVisible(ready)
        self._home_missing_icon.setVisible(not ready)
        if ready:
            self._lbl_home_lang_status.setText(tr(lang, "home_lang_ready", name=lang_sub))
            self._lbl_home_lang_status.setStyleSheet(
                "color: #15803D; font-weight: 600; font-size: 12px;"
            )
            self._btn_home_download_lang.setVisible(False)
        else:
            self._lbl_home_lang_status.setText(tr(lang, "home_lang_missing", name=lang_sub))
            self._lbl_home_lang_status.setStyleSheet(
                "color: #B45309; font-weight: 600; font-size: 12px;"
            )
            self._btn_home_download_lang.setText(tr(lang, "home_btn_download_lang", name=lang_sub))
            self._btn_home_download_lang.setVisible(True)

        for lbl_t, lbl_s, t_key, s_key in self._feat_labels:
            lbl_t.setText(tr(lang, t_key))
            lbl_s.setText(tr(lang, s_key))

        # Language Manager labels
        self._lbl_lm_title.setText(tr(lang, "page_lm_title"))
        self._lbl_lm_sub.setText(tr(lang, "page_lm_sub"))
        self._lbl_lm_guide.setText(tr(lang, "models_switch_guide"))
        self._lbl_lm_url_row.setText(tr(lang, "lbl_model_url"))
        self._lbl_lm_threads_row.setText(tr(lang, "lbl_threads"))
        self.btn_cat_dl.setText(tr(lang, "btn_download_model"))
        self.btn_speed_test.setText(tr(lang, "btn_speed_test"))
        self.btn_cancel_dl.setText(tr(lang, "btn_cancel"))
        self.tbl_catalog.setHorizontalHeaderLabels(
            [
                tr(lang, "cat_col_name"),
                tr(lang, "cat_col_size"),
                tr(lang, "cat_col_status"),
                tr(lang, "cat_col_actions"),
            ]
        )

        # Settings page headers & rows
        self._lbl_set_title.setText(tr(lang, "page_settings_title"))
        self._lbl_set_sub.setText(tr(lang, "page_settings_sub"))
        self._lbl_sec_voice.setText(tr(lang, "tab_voice_mode"))
        self._lbl_sec_typing.setText(tr(lang, "tab_typing_bijoy"))
        self._lbl_ui_lang.setText(tr(lang, "lbl_language"))
        self._lbl_rec_mode.setText(tr(lang, "lbl_recognition_mode"))
        self._lbl_mic_row.setText(tr(lang, "lbl_mic"))
        self.btn_mic_test.setText(tr(lang, "btn_mic_test"))
        self._lbl_ep_row.setText(tr(lang, "lbl_endpoint"))
        self._lbl_start_win_row.setText(tr(lang, "chk_start_windows"))
        self._lbl_enc_row.setText(tr(lang, "lbl_output_encoding"))
        self.btn_bijoy_test.setText(tr(lang, "btn_bijoy_test"))
        self.btn_copy_last.setText(tr(lang, "btn_copy_last_converted"))
        self._lbl_method_row.setText(tr(lang, "lbl_typing_method"))
        self._lbl_live_word_row.setText(tr(lang, "chk_live_word_typing"))
        self._lbl_trailing_row.setText(tr(lang, "chk_trailing_space"))

        # Hotkeys page labels
        self._lbl_hk_title.setText(tr(lang, "page_hotkeys_title"))
        self._lbl_hk_sub.setText(tr(lang, "page_hotkeys_sub"))
        self._lbl_hk_hint.setText(tr(lang, "hotkey_hint"))
        self._lbl_hk_preview_cap.setText(tr(lang, "hotkey_preview_label"))
        self._lbl_hk_key.setText(tr(lang, "lbl_key"))
        self._lbl_hk_presets.setText(tr(lang, "hotkey_presets"))
        self.btn_apply_hotkey.setText(tr(lang, "hotkey_apply"))

        # About page labels
        self._lbl_about_title.setText(tr(lang, "page_about_title"))
        self._lbl_about_sub.setText(tr(lang, "page_about_sub"))
        self._lbl_about_creator_name.setText(tr(lang, "welcome_creator_name"))
        self._lbl_about_creator_role.setText(tr(lang, "welcome_creator_role"))
        self._lbl_about_copyright.setText(__copyright__)
        self._lbl_about_body.setText(
            tr(lang, "about_body", version=__version__, hotkey=self._cfg.hotkey)
        )
        self._btn_open_data.setText(tr(lang, "btn_open_appdata"))
        self._btn_show_welcome.setText(tr(lang, "btn_show_welcome"))
        self._btn_about_quit.setText(tr(lang, "menu_quit"))

        self._sync_settings_widgets()

    def set_audio_level(self, level: float) -> None:
        self._hero_mic.set_level(level)

    def set_preview_text(self, text: str) -> None:
        if not text:
            self._lbl_live_preview.setText("")
            return
        disp = text if len(text) <= 56 else "…" + text[-55:]
        self._lbl_live_preview.setText(disp)

    def set_cached_models(self, sherpa: Optional[object], whisper: Optional[object]) -> None:
        self._cached_sherpa = sherpa
        self._cached_whisper = whisper

    def _sync_settings_widgets(self) -> None:
        lang = self._cfg.language
        widgets = (
            self.combo_ui_lang,
            self.combo_mode,
            self.combo_mic,
            self.combo_endpoint,
            self.combo_encoding,
            self.combo_method,
            self.chk_live_word,
            self.chk_trailing,
            self.chk_start_win,
            self.spin_threads,
        )
        for w in widgets:
            w.blockSignals(True)
        try:
            self.combo_mode.setItemText(0, tr(lang, "mode_fast_label"))
            self.combo_mode.setItemText(1, tr(lang, "mode_accurate_label"))
            for i, label_key in enumerate(("ep_realtime", "ep_fast", "ep_normal", "ep_patient")):
                self.combo_endpoint.setItemText(i, tr(lang, label_key))
            self.combo_encoding.setItemText(0, tr(lang, "enc_unicode"))
            self.combo_encoding.setItemText(1, tr(lang, "enc_bijoy"))
            self.combo_method.setItemText(0, tr(lang, "method_unicode"))
            self.combo_method.setItemText(1, tr(lang, "method_clipboard"))
            if self.combo_mic.count() > 0:
                self.combo_mic.setItemText(0, tr(lang, "mic_default"))

            self.combo_ui_lang.setCurrentIndex(1 if lang == "bn" else 0)
            self.combo_mode.setCurrentIndex(1 if self._cfg.recognition_mode == "accurate" else 0)
            enc_idx = self.combo_encoding.findData(self._cfg.output_encoding)
            if enc_idx >= 0:
                self.combo_encoding.setCurrentIndex(enc_idx)
            m_idx = self.combo_method.findData(self._cfg.typing_method)
            if m_idx >= 0:
                self.combo_method.setCurrentIndex(m_idx)
            ep_idx = self.combo_endpoint.findData(self._cfg.endpoint_sensitivity)
            if ep_idx >= 0:
                self.combo_endpoint.setCurrentIndex(ep_idx)
            self.chk_live_word.setChecked(self._cfg.live_word_typing)
            self.chk_trailing.setChecked(self._cfg.trailing_space)
            self.chk_start_win.setChecked(self._cfg.start_with_windows)
            self.spin_threads.setValue(self._cfg.effective_num_threads())
            self._sync_bijoy_font_label()
        finally:
            for w in widgets:
                w.blockSignals(False)

    def _populate_microphones(self) -> None:
        self.combo_mic.blockSignals(True)
        self.combo_mic.clear()
        self.combo_mic.addItem(tr(self._cfg.language, "mic_default"), None)
        selected = 0
        for dev in list_input_devices():
            self.combo_mic.addItem(dev.name, dev.index)
            if (
                self._cfg.mic_device_index is not None and dev.index == self._cfg.mic_device_index
            ) or (self._cfg.mic_device_name and dev.name == self._cfg.mic_device_name):
                selected = self.combo_mic.count() - 1
        self.combo_mic.setCurrentIndex(selected)
        self.combo_mic.blockSignals(False)

    def _on_settings_live_changed(self) -> None:
        cfg = copy.deepcopy(self._cfg)
        cfg.language = str(self.combo_ui_lang.currentData() or "en")
        cfg.recognition_mode = str(self.combo_mode.currentData() or "fast")
        mic_idx = self.combo_mic.currentData()
        cfg.mic_device_index = int(mic_idx) if mic_idx is not None else None
        cfg.mic_device_name = "" if mic_idx is None else self.combo_mic.currentText()
        cfg.apply_endpoint_preset(str(self.combo_endpoint.currentData() or "fast"))
        cfg.start_with_windows = self.chk_start_win.isChecked()
        cfg.output_encoding = str(self.combo_encoding.currentData() or "unicode")
        cfg.typing_method = str(self.combo_method.currentData() or "unicode")
        cfg.live_word_typing = self.chk_live_word.isChecked()
        cfg.trailing_space = self.chk_trailing.isChecked()
        cfg.num_threads = int(self.spin_threads.value())
        self._cfg = cfg
        self._sync_bijoy_font_label()
        self.config_updated.emit(cfg)

    def _on_test_mic(self) -> None:
        self.btn_mic_test.setEnabled(False)
        self.lbl_mic_status.setText(tr(self._cfg.language, "btn_mic_testing"))
        self.repaint()
        mic_idx = self.combo_mic.currentData()
        ok, level, err = test_microphone(int(mic_idx) if mic_idx is not None else None, duration_sec=0.8)
        self.btn_mic_test.setEnabled(True)
        if not ok:
            self.lbl_mic_status.setText(tr(self._cfg.language, "mic_test_fail", detail=err))
        elif level <= 1:
            self.lbl_mic_status.setText(tr(self._cfg.language, "mic_test_quiet"))
        else:
            self.lbl_mic_status.setText(tr(self._cfg.language, "mic_test_ok", level=level))

    def _sync_bijoy_font_label(self) -> None:
        if self._cfg.output_encoding == "bijoy":
            ok = is_sutonny_mj_installed(QFontDatabase.families())
            self.lbl_bijoy_font.setText(
                tr(self._cfg.language, "bijoy_font_ok" if ok else "bijoy_font_missing")
            )
            if ok:
                self.lbl_bijoy_font.setStyleSheet(
                    "background-color: #F0FDF4; color: #15803D; border: 1px solid #BBF7D0; "
                    "border-radius: 7px; padding: 6px 10px; font-weight: 600; font-size: 11.5px;"
                )
            else:
                self.lbl_bijoy_font.setStyleSheet(
                    "background-color: #FFFBEB; color: #B45309; border: 1px solid #FDE68A; "
                    "border-radius: 7px; padding: 6px 10px; font-weight: 600; font-size: 11.5px;"
                )
        else:
            self.lbl_bijoy_font.setText(tr(self._cfg.language, "bijoy_notice"))
            self.lbl_bijoy_font.setStyleSheet("color: #475569; font-size: 11.5px;")

    def _on_bijoy_test(self) -> None:
        self._bijoy_countdown = 5
        self.btn_bijoy_test.setEnabled(False)
        self.lbl_bijoy_status.setText(tr(self._cfg.language, "bijoy_test_countdown", sec=5))
        self._bijoy_timer.start(1000)

    def _on_bijoy_tick(self) -> None:
        self._bijoy_countdown -= 1
        if self._bijoy_countdown > 0:
            self.lbl_bijoy_status.setText(
                tr(self._cfg.language, "bijoy_test_countdown", sec=self._bijoy_countdown)
            )
            return
        self._bijoy_timer.stop()
        self.btn_bijoy_test.setEnabled(True)
        self._typer.type_text(
            "আমার সোনার বাংলা",
            method=str(self.combo_method.currentData() or "unicode"),
            trailing_space=False,
            output_encoding="bijoy",
        )
        self.lbl_bijoy_status.setText(tr(self._cfg.language, "bijoy_test_done"))

    def _on_copy_last_bijoy(self) -> None:
        last = self._typer.last_converted_text
        if not last:
            self.lbl_bijoy_status.setText(tr(self._cfg.language, "msg_nothing_copied"))
            return
        if self._typer.copy_to_clipboard(last):
            self.lbl_bijoy_status.setText(tr(self._cfg.language, "msg_copied_last"))

    # ------------------------------------------------------------------ Hotkeys
    def _current_hotkey_parts(self) -> list[str]:
        parts: list[str] = []
        if self.chk_ctrl.isChecked():
            parts.append("Ctrl")
        if self.chk_alt.isChecked():
            parts.append("Alt")
        if self.chk_shift.isChecked():
            parts.append("Shift")
        if self.chk_win.isChecked():
            parts.append("Win")
        parts.append(self.combo_hk_key.currentText() or "B")
        return parts

    def _update_hotkey_preview_caps(self) -> None:
        while self._hk_keycap_container.count():
            item = self._hk_keycap_container.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()

        parts = self._current_hotkey_parts()
        for idx, token in enumerate(parts):
            if idx > 0:
                plus = QLabel("+")
                plus.setStyleSheet("color: #64748B; font-weight: 700; font-size: 13px;")
                self._hk_keycap_container.addWidget(plus)
            cap = QLabel(token)
            cap.setStyleSheet(
                "background-color: #FFFFFF; color: #0F172A; "
                "border: 1px solid #CBD5E1; border-bottom: 3px solid #94A3B8; "
                "border-radius: 6px; padding: 4px 11px; font-weight: 700; font-size: 12.5px;"
            )
            self._hk_keycap_container.addWidget(cap)

    def _set_hotkey_widgets(self, hotkey_str: str) -> None:
        parts = [p.strip().upper() for p in hotkey_str.split("+") if p.strip()]
        for chip in (self.chk_ctrl, self.chk_alt, self.chk_shift, self.chk_win):
            chip.blockSignals(True)
        self.combo_hk_key.blockSignals(True)
        try:
            self.chk_ctrl.setChecked("CTRL" in parts or "CONTROL" in parts)
            self.chk_alt.setChecked("ALT" in parts)
            self.chk_shift.setChecked("SHIFT" in parts)
            self.chk_win.setChecked("WIN" in parts or "META" in parts or "SUPER" in parts)
            key_part = next(
                (p for p in parts if p not in ("CTRL", "CONTROL", "ALT", "SHIFT", "WIN", "META", "SUPER")),
                "B",
            )
            idx = self.combo_hk_key.findText(key_part, Qt.MatchFlag.MatchFixedString)
            if idx >= 0:
                self.combo_hk_key.setCurrentIndex(idx)
        finally:
            for chip in (self.chk_ctrl, self.chk_alt, self.chk_shift, self.chk_win):
                chip.blockSignals(False)
            self.combo_hk_key.blockSignals(False)
        self._update_hotkey_preview_caps()

    def _on_apply_hotkey(self) -> None:
        hk = "+".join(self._current_hotkey_parts())
        try:
            parse_hotkey(hk)
        except ValueError as exc:
            self.lbl_hk_feedback.setText(str(exc))
            self.lbl_hk_feedback.setStyleSheet("color: #DC2626; font-weight: 600;")
            return
        self.lbl_hk_feedback.setText(tr(self._cfg.language, "hotkey_saved", hotkey=hk))
        self.lbl_hk_feedback.setStyleSheet("color: #15803D; font-weight: 600;")
        self.hotkey_apply_requested.emit(hk)

    # ------------------------------------------------------------------ Language Manager Table
    def _populate_catalog_table(self) -> None:
        try:
            self._catalog = load_catalog()
        except Exception:
            pass
        lang = self._cfg.language
        self.tbl_catalog.setRowCount(0)
        for row_idx, entry in enumerate(self._catalog):
            self.tbl_catalog.insertRow(row_idx)
            installed_dir = resolve_entry_dir(entry)
            is_inst = installed_dir is not None

            name_item = QTableWidgetItem(entry.display_name(lang))
            name_item.setToolTip(entry.display_description(lang))
            name_item.setFlags(name_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            size_item = QTableWidgetItem(f"{int(round(entry.approx_size_mb))} MB")
            size_item.setFlags(size_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            status_item = QTableWidgetItem(
                tr(lang, "cat_status_installed" if is_inst else "cat_status_missing")
            )
            status_item.setFlags(status_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            status_item.setForeground(QColor("#15803D" if is_inst else "#64748B"))

            self.tbl_catalog.setItem(row_idx, 0, name_item)
            self.tbl_catalog.setItem(row_idx, 1, size_item)
            self.tbl_catalog.setItem(row_idx, 2, status_item)

            act_w = QWidget(self.tbl_catalog)
            arow = QHBoxLayout(act_w)
            arow.setContentsMargins(6, 4, 6, 4)
            arow.setSpacing(6)

            btn_dl = QPushButton(tr(lang, "btn_download_short"), act_w)
            btn_dl.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_dl.setStyleSheet(
                "QPushButton { background-color: #0E7DFD; color: #FFFFFF; border: none; "
                "border-radius: 6px; padding: 4px 10px; font-size: 11px; font-weight: 600; }"
                "QPushButton:hover { background-color: #0560E8; }"
            )
            btn_dl.clicked.connect(lambda _=False, e=entry: self._start_catalog_download(e))

            btn_open = QPushButton(tr(lang, "btn_open_folder_short"), act_w)
            btn_open.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_open.setStyleSheet(
                "QPushButton { background-color: #F8FAFC; color: #334155; border: 1px solid #CBD5E1; "
                "border-radius: 6px; padding: 4px 9px; font-size: 11px; font-weight: 600; }"
                "QPushButton:hover { background-color: #EFF6FF; border-color: #93C5FD; }"
                "QPushButton:disabled { color: #94A3B8; background-color: #F8FAFC; border-color: #E2E8F0; }"
            )
            btn_open.setEnabled(is_inst)
            btn_open.clicked.connect(
                lambda _=False, d=installed_dir: d and QDesktopServices.openUrl(QUrl.fromLocalFile(str(d)))
            )

            btn_del = QPushButton(tr(lang, "btn_delete_short"), act_w)
            btn_del.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_del.setStyleSheet(
                "QPushButton { background-color: #FFF1F2; color: #DC2626; border: 1px solid #FECDD3; "
                "border-radius: 6px; padding: 4px 9px; font-size: 11px; font-weight: 600; }"
                "QPushButton:hover { background-color: #FFE4E6; }"
                "QPushButton:disabled { color: #CBD5E1; background-color: #F8FAFC; border-color: #E2E8F0; }"
            )
            btn_del.setEnabled(is_inst)
            btn_del.clicked.connect(lambda _=False, e=entry: self._delete_catalog_entry(e))

            arow.addWidget(btn_dl)
            arow.addWidget(btn_open)
            arow.addWidget(btn_del)
            self.tbl_catalog.setCellWidget(row_idx, 3, act_w)

        if self._catalog:
            self.tbl_catalog.selectRow(0)
            self.edit_cat_url.setText(self._catalog[0].url)

    def _on_catalog_row_selected(self, row: int, _col: int, _pr: int, _pc: int) -> None:
        if 0 <= row < len(self._catalog):
            self.edit_cat_url.setText(self._catalog[row].url)

    def _download_selected_row(self) -> None:
        row = self.tbl_catalog.currentRow()
        if 0 <= row < len(self._catalog):
            self._start_catalog_download(self._catalog[row])

    def _start_catalog_download(self, entry: CatalogEntry) -> None:
        if self._dl_worker is not None and self._dl_worker.isRunning():
            return
        edited = self.edit_cat_url.text().strip()
        row = self.tbl_catalog.currentRow()
        if 0 <= row < len(self._catalog) and self._catalog[row].id == entry.id and edited:
            entry.url = edited
            save_catalog(self._catalog)

        if entry.engine == "whisper" and entry.requires_ram_gb >= 8:
            ram_gb = get_installed_ram_gb()
            if 0.0 < ram_gb < 8.0:
                QMessageBox.information(
                    self,
                    tr(self._cfg.language, "app_title"),
                    tr(self._cfg.language, "whisper_ram_warning", ram=ram_gb),
                )

        self.progress_dl.setVisible(True)
        self.progress_dl.setRange(0, 100)
        self.progress_dl.setValue(0)
        self.btn_cancel_dl.setVisible(True)
        self.lbl_dl_status.setText(tr(self._cfg.language, "dlg_dl_preparing"))

        self._dl_worker = CatalogDownloadWorker(entry, language=self._cfg.language)
        self._dl_worker.progress_changed.connect(self._on_dl_progress)
        self._dl_worker.status_changed.connect(self.lbl_dl_status.setText)
        self._dl_worker.succeeded.connect(self._on_dl_succeeded)
        self._dl_worker.failed.connect(self._on_dl_failed)
        self._dl_worker.start()

    def _on_dl_progress(self, value: int) -> None:
        if value < 0:
            self.progress_dl.setRange(0, 0)
        else:
            if self.progress_dl.maximum() == 0:
                self.progress_dl.setRange(0, 100)
            self.progress_dl.setValue(value)

    def _cancel_catalog_download(self) -> None:
        if self._dl_worker is not None and self._dl_worker.isRunning():
            self._dl_worker.cancel()
            self._dl_worker.wait(2500)
        self.progress_dl.setVisible(False)
        self.btn_cancel_dl.setVisible(False)
        self.lbl_dl_status.setText(tr(self._cfg.language, "dlg_dl_cancelled"))

    def _on_dl_succeeded(self, entry_id: str, installed_dir: str) -> None:
        self.progress_dl.setVisible(False)
        self.btn_cancel_dl.setVisible(False)
        self.lbl_dl_status.setText(tr(self._cfg.language, "dlg_dl_success"))
        if entry_id == "silero-vad":
            self._cfg.vad_model_dir = installed_dir
        elif entry_id.startswith("whisper-"):
            self._cfg.whisper_model_id = entry_id
            self._cfg.whisper_model_dir = installed_dir
        self._populate_catalog_table()
        self.config_updated.emit(copy.deepcopy(self._cfg))
        self.refresh_state(self._cfg, self._listening, self._engine_state)

    def _on_dl_failed(self, category: str, detail: str) -> None:
        self.progress_dl.setVisible(False)
        self.btn_cancel_dl.setVisible(False)
        if category == "cancelled":
            self.lbl_dl_status.setText(tr(self._cfg.language, "dlg_dl_cancelled"))
            return
        msg = format_download_error_message(self._cfg.language, category, detail)
        self.lbl_dl_status.setText(msg)
        QMessageBox.warning(self, tr(self._cfg.language, "dlg_dl_title"), msg)

    def _delete_catalog_entry(self, entry: CatalogEntry) -> None:
        ans = QMessageBox.question(
            self,
            tr(self._cfg.language, "app_title"),
            tr(self._cfg.language, "confirm_delete_model", name=entry.display_name(self._cfg.language)),
        )
        if ans == QMessageBox.StandardButton.Yes:
            delete_entry_model(entry)
            self._populate_catalog_table()
            self.refresh_state(self._cfg, self._listening, self._engine_state)

    def _run_speed_test(self) -> None:
        if self._speed_worker is not None and self._speed_worker.isRunning():
            return
        self.btn_speed_test.setEnabled(False)
        self.lbl_speed_result.setText(tr(self._cfg.language, "speed_test_running"))
        self._speed_worker = _SpeedTestWorker(
            self._cfg,
            cached_sherpa=self._cached_sherpa,
            cached_whisper=self._cached_whisper,
        )
        self._speed_worker.finished_result.connect(self._on_speed_result)
        self._speed_worker.start()

    def _on_speed_result(self, ok: bool, elapsed: float, dur: float, _txt: str, err: str) -> None:
        self.btn_speed_test.setEnabled(True)
        if not ok:
            self.lbl_speed_result.setText(tr(self._cfg.language, "speed_test_failed", detail=err))
            return
        rtf = elapsed / max(0.1, dur)
        key = "speed_test_result_fast" if rtf <= 1.2 else "speed_test_result_slow"
        self.lbl_speed_result.setText(tr(self._cfg.language, key, elapsed=elapsed, dur=dur, rtf=rtf))

    # ------------------------------------------------------------------ Window Dragging & Close
    def _toggle_maximize(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def mouseDoubleClickEvent(self, event: object) -> None:
        if hasattr(event, "position") and event.position().y() <= 72:  # type: ignore[attr-defined]
            self._toggle_maximize()
        super().mouseDoubleClickEvent(event)  # type: ignore[arg-type]

    def mousePressEvent(self, event: object) -> None:
        if (
            hasattr(event, "button")
            and event.button() == Qt.MouseButton.LeftButton  # type: ignore[attr-defined]
            and event.position().y() <= 72  # type: ignore[attr-defined]
            and not self.isMaximized()
        ):
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()  # type: ignore[attr-defined]
        super().mousePressEvent(event)  # type: ignore[arg-type]

    def mouseMoveEvent(self, event: object) -> None:
        if self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):  # type: ignore[attr-defined]
            self.move(event.globalPosition().toPoint() - self._drag_offset)  # type: ignore[attr-defined]
        super().mouseMoveEvent(event)  # type: ignore[arg-type]

    def mouseReleaseEvent(self, event: object) -> None:
        self._drag_offset = None
        super().mouseReleaseEvent(event)  # type: ignore[arg-type]

    def closeEvent(self, event: object) -> None:
        if hasattr(event, "ignore"):
            event.ignore()  # type: ignore[attr-defined]
        self.hide()
