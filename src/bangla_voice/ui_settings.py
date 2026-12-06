"""Native-styled Settings dialog for microphone, hotkey, Bijoy/Unicode, live typing, and model."""

from __future__ import annotations

import copy
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from bangla_voice.audio import list_input_devices, test_microphone
from bangla_voice.config import AppConfig
from bangla_voice.model_manager import ModelDownloadDialog
from bangla_voice.strings_bn import tr

HOTKEY_KEYS = [
    *[chr(c) for c in range(ord("A"), ord("Z") + 1)],
    *[str(d) for d in range(0, 10)],
    *[f"F{i}" for i in range(1, 13)],
    "Space",
]


class SettingsDialog(QDialog):
    """Modal settings window with clean native Windows layout."""

    def __init__(self, cfg: AppConfig, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._cfg = copy.deepcopy(cfg)
        self._lang = cfg.language

        self.setWindowTitle(tr(self._lang, "settings_title"))
        self.setMinimumWidth(600)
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
            QLineEdit, QComboBox, QSpinBox {
                border: 1px solid #CBD5E1;
                border-radius: 6px;
                padding: 5px 8px;
                background-color: #FFFFFF;
                min-height: 22px;
            }
            QPushButton {
                border: 1px solid #CBD5E1;
                border-radius: 6px;
                padding: 6px 14px;
                background-color: #F1F5F9;
                font-weight: 500;
            }
            QPushButton:hover { background-color: #E2E8F0; }
            """
        )

        root = QVBoxLayout(self)
        root.setSpacing(12)

        # Group 1: Voice, Microphone & Hotkey
        grp_voice = QGroupBox("ভয়েস ও হটকি" if self._lang == "bn" else "Voice & Hotkey", self)
        form_voice = QFormLayout(grp_voice)
        form_voice.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        self.combo_lang = QComboBox(self)
        self.combo_lang.addItem(tr(self._lang, "lang_bn"), "bn")
        self.combo_lang.addItem(tr(self._lang, "lang_en"), "en")
        self.combo_lang.setCurrentIndex(0 if self._cfg.language == "bn" else 1)
        form_voice.addRow(tr(self._lang, "lbl_language"), self.combo_lang)

        mic_row = QHBoxLayout()
        self.combo_mic = QComboBox(self)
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

        self.btn_mic_test = QPushButton(tr(self._lang, "btn_mic_test"), self)
        self.btn_mic_test.clicked.connect(self._on_test_mic)
        mic_row.addWidget(self.combo_mic, stretch=1)
        mic_row.addWidget(self.btn_mic_test)
        form_voice.addRow(tr(self._lang, "lbl_mic"), mic_row)

        self.lbl_mic_status = QLabel("", self)
        self.lbl_mic_status.setWordWrap(True)
        form_voice.addRow("", self.lbl_mic_status)

        hk_row = QHBoxLayout()
        self.chk_ctrl = QCheckBox("Ctrl", self)
        self.chk_alt = QCheckBox("Alt", self)
        self.chk_shift = QCheckBox("Shift", self)
        self.combo_key = QComboBox(self)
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
        hk_row.addWidget(QLabel(tr(self._lang, "lbl_key"), self))
        hk_row.addWidget(self.combo_key)
        hk_row.addStretch()
        form_voice.addRow(tr(self._lang, "lbl_hotkey"), hk_row)
        root.addWidget(grp_voice)

        # Group 2: Typing & Bijoy Output
        grp_typing = QGroupBox("টাইপিং ও বিজয় কনভার্টার" if self._lang == "bn" else "Typing & Bijoy Converter", self)
        form_typing = QFormLayout(grp_typing)
        form_typing.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        self.combo_encoding = QComboBox(self)
        self.combo_encoding.addItem(tr(self._lang, "enc_unicode"), "unicode")
        self.combo_encoding.addItem(tr(self._lang, "enc_bijoy"), "bijoy")
        self.combo_encoding.setCurrentIndex(0 if self._cfg.output_encoding != "bijoy" else 1)
        form_typing.addRow(tr(self._lang, "lbl_output_encoding"), self.combo_encoding)

        self.combo_typing = QComboBox(self)
        self.combo_typing.addItem(tr(self._lang, "method_unicode"), "unicode")
        self.combo_typing.addItem(tr(self._lang, "method_clipboard"), "clipboard")
        self.combo_typing.setCurrentIndex(0 if self._cfg.typing_method != "clipboard" else 1)
        form_typing.addRow(tr(self._lang, "lbl_typing_method"), self.combo_typing)

        self.chk_live_word_typing = QCheckBox(tr(self._lang, "chk_live_word_typing"), self)
        self.chk_live_word_typing.setChecked(self._cfg.live_word_typing)
        form_typing.addRow("", self.chk_live_word_typing)

        self.chk_trailing_space = QCheckBox(tr(self._lang, "chk_trailing_space"), self)
        self.chk_trailing_space.setChecked(self._cfg.trailing_space)
        form_typing.addRow("", self.chk_trailing_space)

        self.chk_start_windows = QCheckBox(tr(self._lang, "chk_start_windows"), self)
        self.chk_start_windows.setChecked(self._cfg.start_with_windows)
        form_typing.addRow("", self.chk_start_windows)
        root.addWidget(grp_typing)

        # Group 3: Model & Engine
        grp_model = QGroupBox("মডেল ও স্পিড" if self._lang == "bn" else "Model & Engine", self)
        form_model = QFormLayout(grp_model)
        form_model.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        model_row = QHBoxLayout()
        self.edit_model_dir = QLineEdit(self._cfg.model_dir, self)
        self.btn_browse_model = QPushButton(tr(self._lang, "btn_browse"), self)
        self.btn_browse_model.clicked.connect(self._on_browse_model)
        model_row.addWidget(self.edit_model_dir, stretch=1)
        model_row.addWidget(self.btn_browse_model)
        form_model.addRow(tr(self._lang, "lbl_model_dir"), model_row)

        url_row = QHBoxLayout()
        self.edit_model_url = QLineEdit(self._cfg.model_download_url, self)
        self.btn_download_model = QPushButton(tr(self._lang, "btn_download_model"), self)
        self.btn_download_model.clicked.connect(self._on_download_model)
        url_row.addWidget(self.edit_model_url, stretch=1)
        url_row.addWidget(self.btn_download_model)
        form_model.addRow(tr(self._lang, "lbl_model_url"), url_row)

        self.spin_threads = QSpinBox(self)
        self.spin_threads.setRange(1, 16)
        self.spin_threads.setValue(self._cfg.effective_num_threads())
        form_model.addRow(tr(self._lang, "lbl_threads"), self.spin_threads)

        self.combo_endpoint = QComboBox(self)
        self.combo_endpoint.addItem(tr(self._lang, "ep_realtime"), "realtime")
        self.combo_endpoint.addItem(tr(self._lang, "ep_fast"), "fast")
        self.combo_endpoint.addItem(tr(self._lang, "ep_normal"), "normal")
        self.combo_endpoint.addItem(tr(self._lang, "ep_patient"), "patient")
        ep_idx = self.combo_endpoint.findData(self._cfg.endpoint_sensitivity)
        self.combo_endpoint.setCurrentIndex(ep_idx if ep_idx >= 0 else 1)
        form_model.addRow(tr(self._lang, "lbl_endpoint"), self.combo_endpoint)
        root.addWidget(grp_model)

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

    def _on_browse_model(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self,
            tr(self._lang, "lbl_model_dir"),
            str(self._cfg.resolved_model_dir()),
        )
        if chosen:
            self.edit_model_dir.setText(chosen)

    def _on_download_model(self) -> None:
        temp_cfg = copy.deepcopy(self._cfg)
        url = self.edit_model_url.text().strip()
        if url:
            temp_cfg.model_download_url = url
        dlg = ModelDownloadDialog(temp_cfg, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.downloaded_model_dir:
            self.edit_model_dir.setText(dlg.downloaded_model_dir)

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

    def _on_save(self) -> None:
        self._cfg.language = str(self.combo_lang.currentData())
        dev_idx = self.combo_mic.currentData()
        self._cfg.mic_device_index = int(dev_idx) if dev_idx is not None else None
        self._cfg.mic_device_name = (
            self.combo_mic.currentText() if dev_idx is not None else ""
        )
        self._cfg.hotkey = self._build_hotkey_string()
        self._cfg.output_encoding = str(self.combo_encoding.currentData())
        self._cfg.typing_method = str(self.combo_typing.currentData())
        self._cfg.live_word_typing = self.chk_live_word_typing.isChecked()
        self._cfg.trailing_space = self.chk_trailing_space.isChecked()
        self._cfg.start_with_windows = self.chk_start_windows.isChecked()
        self._cfg.model_dir = self.edit_model_dir.text().strip() or self._cfg.model_dir
        self._cfg.model_download_url = self.edit_model_url.text().strip() or self._cfg.model_download_url
        self._cfg.num_threads = int(self.spin_threads.value())
        self._cfg.apply_endpoint_preset(str(self.combo_endpoint.currentData()))
        self.accept()

    def updated_config(self) -> AppConfig:
        return self._cfg
