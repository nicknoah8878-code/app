"""Review & Training Samples dialog for auditing, playing, correcting, and exporting local data."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from bangla_voice.corrections import CorrectionDictionary
from bangla_voice.sample_collector import BufferedSample, SampleCollector, TARGET_SAMPLE_RATE
from bangla_voice.strings_bn import tr

logger = logging.getLogger(__name__)


class ReviewDialog(QDialog):
    """Allows the user to play, correct, save samples locally, and add corrections."""

    def __init__(
        self,
        collector: SampleCollector,
        corrections: CorrectionDictionary,
        language: str = "bn",
        on_corrections_changed: Optional[Callable[[], None]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._collector = collector
        self._corrections = corrections
        self._lang = language
        self._on_corrections_changed = on_corrections_changed
        self._items: list[BufferedSample] = []

        self.setWindowTitle(tr(self._lang, "review_title"))
        self.setMinimumSize(720, 500)

        root = QVBoxLayout(self)
        root.setSpacing(10)

        privacy = QLabel(tr(self._lang, "review_privacy_note"), self)
        privacy.setWordWrap(True)
        privacy.setStyleSheet(
            "background-color: #ECFDF5; color: #065F46; border: 1px solid #A7F3D0; "
            "border-radius: 6px; padding: 8px;"
        )
        root.addWidget(privacy)

        self._lbl_status = QLabel("", self)
        root.addWidget(self._lbl_status)

        body = QHBoxLayout()
        self._list = QListWidget(self)
        self._list.currentRowChanged.connect(self._on_select_row)
        body.addWidget(self._list, stretch=2)

        right = QVBoxLayout()
        self._lbl_model_text = QLabel(tr(self._lang, "review_lbl_model_text"), self)
        self._lbl_raw_preview = QLabel("—", self)
        self._lbl_raw_preview.setWordWrap(True)
        self._lbl_raw_preview.setStyleSheet("color: #475569; padding: 4px; background: #F1F5F9; border-radius: 4px;")

        self._lbl_edit = QLabel(tr(self._lang, "review_lbl_corrected"), self)
        self._edit_text = QTextEdit(self)
        self._edit_text.setMaximumHeight(110)

        play_save_row = QHBoxLayout()
        self._btn_play = QPushButton(tr(self._lang, "review_btn_play"), self)
        self._btn_play.clicked.connect(self._on_play)
        self._btn_save_sample = QPushButton(tr(self._lang, "review_btn_save"), self)
        self._btn_save_sample.clicked.connect(self._on_save_sample)
        self._btn_add_corr = QPushButton(tr(self._lang, "review_btn_add_correction"), self)
        self._btn_add_corr.clicked.connect(self._on_add_as_correction)

        play_save_row.addWidget(self._btn_play)
        play_save_row.addWidget(self._btn_save_sample)
        play_save_row.addWidget(self._btn_add_corr)

        right.addWidget(self._lbl_model_text)
        right.addWidget(self._lbl_raw_preview)
        right.addWidget(self._lbl_edit)
        right.addWidget(self._edit_text)
        right.addLayout(play_save_row)
        right.addStretch()
        body.addLayout(right, stretch=3)
        root.addLayout(body, stretch=1)

        footer = QHBoxLayout()
        self._btn_open_folder = QPushButton(tr(self._lang, "review_btn_open_folder"), self)
        self._btn_open_folder.clicked.connect(self._on_open_folder)
        self._btn_export_zip = QPushButton(tr(self._lang, "review_btn_export_zip"), self)
        self._btn_export_zip.clicked.connect(self._on_export_zip)
        self._btn_delete_all = QPushButton(tr(self._lang, "review_btn_delete_all"), self)
        self._btn_delete_all.setStyleSheet("color: #B91C1C;")
        self._btn_delete_all.clicked.connect(self._on_delete_all)
        self._btn_refresh = QPushButton(tr(self._lang, "btn_refresh"), self)
        self._btn_refresh.clicked.connect(self.reload_list)
        self._btn_close = QPushButton(tr(self._lang, "btn_close"), self)
        self._btn_close.clicked.connect(self.accept)

        footer.addWidget(self._btn_open_folder)
        footer.addWidget(self._btn_export_zip)
        footer.addWidget(self._btn_delete_all)
        footer.addStretch()
        footer.addWidget(self._btn_refresh)
        footer.addWidget(self._btn_close)
        root.addLayout(footer)

        self.reload_list()

    def reload_list(self) -> None:
        self._items = self._collector.list_recent()
        self._list.clear()
        saved_count = self._collector.count_saved_samples()
        self._lbl_status.setText(
            tr(
                self._lang,
                "review_status_summary",
                recent=len(self._items),
                saved=saved_count,
                enabled=tr(self._lang, "lbl_on" if self._collector.enabled else "lbl_off"),
            )
        )
        for item in self._items:
            mark = "✓ " if item.saved else ""
            preview = item.model_text if len(item.model_text) <= 45 else item.model_text[:44] + "…"
            li = QListWidgetItem(f"{mark}[{item.duration_seconds:.1f}s] {preview}")
            li.setData(Qt.ItemDataRole.UserRole, item.phrase_id)
            self._list.addItem(li)

        has_items = len(self._items) > 0
        self._btn_play.setEnabled(has_items)
        self._btn_save_sample.setEnabled(has_items)
        self._btn_add_corr.setEnabled(has_items)
        if has_items:
            self._list.setCurrentRow(0)
        else:
            self._lbl_raw_preview.setText(tr(self._lang, "review_empty_list"))
            self._edit_text.clear()

    def _selected_item(self) -> Optional[BufferedSample]:
        row = self._list.currentRow()
        if 0 <= row < len(self._items):
            return self._items[row]
        return None

    def _on_select_row(self, row: int) -> None:
        if 0 <= row < len(self._items):
            item = self._items[row]
            self._lbl_raw_preview.setText(item.model_text)
            self._edit_text.setPlainText(item.corrected_text or item.model_text)

    def _on_play(self) -> None:
        item = self._selected_item()
        if item is None:
            return
        try:
            import sounddevice as sd

            sd.stop()
            sd.play(item.samples_16k, samplerate=TARGET_SAMPLE_RATE, blocking=False)
        except Exception as exc:
            logger.warning("Audio playback failed: %s", exc)
            QMessageBox.warning(self, tr(self._lang, "review_title"), str(exc))

    def _on_save_sample(self) -> None:
        item = self._selected_item()
        if item is None:
            return
        corrected = self._edit_text.toPlainText().strip()
        if not corrected:
            return
        if self._collector.queue_save(item.phrase_id, corrected):
            self._collector.flush(timeout=2.0)
            self.reload_list()
            QMessageBox.information(self, tr(self._lang, "review_title"), tr(self._lang, "review_saved_ok"))

    def _on_add_as_correction(self) -> None:
        item = self._selected_item()
        if item is None:
            return
        wrong = item.model_text.strip()
        right = self._edit_text.toPlainText().strip()
        if not wrong or not right:
            return
        self._corrections.add_or_update(wrong=wrong, right=right, enabled=True)
        self._corrections.save()
        if self._on_corrections_changed is not None:
            self._on_corrections_changed()
        QMessageBox.information(
            self,
            tr(self._lang, "review_title"),
            tr(self._lang, "review_added_correction", wrong=wrong, right=right),
        )

    def _on_open_folder(self) -> None:
        d = self._collector.dataset_dir
        d.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(d)))

    def _on_export_zip(self) -> None:
        default_name = str(Path.home() / "bangla-voice-dataset.zip")
        dest, _ = QFileDialog.getSaveFileName(
            self,
            tr(self._lang, "review_btn_export_zip"),
            default_name,
            "ZIP Archives (*.zip)",
        )
        if not dest:
            return
        try:
            out = self._collector.export_zip(Path(dest))
            QMessageBox.information(
                self,
                tr(self._lang, "review_title"),
                tr(self._lang, "review_exported_ok", path=str(out)),
            )
        except Exception as exc:
            QMessageBox.warning(self, tr(self._lang, "review_title"), str(exc))

    def _on_delete_all(self) -> None:
        reply = QMessageBox.question(
            self,
            tr(self._lang, "review_title"),
            tr(self._lang, "review_confirm_delete"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self._collector.delete_all_samples()
            self.reload_list()
