"""Main Qt application: single-instance, MainWindow hub, floating mini widget, tray menu, multi-language ASR, Bijoy, and sample collector."""

from __future__ import annotations

import logging
import sys
from typing import Any, Optional

from PySide6.QtCore import QObject, QTimer, Qt
from PySide6.QtGui import QAction, QActionGroup, QColor, QFont, QFontDatabase, QIcon, QPainter, QPixmap
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from bangla_voice import __app_name__, __version__
from bangla_voice.audio import resolve_device_index
from bangla_voice.bijoy_converter import is_sutonny_mj_installed
from bangla_voice.config import (
    AppConfig,
    SUPPORTED_SPEECH_LANGUAGES,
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
from bangla_voice.ui_main import MainWindow
from bangla_voice.ui_overlay import FloatingOverlay
from bangla_voice.ui_review import ReviewDialog

SINGLE_INSTANCE_NAME = "BanglaVoiceTyping_SingleInstance_v1"
logger = logging.getLogger(__name__)


def _load_bundled_bengali_font(app: QApplication) -> None:
    """Load bundled Kalpurush TTF for crisp Bengali conjuncts (fallback to Nirmala UI / Vrinda)."""
    fonts_dir = resolve_resource_path("assets/fonts")
    loaded_families: list[str] = []
    kalpurush_family: Optional[str] = None

    if fonts_dir.is_dir():
        font_files = sorted(
            (f for f in fonts_dir.iterdir() if f.suffix.lower() in (".ttf", ".otf")),
            key=lambda p: (0 if "kalpurush" in p.name.lower() else 1, p.name.lower()),
        )
        for font_file in font_files:
            font_id = QFontDatabase.addApplicationFont(str(font_file))
            if font_id >= 0:
                families = QFontDatabase.applicationFontFamilies(font_id)
                for fam in families:
                    loaded_families.append(fam)
                    if "kalpurush" in fam.lower() and kalpurush_family is None:
                        kalpurush_family = fam
                logger.info("Loaded bundled font: %s (%s)", font_file.name, families)

    primary = kalpurush_family or (loaded_families[0] if loaded_families else None)
    if primary:
        font = QFont(primary, 10)
        font.setFamilies([primary, "Segoe UI", "Nirmala UI", "Tahoma"])
        app.setFont(font)
        return

    for fallback in ("Kalpurush", "Nirmala UI", "Vrinda", "Segoe UI"):
        if fallback in QFontDatabase.families():
            font = QFont(fallback, 10)
            font.setFamilies([fallback, "Segoe UI", "Nirmala UI", "Tahoma"])
            app.setFont(font)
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
    painter.setBrush(QColor(220, 38, 38) if listening else QColor(29, 122, 252))
    painter.drawEllipse(2, 2, 28, 28)
    painter.setBrush(QColor(255, 255, 255))
    painter.drawRoundedRect(12, 7, 8, 12, 4, 4)
    painter.drawRect(15, 19, 2, 5)
    painter.drawRect(11, 24, 10, 2)
    painter.end()
    return QIcon(pix)


class BanglaVoiceApp(QObject):
    """Coordinates main window, mini floating widget, tray menu, hotkey, multi-language ASR, and typing."""

    def __init__(
        self,
        app: QApplication,
        cfg: AppConfig,
        server: Optional[QLocalServer] = None,
    ) -> None:
        super().__init__()
        self._app = app
        self._cfg = cfg
        self._server = server
        self._listening = False
        self._engine_state = "idle"
        self._worker: Optional[SpeechEngineWorker] = None
        self._retired_workers: list[SpeechEngineWorker] = []

        self._cached_sherpa: Optional[object] = None
        self._cached_sherpa_sig: Optional[tuple[str, str, int, float, float, float]] = None
        self._cached_whisper: Optional[object] = None
        self._cached_whisper_sig: Optional[tuple[str, int]] = None

        ensure_appdata_catalog()
        self._corrections = CorrectionDictionary()
        self._collector = SampleCollector(enabled=self._cfg.save_training_samples)

        self._icon_idle = _make_tray_icon(listening=False)
        self._icon_listening = _make_tray_icon(listening=True)

        self._typer = TextTyper(self)
        self._typer.admin_required.connect(self._on_admin_required)
        self._typer.typing_failed.connect(self._on_typing_failed)

        # System Tray Menu matching reference design
        self._tray = QSystemTrayIcon(self._icon_idle, self)
        self._menu = QMenu()
        self._act_start = QAction(self)
        self._act_stop = QAction(self)
        self._lang_menu = QMenu(self._menu)
        self._lang_group = QActionGroup(self)
        self._lang_group.setExclusive(True)
        self._lang_actions: dict[str, QAction] = {}
        for code in SUPPORTED_SPEECH_LANGUAGES:
            act = QAction(self)
            act.setCheckable(True)
            act.triggered.connect(lambda _=False, c=code: self.select_speech_language(c))
            self._lang_group.addAction(act)
            self._lang_menu.addAction(act)
            self._lang_actions[code] = act

        self._act_show_main = QAction(self)
        self._act_show_bar = QAction(self)
        self._act_encoding = QAction(self)
        self._act_switch_mode = QAction(self)
        self._act_settings = QAction(self)
        self._act_about = QAction(self)
        self._act_quit = QAction(self)

        self._act_start.triggered.connect(self.start_listening)
        self._act_stop.triggered.connect(self.stop_listening)
        self._act_show_main.triggered.connect(lambda: self.open_main_window(0))
        self._act_show_bar.triggered.connect(self.toggle_floating_bar)
        self._act_encoding.triggered.connect(self.toggle_output_encoding)
        self._act_switch_mode.triggered.connect(self.toggle_recognition_mode)
        self._act_settings.triggered.connect(self.open_settings)
        self._act_about.triggered.connect(self.show_about)
        self._act_quit.triggered.connect(self.quit_app)

        self._menu.addAction(self._act_start)
        self._menu.addAction(self._act_stop)
        self._menu.addMenu(self._lang_menu)
        self._menu.addSeparator()
        self._menu.addAction(self._act_show_main)
        self._menu.addAction(self._act_show_bar)
        self._menu.addAction(self._act_encoding)
        self._menu.addAction(self._act_switch_mode)
        self._menu.addSeparator()
        self._menu.addAction(self._act_settings)
        self._menu.addAction(self._act_about)
        self._menu.addAction(self._act_quit)

        self._tray.setContextMenu(self._menu)
        self._tray.activated.connect(self._on_tray_activated)

        # Floating Mini Widget (top-right draggable non-activating card)
        self._overlay = FloatingOverlay(
            language=self._cfg.language,
            hotkey=self._cfg.hotkey,
            output_encoding=self._cfg.output_encoding,
            speech_language=self._cfg.speech_language,
            saved_x=self._cfg.overlay_x,
            saved_y=self._cfg.overlay_y,
        )
        self._overlay.toggle_clicked.connect(self.toggle_listening)
        self._overlay.encoding_toggled.connect(self.toggle_output_encoding)
        self._overlay.settings_clicked.connect(self.open_settings)
        self._overlay.hide_clicked.connect(self.hide_floating_bar)
        self._overlay.open_main_clicked.connect(lambda: self.open_main_window(0))
        self._overlay.position_changed.connect(self._on_overlay_moved)

        # Main Desktop Window
        self._main_window = MainWindow(
            cfg=self._cfg,
            corrections=self._corrections,
            collector=self._collector,
            typer=self._typer,
            cached_sherpa=self._cached_sherpa,
            cached_whisper=self._cached_whisper,
        )
        self._main_window.toggle_listening_requested.connect(self.toggle_listening)
        self._main_window.speech_language_selected.connect(self.select_speech_language)
        self._main_window.output_encoding_toggled.connect(self.toggle_output_encoding)
        self._main_window.config_updated.connect(self._on_main_config_updated)
        self._main_window.hotkey_apply_requested.connect(self._on_main_hotkey_apply)
        self._main_window.welcome_completed.connect(self._on_welcome_completed)
        self._main_window.quit_requested.connect(self.quit_app)

        self._hotkey = GlobalHotkey(self._app, self)
        self._hotkey.triggered.connect(self.toggle_listening)

        self._refresh_ui_texts()
        self._tray.show()
        self._overlay.show()
        # First run: open BOTH the small floating widget and the big Welcome/Main window.
        # Subsequent runs: open ONLY the small floating mic widget (MainWindow opens via gear/tray).
        if not self._cfg.welcome_seen or self._cfg.show_main_on_startup:
            self._main_window.show()

        ok, err = self._hotkey.register(self._cfg.hotkey)
        if not ok:
            self._notify_error(
                tr(self._cfg.language, "err_hotkey_title"),
                tr(self._cfg.language, "err_hotkey_body", hotkey=self._cfg.hotkey),
            )
            logger.warning("Initial hotkey registration failed: %s", err)

        if self._cfg.missing_requirements_for_speech():
            QTimer.singleShot(350, self._ensure_requirements_for_speech)

    def _ensure_requirements_for_speech(self, speech_lang: Optional[str] = None) -> bool:
        target_lang = speech_lang or self._cfg.speech_language
        missing_ids = self._cfg.missing_requirements_for_speech(target_lang)
        if not missing_ids:
            return True

        try:
            catalog = load_catalog()
        except Exception as exc:
            if target_lang == "bn" and self._cfg.effective_engine_for_speech("bn") == "sherpa":
                downloaded_dir = prompt_and_download_model(self._cfg)
                if downloaded_dir:
                    self._cfg.model_dir = downloaded_dir
                    save_config(self._cfg)
                    self._cached_sherpa = None
                    self._cached_sherpa_sig = None
                    self._refresh_ui_texts()
                    return True
                return False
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
            note = ram_note if (entry.engine == "whisper" and entry.requires_ram_gb >= 8) else ""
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
            elif entry.engine == "sherpa":
                if entry.id == "sherpa-bn-streaming":
                    self._cfg.model_dir = installed
                self._cached_sherpa = None
                self._cached_sherpa_sig = None
            save_config(self._cfg)

        self._refresh_ui_texts()
        return not bool(self._cfg.missing_requirements_for_speech(target_lang))

    @property
    def _lang_code(self) -> str:
        return self._cfg.language

    def _sherpa_signature(self, cfg: Optional[AppConfig] = None) -> tuple[str, str, int, float, float, float]:
        c = cfg or self._cfg
        return (
            c.speech_language,
            str(c.resolved_model_dir()),
            c.effective_num_threads(),
            c.rule1_min_trailing_silence,
            c.rule2_min_trailing_silence,
            c.rule3_min_utterance_length,
        )

    def _whisper_signature(self, cfg: Optional[AppConfig] = None) -> tuple[str, int]:
        c = cfg or self._cfg
        return (
            str(c.resolved_whisper_model_dir()),
            c.effective_num_threads(),
        )

    def _refresh_ui_texts(self) -> None:
        lang = self._cfg.language
        hk = self._cfg.hotkey
        slang = self._cfg.speech_language

        self._act_start.setText(tr(lang, "menu_start"))
        self._act_start.setEnabled(not self._listening)
        self._act_stop.setText(tr(lang, "menu_stop"))
        self._act_stop.setEnabled(self._listening)

        self._lang_menu.setTitle(tr(lang, "menu_select_language"))
        for code, act in self._lang_actions.items():
            native = tr(lang, f"speech_lang_{code}")
            sub = tr(lang, f"speech_lang_sub_{code}")
            act.setText(f"{native} ({sub})" if native != sub else native)
            act.setChecked(code == slang)

        self._act_show_main.setText(tr(lang, "menu_show_main"))
        self._act_show_bar.setText(
            tr(lang, "menu_hide_bar" if self._overlay.isVisible() else "menu_show_bar")
        )
        self._act_encoding.setText(
            tr(lang, "menu_encoding_bijoy" if self._cfg.output_encoding == "bijoy" else "menu_encoding_unicode")
        )
        self._act_encoding.setVisible(slang == "bn")
        self._act_switch_mode.setText(
            tr(lang, "menu_mode_accurate" if self._cfg.recognition_mode == "accurate" else "menu_mode_fast")
        )
        self._act_settings.setText(tr(lang, "menu_settings"))
        self._act_about.setText(tr(lang, "menu_about"))
        self._act_quit.setText(tr(lang, "menu_quit"))

        self._tray.setIcon(self._icon_listening if self._listening else self._icon_idle)
        self._tray.setToolTip(tr(lang, "tray_listening" if self._listening else "tray_idle", hotkey=hk))
        self._overlay.set_config_state(lang, hk, self._cfg.output_encoding, speech_language=slang)
        self._main_window.refresh_state(self._cfg, self._listening, self._engine_state)

    def _on_overlay_moved(self, x: int, y: int) -> None:
        self._cfg.overlay_x = x
        self._cfg.overlay_y = y
        save_config(self._cfg)

    def open_main_window(self, page_index: Optional[int] = None) -> None:
        if page_index is not None:
            self._main_window.set_active_page(page_index)
        self._main_window.showNormal()
        self._main_window.raise_()
        self._main_window.activateWindow()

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

    def select_speech_language(self, speech_lang: str) -> None:
        if speech_lang not in SUPPORTED_SPEECH_LANGUAGES:
            return
        if self._listening:
            self.stop_listening()
            if self._worker is not None:
                self._worker.wait(2000)

        self._cfg.speech_language = speech_lang
        save_config(self._cfg)
        self._refresh_ui_texts()

        if self._cfg.missing_requirements_for_speech(speech_lang):
            self._ensure_requirements_for_speech(speech_lang)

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
        self._cfg.recognition_mode = target
        if self._cfg.missing_requirements_for_speech():
            self._ensure_requirements_for_speech()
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

    def _on_main_config_updated(self, new_cfg: AppConfig) -> None:
        if new_cfg.start_with_windows != self._cfg.start_with_windows:
            ok_reg, reg_err = set_start_with_windows(new_cfg.start_with_windows)
            if not ok_reg:
                logger.warning("Failed to update Windows startup entry: %s", reg_err)

        if self._sherpa_signature() != self._sherpa_signature(new_cfg):
            self._cached_sherpa = None
            self._cached_sherpa_sig = None

        if self._whisper_signature() != self._whisper_signature(new_cfg):
            self._cached_whisper = None
            self._cached_whisper_sig = None

        self._cfg = new_cfg
        self._collector.set_enabled(self._cfg.save_training_samples)
        save_config(self._cfg)
        self._main_window.set_cached_models(self._cached_sherpa, self._cached_whisper)
        self._refresh_ui_texts()

    def _on_main_hotkey_apply(self, hotkey_str: str) -> None:
        if hotkey_str == self._cfg.hotkey:
            return
        ok, _ = self._hotkey.register(hotkey_str)
        if not ok:
            QMessageBox.warning(
                self._main_window,
                tr(self._cfg.language, "err_hotkey_title"),
                tr(self._cfg.language, "err_hotkey_body", hotkey=hotkey_str),
            )
            self._hotkey.register(self._cfg.hotkey)
            return
        self._cfg.hotkey = hotkey_str
        save_config(self._cfg)
        self._refresh_ui_texts()

    def _on_welcome_completed(self) -> None:
        self._cfg.welcome_seen = True
        save_config(self._cfg)
        self._refresh_ui_texts()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.open_main_window(0)

    def notify_already_running(self) -> None:
        # Silently reveal the floating mic widget (and Welcome window if not yet seen) without annoying popups
        self.show_floating_bar()
        self._overlay.raise_()
        if not self._cfg.welcome_seen:
            self.open_main_window(0)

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

        if not self._ensure_requirements_for_speech():
            return

        engine_kind = self._cfg.effective_engine_for_speech()
        device_idx = resolve_device_index(self._cfg.mic_device_index, self._cfg.mic_device_name)

        if engine_kind == "whisper":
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

        if self._worker is not None:
            if self._worker.isRunning():
                self._worker.request_stop()
                self._worker.wait(1500)
            if self._worker is not None and self._worker.isRunning():
                self._retired_workers.append(self._worker)
                self._worker = None

        worker.model_loaded.connect(self._on_model_loaded)
        worker.partial_text.connect(self._on_partial_text)
        worker.audio_level.connect(self._on_audio_level)
        worker.state_changed.connect(self._on_engine_state_changed)
        worker.final_text.connect(self._on_final_text)
        worker.utterance_audio_ready.connect(self._on_utterance_audio_ready)
        worker.error_occurred.connect(self._on_worker_error)
        worker.finished.connect(lambda w=worker: self._on_worker_finished(w))

        self._worker = worker
        self._listening = True
        self._engine_state = "loading"
        self._overlay.set_loading()
        self._overlay.show()
        self._refresh_ui_texts()
        worker.start()

    def stop_listening(self) -> None:
        if not self._listening:
            return
        self._listening = False
        self._engine_state = "idle"
        if self._worker is not None:
            self._worker.request_stop()
            if self._worker.isRunning():
                self._retired_workers.append(self._worker)
            self._worker = None
        self._overlay.set_idle()
        self._main_window.set_preview_text("")
        self._refresh_ui_texts()

    def _on_audio_level(self, level: float) -> None:
        self._overlay.set_audio_level(level)
        self._main_window.set_audio_level(level)

    def _on_engine_state_changed(self, state: str) -> None:
        if not self._listening and state != "idle":
            return
        self._engine_state = state
        self._overlay.set_engine_state(state)
        self._main_window.refresh_state(self._cfg, self._listening, self._engine_state)

    def _on_model_loaded(self) -> None:
        if isinstance(self._worker, SherpaEngine) and self._worker.recognizer is not None:
            self._cached_sherpa = self._worker.recognizer
            self._cached_sherpa_sig = self._sherpa_signature()
        elif isinstance(self._worker, WhisperEngine) and self._worker.whisper_model is not None:
            self._cached_whisper = self._worker.whisper_model
            self._cached_whisper_sig = self._whisper_signature()
        self._main_window.set_cached_models(self._cached_sherpa, self._cached_whisper)
        if self._listening:
            self._engine_state = "listening"
            self._overlay.set_engine_state("listening")
            self._main_window.refresh_state(self._cfg, self._listening, self._engine_state)

    def _on_partial_text(self, raw_unicode_text: str) -> None:
        if raw_unicode_text:
            corrected = (
                self._corrections.apply(raw_unicode_text)
                if self._cfg.speech_language == "bn"
                else raw_unicode_text
            )
            self._overlay.set_partial_text(corrected)
            self._main_window.set_preview_text(corrected)
        else:
            self._overlay.set_partial_text("")
            self._main_window.set_preview_text("")

    def _on_utterance_audio_ready(self, samples_16k: Any, raw_unicode_text: str) -> None:
        self._collector.record_phrase(samples_16k, raw_unicode_text)

    def _on_final_text(self, raw_unicode_text: str) -> None:
        if self._cfg.speech_language == "bn":
            corrected_unicode = self._corrections.apply(raw_unicode_text)
            encoding = self._cfg.output_encoding
        else:
            corrected_unicode = raw_unicode_text.strip()
            encoding = "unicode"

        if not corrected_unicode:
            return

        self._overlay.set_final_text(corrected_unicode)
        self._main_window.set_preview_text(corrected_unicode)
        self._typer.type_text(
            corrected_unicode,
            method=self._cfg.typing_method,
            trailing_space=self._cfg.trailing_space,
            output_encoding=encoding,
        )

    def _on_worker_error(self, code: str, detail: str) -> None:
        lang = self._cfg.language
        title = tr(lang, "app_title")
        if code in ("MODEL_MISSING", "WHISPER_MODEL_MISSING"):
            self.stop_listening()
            self._ensure_requirements_for_speech()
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

    def _on_worker_finished(self, worker: Optional[SpeechEngineWorker] = None) -> None:
        target = worker or self._worker
        if target is self._worker:
            self._listening = False
            self._engine_state = "idle"
            self._overlay.set_idle()
            self._refresh_ui_texts()
            self._worker = None
        if target is not None:
            if target in self._retired_workers:
                self._retired_workers.remove(target)
            target.deleteLater()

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
        self.open_main_window(2)

    def show_about(self) -> None:
        self.open_main_window(4)

    def _release_single_instance_server(self) -> None:
        if self._server is not None:
            try:
                self._server.close()
            except Exception:
                pass
            self._server = None
        try:
            QLocalServer.removeServer(SINGLE_INSTANCE_NAME)
        except Exception:
            pass

    def quit_app(self) -> None:
        self._release_single_instance_server()
        self.stop_listening()
        for w in list(self._retired_workers):
            if w.isRunning():
                w.request_stop()
                w.wait(2000)
        if self._worker is not None and self._worker.isRunning():
            self._worker.request_stop()
            self._worker.wait(2000)
        self._collector.flush(timeout=2.0)
        self._hotkey.cleanup()
        self._main_window.hide()
        self._main_window.deleteLater()
        self._overlay.close()
        self._tray.hide()
        self._app.quit()


def _install_global_exception_hook(controller: BanglaVoiceApp) -> None:
    def _excepthook(exc_type: type[BaseException], exc_value: BaseException, exc_tb: object) -> None:
        logger.critical("Unhandled exception", exc_info=(exc_type, exc_value, exc_tb))
        try:
            controller._notify_error(__app_name__, str(exc_value))
        except Exception:
            pass

    sys.excepthook = _excepthook


def main() -> int:
    setup_logging()
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setQuitOnLastWindowClosed(False)
    ico_path = resolve_resource_path("assets/icons/app.ico")
    if ico_path.is_file():
        app.setWindowIcon(QIcon(str(ico_path)))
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
    controller = BanglaVoiceApp(app, cfg, server=server)
    _install_global_exception_hook(controller)
    app.aboutToQuit.connect(controller._release_single_instance_server)

    def _on_new_connection() -> None:
        conn = server.nextPendingConnection()
        if conn is not None:
            conn.close()
        controller.notify_already_running()

    server.newConnection.connect(_on_new_connection)

    exit_code = app.exec()
    controller._release_single_instance_server()
    return exit_code
