"""Main Qt application: single-instance, always-on floating bar, tray icon, dual ASR engines, corrections, and sample collector."""

from __future__ import annotations

import logging
import sys
from typing import Any, Optional

from PySide6.QtCore import QObject, QTimer, Qt
from PySide6.QtGui import QAction, QColor, QFont, QFontDatabase, QIcon, QPainter, QPixmap
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from bangla_voice import __version__
from bangla_voice.audio import resolve_device_index
from bangla_voice.bijoy_converter import is_sutonny_mj_installed
from bangla_voice.config import (
    AppConfig,
    get_installed_ram_gb,
    load_config,
    resolve_resource_path,
    save_config,
    set_start_with_windows,
    setup_logging,
)
from bangla_voice.corrections import CorrectionDictionary
from bangla_voice.engines.base import SpeechEngineWorker
from bangla_voice.engines.sherpa_engine import SherpaEngine
from bangla_voice.engines.whisper_engine import WhisperEngine
from bangla_voice.hotkey import GlobalHotkey
from bangla_voice.model_manager import (
    ensure_appdata_catalog,
    load_catalog,
    prompt_and_download_entry,
    prompt_and_download_model,
)
from bangla_voice.sample_collector import SampleCollector
from bangla_voice.strings_bn import tr
from bangla_voice.typer import TextTyper
from bangla_voice.ui_overlay import FloatingOverlay
from bangla_voice.ui_review import ReviewDialog
from bangla_voice.ui_settings import SettingsDialog

SINGLE_INSTANCE_NAME = "BanglaVoiceTyping_SingleInstance_v1"
logger = logging.getLogger(__name__)


def _load_bundled_bengali_font(app: QApplication) -> None:
    """Load Noto Sans Bengali from assets/fonts if present, else rely on Windows fonts."""
    fonts_dir = resolve_resource_path("assets/fonts")
    if fonts_dir.is_dir():
        for font_file in sorted(fonts_dir.iterdir()):
            if font_file.suffix.lower() in (".ttf", ".otf"):
                font_id = QFontDatabase.addApplicationFont(str(font_file))
                if font_id >= 0:
                    families = QFontDatabase.applicationFontFamilies(font_id)
                    if families:
                        app.setFont(QFont(families[0], 10))
                        logger.info("Loaded bundled font: %s (%s)", font_file.name, families[0])
                        return
    for fallback in ("Nirmala UI", "Vrinda", "Segoe UI"):
        if fallback in QFontDatabase.families():
            app.setFont(QFont(fallback, 10))
            return


def _make_tray_icon(listening: bool) -> QIcon:
    """Load tray PNG from assets/icons or draw a crisp fallback circle icon."""
    filename = "tray_listening.png" if listening else "tray_idle.png"
    icon_path = resolve_resource_path(f"assets/icons/{filename}")
    if icon_path.is_file():
        icon = QIcon(str(icon_path))
        if not icon.isNull():
            return icon

    pix = QPixmap(32, 32)
    pix.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(220, 38, 38) if listening else QColor(107, 114, 128))
    painter.drawEllipse(2, 2, 28, 28)
    painter.setBrush(QColor(255, 255, 255))
    painter.drawRoundedRect(12, 7, 8, 12, 4, 4)
    painter.drawRect(15, 19, 2, 5)
    painter.drawRect(11, 24, 10, 2)
    painter.end()
    return QIcon(pix)


class BanglaVoiceApp(QObject):
    """Coordinates overlay, system tray, hotkey, dual ASR engines, corrections, sample saving, and typing."""

    def __init__(self, app: QApplication, cfg: AppConfig) -> None:
        super().__init__()
        self._app = app
        self._cfg = cfg
        self._listening = False
        self._worker: Optional[SpeechEngineWorker] = None

        self._cached_sherpa: Optional[object] = None
        self._cached_sherpa_sig: Optional[tuple[str, int, float, float, float]] = None
        self._cached_whisper: Optional[object] = None
        self._cached_whisper_sig: Optional[tuple[str, int]] = None

        ensure_appdata_catalog()
        self._corrections = CorrectionDictionary()
        self._collector = SampleCollector(enabled=self._cfg.save_training_samples)

        self._icon_idle = _make_tray_icon(listening=False)
        self._icon_listening = _make_tray_icon(listening=True)

        self._tray = QSystemTrayIcon(self._icon_idle, self)
        self._menu = QMenu()
        self._act_toggle = QAction(self)
        self._act_show_bar = QAction(self)
        self._act_encoding = QAction(self)
        self._act_switch_mode = QAction(self)
        self._act_review = QAction(self)
        self._act_settings = QAction(self)
        self._act_about = QAction(self)
        self._act_quit = QAction(self)

        self._act_toggle.triggered.connect(self.toggle_listening)
        self._act_show_bar.triggered.connect(self.toggle_floating_bar)
        self._act_encoding.triggered.connect(self.toggle_output_encoding)
        self._act_switch_mode.triggered.connect(self.toggle_recognition_mode)
        self._act_review.triggered.connect(self.open_review)
        self._act_settings.triggered.connect(self.open_settings)
        self._act_about.triggered.connect(self.show_about)
        self._act_quit.triggered.connect(self.quit_app)

        self._menu.addAction(self._act_toggle)
        self._menu.addAction(self._act_show_bar)
        self._menu.addAction(self._act_encoding)
        self._menu.addAction(self._act_switch_mode)
        self._menu.addAction(self._act_review)
        self._menu.addSeparator()
        self._menu.addAction(self._act_settings)
        self._menu.addAction(self._act_about)
        self._menu.addSeparator()
        self._menu.addAction(self._act_quit)

        self._tray.setContextMenu(self._menu)
        self._tray.activated.connect(self._on_tray_activated)

        self._overlay = FloatingOverlay(
            language=self._cfg.language,
            hotkey=self._cfg.hotkey,
            output_encoding=self._cfg.output_encoding,
            saved_x=self._cfg.overlay_x,
            saved_y=self._cfg.overlay_y,
        )
        self._overlay.toggle_clicked.connect(self.toggle_listening)
        self._overlay.encoding_toggled.connect(self.toggle_output_encoding)
        self._overlay.settings_clicked.connect(self.open_settings)
        self._overlay.hide_clicked.connect(self.hide_floating_bar)
        self._overlay.position_changed.connect(self._on_overlay_moved)

        self._typer = TextTyper(self)
        self._typer.admin_required.connect(self._on_admin_required)
        self._typer.typing_failed.connect(self._on_typing_failed)

        self._hotkey = GlobalHotkey(self._app, self)
        self._hotkey.triggered.connect(self.toggle_listening)

        self._refresh_ui_texts()
        self._tray.show()
        self._overlay.show()

        ok, err = self._hotkey.register(self._cfg.hotkey)
        if not ok:
            self._notify_error(
                tr(self._cfg.language, "err_hotkey_title"),
                tr(self._cfg.language, "err_hotkey_body", hotkey=self._cfg.hotkey),
            )
            logger.warning("Initial hotkey registration failed: %s", err)

        if self._cfg.recognition_mode == "fast" and self._cfg.missing_model_files():
            QTimer.singleShot(250, self._offer_fast_model_download)
        elif self._cfg.recognition_mode == "accurate" and self._cfg.missing_whisper_mode_requirements():
            QTimer.singleShot(250, self._offer_accurate_model_downloads)

    def _offer_fast_model_download(self) -> bool:
        try:
            catalog = load_catalog()
            entry = next((e for e in catalog if e.id == "sherpa-bn-streaming"), None)
        except Exception:
            entry = None

        downloaded_dir = (
            prompt_and_download_entry(entry, self._cfg.language)
            if entry is not None
            else prompt_and_download_model(self._cfg)
        )
        if downloaded_dir:
            self._cfg.model_dir = downloaded_dir
            save_config(self._cfg)
            self._cached_sherpa = None
            self._cached_sherpa_sig = None
            return True
        return False

    def _offer_accurate_model_downloads(self) -> bool:
        missing_ids = self._cfg.missing_whisper_mode_requirements()
        if not missing_ids:
            return True
        try:
            catalog = load_catalog()
        except Exception as exc:
            self._notify_error(tr(self._lang_code, "app_title"), str(exc))
            return False

        ram_gb = get_installed_ram_gb()
        ram_note = (
            tr(self._lang_code, "whisper_ram_warning", ram=ram_gb)
            if 0.0 < ram_gb < 8.0
            else ""
        )

        for req_id in missing_ids:
            entry = next((e for e in catalog if e.id == req_id), None)
            if entry is None:
                continue
            note = ram_note if entry.engine == "whisper" else ""
            installed = prompt_and_download_entry(entry, self._lang_code, extra_note=note)
            if not installed:
                return False
            if entry.id == "silero-vad":
                self._cfg.vad_model_dir = installed
            elif entry.engine == "whisper":
                self._cfg.whisper_model_id = entry.id
                self._cfg.whisper_model_dir = installed
                self._cached_whisper = None
                self._cached_whisper_sig = None
            save_config(self._cfg)
        return not bool(self._cfg.missing_whisper_mode_requirements())

    @property
    def _lang_code(self) -> str:
        return self._cfg.language

    def _sherpa_signature(self) -> tuple[str, int, float, float, float]:
        return (
            str(self._cfg.resolved_model_dir()),
            self._cfg.effective_num_threads(),
            self._cfg.rule1_min_trailing_silence,
            self._cfg.rule2_min_trailing_silence,
            self._cfg.rule3_min_utterance_length,
        )

    def _whisper_signature(self) -> tuple[str, int]:
        return (
            str(self._cfg.resolved_whisper_model_dir()),
            self._cfg.effective_num_threads(),
        )

    def _refresh_ui_texts(self) -> None:
        lang = self._cfg.language
        hk = self._cfg.hotkey
        self._act_toggle.setText(tr(lang, "menu_stop" if self._listening else "menu_start", hotkey=hk))
        self._act_show_bar.setText(
            tr(lang, "menu_hide_bar" if self._overlay.isVisible() else "menu_show_bar")
        )
        self._act_encoding.setText(
            tr(lang, "menu_encoding_bijoy" if self._cfg.output_encoding == "bijoy" else "menu_encoding_unicode")
        )
        self._act_switch_mode.setText(
            tr(lang, "menu_mode_accurate" if self._cfg.recognition_mode == "accurate" else "menu_mode_fast")
        )
        self._act_review.setText(tr(lang, "menu_review"))
        self._act_settings.setText(tr(lang, "menu_settings"))
        self._act_about.setText(tr(lang, "menu_about"))
        self._act_quit.setText(tr(lang, "menu_quit"))
        self._tray.setIcon(self._icon_listening if self._listening else self._icon_idle)
        self._tray.setToolTip(tr(lang, "tray_listening" if self._listening else "tray_idle", hotkey=hk))
        self._overlay.set_config_state(lang, hk, self._cfg.output_encoding)

    def _on_overlay_moved(self, x: int, y: int) -> None:
        self._cfg.overlay_x = x
        self._cfg.overlay_y = y
        save_config(self._cfg)

    def show_floating_bar(self) -> None:
        self._overlay.show()
        self._refresh_ui_texts()

    def hide_floating_bar(self) -> None:
        self._overlay.hide()
        self._refresh_ui_texts()

    def toggle_floating_bar(self) -> None:
        if self._overlay.isVisible():
            self._overlay.hide()
        else:
            self._overlay.show()
        self._refresh_ui_texts()

    def toggle_output_encoding(self) -> None:
        self._cfg.output_encoding = "bijoy" if self._cfg.output_encoding == "unicode" else "unicode"
        save_config(self._cfg)
        self._refresh_ui_texts()
        if self._cfg.output_encoding == "bijoy" and not is_sutonny_mj_installed(QFontDatabase.families()):
            self._notify_error(
                tr(self._cfg.language, "app_title"),
                tr(self._cfg.language, "bijoy_font_missing"),
            )

    def toggle_recognition_mode(self) -> None:
        if self._listening:
            self.stop_listening()
            if self._worker is not None:
                self._worker.wait(2000)

        target = "accurate" if self._cfg.recognition_mode != "accurate" else "fast"
        if target == "accurate" and self._cfg.missing_whisper_mode_requirements():
            if not self._offer_accurate_model_downloads():
                return
        elif target == "fast" and self._cfg.missing_model_files():
            if not self._offer_fast_model_download() or self._cfg.missing_model_files():
                return

        self._cfg.recognition_mode = target
        save_config(self._cfg)
        self._refresh_ui_texts()
        self._tray.showMessage(
            tr(self._cfg.language, "app_title"),
            tr(
                self._cfg.language,
                "notify_mode_accurate" if target == "accurate" else "notify_mode_fast",
            ),
            QSystemTrayIcon.MessageIcon.Information,
            2500,
        )

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.show_floating_bar()

    def notify_already_running(self) -> None:
        self.show_floating_bar()
        self._tray.showMessage(
            tr(self._cfg.language, "app_title"),
            tr(self._cfg.language, "notify_already_running"),
            QSystemTrayIcon.MessageIcon.Information,
            2500,
        )

    def _notify_error(self, title: str, message: str) -> None:
        self._tray.showMessage(title, message, QSystemTrayIcon.MessageIcon.Warning, 5000)

    def toggle_listening(self) -> None:
        if self._listening:
            self.stop_listening()
        else:
            self.start_listening()

    def start_listening(self) -> None:
        if self._listening:
            return

        if self._cfg.recognition_mode == "accurate":
            if self._cfg.missing_whisper_mode_requirements():
                if not self._offer_accurate_model_downloads():
                    return
        else:
            if self._cfg.missing_model_files():
                if not self._offer_fast_model_download() or self._cfg.missing_model_files():
                    return

        device_idx = resolve_device_index(self._cfg.mic_device_index, self._cfg.mic_device_name)

        if self._cfg.recognition_mode == "accurate":
            worker: SpeechEngineWorker = WhisperEngine(self._cfg, device_index=device_idx)
            wsig = self._whisper_signature()
            if self._cached_whisper is not None and self._cached_whisper_sig == wsig:
                worker.set_cached_model(self._cached_whisper)  # type: ignore[attr-defined]
            else:
                self._tray.showMessage(
                    tr(self._cfg.language, "app_title"),
                    tr(self._cfg.language, "notify_loading_whisper"),
                    QSystemTrayIcon.MessageIcon.Information,
                    3500,
                )
        else:
            worker = SherpaEngine(self._cfg, device_index=device_idx)
            sig = self._sherpa_signature()
            if self._cached_sherpa is not None and self._cached_sherpa_sig == sig:
                worker.set_cached_recognizer(self._cached_sherpa)  # type: ignore[attr-defined]

        worker.model_loaded.connect(self._on_model_loaded)
        worker.partial_text.connect(self._on_partial_text)
        worker.audio_level.connect(self._overlay.set_audio_level)
        worker.state_changed.connect(self._overlay.set_engine_state)
        worker.final_text.connect(self._on_final_text)
        worker.utterance_audio_ready.connect(self._on_utterance_audio_ready)
        worker.error_occurred.connect(self._on_worker_error)
        worker.finished.connect(self._on_worker_finished)

        self._worker = worker
        self._listening = True
        self._overlay.set_loading()
        self._overlay.show()
        self._refresh_ui_texts()
        worker.start()

    def stop_listening(self) -> None:
        if not self._listening:
            return
        self._listening = False
        if self._worker is not None:
            self._worker.request_stop()
        self._overlay.set_idle()
        self._refresh_ui_texts()

    def _on_model_loaded(self) -> None:
        if isinstance(self._worker, SherpaEngine) and self._worker.recognizer is not None:
            self._cached_sherpa = self._worker.recognizer
            self._cached_sherpa_sig = self._sherpa_signature()
        elif isinstance(self._worker, WhisperEngine) and self._worker.whisper_model is not None:
            self._cached_whisper = self._worker.whisper_model
            self._cached_whisper_sig = self._whisper_signature()
        if self._listening:
            self._overlay.set_engine_state("listening")

    def _on_partial_text(self, raw_unicode_text: str) -> None:
        if raw_unicode_text:
            self._overlay.set_partial_text(self._corrections.apply(raw_unicode_text))
        else:
            self._overlay.set_partial_text("")

    def _on_utterance_audio_ready(self, samples_16k: Any, raw_unicode_text: str) -> None:
        # Capture raw model output + 16 kHz audio in rolling 50-item buffer if opt-in ON
        self._collector.record_phrase(samples_16k, raw_unicode_text)

    def _on_final_text(self, raw_unicode_text: str) -> None:
        # Pipeline order:
        # 1. Apply corrections dictionary on Unicode Bengali
        corrected_unicode = self._corrections.apply(raw_unicode_text)
        if not corrected_unicode:
            return
        # 2. Show readable Unicode Bengali on the floating bar (even in Bijoy mode)
        self._overlay.set_final_text(corrected_unicode)
        # 3. Convert to Bijoy (only if Bijoy output is selected) + SendInput UTF-16
        self._typer.type_text(
            corrected_unicode,
            method=self._cfg.typing_method,
            trailing_space=self._cfg.trailing_space,
            output_encoding=self._cfg.output_encoding,
        )

    def _on_worker_error(self, code: str, detail: str) -> None:
        lang = self._cfg.language
        title = tr(lang, "app_title")
        if code == "MODEL_MISSING":
            self.stop_listening()
            self._offer_fast_model_download()
            return
        if code == "WHISPER_MODEL_MISSING":
            self.stop_listening()
            self._offer_accurate_model_downloads()
            return
        if code == "NO_MICROPHONE":
            title = tr(lang, "err_no_mic_title")
            msg = tr(lang, "err_no_mic_body")
        elif code == "MIC_DISCONNECTED":
            msg = tr(lang, "err_mic_disconnected")
        elif code == "OUT_OF_MEMORY":
            msg = tr(lang, "err_oom")
        else:
            msg = tr(lang, "err_generic", detail=detail or code)
        self._notify_error(title, msg)
        self.stop_listening()

    def _on_worker_finished(self) -> None:
        self._listening = False
        self._overlay.set_idle()
        self._refresh_ui_texts()
        if self._worker is not None:
            self._worker.deleteLater()
            self._worker = None

    def _on_admin_required(self) -> None:
        self._notify_error(
            tr(self._cfg.language, "app_title"),
            tr(self._cfg.language, "err_admin_target"),
        )

    def _on_typing_failed(self, detail: str) -> None:
        self._notify_error(
            tr(self._cfg.language, "app_title"),
            tr(self._cfg.language, "err_generic", detail=detail),
        )

    def open_review(self) -> None:
        dlg = ReviewDialog(
            collector=self._collector,
            corrections=self._corrections,
            language=self._cfg.language,
        )
        dlg.exec()

    def open_settings(self) -> None:
        was_listening = self._listening
        if was_listening:
            self.stop_listening()
            if self._worker is not None:
                self._worker.wait(2000)

        dlg = SettingsDialog(
            cfg=self._cfg,
            corrections=self._corrections,
            collector=self._collector,
            typer=self._typer,
            cached_sherpa=self._cached_sherpa,
            cached_whisper=self._cached_whisper,
        )
        if dlg.exec() == SettingsDialog.DialogCode.Accepted:
            new_cfg = dlg.updated_config()
            if new_cfg.hotkey != self._cfg.hotkey:
                ok, _ = self._hotkey.register(new_cfg.hotkey)
                if not ok:
                    QMessageBox.warning(
                        None,
                        tr(new_cfg.language, "err_hotkey_title"),
                        tr(new_cfg.language, "err_hotkey_body", hotkey=new_cfg.hotkey),
                    )
                    new_cfg.hotkey = self._cfg.hotkey
                    self._hotkey.register(self._cfg.hotkey)

            if new_cfg.start_with_windows != self._cfg.start_with_windows:
                ok_reg, reg_err = set_start_with_windows(new_cfg.start_with_windows)
                if not ok_reg:
                    logger.warning("Failed to update Windows startup entry: %s", reg_err)

            if self._sherpa_signature() != (
                str(new_cfg.resolved_model_dir()),
                new_cfg.effective_num_threads(),
                new_cfg.rule1_min_trailing_silence,
                new_cfg.rule2_min_trailing_silence,
                new_cfg.rule3_min_utterance_length,
            ):
                self._cached_sherpa = None
                self._cached_sherpa_sig = None

            if self._whisper_signature() != (
                str(new_cfg.resolved_whisper_model_dir()),
                new_cfg.effective_num_threads(),
            ):
                self._cached_whisper = None
                self._cached_whisper_sig = None

            self._cfg = new_cfg
            self._collector.set_enabled(self._cfg.save_training_samples)
            save_config(self._cfg)
            self._refresh_ui_texts()

    def show_about(self) -> None:
        QMessageBox.information(
            None,
            tr(self._cfg.language, "about_title"),
            tr(
                self._cfg.language,
                "about_body",
                version=__version__,
                hotkey=self._cfg.hotkey,
            ),
        )

    def quit_app(self) -> None:
        self.stop_listening()
        if self._worker is not None:
            self._worker.wait(2500)
        self._collector.flush(timeout=3.0)
        self._hotkey.cleanup()
        self._overlay.close()
        self._tray.hide()
        self._app.quit()


def _install_global_exception_hook(controller: BanglaVoiceApp) -> None:
    def _excepthook(exc_type: type[BaseException], exc_value: BaseException, exc_tb: object) -> None:
        logger.critical("Unhandled exception", exc_info=(exc_type, exc_value, exc_tb))
        try:
            controller._notify_error("Bangla Voice Typing", str(exc_value))
        except Exception:
            pass

    sys.excepthook = _excepthook


def main() -> int:
    setup_logging()
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setQuitOnLastWindowClosed(False)
    _load_bundled_bengali_font(app)

    probe = QLocalSocket()
    probe.connectToServer(SINGLE_INSTANCE_NAME)
    if probe.waitForConnected(250):
        probe.write(b"SHOW")
        probe.waitForBytesWritten(250)
        probe.disconnectFromServer()
        return 0

    QLocalServer.removeServer(SINGLE_INSTANCE_NAME)
    server = QLocalServer()
    server.listen(SINGLE_INSTANCE_NAME)

    cfg = load_config()
    controller = BanglaVoiceApp(app, cfg)
    _install_global_exception_hook(controller)

    def _on_new_connection() -> None:
        conn = server.nextPendingConnection()
        if conn is not None:
            conn.close()
        controller.notify_already_running()

    server.newConnection.connect(_on_new_connection)

    exit_code = app.exec()
    server.close()
    return exit_code
