"""Main Qt application: single-instance, always-on floating bar, tray icon, and worker."""

from __future__ import annotations

import logging
import sys
from typing import Optional

from PySide6.QtCore import QObject, QTimer, Qt
from PySide6.QtGui import QAction, QColor, QFont, QFontDatabase, QIcon, QPainter, QPixmap
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from bangla_voice import __version__
from bangla_voice.audio import resolve_device_index
from bangla_voice.config import (
    AppConfig,
    load_config,
    resolve_resource_path,
    save_config,
    set_start_with_windows,
    setup_logging,
)
from bangla_voice.hotkey import GlobalHotkey
from bangla_voice.model_manager import prompt_and_download_model
from bangla_voice.recognizer import RecognizerWorker
from bangla_voice.strings_bn import tr
from bangla_voice.typer import TextTyper
from bangla_voice.ui_overlay import FloatingOverlay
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
    """Coordinates floating control bar, system tray, hotkey, audio/ASR worker, and typing."""

    def __init__(self, app: QApplication, cfg: AppConfig) -> None:
        super().__init__()
        self._app = app
        self._cfg = cfg
        self._listening = False
        self._worker: Optional[RecognizerWorker] = None
        self._cached_recognizer: Optional[object] = None
        self._cached_model_signature: Optional[tuple[str, int, float, float, float]] = None

        self._icon_idle = _make_tray_icon(listening=False)
        self._icon_listening = _make_tray_icon(listening=True)

        self._tray = QSystemTrayIcon(self._icon_idle, self)
        self._menu = QMenu()
        self._act_toggle = QAction(self)
        self._act_show_bar = QAction(self)
        self._act_encoding = QAction(self)
        self._act_settings = QAction(self)
        self._act_about = QAction(self)
        self._act_quit = QAction(self)

        self._act_toggle.triggered.connect(self.toggle_listening)
        self._act_show_bar.triggered.connect(self.toggle_floating_bar)
        self._act_encoding.triggered.connect(self.toggle_output_encoding)
        self._act_settings.triggered.connect(self.open_settings)
        self._act_about.triggered.connect(self.show_about)
        self._act_quit.triggered.connect(self.quit_app)

        self._menu.addAction(self._act_toggle)
        self._menu.addAction(self._act_show_bar)
        self._menu.addAction(self._act_encoding)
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
        # Show the draggable control bar immediately when app launches
        self._overlay.show()

        ok, err = self._hotkey.register(self._cfg.hotkey)
        if not ok:
            self._notify_error(
                tr(self._cfg.language, "err_hotkey_title"),
                tr(self._cfg.language, "err_hotkey_body", hotkey=self._cfg.hotkey),
            )
            logger.warning("Initial hotkey registration failed: %s", err)

        if self._cfg.missing_model_files():
            QTimer.singleShot(250, self._offer_model_download)

    def _offer_model_download(self) -> bool:
        downloaded_dir = prompt_and_download_model(self._cfg)
        if downloaded_dir:
            self._cfg.model_dir = downloaded_dir
            save_config(self._cfg)
            self._cached_recognizer = None
            self._cached_model_signature = None
            return True
        return False

    def _model_signature(self) -> tuple[str, int, float, float, float]:
        return (
            str(self._cfg.resolved_model_dir()),
            self._cfg.effective_num_threads(),
            self._cfg.rule1_min_trailing_silence,
            self._cfg.rule2_min_trailing_silence,
            self._cfg.rule3_min_utterance_length,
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

        if self._cfg.missing_model_files():
            if not self._offer_model_download() or self._cfg.missing_model_files():
                return

        device_idx = resolve_device_index(self._cfg.mic_device_index, self._cfg.mic_device_name)
        worker = RecognizerWorker(self._cfg, device_index=device_idx)

        sig = self._model_signature()
        if self._cached_recognizer is not None and self._cached_model_signature == sig:
            worker.set_cached_recognizer(self._cached_recognizer)  # type: ignore[arg-type]

        worker.model_loaded.connect(self._on_model_loaded)
        worker.partial_text.connect(self._overlay.set_partial_text)
        worker.audio_level.connect(self._overlay.set_audio_level)
        worker.final_text.connect(self._on_final_text)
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
        if self._worker is not None and self._worker.recognizer is not None:
            self._cached_recognizer = self._worker.recognizer
            self._cached_model_signature = self._model_signature()
        if self._listening:
            self._overlay.set_partial_text("")

    def _on_final_text(self, text: str) -> None:
        self._typer.type_text(
            text,
            method=self._cfg.typing_method,
            trailing_space=self._cfg.trailing_space,
            output_encoding=self._cfg.output_encoding,
        )

    def _on_worker_error(self, code: str, detail: str) -> None:
        lang = self._cfg.language
        title = tr(lang, "app_title")
        if code == "MODEL_MISSING":
            self.stop_listening()
            self._offer_model_download()
            return
        elif code == "NO_MICROPHONE":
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

    def open_settings(self) -> None:
        if self._listening:
            self.stop_listening()

        dlg = SettingsDialog(self._cfg)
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

            self._cfg = new_cfg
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
            self._worker.wait(2000)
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
