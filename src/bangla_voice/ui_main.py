"""Universal Voice Typing modern Windows 11 main window (Home, Language Manager, Settings, Hotkeys, About)."""

from __future__ import annotations

import copy
import math
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QFont,
    QFontDatabase,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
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
)

from bangla_voice import __version__
from bangla_voice.audio import list_input_devices, test_microphone
from bangla_voice.bijoy_converter import is_sutonny_mj_installed
from bangla_voice.config import (
    AppConfig,
    get_app_data_dir,
    get_installed_ram_gb,
)
from bangla_voice.corrections import CorrectionDictionary, CorrectionEntry
from bangla_voice.engines import run_speed_test
from bangla_voice.hotkey import parse_hotkey
from bangla_voice.model_manager import (
    CatalogDownloadWorker,
    CatalogEntry,
    delete_entry_model,
    format_download_error_message,
    is_entry_installed,
    load_catalog,
    resolve_entry_dir,
    save_catalog,
)
from bangla_voice.sample_collector import SampleCollector
from bangla_voice.strings_bn import tr
from bangla_voice.typer import TextTyper
from bangla_voice.ui_review import ReviewDialog
from bangla_voice.ui_settings import HOTKEY_KEYS, _CorrectionEditDialog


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
            grad.setColorAt(0.0, QColor(41, 152, 255))
            grad.setColorAt(1.0, QColor(6, 92, 229))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(grad)
            p.drawEllipse(1, 1, int(w - 2), int(h - 2))
            p.setBrush(QColor(255, 255, 255))
            p.drawRoundedRect(QRectF(cx - w * 0.11, cy - h * 0.28, w * 0.22, h * 0.34), 4, 4)
            pen = QPen(QColor(255, 255, 255), max(1.6, w * 0.06), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawArc(QRectF(cx - w * 0.20, cy - h * 0.10, w * 0.40, h * 0.30), 180 * 16, 180 * 16)
            p.drawLine(QPointF(cx, cy + h * 0.20), QPointF(cx, cy + h * 0.31))
            p.drawLine(QPointF(cx - w * 0.14, cy + h * 0.31), QPointF(cx + w * 0.14, cy + h * 0.31))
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

        # Soft concentric radial halo
        halo = QRadialGradient(cx, cy, outer_r)
        halo.setColorAt(0.60, QColor(*base_rgb, halo_alpha))
        halo.setColorAt(0.84, QColor(*base_rgb, int(halo_alpha * 0.45)))
        halo.setColorAt(1.0, QColor(*base_rgb, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(halo)
        p.drawEllipse(QPointF(cx, cy), outer_r, outer_r)

        # Light inner rim ring
        p.setBrush(QColor(255, 255, 255, 195))
        p.drawEllipse(QPointF(cx, cy), 60.0, 60.0)

        # Main glossy circle gradient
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

        # Crisp white microphone glyph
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
        nf.setPointSize(11)
        nf.setBold(True)
        self._lbl_native.setFont(nf)
        self._lbl_sub = QLabel(self)
        sf = QFont()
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


class _CorrectionsDialog(QDialog):
    """Clean dialog for managing local wrong -> right auto-correction rules."""

    def __init__(
        self,
        lang: str,
        corrections: CorrectionDictionary,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._lang = lang
        self._corrections = corrections
        self.setWindowTitle(tr(lang, "btn_open_corrections"))
        self.setMinimumSize(600, 420)

        root = QVBoxLayout(self)
        note = QLabel(tr(lang, "corr_note"), self)
        note.setWordWrap(True)
        note.setStyleSheet("color: #334155;")
        root.addWidget(note)

        self.tbl = QTableWidget(self)
        self.tbl.setColumnCount(3)
        self.tbl.setHorizontalHeaderLabels(
            [tr(lang, "corr_col_wrong"), tr(lang, "corr_col_right"), tr(lang, "corr_col_enabled")]
        )
        self.tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tbl.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.tbl.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        root.addWidget(self.tbl, stretch=1)

        btn_row = QHBoxLayout()
        for label, slot in (
            (tr(lang, "btn_add"), self._add),
            (tr(lang, "btn_edit"), self._edit),
            (tr(lang, "btn_delete"), self._delete),
            (tr(lang, "btn_import"), self._import),
            (tr(lang, "btn_export"), self._export),
        ):
            b = QPushButton(label, self)
            b.clicked.connect(slot)
            btn_row.addWidget(b)
        btn_row.addStretch()
        btn_close = QPushButton(tr(lang, "btn_close"), self)
        btn_close.clicked.connect(self.accept)
        btn_row.addWidget(btn_close)
        root.addLayout(btn_row)

        self._refresh()

    def _refresh(self) -> None:
        self.tbl.setRowCount(0)
        for entry in self._corrections.entries:
            row = self.tbl.rowCount()
            self.tbl.insertRow(row)
            w_item = QTableWidgetItem(entry.wrong)
            w_item.setFlags(w_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            r_item = QTableWidgetItem(entry.right)
            r_item.setFlags(r_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            chk_item = QTableWidgetItem()
            chk_item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsSelectable)
            chk_item.setCheckState(Qt.CheckState.Checked if entry.enabled else Qt.CheckState.Unchecked)
            self.tbl.setItem(row, 0, w_item)
            self.tbl.setItem(row, 1, r_item)
            self.tbl.setItem(row, 2, chk_item)
        self.tbl.itemChanged.connect(self._on_item_changed)

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if item.column() != 2:
            return
        row = item.row()
        if 0 <= row < len(self._corrections.entries):
            self._corrections.entries[row].enabled = item.checkState() == Qt.CheckState.Checked
            self._corrections.save()

    def _add(self) -> None:
        dlg = _CorrectionEditDialog(self._lang, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            w, r = dlg.edit_wrong.text().strip(), dlg.edit_right.text().strip()
            if w and r:
                self._corrections.add_or_update(w, r, enabled=dlg.chk_enabled.isChecked())
                self.tbl.itemChanged.disconnect(self._on_item_changed)
                self._refresh()

    def _edit(self) -> None:
        row = self.tbl.currentRow()
        if row < 0 or row >= len(self._corrections.entries):
            return
        cur = self._corrections.entries[row]
        dlg = _CorrectionEditDialog(self._lang, cur.wrong, cur.right, cur.enabled, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            w, r = dlg.edit_wrong.text().strip(), dlg.edit_right.text().strip()
            if w and r:
                self._corrections.entries[row] = CorrectionEntry(w, r, dlg.chk_enabled.isChecked())
                self._corrections.save()
                self.tbl.itemChanged.disconnect(self._on_item_changed)
                self._refresh()

    def _delete(self) -> None:
        row = self.tbl.currentRow()
        if 0 <= row < len(self._corrections.entries):
            self._corrections.remove_at(row)
            self.tbl.itemChanged.disconnect(self._on_item_changed)
            self._refresh()

    def _import(self) -> None:
        path_str, _ = QFileDialog.getOpenFileName(
            self, tr(self._lang, "btn_import"), str(Path.home()), "JSON / CSV (*.json *.csv)"
        )
        if path_str:
            count = self._corrections.import_file(Path(path_str))
            QMessageBox.information(self, tr(self._lang, "app_title"), tr(self._lang, "corr_import_ok", count=count))
            self.tbl.itemChanged.disconnect(self._on_item_changed)
            self._refresh()

    def _export(self) -> None:
        path_str, _ = QFileDialog.getSaveFileName(
            self, tr(self._lang, "btn_export"), str(Path.home() / "corrections.json"), "JSON (*.json);;CSV (*.csv)"
        )
        if path_str:
            self._corrections.export_file(Path(path_str))
            QMessageBox.information(self, tr(self._lang, "app_title"), tr(self._lang, "corr_export_ok", path=path_str))


class MainWindow(QWidget):
    """Frameless-chrome modern Windows 11 desktop hub for Universal Voice Typing."""

    toggle_listening_requested = Signal()
    speech_language_selected = Signal(str)
    output_encoding_toggled = Signal()
    config_updated = Signal(object)  # emits AppConfig
    hotkey_apply_requested = Signal(str)
    open_review_requested = Signal()
    quit_requested = Signal()

    def __init__(
        self,
        cfg: AppConfig,
        corrections: CorrectionDictionary,
        collector: SampleCollector,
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
        self.resize(900, 600)
        self.setMinimumSize(780, 520)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 6, 6, 6)

        self._shell = QFrame(self)
        self._shell.setObjectName("MainShell")
        self._shell.setStyleSheet(
            """
            QFrame#MainShell {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #F5F9FF, stop:1 #EBF3FF);
                border: 1px solid #C8DBF4;
                border-radius: 14px;
            }
            QLabel { color: #0F172A; }
            QGroupBox {
                font-weight: 600;
                border: 1px solid #D5E2F5;
                border-radius: 10px;
                margin-top: 10px;
                padding-top: 12px;
                background-color: #FFFFFF;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 12px;
                padding: 0 6px;
                color: #0F172A;
            }
            QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
                border: 1px solid #CBD5E1;
                border-radius: 6px;
                padding: 4px 8px;
                background-color: #FFFFFF;
                min-height: 22px;
            }
            QPushButton {
                border: 1px solid #CBD5E1;
                border-radius: 7px;
                padding: 6px 12px;
                background-color: #F8FAFC;
                color: #0F172A;
                font-weight: 500;
            }
            QPushButton:hover { background-color: #EFF6FF; border-color: #93C5FD; }
            """
        )
        outer.addWidget(self._shell)

        shell_layout = QVBoxLayout(self._shell)
        shell_layout.setContentsMargins(0, 0, 0, 0)
        shell_layout.setSpacing(0)

        self._build_header(shell_layout)

        body_row = QHBoxLayout()
        body_row.setContentsMargins(0, 0, 0, 0)
        body_row.setSpacing(0)
        self._build_sidebar(body_row)

        self._stack = QStackedWidget(self._shell)
        self._stack.setStyleSheet("QStackedWidget { background: transparent; }")
        body_row.addWidget(self._stack, stretch=1)
        shell_layout.addLayout(body_row, stretch=1)

        self._build_home_page()
        self._build_language_manager_page()
        self._build_settings_page()
        self._build_hotkeys_page()
        self._build_about_page()

        self.set_active_page(0)
        self.refresh_state(self._cfg, self._listening, self._engine_state)

    # ------------------------------------------------------------------ Header & Sidebar
    def _build_header(self, parent_layout: QVBoxLayout) -> None:
        self._header = QFrame(self._shell)
        self._header.setFixedHeight(66)
        self._header.setStyleSheet(
            "QFrame { background: rgba(255,255,255,0.68); "
            "border-bottom: 1px solid #D7E3F5; border-top-left-radius: 14px; border-top-right-radius: 14px; }"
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
            "padding: 5px 10px; color: #334155; font-size: 12px; font-weight: 500; }"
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
            "color: #334155; font-size: 14px; font-weight: 600; }"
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
            "color: #334155; font-size: 16px; font-weight: 600; }"
            "QPushButton:hover { background: #FEE2E2; color: #DC2626; }"
        )
        btn_close.clicked.connect(self.hide)

        row.addWidget(btn_min)
        row.addWidget(btn_max)
        row.addWidget(btn_close)
        parent_layout.addWidget(self._header)

    def _build_sidebar(self, parent_layout: QHBoxLayout) -> None:
        sidebar = QFrame(self._shell)
        sidebar.setFixedWidth(196)
        sidebar.setStyleSheet(
            "QFrame { background-color: rgba(236, 243, 253, 0.92); "
            "border-right: 1px solid #D7E3F5; border-bottom-left-radius: 14px; }"
        )
        col = QVBoxLayout(sidebar)
        col.setContentsMargins(12, 16, 12, 16)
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
        parent_layout.addWidget(sidebar)

    def set_active_page(self, index: int) -> None:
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

        # Left Hero Column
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

        # Right Card: Select Language
        lang_card = QFrame(page)
        lang_card.setStyleSheet(
            "QFrame { background-color: rgba(255, 255, 255, 0.94); "
            "border: 1px solid #D5E3F5; border-radius: 16px; }"
        )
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
        self._lbl_select_lang.setStyleSheet("color: #0F172A; border: none; background: transparent;")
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
        self._lbl_home_lang_status.setStyleSheet("border: none; background: transparent; font-size: 12px;")
        status_row.addWidget(self._home_ready_icon)
        status_row.addWidget(self._home_missing_icon)
        status_row.addWidget(self._lbl_home_lang_status, stretch=1)
        lc_col.addLayout(status_row)

        self._btn_home_download_lang = QPushButton(lang_card)
        self._btn_home_download_lang.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_home_download_lang.setStyleSheet(
            "QPushButton { background-color: #0E7DFD; color: #FFFFFF; border: none; "
            "border-radius: 8px; padding: 7px 14px; font-weight: 600; }"
            "QPushButton:hover { background-color: #0560E8; }"
        )
        self._btn_home_download_lang.clicked.connect(lambda: self.set_active_page(1))
        lc_col.addWidget(self._btn_home_download_lang)
        lc_col.addStretch()

        top_row.addWidget(lang_card, stretch=6)
        root.addLayout(top_row, stretch=1)

        # Bottom 4 Feature Cards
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
                "QFrame { background-color: rgba(255, 255, 255, 0.92); "
                "border: 1px solid #D5E3F5; border-radius: 12px; }"
            )
            crow = QHBoxLayout(card)
            crow.setContentsMargins(10, 10, 10, 10)
            crow.setSpacing(9)
            crow.addWidget(_VectorIcon(kind, size=34, parent=card))
            tcol = QVBoxLayout()
            tcol.setSpacing(1)
            lbl_t = QLabel(card)
            lbl_t.setStyleSheet("color: #0F172A; font-weight: 600; font-size: 12px; border: none; background: transparent;")
            lbl_s = QLabel(card)
            lbl_s.setStyleSheet("color: #475569; font-size: 10.5px; border: none; background: transparent;")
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
        outer.setContentsMargins(18, 16, 18, 16)
        outer.setSpacing(10)

        self._lbl_lm_guide = QLabel(page)
        self._lbl_lm_guide.setWordWrap(True)
        self._lbl_lm_guide.setStyleSheet(
            "background-color: #EFF6FF; color: #1E3A8A; border: 1px solid #BFDBFE; "
            "border-radius: 8px; padding: 8px 10px;"
        )
        outer.addWidget(self._lbl_lm_guide)

        self.tbl_catalog = QTableWidget(page)
        self.tbl_catalog.setColumnCount(4)
        self.tbl_catalog.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tbl_catalog.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.tbl_catalog.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.tbl_catalog.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.tbl_catalog.verticalHeader().setDefaultSectionSize(40)
        self.tbl_catalog.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tbl_catalog.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.tbl_catalog.currentCellChanged.connect(self._on_catalog_row_selected)
        outer.addWidget(self.tbl_catalog, stretch=1)

        dl_row = QHBoxLayout()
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
        self.lbl_dl_status.setStyleSheet("color: #334155;")
        outer.addWidget(self.lbl_dl_status)

        grp_adv = QGroupBox(tr(self._cfg.language, "lbl_whisper_model_choice"), page)
        form = QFormLayout(grp_adv)
        self.edit_cat_url = QLineEdit(page)
        self.btn_cat_dl = QPushButton(tr(self._cfg.language, "btn_download_model"), page)
        self.btn_cat_dl.clicked.connect(self._download_selected_row)
        url_row = QHBoxLayout()
        url_row.addWidget(self.edit_cat_url, stretch=1)
        url_row.addWidget(self.btn_cat_dl)
        form.addRow(tr(self._cfg.language, "lbl_model_url"), url_row)

        perf_row = QHBoxLayout()
        self.spin_threads = QSpinBox(page)
        self.spin_threads.setRange(1, 16)
        self.spin_threads.setValue(self._cfg.effective_num_threads())
        self.spin_threads.valueChanged.connect(self._on_settings_live_changed)
        self.btn_speed_test = QPushButton(tr(self._cfg.language, "btn_speed_test"), page)
        self.btn_speed_test.clicked.connect(self._run_speed_test)
        perf_row.addWidget(self.spin_threads)
        perf_row.addSpacing(12)
        perf_row.addWidget(self.btn_speed_test)
        perf_row.addStretch()
        form.addRow(tr(self._cfg.language, "lbl_threads"), perf_row)

        self.lbl_speed_result = QLabel("", page)
        self.lbl_speed_result.setWordWrap(True)
        form.addRow("", self.lbl_speed_result)
        outer.addWidget(grp_adv)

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
        v.setContentsMargins(18, 14, 18, 16)
        v.setSpacing(10)

        # Group 1: Voice, Engine, Mic & UI
        self._grp_voice = QGroupBox(tr(self._cfg.language, "tab_voice_mode"), container)
        f1 = QFormLayout(self._grp_voice)

        self.combo_ui_lang = QComboBox(container)
        self.combo_ui_lang.addItem("English", "en")
        self.combo_ui_lang.addItem("বাংলা", "bn")
        self.combo_ui_lang.setCurrentIndex(1 if self._cfg.language == "bn" else 0)
        self.combo_ui_lang.currentIndexChanged.connect(self._on_settings_live_changed)
        f1.addRow(tr(self._cfg.language, "lbl_language"), self.combo_ui_lang)

        self.combo_mode = QComboBox(container)
        self.combo_mode.addItem(tr(self._cfg.language, "mode_fast_label"), "fast")
        self.combo_mode.addItem(tr(self._cfg.language, "mode_accurate_label"), "accurate")
        self.combo_mode.setCurrentIndex(1 if self._cfg.recognition_mode == "accurate" else 0)
        self.combo_mode.currentIndexChanged.connect(self._on_settings_live_changed)
        f1.addRow(tr(self._cfg.language, "lbl_recognition_mode"), self.combo_mode)

        self.combo_mic = QComboBox(container)
        self.btn_mic_test = QPushButton(tr(self._cfg.language, "btn_mic_test"), container)
        self.btn_mic_test.clicked.connect(self._on_test_mic)
        mic_row = QHBoxLayout()
        mic_row.addWidget(self.combo_mic, stretch=1)
        mic_row.addWidget(self.btn_mic_test)
        f1.addRow(tr(self._cfg.language, "lbl_mic"), mic_row)

        self.lbl_mic_status = QLabel("", container)
        self.lbl_mic_status.setWordWrap(True)
        f1.addRow("", self.lbl_mic_status)

        self.combo_endpoint = QComboBox(container)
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
        f1.addRow(tr(self._cfg.language, "lbl_endpoint"), self.combo_endpoint)

        self.edit_prompt = QLineEdit(self._cfg.whisper_initial_prompt, container)
        self.edit_prompt.setPlaceholderText(tr(self._cfg.language, "initial_prompt_placeholder"))
        self.edit_prompt.editingFinished.connect(self._on_settings_live_changed)
        f1.addRow(tr(self._cfg.language, "lbl_initial_prompt"), self.edit_prompt)

        self.chk_start_win = QCheckBox(tr(self._cfg.language, "chk_start_windows"), container)
        self.chk_start_win.setChecked(self._cfg.start_with_windows)
        self.chk_start_win.toggled.connect(self._on_settings_live_changed)
        f1.addRow("", self.chk_start_win)
        v.addWidget(self._grp_voice)

        # Group 2: Typing & Bijoy (SutonnyMJ)
        self._grp_typing = QGroupBox(tr(self._cfg.language, "tab_typing_bijoy"), container)
        f2 = QFormLayout(self._grp_typing)

        self.combo_encoding = QComboBox(container)
        self.combo_encoding.addItem(tr(self._cfg.language, "enc_unicode"), "unicode")
        self.combo_encoding.addItem(tr(self._cfg.language, "enc_bijoy"), "bijoy")
        self.combo_encoding.setCurrentIndex(1 if self._cfg.output_encoding == "bijoy" else 0)
        self.combo_encoding.currentIndexChanged.connect(self._on_settings_live_changed)
        f2.addRow(tr(self._cfg.language, "lbl_output_encoding"), self.combo_encoding)

        self.lbl_bijoy_font = QLabel("", container)
        self.lbl_bijoy_font.setWordWrap(True)
        f2.addRow("", self.lbl_bijoy_font)

        bijoy_row = QHBoxLayout()
        self.btn_bijoy_test = QPushButton(tr(self._cfg.language, "btn_bijoy_test"), container)
        self.btn_bijoy_test.clicked.connect(self._on_bijoy_test)
        self.btn_copy_last = QPushButton(tr(self._cfg.language, "btn_copy_last_converted"), container)
        self.btn_copy_last.clicked.connect(self._on_copy_last_bijoy)
        bijoy_row.addWidget(self.btn_bijoy_test)
        bijoy_row.addWidget(self.btn_copy_last)
        bijoy_row.addStretch()
        f2.addRow("", bijoy_row)

        self.lbl_bijoy_status = QLabel("", container)
        self.lbl_bijoy_status.setWordWrap(True)
        f2.addRow("", self.lbl_bijoy_status)

        self.combo_method = QComboBox(container)
        self.combo_method.addItem(tr(self._cfg.language, "method_unicode"), "unicode")
        self.combo_method.addItem(tr(self._cfg.language, "method_clipboard"), "clipboard")
        self.combo_method.setCurrentIndex(1 if self._cfg.typing_method == "clipboard" else 0)
        self.combo_method.currentIndexChanged.connect(self._on_settings_live_changed)
        f2.addRow(tr(self._cfg.language, "lbl_typing_method"), self.combo_method)

        self.chk_live_word = QCheckBox(tr(self._cfg.language, "chk_live_word_typing"), container)
        self.chk_live_word.setChecked(self._cfg.live_word_typing)
        self.chk_live_word.toggled.connect(self._on_settings_live_changed)
        f2.addRow("", self.chk_live_word)

        self.chk_trailing = QCheckBox(tr(self._cfg.language, "chk_trailing_space"), container)
        self.chk_trailing.setChecked(self._cfg.trailing_space)
        self.chk_trailing.toggled.connect(self._on_settings_live_changed)
        f2.addRow("", self.chk_trailing)
        v.addWidget(self._grp_typing)

        # Group 3: Corrections & Local Dataset
        self._grp_data = QGroupBox(tr(self._cfg.language, "tab_corrections_data"), container)
        dcol = QVBoxLayout(self._grp_data)
        self.chk_save_samples = QCheckBox(tr(self._cfg.language, "chk_save_samples"), container)
        self.chk_save_samples.setChecked(self._cfg.save_training_samples)
        self.chk_save_samples.toggled.connect(self._on_settings_live_changed)
        dcol.addWidget(self.chk_save_samples)

        data_btn_row = QHBoxLayout()
        self.btn_open_corr = QPushButton(tr(self._cfg.language, "btn_open_corrections"), container)
        self.btn_open_corr.clicked.connect(self._open_corrections_dialog)
        self.btn_open_review = QPushButton(tr(self._cfg.language, "btn_open_review"), container)
        self.btn_open_review.clicked.connect(self.open_review_requested.emit)
        data_btn_row.addWidget(self.btn_open_corr)
        data_btn_row.addWidget(self.btn_open_review)
        data_btn_row.addStretch()
        dcol.addLayout(data_btn_row)
        v.addWidget(self._grp_data)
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
        v.setContentsMargins(24, 20, 24, 20)
        v.setSpacing(14)

        grp = QGroupBox(tr(self._cfg.language, "lbl_hotkey"), page)
        gv = QVBoxLayout(grp)
        gv.setSpacing(12)

        hint = QLabel(tr(self._cfg.language, "hotkey_hint"), grp)
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #334155;")
        gv.addWidget(hint)

        hk_row = QHBoxLayout()
        self.chk_ctrl = QCheckBox("Ctrl", grp)
        self.chk_alt = QCheckBox("Alt", grp)
        self.chk_shift = QCheckBox("Shift", grp)
        self.chk_win = QCheckBox("Win", grp)
        self.combo_hk_key = QComboBox(grp)
        self.combo_hk_key.addItems(HOTKEY_KEYS)
        hk_row.addWidget(self.chk_ctrl)
        hk_row.addWidget(self.chk_alt)
        hk_row.addWidget(self.chk_shift)
        hk_row.addWidget(self.chk_win)
        hk_row.addWidget(QLabel(tr(self._cfg.language, "lbl_key"), grp))
        hk_row.addWidget(self.combo_hk_key)
        hk_row.addStretch()
        gv.addLayout(hk_row)

        preset_row = QHBoxLayout()
        preset_row.addWidget(QLabel(tr(self._cfg.language, "hotkey_presets"), grp))
        for preset in ("Ctrl+Alt+B", "Ctrl+Shift+V", "F9"):
            b = QPushButton(preset, grp)
            b.clicked.connect(lambda _=False, p=preset: self._set_hotkey_widgets(p))
            preset_row.addWidget(b)
        preset_row.addStretch()
        gv.addLayout(preset_row)

        apply_row = QHBoxLayout()
        self.btn_apply_hotkey = QPushButton(tr(self._cfg.language, "hotkey_apply"), grp)
        self.btn_apply_hotkey.setStyleSheet(
            "QPushButton { background-color: #0E7DFD; color: #FFFFFF; border: none; "
            "border-radius: 8px; padding: 7px 16px; font-weight: 600; }"
            "QPushButton:hover { background-color: #0560E8; }"
        )
        self.btn_apply_hotkey.clicked.connect(self._on_apply_hotkey)
        self.lbl_hk_feedback = QLabel("", grp)
        apply_row.addWidget(self.btn_apply_hotkey)
        apply_row.addWidget(self.lbl_hk_feedback, stretch=1)
        gv.addLayout(apply_row)

        v.addWidget(grp)
        v.addStretch()
        self._stack.addWidget(page)
        self._set_hotkey_widgets(self._cfg.hotkey)

    # ------------------------------------------------------------------ Page 4: About
    def _build_about_page(self) -> None:
        page = QWidget(self._stack)
        v = QVBoxLayout(page)
        v.setContentsMargins(24, 20, 24, 20)
        v.setSpacing(14)

        card = QFrame(page)
        card.setStyleSheet(
            "QFrame { background-color: #FFFFFF; border: 1px solid #D5E3F5; border-radius: 14px; }"
        )
        cv = QVBoxLayout(card)
        cv.setContentsMargins(20, 18, 20, 18)
        cv.setSpacing(12)

        self._lbl_about_body = QLabel(card)
        self._lbl_about_body.setWordWrap(True)
        self._lbl_about_body.setStyleSheet("border: none; color: #1E293B; line-height: 1.5; font-size: 13px;")
        cv.addWidget(self._lbl_about_body)

        btn_row = QHBoxLayout()
        btn_open_data = QPushButton(tr(self._cfg.language, "btn_open_appdata"), card)
        btn_open_data.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(get_app_data_dir())))
        )
        btn_quit = QPushButton(tr(self._cfg.language, "menu_quit"), card)
        btn_quit.clicked.connect(self.quit_requested.emit)
        btn_row.addWidget(btn_open_data)
        btn_row.addWidget(btn_quit)
        btn_row.addStretch()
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
                "color: #15803D; font-weight: 600; font-size: 12px; border: none; background: transparent;"
            )
            self._btn_home_download_lang.setVisible(False)
        else:
            self._lbl_home_lang_status.setText(tr(lang, "home_lang_missing", name=lang_sub))
            self._lbl_home_lang_status.setStyleSheet(
                "color: #B45309; font-weight: 600; font-size: 12px; border: none; background: transparent;"
            )
            self._btn_home_download_lang.setText(tr(lang, "home_btn_download_lang", name=lang_sub))
            self._btn_home_download_lang.setVisible(True)

        for lbl_t, lbl_s, t_key, s_key in self._feat_labels:
            lbl_t.setText(tr(lang, t_key))
            lbl_s.setText(tr(lang, s_key))

        # Language Manager labels & About body
        self._lbl_lm_guide.setText(tr(lang, "models_switch_guide"))
        self.tbl_catalog.setHorizontalHeaderLabels(
            [
                tr(lang, "cat_col_name"),
                tr(lang, "cat_col_size"),
                tr(lang, "cat_col_status"),
                tr(lang, "cat_col_actions"),
            ]
        )
        self._lbl_about_body.setText(
            tr(lang, "about_body", version=__version__, hotkey=self._cfg.hotkey)
        )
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
            self.chk_save_samples,
            self.spin_threads,
        )
        for w in widgets:
            w.blockSignals(True)
        try:
            self.combo_ui_lang.setCurrentIndex(1 if self._cfg.language == "bn" else 0)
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
            self.chk_save_samples.setChecked(self._cfg.save_training_samples)
            self.spin_threads.setValue(self._cfg.effective_num_threads())
            self.edit_prompt.setText(self._cfg.whisper_initial_prompt)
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
        cfg.whisper_initial_prompt = self.edit_prompt.text().strip()
        cfg.start_with_windows = self.chk_start_win.isChecked()
        cfg.output_encoding = str(self.combo_encoding.currentData() or "unicode")
        cfg.typing_method = str(self.combo_method.currentData() or "unicode")
        cfg.live_word_typing = self.chk_live_word.isChecked()
        cfg.trailing_space = self.chk_trailing.isChecked()
        cfg.save_training_samples = self.chk_save_samples.isChecked()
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
            self.lbl_bijoy_font.setStyleSheet(
                f"color: {'#15803D' if ok else '#B45309'}; font-weight: 500;"
            )
        else:
            self.lbl_bijoy_font.setText(tr(self._cfg.language, "bijoy_notice"))
            self.lbl_bijoy_font.setStyleSheet("color: #475569;")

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

    def _open_corrections_dialog(self) -> None:
        dlg = _CorrectionsDialog(self._cfg.language, self._corrections, parent=self)
        dlg.exec()

    # ------------------------------------------------------------------ Hotkeys
    def _set_hotkey_widgets(self, hotkey_str: str) -> None:
        parts = [p.strip().upper() for p in hotkey_str.split("+") if p.strip()]
        self.chk_ctrl.setChecked("CTRL" in parts or "CONTROL" in parts)
        self.chk_alt.setChecked("ALT" in parts)
        self.chk_shift.setChecked("SHIFT" in parts)
        self.chk_win.setChecked("WIN" in parts or "META" in parts or "SUPER" in parts)
        key_part = next((p for p in parts if p not in ("CTRL", "CONTROL", "ALT", "SHIFT", "WIN", "META", "SUPER")), "B")
        idx = self.combo_hk_key.findText(key_part, Qt.MatchFlag.MatchFixedString)
        if idx >= 0:
            self.combo_hk_key.setCurrentIndex(idx)

    def _on_apply_hotkey(self) -> None:
        mods: list[str] = []
        if self.chk_ctrl.isChecked():
            mods.append("Ctrl")
        if self.chk_alt.isChecked():
            mods.append("Alt")
        if self.chk_shift.isChecked():
            mods.append("Shift")
        if self.chk_win.isChecked():
            mods.append("Win")
        mods.append(self.combo_hk_key.currentText())
        hk = "+".join(mods)
        try:
            parse_hotkey(hk)
        except ValueError as exc:
            self.lbl_hk_feedback.setText(str(exc))
            self.lbl_hk_feedback.setStyleSheet("color: #DC2626;")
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
            arow.setContentsMargins(4, 2, 4, 2)
            arow.setSpacing(4)

            btn_dl = QPushButton(tr(lang, "btn_download_short"), act_w)
            btn_dl.setStyleSheet("padding: 2px 8px; font-size: 11px;")
            btn_dl.clicked.connect(lambda _=False, e=entry: self._start_catalog_download(e))
            btn_del = QPushButton(tr(lang, "btn_delete_short"), act_w)
            btn_del.setStyleSheet("padding: 2px 8px; font-size: 11px;")
            btn_del.setEnabled(is_inst)
            btn_del.clicked.connect(lambda _=False, e=entry: self._delete_catalog_entry(e))
            btn_open = QPushButton(tr(lang, "btn_open_folder_short"), act_w)
            btn_open.setStyleSheet("padding: 2px 8px; font-size: 11px;")
            btn_open.setEnabled(is_inst)
            btn_open.clicked.connect(
                lambda _=False, d=installed_dir: d and QDesktopServices.openUrl(QUrl.fromLocalFile(str(d)))
            )
            arow.addWidget(btn_dl)
            arow.addWidget(btn_del)
            arow.addWidget(btn_open)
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
        # Closing main window minimizes to tray cleanly unless app is exiting
        if hasattr(event, "ignore"):
            event.ignore()  # type: ignore[attr-defined]
        self.hide()
