"""Built-in fallback model downloader (uses Python standard library urllib only).

Runs ONLY when the model is missing/incomplete or when the user explicitly clicks
'Download model' in Settings. Once downloaded into %APPDATA%\\BanglaVoiceTyping\\models\\,
no network calls are made at runtime.
"""

from __future__ import annotations

import logging
import shutil
import socket
import tarfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from bangla_voice.config import AppConfig, get_appdata_models_dir
from bangla_voice.strings_bn import tr

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
CHUNK_BYTES = 65536


def verify_model_folder(model_dir: Path, required_files: tuple[str, ...]) -> bool:
    """Verify that all required ONNX/tokens files exist and are non-empty."""
    return all((model_dir / name).is_file() and (model_dir / name).stat().st_size > 0 for name in required_files)


def _locate_extracted_model(models_root: Path, required_files: tuple[str, ...], preferred_names: list[str]) -> Optional[Path]:
    """Find the extracted model folder containing encoder/decoder/joiner/tokens."""
    if verify_model_folder(models_root, required_files):
        return models_root

    for name in preferred_names:
        cand = models_root / name
        if cand.is_dir() and verify_model_folder(cand, required_files):
            return cand

    for child in sorted(models_root.iterdir()):
        if child.is_dir() and verify_model_folder(child, required_files):
            return child
    return None


def _safe_extract_tar(archive_path: Path, dest_dir: Path) -> list[str]:
    """Safely extract .tar / .tar.bz2 / .tar.gz / .tar.xz preventing path traversal."""
    dest_resolved = dest_dir.resolve()
    top_dirs: list[str] = []
    with tarfile.open(archive_path, "r:*") as tar:
        members = tar.getmembers()
        for member in members:
            target = (dest_resolved / member.name).resolve()
            if not str(target).startswith(str(dest_resolved)):
                raise RuntimeError(f"Unsafe archive path: {member.name}")
            first_part = Path(member.name).parts[0] if Path(member.name).parts else ""
            if first_part and first_part not in top_dirs:
                top_dirs.append(first_part)
        tar.extractall(path=dest_dir)
    return top_dirs


class ModelDownloadWorker(QThread):
    """Downloads and extracts the speech model archive in a background thread."""

    progress_changed = Signal(int)  # 0-100, or -1 for indeterminate
    status_changed = Signal(str)
    succeeded = Signal(str)  # absolute path to verified model folder
    failed = Signal(bool, str)  # (is_network_error, detail)

    def __init__(self, url: str, required_files: tuple[str, ...], language: str = "bn") -> None:
        super().__init__()
        self._url = url.strip()
        self._required_files = required_files
        self._lang = language
        self._cancel_event = threading.Event()

    def cancel(self) -> None:
        self._cancel_event.set()

    def _download_with_resume_and_retries(self, dest_part: Path) -> None:
        last_exc: Optional[Exception] = None
        for attempt in range(1, MAX_ATTEMPTS + 1):
            if self._cancel_event.is_set():
                raise InterruptedError("CANCELLED")
            try:
                existing_bytes = dest_part.stat().st_size if dest_part.is_file() else 0
                headers = {"User-Agent": "BanglaVoiceTyping/1.0"}
                if existing_bytes > 0:
                    headers["Range"] = f"bytes={existing_bytes}-"

                req = urllib.request.Request(self._url, headers=headers)
                with urllib.request.urlopen(req, timeout=25) as resp:
                    status = getattr(resp, "status", 200)
                    if status == 206:
                        mode = "ab"
                        downloaded = existing_bytes
                        content_len = resp.headers.get("Content-Length")
                        total_bytes = existing_bytes + int(content_len) if content_len else 0
                    else:
                        mode = "wb"
                        downloaded = 0
                        content_len = resp.headers.get("Content-Length")
                        total_bytes = int(content_len) if content_len else 0

                    with open(dest_part, mode) as out_f:
                        while not self._cancel_event.is_set():
                            chunk = resp.read(CHUNK_BYTES)
                            if not chunk:
                                break
                            out_f.write(chunk)
                            downloaded += len(chunk)
                            dl_mb = downloaded / (1024 * 1024)
                            if total_bytes > 0:
                                pct = min(100, int((downloaded * 100) / total_bytes))
                                tot_mb = total_bytes / (1024 * 1024)
                                self.progress_changed.emit(pct)
                                self.status_changed.emit(
                                    tr(self._lang, "dlg_dl_downloading", downloaded=dl_mb, total=tot_mb)
                                )
                            else:
                                self.progress_changed.emit(-1)
                                self.status_changed.emit(
                                    tr(self._lang, "dlg_dl_downloading_unknown", downloaded=dl_mb)
                                )

                if self._cancel_event.is_set():
                    raise InterruptedError("CANCELLED")
                return
            except InterruptedError:
                raise
            except (urllib.error.URLError, urllib.error.HTTPError, socket.timeout, TimeoutError, OSError) as exc:
                last_exc = exc
                logger.warning("Download attempt %d/%d failed: %s", attempt, MAX_ATTEMPTS, exc)
                if attempt < MAX_ATTEMPTS and not self._cancel_event.is_set():
                    self.status_changed.emit(tr(self._lang, "dlg_dl_retrying", attempt=attempt + 1))
                    time.sleep(1.5 * attempt)

        if last_exc is not None:
            raise last_exc

    def run(self) -> None:
        models_root = get_appdata_models_dir()
        filename = Path(urllib.request.url2pathname(self._url.split("?")[0])).name or "model.tar.bz2"
        part_path = models_root / f"{filename}.part"
        archive_path = models_root / filename

        try:
            self.status_changed.emit(tr(self._lang, "dlg_dl_preparing"))
            self._download_with_resume_and_retries(part_path)

            if self._cancel_event.is_set():
                self.failed.emit(False, tr(self._lang, "dlg_dl_cancelled"))
                return

            if archive_path.exists():
                archive_path.unlink()
            part_path.replace(archive_path)

            self.progress_changed.emit(-1)
            self.status_changed.emit(tr(self._lang, "dlg_dl_extracting"))
            top_dirs = _safe_extract_tar(archive_path, models_root)

            self.status_changed.emit(tr(self._lang, "dlg_dl_verifying"))
            verified = _locate_extracted_model(models_root, self._required_files, top_dirs)
            if verified is None:
                raise RuntimeError(
                    f"Required files missing after extraction: {', '.join(self._required_files)}"
                )

            if archive_path.exists():
                archive_path.unlink()

            logger.info("Downloaded and verified model at %s", verified)
            self.progress_changed.emit(100)
            self.succeeded.emit(str(verified))
        except InterruptedError:
            self.failed.emit(False, tr(self._lang, "dlg_dl_cancelled"))
        except (urllib.error.URLError, urllib.error.HTTPError, socket.timeout, TimeoutError) as exc:
            logger.error("Network error downloading model: %s", exc)
            self.failed.emit(True, str(exc))
        except Exception as exc:
            logger.exception("Model download/extraction failed")
            if archive_path.exists():
                archive_path.unlink(missing_ok=True)
            self.failed.emit(False, str(exc))


class ModelDownloadDialog(QDialog):
    """Progress dialog for downloading the speech model into %APPDATA%\\BanglaVoiceTyping\\models\\."""

    def __init__(self, cfg: AppConfig, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._cfg = cfg
        self._lang = cfg.language
        self._downloaded_model_dir: Optional[str] = None

        self.setWindowTitle(tr(self._lang, "dlg_dl_title"))
        self.setMinimumWidth(440)
        self.setModal(True)

        layout = QVBoxLayout(self)
        self._lbl_status = QLabel(tr(self._lang, "dlg_dl_preparing"), self)
        self._lbl_status.setWordWrap(True)
        self._progress = QProgressBar(self)
        self._progress.setRange(0, 100)
        self._progress.setValue(0)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self._btn_cancel = QPushButton(tr(self._lang, "btn_cancel"), self)
        self._btn_cancel.clicked.connect(self._on_cancel)
        btn_row.addWidget(self._btn_cancel)

        layout.addWidget(self._lbl_status)
        layout.addWidget(self._progress)
        layout.addLayout(btn_row)

        self._worker = ModelDownloadWorker(
            url=cfg.model_download_url,
            required_files=cfg.required_model_filenames(),
            language=self._lang,
        )
        self._worker.progress_changed.connect(self._on_progress)
        self._worker.status_changed.connect(self._lbl_status.setText)
        self._worker.succeeded.connect(self._on_succeeded)
        self._worker.failed.connect(self._on_failed)
        self._worker.start()

    @property
    def downloaded_model_dir(self) -> Optional[str]:
        return self._downloaded_model_dir

    def _on_progress(self, value: int) -> None:
        if value < 0:
            self._progress.setRange(0, 0)
        else:
            if self._progress.maximum() == 0:
                self._progress.setRange(0, 100)
            self._progress.setValue(value)

    def _on_cancel(self) -> None:
        self._btn_cancel.setEnabled(False)
        self._worker.cancel()
        self._worker.wait(3000)
        self.reject()

    def _on_succeeded(self, model_dir: str) -> None:
        self._downloaded_model_dir = model_dir
        QMessageBox.information(
            self,
            tr(self._lang, "dlg_dl_title"),
            tr(self._lang, "dlg_dl_success"),
        )
        self.accept()

    def _on_failed(self, is_network_err: bool, detail: str) -> None:
        msg = (
            tr(self._lang, "dlg_dl_no_internet", detail=detail)
            if is_network_err
            else tr(self._lang, "dlg_dl_failed", detail=detail)
        )
        QMessageBox.warning(self, tr(self._lang, "dlg_dl_title"), msg)
        self.reject()

    def closeEvent(self, event: object) -> None:
        if self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait(3000)
        super().closeEvent(event)  # type: ignore[arg-type]


def prompt_and_download_model(cfg: AppConfig, parent: Optional[QWidget] = None) -> Optional[str]:
    """Ask the user if they want to download the missing model, then run the downloader."""
    lang = cfg.language
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Question)
    box.setWindowTitle(tr(lang, "err_model_missing_title"))
    box.setText(tr(lang, "err_model_missing_body", path=str(cfg.resolved_model_dir())))
    btn_dl = box.addButton(tr(lang, "btn_download_now"), QMessageBox.ButtonRole.AcceptRole)
    box.addButton(tr(lang, "btn_later"), QMessageBox.ButtonRole.RejectRole)
    box.exec()

    if box.clickedButton() != btn_dl:
        return None

    dlg = ModelDownloadDialog(cfg, parent=parent)
    if dlg.exec() == QDialog.DialogCode.Accepted:
        return dlg.downloaded_model_dir
    return None
