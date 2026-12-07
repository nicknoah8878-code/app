"""Unified 4-tab Settings window (Voice & Mode, Typing & Bijoy, Models & Speed, Corrections & Data)."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFontDatabase
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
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
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from bangla_voice.audio import list_input_devices, test_microphone
from bangla_voice.bijoy_converter import is_sutonny_mj_installed
from bangla_voice.config import AppConfig, get_appdata_models_dir, get_installed_ram_gb
from bangla_voice.corrections import CorrectionDictionary, CorrectionEntry
from bangla_voice.engines import run_speed_test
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

HOTKEY_KEYS = [
    *[chr(c) for c in range(ord("A"), ord("Z") + 1)],
    *[str(d) for d in range(0, 10)],
    *[f"F{i}" for i in range(1, 13)],
    "Space",
]


class _SpeedTestWorker(QThread):
    """Runs the bundled WAV speed benchmark in a background thread."""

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


class _CorrectionEditDialog(QDialog):
    """Small modal dialog for adding/editing one wrong -> right correction pair."""

    def __init__(
        self,
        lang: str,
        wrong: str = "",
        right: str = "",
        enabled: bool = True,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr(lang, "btn_add" if not wrong else "btn_edit"))
        self.setMinimumWidth(420)
        layout = QFormLayout(self)
        self.edit_wrong = QLineEdit(wrong, self)
        self.edit_right = QLineEdit(right, self)
        self.chk_enabled = QCheckBox(tr(lang, "corr_dlg_enabled"), self)
        self.chk_enabled.setChecked(enabled)
        layout.addRow(tr(lang, "corr_dlg_wrong"), self.edit_wrong)
        layout.addRow(tr(lang, "corr_dlg_right"), self.edit_right)
        layout.addRow("", self.chk_enabled)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)


class SettingsDialog(QDialog):
    """Unified tabbed settings dialog for Bangla Voice Typing."""

    def __init__(
        self,
        cfg: AppConfig,
        corrections: CorrectionDictionary,
        collector: SampleCollector,
        typer: Optional[TextTyper] = None,
        cached_sherpa: Optional[object] = None,
        cached_whisper: Optional[object] = None,
        on_corrections_changed: Optional[Callable[[], None]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._cfg = copy.deepcopy(cfg)
        self._lang = cfg.language
        self._corrections = corrections
        self._collector = collector
        self._typer = typer or TextTyper(self)
        self._cached_sherpa = cached_sherpa
        self._cached_whisper = cached_whisper
        self._on_corrections_changed = on_corrections_changed

        try:
            self._catalog: list[CatalogEntry] = load_catalog()
        except Exception:
            self._catalog = []

        self._dl_worker: Optional[CatalogDownloadWorker] = None
        self._speed_worker: Optional[_SpeedTestWorker] = None
        self._bijoy_countdown_left = 0
        self._bijoy_timer = QTimer(self)
        self._bijoy_timer.timeout.connect(self._on_bijoy_countdown_tick)

        self.setWindowTitle(tr(self._lang, "settings_title"))
        self.setMinimumSize(740, 480)
        self.setStyleSheet(
            """
            QDialog { background-color: #F8FAFC; color: #0F172A; }
            QGroupBox {
                font-weight: 600;
                border: 1px solid #CBD5E1;
                border-radius: 8px;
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
                border-radius: 6px;
                padding: 6px 12px;
                background-color: #F1F5F9;
                font-weight: 500;
            }
            QPushButton:hover { background-color: #E2E8F0; }
            """
        )

        root = QVBoxLayout(self)
        root.setSpacing(10)

        self._tabs = QTabWidget(self)
        root.addWidget(self._tabs, stretch=1)

        self._build_voice_mode_tab()
        self._build_typing_bijoy_tab()
        self._build_models_speed_tab()
        self._build_corrections_data_tab()

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.btn_cancel = QPushButton(tr(self._lang, "btn_cancel"), self)
        self.btn_cancel.clicked.connect(self.reject)
        self.btn_save = QPushButton(tr(self._lang, "btn_save"), self)
        self.btn_save.setDefault(True)
        self.btn_save.setStyleSheet(
            "QPushButton { background-color: #059669; color: #FFFFFF; border: none; padding: 7px 18px; font-weight: 600; }"
            "QPushButton:hover { background-color: #047857; }"
        )
        self.btn_save.clicked.connect(self._on_save)
        btn_row.addWidget(self.btn_cancel)
        btn_row.addWidget(self.btn_save)
        root.addLayout(btn_row)

        self._sync_mode_visibility()
        self._sync_bijoy_status()

    # ------------------------------------------------------------------ Tab 1
    def _build_voice_mode_tab(self) -> None:
        tab = QWidget(self)
        v = QVBoxLayout(tab)

        grp_lang = QGroupBox(tr(self._lang, "tab_voice_mode"), tab)
        form = QFormLayout(grp_lang)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        self.combo_lang = QComboBox(tab)
        self.combo_lang.addItem(tr(self._lang, "lang_bn"), "bn")
        self.combo_lang.addItem(tr(self._lang, "lang_en"), "en")
        self.combo_lang.setCurrentIndex(0 if self._cfg.language == "bn" else 1)
        form.addRow(tr(self._lang, "lbl_language"), self.combo_lang)

        self.combo_mode = QComboBox(tab)
        self.combo_mode.addItem(tr(self._lang, "mode_fast_label"), "fast")
        self.combo_mode.addItem(tr(self._lang, "mode_accurate_label"), "accurate")
        self.combo_mode.setCurrentIndex(1 if self._cfg.recognition_mode == "accurate" else 0)
        self.combo_mode.currentIndexChanged.connect(self._on_mode_tab1_changed)
        form.addRow(tr(self._lang, "lbl_recognition_mode"), self.combo_mode)

        self.lbl_mode_note = QLabel(tr(self._lang, "mode_accurate_note"), tab)
        self.lbl_mode_note.setWordWrap(True)
        self.lbl_mode_note.setStyleSheet("color: #334155;")
        form.addRow("", self.lbl_mode_note)

        ram_gb = get_installed_ram_gb()
        self.lbl_ram_warn = QLabel("", tab)
        self.lbl_ram_warn.setWordWrap(True)
        if 0.0 < ram_gb < 8.0:
            self.lbl_ram_warn.setText(tr(self._lang, "whisper_ram_warning", ram=ram_gb))
            self.lbl_ram_warn.setStyleSheet(
                "background-color: #FEF3C7; color: #92400E; border: 1px solid #F59E0B; "
                "border-radius: 6px; padding: 6px;"
            )
        else:
            self.lbl_ram_warn.setVisible(False)
        form.addRow("", self.lbl_ram_warn)

        self.edit_initial_prompt = QLineEdit(self._cfg.whisper_initial_prompt, tab)
        self.edit_initial_prompt.setPlaceholderText(tr(self._lang, "initial_prompt_placeholder"))
        form.addRow(tr(self._lang, "lbl_initial_prompt"), self.edit_initial_prompt)

        self.lbl_prompt_note = QLabel(tr(self._lang, "initial_prompt_note"), tab)
        self.lbl_prompt_note.setWordWrap(True)
        self.lbl_prompt_note.setStyleSheet("color: #475569; font-size: 11px;")
        form.addRow("", self.lbl_prompt_note)

        mic_row = QHBoxLayout()
        self.combo_mic = QComboBox(tab)
        self.combo_mic.addItem(tr(self._lang, "mic_default"), None)
        self._devices = list_input_devices()
        selected_row = 0
        for i, dev in enumerate(self._devices, start=1):
            self.combo_mic.addItem(dev.name, dev.index)
            if (self._cfg.mic_device_name and dev.name == self._cfg.mic_device_name) or (
                self._cfg.mic_device_index is not None and dev.index == self._cfg.mic_device_index
            ):
                selected_row = i
        self.combo_mic.setCurrentIndex(selected_row)

        self.btn_mic_test = QPushButton(tr(self._lang, "btn_mic_test"), tab)
        self.btn_mic_test.clicked.connect(self._on_test_mic)
        mic_row.addWidget(self.combo_mic, stretch=1)
        mic_row.addWidget(self.btn_mic_test)
        form.addRow(tr(self._lang, "lbl_mic"), mic_row)

        self.lbl_mic_status = QLabel("", tab)
        self.lbl_mic_status.setWordWrap(True)
        form.addRow("", self.lbl_mic_status)

        hk_row = QHBoxLayout()
        self.chk_ctrl = QCheckBox("Ctrl", tab)
        self.chk_alt = QCheckBox("Alt", tab)
        self.chk_shift = QCheckBox("Shift", tab)
        self.combo_key = QComboBox(tab)
        self.combo_key.addItems(HOTKEY_KEYS)
        hk_parts = [p.strip().upper() for p in self._cfg.hotkey.split("+") if p.strip()]
        self.chk_ctrl.setChecked("CTRL" in hk_parts or "CONTROL" in hk_parts)
        self.chk_alt.setChecked("ALT" in hk_parts)
        self.chk_shift.setChecked("SHIFT" in hk_parts)
        main_key = next((p for p in hk_parts if p not in ("CTRL", "CONTROL", "ALT", "SHIFT", "WIN")), "B")
        key_idx = self.combo_key.findText(main_key, Qt.MatchFlag.MatchFixedString)
        if key_idx >= 0:
            self.combo_key.setCurrentIndex(key_idx)

        hk_row.addWidget(self.chk_ctrl)
        hk_row.addWidget(self.chk_alt)
        hk_row.addWidget(self.chk_shift)
        hk_row.addWidget(QLabel(tr(self._lang, "lbl_key"), tab))
        hk_row.addWidget(self.combo_key)
        hk_row.addStretch()
        form.addRow(tr(self._lang, "lbl_hotkey"), hk_row)

        v.addWidget(grp_lang)
        v.addStretch()
        self._tabs.addTab(tab, tr(self._lang, "tab_voice_mode"))

    # ------------------------------------------------------------------ Tab 2
    def _build_typing_bijoy_tab(self) -> None:
        tab = QWidget(self)
        v = QVBoxLayout(tab)

        grp = QGroupBox(tr(self._lang, "tab_typing_bijoy"), tab)
        form = QFormLayout(grp)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        self.combo_encoding = QComboBox(tab)
        self.combo_encoding.addItem(tr(self._lang, "enc_unicode"), "unicode")
        self.combo_encoding.addItem(tr(self._lang, "enc_bijoy"), "bijoy")
        self.combo_encoding.setCurrentIndex(1 if self._cfg.output_encoding == "bijoy" else 0)
        self.combo_encoding.currentIndexChanged.connect(self._sync_bijoy_status)
        form.addRow(tr(self._lang, "lbl_output_encoding"), self.combo_encoding)

        self.lbl_bijoy_notice = QLabel(tr(self._lang, "bijoy_notice"), tab)
        self.lbl_bijoy_notice.setWordWrap(True)
        self.lbl_bijoy_notice.setStyleSheet(
            "background-color: #EFF6FF; color: #1E3A8A; border: 1px solid #BFDBFE; border-radius: 6px; padding: 6px;"
        )
        form.addRow("", self.lbl_bijoy_notice)

        self.lbl_sutonny_status = QLabel("", tab)
        self.lbl_sutonny_status.setWordWrap(True)
        form.addRow("", self.lbl_sutonny_status)

        bijoy_tools = QHBoxLayout()
        self.btn_bijoy_test = QPushButton(tr(self._lang, "btn_bijoy_test"), tab)
        self.btn_bijoy_test.clicked.connect(self._on_start_bijoy_test)
        self.btn_copy_last = QPushButton(tr(self._lang, "btn_copy_last_converted"), tab)
        self.btn_copy_last.clicked.connect(self._on_copy_last_converted)
        bijoy_tools.addWidget(self.btn_bijoy_test)
        bijoy_tools.addWidget(self.btn_copy_last)
        bijoy_tools.addStretch()
        form.addRow("", bijoy_tools)

        self.lbl_bijoy_test_status = QLabel("", tab)
        self.lbl_bijoy_test_status.setWordWrap(True)
        form.addRow("", self.lbl_bijoy_test_status)

        self.combo_typing = QComboBox(tab)
        self.combo_typing.addItem(tr(self._lang, "method_unicode"), "unicode")
        self.combo_typing.addItem(tr(self._lang, "method_clipboard"), "clipboard")
        self.combo_typing.setCurrentIndex(1 if self._cfg.typing_method == "clipboard" else 0)
        form.addRow(tr(self._lang, "lbl_typing_method"), self.combo_typing)

        self.chk_live_word_typing = QCheckBox(tr(self._lang, "chk_live_word_typing"), tab)
        self.chk_live_word_typing.setChecked(self._cfg.live_word_typing)
        form.addRow("", self.chk_live_word_typing)

        self.chk_trailing_space = QCheckBox(tr(self._lang, "chk_trailing_space"), tab)
        self.chk_trailing_space.setChecked(self._cfg.trailing_space)
        form.addRow("", self.chk_trailing_space)

        self.chk_start_windows = QCheckBox(tr(self._lang, "chk_start_windows"), tab)
        self.chk_start_windows.setChecked(self._cfg.start_with_windows)
        form.addRow("", self.chk_start_windows)

        v.addWidget(grp)
        v.addStretch()
        self._tabs.addTab(tab, tr(self._lang, "tab_typing_bijoy"))

    # ------------------------------------------------------------------ Tab 3
    def _build_models_speed_tab(self) -> None:
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)

        tab = QWidget(scroll)
        v = QVBoxLayout(tab)
        v.setSpacing(8)

        # Direct active model/mode switcher bar right above the catalog
        mode_row = QHBoxLayout()
        lbl_active = QLabel(tr(self._lang, "lbl_active_engine"), tab)
        lbl_active.setStyleSheet("font-weight: 600;")
        self.combo_mode_tab3 = QComboBox(tab)
        self.combo_mode_tab3.addItem(tr(self._lang, "mode_fast_label"), "fast")
        self.combo_mode_tab3.addItem(tr(self._lang, "mode_accurate_label"), "accurate")
        self.combo_mode_tab3.setCurrentIndex(1 if self._cfg.recognition_mode == "accurate" else 0)
        self.combo_mode_tab3.currentIndexChanged.connect(self._on_mode_tab3_changed)
        mode_row.addWidget(lbl_active)
        mode_row.addWidget(self.combo_mode_tab3, stretch=1)
        v.addLayout(mode_row)

        guide = QLabel(tr(self._lang, "models_switch_guide"), tab)
        guide.setWordWrap(True)
        guide.setStyleSheet(
            "background-color: #EFF6FF; color: #1E3A8A; border: 1px solid #BFDBFE; "
            "border-radius: 6px; padding: 6px; font-size: 12px;"
        )
        v.addWidget(guide)

        # Catalog table
        self._table_catalog = QTableWidget(0, 4, tab)
        self._table_catalog.setHorizontalHeaderLabels(
            [
                tr(self._lang, "cat_col_name"),
                tr(self._lang, "cat_col_size"),
                tr(self._lang, "cat_col_status"),
                tr(self._lang, "cat_col_actions"),
            ]
        )
        self._table_catalog.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._table_catalog.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self._table_catalog.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self._table_catalog.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self._table_catalog.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._table_catalog.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table_catalog.currentCellChanged.connect(self._on_catalog_selection_changed)
        self._table_catalog.setMinimumHeight(132)
        v.addWidget(self._table_catalog)

        # Download progress bar + cancel
        dl_row = QHBoxLayout()
        self._lbl_dl_status = QLabel("", tab)
        self._lbl_dl_status.setWordWrap(True)
        self._dl_progress = QProgressBar(tab)
        self._dl_progress.setRange(0, 100)
        self._dl_progress.setVisible(False)
        self._btn_dl_cancel = QPushButton(tr(self._lang, "btn_cancel"), tab)
        self._btn_dl_cancel.setVisible(False)
        self._btn_dl_cancel.clicked.connect(self._on_cancel_catalog_download)
        dl_row.addWidget(self._lbl_dl_status, stretch=1)
        dl_row.addWidget(self._dl_progress, stretch=1)
        dl_row.addWidget(self._btn_dl_cancel)
        v.addLayout(dl_row)

        grp_cfg = QGroupBox(tr(self._lang, "tab_models_speed"), tab)
        form = QFormLayout(grp_cfg)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        self.combo_whisper_model = QComboBox(tab)
        form.addRow(tr(self._lang, "lbl_whisper_model_choice"), self.combo_whisper_model)

        model_row = QHBoxLayout()
        self.edit_model_dir = QLineEdit(self._cfg.model_dir, tab)
        self.btn_browse_model = QPushButton(tr(self._lang, "btn_browse"), tab)
        self.btn_browse_model.clicked.connect(self._on_browse_model)
        model_row.addWidget(self.edit_model_dir, stretch=1)
        model_row.addWidget(self.btn_browse_model)
        form.addRow(tr(self._lang, "lbl_model_dir"), model_row)

        url_row = QHBoxLayout()
        self.edit_model_url = QLineEdit(self._cfg.model_download_url, tab)
        self.btn_download_model = QPushButton(tr(self._lang, "btn_download_model"), tab)
        self.btn_download_model.clicked.connect(self._on_download_selected_entry)
        url_row.addWidget(self.edit_model_url, stretch=1)
        url_row.addWidget(self.btn_download_model)
        form.addRow(tr(self._lang, "lbl_model_url"), url_row)

        self.spin_threads = QSpinBox(tab)
        self.spin_threads.setRange(1, 16)
        self.spin_threads.setValue(self._cfg.effective_num_threads())
        form.addRow(tr(self._lang, "lbl_threads"), self.spin_threads)

        self.combo_endpoint = QComboBox(tab)
        self.combo_endpoint.addItem(tr(self._lang, "ep_realtime"), "realtime")
        self.combo_endpoint.addItem(tr(self._lang, "ep_fast"), "fast")
        self.combo_endpoint.addItem(tr(self._lang, "ep_normal"), "normal")
        self.combo_endpoint.addItem(tr(self._lang, "ep_patient"), "patient")
        ep_idx = self.combo_endpoint.findData(self._cfg.endpoint_sensitivity)
        self.combo_endpoint.setCurrentIndex(ep_idx if ep_idx >= 0 else 1)
        form.addRow(tr(self._lang, "lbl_endpoint"), self.combo_endpoint)

        vad_grid = QGridLayout()
        vad_grid.setHorizontalSpacing(10)
        vad_grid.setVerticalSpacing(6)
        self.spin_vad_silence = QDoubleSpinBox(tab)
        self.spin_vad_silence.setRange(0.2, 5.0)
        self.spin_vad_silence.setSingleStep(0.1)
        self.spin_vad_silence.setValue(float(self._cfg.vad_min_silence_sec))

        self.spin_vad_min_speech = QDoubleSpinBox(tab)
        self.spin_vad_min_speech.setRange(0.1, 3.0)
        self.spin_vad_min_speech.setSingleStep(0.05)
        self.spin_vad_min_speech.setValue(float(self._cfg.vad_min_speech_sec))

        self.spin_vad_max_speech = QDoubleSpinBox(tab)
        self.spin_vad_max_speech.setRange(5.0, 28.0)
        self.spin_vad_max_speech.setSingleStep(1.0)
        self.spin_vad_max_speech.setValue(min(28.0, float(self._cfg.vad_max_speech_sec)))

        self.spin_beam_size = QSpinBox(tab)
        self.spin_beam_size.setRange(1, 10)
        self.spin_beam_size.setValue(int(self._cfg.whisper_beam_size))

        vad_grid.addWidget(QLabel(tr(self._lang, "lbl_vad_silence"), tab), 0, 0)
        vad_grid.addWidget(self.spin_vad_silence, 0, 1)
        vad_grid.addWidget(QLabel(tr(self._lang, "lbl_vad_min_speech"), tab), 0, 2)
        vad_grid.addWidget(self.spin_vad_min_speech, 0, 3)
        vad_grid.addWidget(QLabel(tr(self._lang, "lbl_vad_max_speech"), tab), 1, 0)
        vad_grid.addWidget(self.spin_vad_max_speech, 1, 1)
        vad_grid.addWidget(QLabel(tr(self._lang, "lbl_whisper_beam"), tab), 1, 2)
        vad_grid.addWidget(self.spin_beam_size, 1, 3)
        form.addRow("Whisper / VAD:", vad_grid)

        speed_row = QHBoxLayout()
        self.btn_speed_test = QPushButton(tr(self._lang, "btn_speed_test"), tab)
        self.btn_speed_test.clicked.connect(self._on_run_speed_test)
        self.lbl_speed_result = QLabel("", tab)
        self.lbl_speed_result.setWordWrap(True)
        speed_row.addWidget(self.btn_speed_test)
        speed_row.addWidget(self.lbl_speed_result, stretch=1)
        form.addRow("", speed_row)

        v.addWidget(grp_cfg)
        scroll.setWidget(tab)
        self._tabs.addTab(scroll, tr(self._lang, "tab_models_speed"))
        self._refresh_catalog_table()

    # ------------------------------------------------------------------ Tab 4
    def _build_corrections_data_tab(self) -> None:
        tab = QWidget(self)
        v = QVBoxLayout(tab)
        v.setSpacing(8)

        note = QLabel(tr(self._lang, "corr_note"), tab)
        note.setWordWrap(True)
        v.addWidget(note)

        self._table_corr = QTableWidget(0, 3, tab)
        self._table_corr.setHorizontalHeaderLabels(
            [
                tr(self._lang, "corr_col_wrong"),
                tr(self._lang, "corr_col_right"),
                tr(self._lang, "corr_col_enabled"),
            ]
        )
        self._table_corr.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self._table_corr.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self._table_corr.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self._table_corr.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._table_corr.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        v.addWidget(self._table_corr, stretch=1)

        corr_btns = QHBoxLayout()
        btn_add = QPushButton(tr(self._lang, "btn_add"), tab)
        btn_add.clicked.connect(self._on_corr_add)
        btn_edit = QPushButton(tr(self._lang, "btn_edit"), tab)
        btn_edit.clicked.connect(self._on_corr_edit)
        btn_del = QPushButton(tr(self._lang, "btn_delete"), tab)
        btn_del.clicked.connect(self._on_corr_delete)
        btn_imp = QPushButton(tr(self._lang, "btn_import"), tab)
        btn_imp.clicked.connect(self._on_corr_import)
        btn_exp = QPushButton(tr(self._lang, "btn_export"), tab)
        btn_exp.clicked.connect(self._on_corr_export)

        corr_btns.addWidget(btn_add)
        corr_btns.addWidget(btn_edit)
        corr_btns.addWidget(btn_del)
        corr_btns.addStretch()
        corr_btns.addWidget(btn_imp)
        corr_btns.addWidget(btn_exp)
        v.addLayout(corr_btns)

        grp_data = QGroupBox(tr(self._lang, "tab_corrections_data"), tab)
        dv = QVBoxLayout(grp_data)
        self.chk_save_samples = QCheckBox(tr(self._lang, "chk_save_samples"), tab)
        self.chk_save_samples.setChecked(self._cfg.save_training_samples)
        dv.addWidget(self.chk_save_samples)

        pnote = QLabel(tr(self._lang, "privacy_samples_note"), tab)
        pnote.setWordWrap(True)
        pnote.setStyleSheet("color: #065F46;")
        dv.addWidget(pnote)

        review_row = QHBoxLayout()
        self.btn_open_review = QPushButton(tr(self._lang, "btn_open_review"), tab)
        self.btn_open_review.clicked.connect(self._on_open_review)
        review_row.addWidget(self.btn_open_review)
        review_row.addStretch()
        dv.addLayout(review_row)

        v.addWidget(grp_data)
        self._tabs.addTab(tab, tr(self._lang, "tab_corrections_data"))
        self._refresh_corrections_table()

    # ------------------------------------------------------------------ Helpers
    def _on_mode_tab1_changed(self, idx: int) -> None:
        if hasattr(self, "combo_mode_tab3"):
            self.combo_mode_tab3.blockSignals(True)
            self.combo_mode_tab3.setCurrentIndex(idx)
            self.combo_mode_tab3.blockSignals(False)
        self._sync_mode_visibility()

    def _on_mode_tab3_changed(self, idx: int) -> None:
        self.combo_mode.blockSignals(True)
        self.combo_mode.setCurrentIndex(idx)
        self.combo_mode.blockSignals(False)
        self._sync_mode_visibility()

    def _sync_mode_visibility(self) -> None:
        is_acc = self.combo_mode.currentData() == "accurate"
        self.lbl_mode_note.setVisible(is_acc)
        self.edit_initial_prompt.setEnabled(is_acc)
        self.lbl_prompt_note.setEnabled(is_acc)
        self.chk_live_word_typing.setEnabled(not is_acc)
        ram_gb = get_installed_ram_gb()
        self.lbl_ram_warn.setVisible(is_acc and 0.0 < ram_gb < 8.0)

    def _sync_bijoy_status(self) -> None:
        is_bijoy = self.combo_encoding.currentData() == "bijoy"
        self.lbl_bijoy_notice.setVisible(is_bijoy)
        installed = is_sutonny_mj_installed(QFontDatabase.families())
        if installed:
            self.lbl_sutonny_status.setText(tr(self._lang, "bijoy_font_ok"))
            self.lbl_sutonny_status.setStyleSheet("color: #065F46;")
            self.lbl_sutonny_status.setVisible(is_bijoy)
        else:
            self.lbl_sutonny_status.setText(tr(self._lang, "bijoy_font_missing"))
            self.lbl_sutonny_status.setStyleSheet(
                "background-color: #FEF3C7; color: #92400E; border: 1px solid #F59E0B; "
                "border-radius: 6px; padding: 6px;"
            )
            self.lbl_sutonny_status.setVisible(is_bijoy)

    def _on_test_mic(self) -> None:
        self.btn_mic_test.setEnabled(False)
        self.btn_mic_test.setText(tr(self._lang, "btn_mic_testing"))
        self.lbl_mic_status.setText("")
        self.repaint()

        dev_index = self.combo_mic.currentData()
        ok, level, err = test_microphone(dev_index, duration_sec=1.0)
        if not ok:
            self.lbl_mic_status.setText(tr(self._lang, "mic_test_fail", detail=err))
        elif level <= 1:
            self.lbl_mic_status.setText(tr(self._lang, "mic_test_quiet"))
        else:
            self.lbl_mic_status.setText(tr(self._lang, "mic_test_ok", level=level))

        self.btn_mic_test.setEnabled(True)
        self.btn_mic_test.setText(tr(self._lang, "btn_mic_test"))

    def _on_start_bijoy_test(self) -> None:
        if self._bijoy_timer.isActive():
            return
        self._bijoy_countdown_left = 5
        self.btn_bijoy_test.setEnabled(False)
        self.lbl_bijoy_test_status.setText(
            tr(self._lang, "bijoy_test_countdown", sec=self._bijoy_countdown_left)
        )
        self._bijoy_timer.start(1000)

    def _on_bijoy_countdown_tick(self) -> None:
        self._bijoy_countdown_left -= 1
        if self._bijoy_countdown_left > 0:
            self.lbl_bijoy_test_status.setText(
                tr(self._lang, "bijoy_test_countdown", sec=self._bijoy_countdown_left)
            )
            return

        self._bijoy_timer.stop()
        self.btn_bijoy_test.setEnabled(True)
        self._typer.type_text(
            "আমার সোনার বাংলা",
            method=str(self.combo_typing.currentData()),
            trailing_space=False,
            output_encoding="bijoy",
        )
        self.lbl_bijoy_test_status.setText(tr(self._lang, "bijoy_test_done"))

    def _on_copy_last_converted(self) -> None:
        last = self._typer.last_converted_text
        if not last:
            QMessageBox.information(self, tr(self._lang, "app_title"), tr(self._lang, "msg_nothing_copied"))
            return
        self._typer.copy_to_clipboard(last)
        QMessageBox.information(self, tr(self._lang, "app_title"), tr(self._lang, "msg_copied_last"))

    # ------------------------------------------------------------------ Catalog
    def _refresh_catalog_table(self) -> None:
        self._table_catalog.setRowCount(0)
        self.combo_whisper_model.clear()

        for row, entry in enumerate(self._catalog):
            self._table_catalog.insertRow(row)
            installed = is_entry_installed(entry)
            name_item = QTableWidgetItem(entry.display_name(self._lang))
            name_item.setToolTip(entry.display_description(self._lang))
            size_item = QTableWidgetItem(f"{int(entry.approx_size_mb)} MB")
            status_item = QTableWidgetItem(
                tr(self._lang, "cat_status_installed" if installed else "cat_status_missing")
            )
            status_item.setForeground(Qt.GlobalColor.darkGreen if installed else Qt.GlobalColor.darkRed)

            self._table_catalog.setItem(row, 0, name_item)
            self._table_catalog.setItem(row, 1, size_item)
            self._table_catalog.setItem(row, 2, status_item)

            act_widget = QWidget()
            act_layout = QHBoxLayout(act_widget)
            act_layout.setContentsMargins(2, 2, 2, 2)
            act_layout.setSpacing(4)

            btn_dl = QPushButton(tr(self._lang, "btn_download_short"))
            btn_dl.clicked.connect(lambda _=False, idx=row: self._start_catalog_download(idx))
            btn_del = QPushButton(tr(self._lang, "btn_delete_short"))
            btn_del.setEnabled(installed)
            btn_del.clicked.connect(lambda _=False, idx=row: self._delete_catalog_entry(idx))
            btn_open = QPushButton(tr(self._lang, "btn_open_folder_short"))
            btn_open.clicked.connect(lambda _=False, idx=row: self._open_catalog_folder(idx))

            act_layout.addWidget(btn_dl)
            act_layout.addWidget(btn_del)
            act_layout.addWidget(btn_open)
            self._table_catalog.setCellWidget(row, 3, act_widget)

            if entry.engine == "whisper" and installed:
                self.combo_whisper_model.addItem(entry.display_name(self._lang), entry.id)

        if self.combo_whisper_model.count() == 0:
            self.combo_whisper_model.addItem(tr(self._lang, "whisper_none_installed"), self._cfg.whisper_model_id)
        else:
            w_idx = self.combo_whisper_model.findData(self._cfg.whisper_model_id)
            if w_idx >= 0:
                self.combo_whisper_model.setCurrentIndex(w_idx)

    def _on_catalog_selection_changed(self, row: int, *_args: object) -> None:
        if 0 <= row < len(self._catalog):
            entry = self._catalog[row]
            self.edit_model_url.setText(entry.url)
            resolved = resolve_entry_dir(entry)
            if resolved is not None:
                self.edit_model_dir.setText(str(resolved))
            else:
                self.edit_model_dir.setText(str(get_appdata_models_dir() / entry.folder_name))

    def _on_download_selected_entry(self) -> None:
        row = self._table_catalog.currentRow()
        if row < 0 and self._catalog:
            row = 0
        if 0 <= row < len(self._catalog):
            self._catalog[row].url = self.edit_model_url.text().strip() or self._catalog[row].url
            save_catalog(self._catalog)
            self._start_catalog_download(row)

    def _start_catalog_download(self, row: int) -> None:
        if self._dl_worker is not None and self._dl_worker.isRunning():
            return
        if not (0 <= row < len(self._catalog)):
            return
        entry = self._catalog[row]
        if row == self._table_catalog.currentRow() and self.edit_model_url.text().strip():
            entry.url = self.edit_model_url.text().strip()
            save_catalog(self._catalog)

        self._dl_progress.setVisible(True)
        self._dl_progress.setRange(0, 100)
        self._dl_progress.setValue(0)
        self._btn_dl_cancel.setVisible(True)
        self._btn_dl_cancel.setEnabled(True)
        self._lbl_dl_status.setText(tr(self._lang, "dlg_dl_preparing"))

        worker = CatalogDownloadWorker(entry, language=self._lang)
        worker.progress_changed.connect(self._on_dl_progress)
        worker.status_changed.connect(self._lbl_dl_status.setText)
        worker.succeeded.connect(self._on_dl_succeeded)
        worker.failed.connect(self._on_dl_failed)
        self._dl_worker = worker
        worker.start()

    def _on_dl_progress(self, pct: int) -> None:
        if pct < 0:
            self._dl_progress.setRange(0, 0)
        else:
            if self._dl_progress.maximum() == 0:
                self._dl_progress.setRange(0, 100)
            self._dl_progress.setValue(pct)

    def _on_cancel_catalog_download(self) -> None:
        if self._dl_worker is not None and self._dl_worker.isRunning():
            self._btn_dl_cancel.setEnabled(False)
            self._dl_worker.cancel()

    def _on_dl_succeeded(self, entry_id: str, installed_dir: str) -> None:
        self._dl_progress.setVisible(False)
        self._btn_dl_cancel.setVisible(False)
        self._lbl_dl_status.setText(tr(self._lang, "dlg_dl_success"))
        if entry_id == "sherpa-bn-streaming":
            self._cfg.model_dir = installed_dir
            self.edit_model_dir.setText(installed_dir)
        elif entry_id == "silero-vad":
            self._cfg.vad_model_dir = installed_dir
        else:
            entry = next((e for e in self._catalog if e.id == entry_id), None)
            if entry and entry.engine == "whisper":
                self._cfg.whisper_model_id = entry_id
                self._cfg.whisper_model_dir = installed_dir
        self._refresh_catalog_table()

    def _on_dl_failed(self, category: str, detail: str) -> None:
        self._dl_progress.setVisible(False)
        self._btn_dl_cancel.setVisible(False)
        msg = format_download_error_message(self._lang, category, detail)
        self._lbl_dl_status.setText(msg.splitlines()[0])
        if category != "cancelled":
            QMessageBox.warning(self, tr(self._lang, "dlg_dl_title"), msg)

    def _delete_catalog_entry(self, row: int) -> None:
        if not (0 <= row < len(self._catalog)):
            return
        entry = self._catalog[row]
        ans = QMessageBox.question(
            self,
            tr(self._lang, "settings_title"),
            tr(self._lang, "confirm_delete_model", name=entry.display_name(self._lang)),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans == QMessageBox.StandardButton.Yes:
            delete_entry_model(entry)
            self._refresh_catalog_table()

    def _open_catalog_folder(self, row: int) -> None:
        if not (0 <= row < len(self._catalog)):
            return
        entry = self._catalog[row]
        target = resolve_entry_dir(entry) or (get_appdata_models_dir() / entry.folder_name)
        target.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))

    def _on_browse_model(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self,
            tr(self._lang, "lbl_model_dir"),
            str(self._cfg.resolved_model_dir()),
        )
        if chosen:
            self.edit_model_dir.setText(chosen)

    def _on_run_speed_test(self) -> None:
        if self._speed_worker is not None and self._speed_worker.isRunning():
            return
        temp_cfg = self._collect_config_copy()
        self.btn_speed_test.setEnabled(False)
        self.lbl_speed_result.setText(tr(self._lang, "speed_test_running"))
        worker = _SpeedTestWorker(
            temp_cfg,
            cached_sherpa=self._cached_sherpa,
            cached_whisper=self._cached_whisper,
        )
        worker.finished_result.connect(self._on_speed_test_finished)
        self._speed_worker = worker
        worker.start()

    def _on_speed_test_finished(
        self, ok: bool, elapsed: float, dur: float, _text: str, err: str
    ) -> None:
        self.btn_speed_test.setEnabled(True)
        if not ok:
            self.lbl_speed_result.setText(tr(self._lang, "speed_test_failed", detail=err))
            return
        rtf = elapsed / max(0.1, dur)
        key = "speed_test_result_fast" if rtf <= 1.0 else "speed_test_result_slow"
        self.lbl_speed_result.setText(tr(self._lang, key, elapsed=elapsed, dur=dur, rtf=rtf))

    # ------------------------------------------------------------------ Corrections
    def _refresh_corrections_table(self) -> None:
        entries = self._corrections.entries
        self._table_corr.setRowCount(0)
        for row, entry in enumerate(entries):
            self._table_corr.insertRow(row)
            self._table_corr.setItem(row, 0, QTableWidgetItem(entry.wrong))
            self._table_corr.setItem(row, 1, QTableWidgetItem(entry.right))
            chk = QCheckBox()
            chk.setChecked(entry.enabled)
            chk.toggled.connect(lambda checked, idx=row: self._on_corr_toggled(idx, checked))
            wrap = QWidget()
            hl = QHBoxLayout(wrap)
            hl.setContentsMargins(0, 0, 0, 0)
            hl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            hl.addWidget(chk)
            self._table_corr.setCellWidget(row, 2, wrap)

    def _on_corr_toggled(self, row: int, enabled: bool) -> None:
        entries = self._corrections.entries
        if 0 <= row < len(entries):
            entries[row].enabled = enabled
            self._corrections.set_entries(entries)
            self._corrections.save()
            if self._on_corrections_changed is not None:
                self._on_corrections_changed()

    def _on_corr_add(self) -> None:
        dlg = _CorrectionEditDialog(self._lang, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            w = dlg.edit_wrong.text().strip()
            r = dlg.edit_right.text().strip()
            if w:
                self._corrections.add_or_update(w, r, dlg.chk_enabled.isChecked())
                self._corrections.save()
                self._refresh_corrections_table()
                if self._on_corrections_changed is not None:
                    self._on_corrections_changed()

    def _on_corr_edit(self) -> None:
        row = self._table_corr.currentRow()
        entries = self._corrections.entries
        if not (0 <= row < len(entries)):
            return
        cur = entries[row]
        dlg = _CorrectionEditDialog(self._lang, cur.wrong, cur.right, cur.enabled, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            w = dlg.edit_wrong.text().strip()
            r = dlg.edit_right.text().strip()
            if w:
                entries[row] = CorrectionEntry(wrong=w, right=r, enabled=dlg.chk_enabled.isChecked())
                self._corrections.set_entries(entries)
                self._corrections.save()
                self._refresh_corrections_table()
                if self._on_corrections_changed is not None:
                    self._on_corrections_changed()

    def _on_corr_delete(self) -> None:
        row = self._table_corr.currentRow()
        if row >= 0:
            self._corrections.remove_at(row)
            self._corrections.save()
            self._refresh_corrections_table()
            if self._on_corrections_changed is not None:
                self._on_corrections_changed()

    def _on_corr_import(self) -> None:
        src, _ = QFileDialog.getOpenFileName(
            self,
            tr(self._lang, "btn_import"),
            str(Path.home()),
            "Corrections (*.json *.csv)",
        )
        if not src:
            return
        try:
            count = self._corrections.import_file(Path(src), merge=True)
            self._corrections.save()
            self._refresh_corrections_table()
            if self._on_corrections_changed is not None:
                self._on_corrections_changed()
            QMessageBox.information(
                self, tr(self._lang, "settings_title"), tr(self._lang, "corr_import_ok", count=count)
            )
        except Exception as exc:
            QMessageBox.warning(self, tr(self._lang, "settings_title"), str(exc))

    def _on_corr_export(self) -> None:
        dest, _ = QFileDialog.getSaveFileName(
            self,
            tr(self._lang, "btn_export"),
            str(Path.home() / "bangla_corrections.json"),
            "JSON (*.json);;CSV (*.csv)",
        )
        if not dest:
            return
        try:
            p = Path(dest)
            self._corrections.export_file(p)
            QMessageBox.information(
                self, tr(self._lang, "settings_title"), tr(self._lang, "corr_export_ok", path=str(p))
            )
        except Exception as exc:
            QMessageBox.warning(self, tr(self._lang, "settings_title"), str(exc))

    def _on_open_review(self) -> None:
        dlg = ReviewDialog(
            collector=self._collector,
            corrections=self._corrections,
            language=self._lang,
            on_corrections_changed=self._on_corrections_changed,
            parent=self,
        )
        dlg.exec()
        self._refresh_corrections_table()

    # ------------------------------------------------------------------ Save
    def _build_hotkey_string(self) -> str:
        mods: list[str] = []
        if self.chk_ctrl.isChecked():
            mods.append("Ctrl")
        if self.chk_alt.isChecked():
            mods.append("Alt")
        if self.chk_shift.isChecked():
            mods.append("Shift")
        key = self.combo_key.currentText()
        if not mods and not key.upper().startswith("F"):
            mods = ["Ctrl", "Alt"]
        return "+".join([*mods, key])

    def _collect_config_copy(self) -> AppConfig:
        cfg = copy.deepcopy(self._cfg)
        cfg.language = str(self.combo_lang.currentData())
        cfg.recognition_mode = str(self.combo_mode.currentData())
        dev_idx = self.combo_mic.currentData()
        cfg.mic_device_index = int(dev_idx) if dev_idx is not None else None
        cfg.mic_device_name = self.combo_mic.currentText() if dev_idx is not None else ""
        cfg.hotkey = self._build_hotkey_string()
        cfg.output_encoding = str(self.combo_encoding.currentData())
        cfg.typing_method = str(self.combo_typing.currentData())
        cfg.live_word_typing = self.chk_live_word_typing.isChecked()
        cfg.trailing_space = self.chk_trailing_space.isChecked()
        cfg.start_with_windows = self.chk_start_windows.isChecked()

        cfg.whisper_initial_prompt = self.edit_initial_prompt.text().strip()
        chosen_whisper_id = str(self.combo_whisper_model.currentData() or cfg.whisper_model_id)
        cfg.whisper_model_id = chosen_whisper_id
        w_entry = next((e for e in self._catalog if e.id == chosen_whisper_id), None)
        if w_entry is not None:
            w_dir = resolve_entry_dir(w_entry)
            cfg.whisper_model_dir = str(w_dir) if w_dir else f"models/{w_entry.folder_name}"

        vad_entry = next((e for e in self._catalog if e.id == "silero-vad"), None)
        if vad_entry is not None:
            v_dir = resolve_entry_dir(vad_entry)
            if v_dir:
                cfg.vad_model_dir = str(v_dir)

        cfg.num_threads = int(self.spin_threads.value())
        cfg.apply_endpoint_preset(str(self.combo_endpoint.currentData()))
        cfg.vad_min_silence_sec = float(self.spin_vad_silence.value())
        cfg.vad_min_speech_sec = float(self.spin_vad_min_speech.value())
        cfg.vad_max_speech_sec = min(28.0, float(self.spin_vad_max_speech.value()))
        cfg.whisper_beam_size = int(self.spin_beam_size.value())
        cfg.save_training_samples = self.chk_save_samples.isChecked()

        # Persist edited catalog URL if a catalog row is active
        row = self._table_catalog.currentRow()
        if 0 <= row < len(self._catalog):
            edited_url = self.edit_model_url.text().strip()
            if edited_url:
                self._catalog[row].url = edited_url
                save_catalog(self._catalog)
                if self._catalog[row].id == "sherpa-bn-streaming":
                    cfg.model_download_url = edited_url

        if self.edit_model_dir.text().strip():
            # Only overwrite sherpa model_dir when selected row is sherpa or user browsed custom
            if row < 0 or (0 <= row < len(self._catalog) and self._catalog[row].engine == "sherpa"):
                cfg.model_dir = self.edit_model_dir.text().strip()
        return cfg

    def _on_save(self) -> None:
        self._cfg = self._collect_config_copy()
        self.accept()

    def updated_config(self) -> AppConfig:
        return self._cfg

    def closeEvent(self, event: object) -> None:
        self._bijoy_timer.stop()
        if self._dl_worker is not None and self._dl_worker.isRunning():
            self._dl_worker.cancel()
            self._dl_worker.wait(2000)
        if self._speed_worker is not None and self._speed_worker.isRunning():
            self._speed_worker.wait(1000)
        super().closeEvent(event)  # type: ignore[arg-type]
