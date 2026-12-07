"""Catalog-driven, offline-first model manager using Python stdlib urllib only.

Supports .tar.bz2, .zip, and single-file downloads (e.g. silero_vad.onnx), HTTP Range
resume via .part files, SHA-256 verification, and zip-slip/traversal-safe atomic
extraction. Pure-Python helpers can be imported and unit-tested without PySide6.
"""

from __future__ import annotations

import errno
import hashlib
import json
import logging
import os
import shutil
import socket
import stat
import tarfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Optional

from bangla_voice.config import (
    AppConfig,
    get_appdata_models_dir,
    get_catalog_path,
    resolve_resource_path,
)
from bangla_voice.strings_bn import tr

try:
    from PySide6.QtCore import QThread, Signal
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

    HAS_QT = True
except ImportError:  # pragma: no cover - headless Linux test environment
    HAS_QT = False
    QThread = object  # type: ignore[misc, assignment]
    QDialog = object  # type: ignore[misc, assignment]
    QWidget = object  # type: ignore[misc, assignment]

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
CHUNK_BYTES = 65536
USER_AGENT = "BanglaVoiceTyping/1.0 (+https://github.com/YOUR_GITHUB_USERNAME/YOUR_REPO_NAME)"


class ModelDownloadError(RuntimeError):
    """Structured download/extraction error classified for clear Bengali messages."""

    def __init__(self, category: str, detail: str) -> None:
        super().__init__(detail)
        self.category = category  # "no_internet" | "http_404" | "disk_full" | "corrupt_archive" | "cancelled" | "other"
        self.detail = detail


@dataclass
class CatalogEntry:
    """Single model definition in models_catalog.json."""

    id: str
    name_bn: str
    description_bn: str
    engine: str  # "sherpa" | "whisper" | "vad"
    url: str
    archive: str  # "tar.bz2" | "zip" | "file" | "hf_files"
    folder_name: str
    required_files: list[str] = field(default_factory=list)
    approx_size_mb: float = 0.0
    sha256: str = ""
    license_note: str = ""
    name_en: str = ""
    description_en: str = ""
    required_any_of: list[list[str]] = field(default_factory=list)
    requires_ram_gb: int = 0
    languages: list[str] = field(default_factory=list)

    def display_name(self, lang: str) -> str:
        if lang == "en" and self.name_en:
            return self.name_en
        return self.name_bn or self.id

    def display_description(self, lang: str) -> str:
        if lang == "en" and self.description_en:
            return self.description_en
        return self.description_bn

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "CatalogEntry":
        req_id = str(raw.get("id", "")).strip()
        if not req_id:
            raise ValueError("Catalog entry missing 'id'")
        engine = str(raw.get("engine", "")).strip()
        if engine not in ("sherpa", "whisper", "vad"):
            raise ValueError(f"Catalog entry '{req_id}' has unsupported engine '{engine}'")
        archive = str(raw.get("archive", "")).strip()
        if archive not in ("tar.bz2", "zip", "file", "hf_files"):
            raise ValueError(f"Catalog entry '{req_id}' has unsupported archive '{archive}'")
        folder_name = str(raw.get("folder_name", "")).strip() or req_id
        if Path(folder_name).is_absolute() or ".." in Path(folder_name).parts:
            raise ValueError(f"Catalog entry '{req_id}' has unsafe folder_name '{folder_name}'")

        return cls(
            id=req_id,
            name_bn=str(raw.get("name_bn", req_id)),
            name_en=str(raw.get("name_en", "")),
            description_bn=str(raw.get("description_bn", "")),
            description_en=str(raw.get("description_en", "")),
            engine=engine,
            url=str(raw.get("url", "")).strip(),
            archive=archive,
            folder_name=folder_name,
            required_files=[str(x) for x in raw.get("required_files", [])],
            required_any_of=[[str(y) for y in group] for group in raw.get("required_any_of", [])],
            approx_size_mb=float(raw.get("approx_size_mb", 0.0)),
            requires_ram_gb=int(raw.get("requires_ram_gb", 0)),
            sha256=str(raw.get("sha256", "")).strip().lower(),
            license_note=str(raw.get("license_note", "")),
            languages=[str(x) for x in raw.get("languages", [])],
        )


def is_placeholder_url(url: str) -> bool:
    """Return True if URL still contains template GitHub owner/repo placeholders."""
    u = url.strip()
    return "YOUR_GITHUB_USERNAME" in u or "YOUR_REPO_NAME" in u


def _default_bundled_catalog_path() -> Path:
    bundled = resolve_resource_path("models_catalog.json")
    if bundled.is_file():
        return bundled
    return Path(__file__).resolve().parents[2] / "models_catalog.json"


def ensure_appdata_catalog(
    target_path: Optional[Path] = None,
    bundled_path: Optional[Path] = None,
) -> Path:
    """Copy bundled models_catalog.json to %APPDATA%\\BanglaVoiceTyping and sync placeholder URLs."""
    target = target_path or get_catalog_path()
    src = bundled_path or _default_bundled_catalog_path()
    if not target.is_file():
        if src.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, target)
        return target

    if src.is_file():
        try:
            bundled_raw = json.loads(src.read_text(encoding="utf-8"))
            target_raw = json.loads(target.read_text(encoding="utf-8"))
            bundled_models = [
                item for item in bundled_raw.get("models", []) if isinstance(item, dict) and item.get("id")
            ]
            bundled_urls = {
                str(item["id"]): str(item.get("url", "")).strip() for item in bundled_models
            }
            target_models = target_raw.get("models", [])
            if not isinstance(target_models, list):
                target_models = []
                target_raw["models"] = target_models
            existing_ids = {str(item.get("id", "")) for item in target_models if isinstance(item, dict)}

            changed = False
            for item in target_models:
                if not isinstance(item, dict):
                    continue
                entry_id = str(item.get("id", ""))
                cur_url = str(item.get("url", "")).strip()
                new_url = bundled_urls.get(entry_id, "")
                if cur_url and is_placeholder_url(cur_url) and new_url and not is_placeholder_url(new_url):
                    item["url"] = new_url
                    changed = True

            # Append any newly introduced bundled catalog entries (e.g. English/Arabic/Urdu models)
            for b_item in bundled_models:
                if str(b_item["id"]) not in existing_ids:
                    target_models.append(b_item)
                    changed = True

            if changed:
                target.write_text(
                    json.dumps(target_raw, indent=2, ensure_ascii=False),
                    encoding="utf-8",
                )
        except Exception as exc:
            logger.debug("Skipped AppData catalog placeholder sync: %s", exc)
    return target


def load_catalog(catalog_path: Optional[Path] = None) -> list[CatalogEntry]:
    """Load and validate catalog entries from AppData or bundled models_catalog.json."""
    path = catalog_path or ensure_appdata_catalog()
    if not path.is_file():
        fallback = _default_bundled_catalog_path()
        path = fallback
    raw = json.loads(path.read_text(encoding="utf-8"))
    models_raw = raw.get("models")
    if not isinstance(models_raw, list):
        raise ValueError("models_catalog.json must contain a 'models' list")
    entries: list[CatalogEntry] = []
    seen_ids: set[str] = set()
    for item in models_raw:
        entry = CatalogEntry.from_dict(item)
        if entry.id in seen_ids:
            raise ValueError(f"Duplicate catalog id: {entry.id}")
        seen_ids.add(entry.id)
        entries.append(entry)
    return entries


def save_catalog(entries: list[CatalogEntry], catalog_path: Optional[Path] = None) -> Path:
    """Persist catalog entries (e.g. edited URL) to %APPDATA%\\BanglaVoiceTyping\\models_catalog.json."""
    path = catalog_path or get_catalog_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"version": 1, "models": [asdict(e) for e in entries]}
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def verify_model_folder(
    model_dir: Path,
    required_files: tuple[str, ...] | list[str],
    required_any_of: Optional[list[list[str]]] = None,
) -> bool:
    """Verify all required files and optional alternatives (e.g. vocabulary.json|txt) exist."""
    if not model_dir.is_dir():
        return False
    for name in required_files:
        p = model_dir / name
        if not p.is_file() or p.stat().st_size <= 0:
            return False
    if required_any_of:
        for group in required_any_of:
            if not any((model_dir / cand).is_file() and (model_dir / cand).stat().st_size > 0 for cand in group):
                return False
    return True


def resolve_entry_dir(entry: CatalogEntry) -> Optional[Path]:
    """Find an installed location for a catalog entry (AppData models/ or bundled models/)."""
    candidates = [
        get_appdata_models_dir() / entry.folder_name,
        resolve_resource_path(f"models/{entry.folder_name}"),
    ]
    for cand in candidates:
        if verify_model_folder(cand, entry.required_files, entry.required_any_of):
            return cand
    return None


def is_entry_installed(entry: CatalogEntry) -> bool:
    return resolve_entry_dir(entry) is not None


def delete_entry_model(entry: CatalogEntry) -> bool:
    """Delete an installed model folder inside AppData\\models\\."""
    target = get_appdata_models_dir() / entry.folder_name
    if target.is_dir():
        shutil.rmtree(target)
        return True
    return False


def _validate_archive_member_path(member_name: str, dest_resolved: Path) -> Path:
    """Validate an archive member path to prevent path traversal / zip-slip."""
    if not member_name or "\x00" in member_name:
        raise ModelDownloadError("corrupt_archive", f"Invalid archive member name: {member_name!r}")
    normalized = member_name.replace("\\", "/")
    if normalized.startswith("/") or (len(normalized) >= 2 and normalized[1] == ":"):
        raise ModelDownloadError("corrupt_archive", f"Absolute archive path rejected: {member_name}")
    parts = [p for p in normalized.split("/") if p and p != "."]
    if any(p == ".." for p in parts):
        raise ModelDownloadError("corrupt_archive", f"Path traversal rejected: {member_name}")
    target = (dest_resolved / normalized).resolve()
    if target != dest_resolved and dest_resolved not in target.parents:
        raise ModelDownloadError("corrupt_archive", f"Archive path escapes destination: {member_name}")
    return target


def _safe_extract_tar(archive_path: Path, dest_dir: Path) -> list[str]:
    """Safely extract .tar / .tar.bz2 / .tar.gz rejecting symlinks and path traversal."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_resolved = dest_dir.resolve()
    top_dirs: list[str] = []
    try:
        with tarfile.open(archive_path, "r:*") as tar:
            members = tar.getmembers()
            for member in members:
                if member.issym() or member.islnk() or member.ischr() or member.isblk() or member.isfifo():
                    raise ModelDownloadError(
                        "corrupt_archive", f"Unsupported/symlink tar entry rejected: {member.name}"
                    )
                _validate_archive_member_path(member.name, dest_resolved)
                first_part = Path(member.name).parts[0] if Path(member.name).parts else ""
                if first_part and first_part not in top_dirs:
                    top_dirs.append(first_part)

            for member in members:
                target = _validate_archive_member_path(member.name, dest_resolved)
                if member.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                elif member.isfile():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    src_f = tar.extractfile(member)
                    if src_f is None:
                        continue
                    with src_f, open(target, "wb") as dst_f:
                        shutil.copyfileobj(src_f, dst_f)
    except ModelDownloadError:
        raise
    except (tarfile.TarError, EOFError, OSError) as exc:
        if getattr(exc, "errno", None) == errno.ENOSPC:
            raise ModelDownloadError("disk_full", str(exc)) from exc
        raise ModelDownloadError("corrupt_archive", str(exc)) from exc
    return top_dirs


def safe_extract_zip(archive_path: Path, dest_dir: Path) -> list[str]:
    """Safely extract a .zip archive rejecting symlinks and zip-slip traversal."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_resolved = dest_dir.resolve()
    top_dirs: list[str] = []
    try:
        with zipfile.ZipFile(archive_path, "r") as zf:
            infos = zf.infolist()
            for info in infos:
                # Unix symlink bit check (0o120000) in high 16 bits of external_attr
                mode = (info.external_attr >> 16) & 0o170000
                if mode == stat.S_IFLNK:
                    raise ModelDownloadError("corrupt_archive", f"Symlink zip entry rejected: {info.filename}")
                _validate_archive_member_path(info.filename, dest_resolved)
                first_part = Path(info.filename).parts[0] if Path(info.filename).parts else ""
                if first_part and first_part not in top_dirs:
                    top_dirs.append(first_part)

            for info in infos:
                target = _validate_archive_member_path(info.filename, dest_resolved)
                if info.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(info, "r") as src_f, open(target, "wb") as dst_f:
                        shutil.copyfileobj(src_f, dst_f)
    except ModelDownloadError:
        raise
    except (zipfile.BadZipFile, EOFError, OSError) as exc:
        if getattr(exc, "errno", None) == errno.ENOSPC:
            raise ModelDownloadError("disk_full", str(exc)) from exc
        raise ModelDownloadError("corrupt_archive", str(exc)) from exc
    return top_dirs


def compute_sha256(file_path: Path) -> str:
    """Compute lowercase SHA-256 hex digest using bounded chunk reads."""
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        while True:
            chunk = f.read(CHUNK_BYTES)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest().lower()


def _locate_extracted_model(
    staging_root: Path,
    required_files: list[str],
    required_any_of: list[list[str]],
) -> Optional[Path]:
    """Locate verified model payload inside extraction staging directory."""
    if verify_model_folder(staging_root, required_files, required_any_of):
        return staging_root
    for child in sorted(staging_root.iterdir()):
        if child.is_dir() and verify_model_folder(child, required_files, required_any_of):
            return child
    for sub in sorted(staging_root.rglob("*")):
        if sub.is_dir() and verify_model_folder(sub, required_files, required_any_of):
            return sub
    return None


def download_with_resume(
    url: str,
    dest_part: Path,
    cancel_event: Optional[threading.Event] = None,
    progress_cb: Optional[Callable[[int, int, float], None]] = None,
    retry_cb: Optional[Callable[[int], None]] = None,
    timeout_sec: float = 25.0,
) -> Path:
    """Download URL into `.part` file with HTTP Range resume, redirects, and 3 retries."""
    if is_placeholder_url(url):
        raise ModelDownloadError("placeholder_url", url)
    last_exc: Optional[Exception] = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        if cancel_event is not None and cancel_event.is_set():
            raise ModelDownloadError("cancelled", "Cancelled")
        try:
            existing_bytes = dest_part.stat().st_size if dest_part.is_file() else 0
            headers = {"User-Agent": USER_AGENT}
            if existing_bytes > 0:
                headers["Range"] = f"bytes={existing_bytes}-"

            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                status = getattr(resp, "status", 200)
                if status == 206 and existing_bytes > 0:
                    mode = "ab"
                    downloaded = existing_bytes
                    content_range = resp.headers.get("Content-Range", "")
                    content_len = resp.headers.get("Content-Length")
                    if "/" in content_range and content_range.rsplit("/", 1)[1].isdigit():
                        total_bytes = int(content_range.rsplit("/", 1)[1])
                    elif content_len and content_len.isdigit():
                        total_bytes = existing_bytes + int(content_len)
                    else:
                        total_bytes = 0
                else:
                    mode = "wb"
                    downloaded = 0
                    content_len = resp.headers.get("Content-Length")
                    total_bytes = int(content_len) if content_len and content_len.isdigit() else 0

                started = time.monotonic()
                session_bytes = 0
                dest_part.parent.mkdir(parents=True, exist_ok=True)
                with open(dest_part, mode) as out_f:
                    while True:
                        if cancel_event is not None and cancel_event.is_set():
                            raise ModelDownloadError("cancelled", "Cancelled")
                        chunk = resp.read(CHUNK_BYTES)
                        if not chunk:
                            break
                        out_f.write(chunk)
                        downloaded += len(chunk)
                        session_bytes += len(chunk)
                        elapsed = max(0.05, time.monotonic() - started)
                        speed_bps = session_bytes / elapsed
                        if progress_cb is not None:
                            progress_cb(downloaded, total_bytes, speed_bps)
                return dest_part
        except ModelDownloadError:
            raise
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise ModelDownloadError("http_404", f"HTTP 404: {url}") from exc
            if exc.code == 416 and dest_part.is_file():
                # Requested range already complete or invalid; reset .part cleanly
                dest_part.unlink(missing_ok=True)
            last_exc = exc
        except OSError as exc:
            if getattr(exc, "errno", None) == errno.ENOSPC:
                raise ModelDownloadError("disk_full", str(exc)) from exc
            last_exc = exc
        except (urllib.error.URLError, socket.timeout, TimeoutError) as exc:
            last_exc = exc

        if attempt < MAX_ATTEMPTS and (cancel_event is None or not cancel_event.is_set()):
            if retry_cb is not None:
                retry_cb(attempt + 1)
            time.sleep(1.2 * attempt)

    if isinstance(last_exc, urllib.error.HTTPError):
        raise ModelDownloadError("no_internet", f"HTTP {last_exc.code}: {last_exc.reason}")
    raise ModelDownloadError("no_internet", str(last_exc or "Network failure"))


def install_catalog_entry(
    entry: CatalogEntry,
    models_root: Optional[Path] = None,
    cancel_event: Optional[threading.Event] = None,
    progress_cb: Optional[Callable[[int, int, float], None]] = None,
    retry_cb: Optional[Callable[[int], None]] = None,
    stage_cb: Optional[Callable[[str], None]] = None,
) -> Path:
    """Download, verify SHA-256, safely extract, and atomically install a catalog entry."""
    root = models_root or get_appdata_models_dir()
    root.mkdir(parents=True, exist_ok=True)

    url = entry.url.strip()
    if not url:
        raise ModelDownloadError("other", "Missing model download URL")
    if is_placeholder_url(url):
        raise ModelDownloadError("placeholder_url", url)

    parsed_path = urllib.parse.unquote(urllib.parse.urlparse(url).path)
    url_name = PurePosixPath(parsed_path).name
    if entry.archive == "file":
        filename = entry.required_files[0] if entry.required_files else (url_name or f"{entry.id}.bin")
    elif entry.archive == "zip":
        filename = url_name if url_name.endswith(".zip") else f"{entry.id}.zip"
    else:
        filename = url_name or f"{entry.id}.tar.bz2"
    filename = Path(filename).name or f"{entry.id}.bin"

    part_path = root / f"{entry.id}__{filename}.part"
    archive_path = root / f"{entry.id}__{filename}"
    staging_dir = root / f"_staging_{entry.id}_{os.getpid()}"
    target_dir = root / entry.folder_name

    if staging_dir.exists():
        shutil.rmtree(staging_dir, ignore_errors=True)

    try:
        if entry.archive == "hf_files":
            base_url = url.rstrip("/")
            if not entry.required_files:
                raise ModelDownloadError("other", f"No required_files listed for hf_files entry {entry.id}")
            staging_dir.mkdir(parents=True, exist_ok=True)
            for fname in entry.required_files:
                safe_fname = Path(fname).name
                file_url = f"{base_url}/{safe_fname}"
                f_part = root / f"{entry.id}__{safe_fname}.part"
                download_with_resume(
                    url=file_url,
                    dest_part=f_part,
                    cancel_event=cancel_event,
                    progress_cb=progress_cb,
                    retry_cb=retry_cb,
                )
                shutil.move(str(f_part), str(staging_dir / safe_fname))
            if stage_cb is not None:
                stage_cb("verifying")
            verified_src = staging_dir
        else:
            download_with_resume(
                url=url,
                dest_part=part_path,
                cancel_event=cancel_event,
                progress_cb=progress_cb,
                retry_cb=retry_cb,
            )
            if archive_path.exists():
                archive_path.unlink()
            part_path.replace(archive_path)

            if entry.sha256:
                if stage_cb is not None:
                    stage_cb("verifying")
                actual_hash = compute_sha256(archive_path)
                if actual_hash != entry.sha256.lower():
                    raise ModelDownloadError(
                        "corrupt_archive",
                        f"SHA-256 mismatch: expected {entry.sha256}, got {actual_hash}",
                    )

            staging_dir.mkdir(parents=True, exist_ok=True)
            if entry.archive == "file":
                if stage_cb is not None:
                    stage_cb("verifying")
                target_file_name = entry.required_files[0] if entry.required_files else filename
                shutil.move(str(archive_path), str(staging_dir / target_file_name))
                verified_src = staging_dir
            else:
                if stage_cb is not None:
                    stage_cb("extracting")
                if entry.archive == "zip":
                    safe_extract_zip(archive_path, staging_dir)
                else:
                    _safe_extract_tar(archive_path, staging_dir)
                if stage_cb is not None:
                    stage_cb("verifying")
                verified_src = _locate_extracted_model(
                    staging_dir, entry.required_files, entry.required_any_of
                )
                if verified_src is None:
                    raise ModelDownloadError(
                        "corrupt_archive",
                        f"Required files missing after extraction: {', '.join(entry.required_files)}",
                    )

        if not verify_model_folder(verified_src, entry.required_files, entry.required_any_of):
            raise ModelDownloadError("corrupt_archive", "Extracted model failed file verification")

        # Atomic swap into %APPDATA%\BanglaVoiceTyping\models\<folder_name>
        backup_dir = root / f"_backup_{entry.folder_name}_{os.getpid()}"
        if backup_dir.exists():
            shutil.rmtree(backup_dir, ignore_errors=True)
        if target_dir.exists():
            target_dir.replace(backup_dir)
        try:
            shutil.move(str(verified_src), str(target_dir))
            if backup_dir.exists():
                shutil.rmtree(backup_dir, ignore_errors=True)
        except Exception:
            if backup_dir.exists() and not target_dir.exists():
                backup_dir.replace(target_dir)
            raise

        return target_dir
    finally:
        if staging_dir.exists():
            shutil.rmtree(staging_dir, ignore_errors=True)
        if archive_path.exists():
            archive_path.unlink(missing_ok=True)


def format_download_error_message(lang: str, category: str, detail: str) -> str:
    """Map structured error category into clear Bengali/English user guidance."""
    if category == "placeholder_url":
        return tr(lang, "dlg_dl_err_placeholder_url", detail=detail)
    if category == "http_404":
        return tr(lang, "dlg_dl_err_404", detail=detail)
    if category == "disk_full":
        return tr(lang, "dlg_dl_err_disk_full", detail=detail)
    if category == "corrupt_archive":
        return tr(lang, "dlg_dl_err_corrupt", detail=detail)
    if category == "no_internet":
        return tr(lang, "dlg_dl_no_internet", detail=detail)
    if category == "cancelled":
        return tr(lang, "dlg_dl_cancelled")
    return tr(lang, "dlg_dl_failed", detail=detail)


if HAS_QT:

    class CatalogDownloadWorker(QThread):
        """Background Qt worker that downloads & extracts a single catalog model entry."""

        progress_changed = Signal(int)  # 0..100 or -1
        status_changed = Signal(str)
        succeeded = Signal(str, str)  # (entry_id, installed_dir)
        failed = Signal(str, str)  # (category, detail)

        def __init__(self, entry: CatalogEntry, language: str = "bn") -> None:
            super().__init__()
            self._entry = entry
            self._lang = language
            self._cancel_event = threading.Event()

        def cancel(self) -> None:
            self._cancel_event.set()

        def run(self) -> None:
            self.status_changed.emit(tr(self._lang, "dlg_dl_preparing"))

            def on_progress(downloaded: int, total: int, speed_bps: float) -> None:
                dl_mb = downloaded / (1024 * 1024)
                speed_mb = speed_bps / (1024 * 1024)
                if total > 0:
                    pct = min(100, int((downloaded * 100) / total))
                    tot_mb = total / (1024 * 1024)
                    self.progress_changed.emit(pct)
                    self.status_changed.emit(
                        tr(
                            self._lang,
                            "dlg_dl_downloading_speed",
                            downloaded=dl_mb,
                            total=tot_mb,
                            speed=speed_mb,
                        )
                    )
                else:
                    self.progress_changed.emit(-1)
                    self.status_changed.emit(
                        tr(
                            self._lang,
                            "dlg_dl_downloading_unknown_speed",
                            downloaded=dl_mb,
                            speed=speed_mb,
                        )
                    )

            def on_retry(attempt_num: int) -> None:
                self.status_changed.emit(tr(self._lang, "dlg_dl_retrying", attempt=attempt_num))

            def on_stage(stage: str) -> None:
                self.progress_changed.emit(-1)
                if stage == "extracting":
                    self.status_changed.emit(tr(self._lang, "dlg_dl_extracting"))
                elif stage == "verifying":
                    self.status_changed.emit(tr(self._lang, "dlg_dl_verifying"))

            try:
                installed_dir = install_catalog_entry(
                    self._entry,
                    cancel_event=self._cancel_event,
                    progress_cb=on_progress,
                    retry_cb=on_retry,
                    stage_cb=on_stage,
                )
                self.progress_changed.emit(100)
                self.succeeded.emit(self._entry.id, str(installed_dir))
            except ModelDownloadError as exc:
                self.failed.emit(exc.category, exc.detail)
            except Exception as exc:
                logger.exception("Unexpected error downloading model %s", self._entry.id)
                self.failed.emit("other", str(exc))

    class ModelDownloadDialog(QDialog):
        """Modal progress dialog for downloading a catalog entry (or sequence of entries)."""

        def __init__(
            self,
            entry_or_cfg: CatalogEntry | AppConfig,
            language: Optional[str] = None,
            parent: Optional[QWidget] = None,
        ) -> None:
            super().__init__(parent)
            if isinstance(entry_or_cfg, CatalogEntry):
                self._entry = entry_or_cfg
                self._lang = language or "bn"
            else:
                cfg = entry_or_cfg
                self._lang = language or cfg.language
                self._entry = CatalogEntry(
                    id="sherpa-bn-streaming",
                    name_bn="বাংলা স্পিচ মডেল",
                    name_en="Bangla Speech Model",
                    description_bn="",
                    engine="sherpa",
                    url=cfg.model_download_url,
                    archive="tar.bz2",
                    folder_name="sherpa-onnx-streaming-zipformer-bn-vosk-2026-02-09",
                    required_files=list(cfg.required_model_filenames()),
                )

            self._downloaded_model_dir: Optional[str] = None
            self.setWindowTitle(
                f"{tr(self._lang, 'dlg_dl_title')} — {self._entry.display_name(self._lang)}"
            )
            self.setMinimumWidth(480)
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

            self._worker = CatalogDownloadWorker(self._entry, language=self._lang)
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

        def _on_succeeded(self, _entry_id: str, model_dir: str) -> None:
            self._downloaded_model_dir = model_dir
            QMessageBox.information(
                self,
                tr(self._lang, "dlg_dl_title"),
                tr(self._lang, "dlg_dl_success"),
            )
            self.accept()

        def _on_failed(self, category: str, detail: str) -> None:
            if category == "cancelled":
                self.reject()
                return
            msg = format_download_error_message(self._lang, category, detail)
            QMessageBox.warning(self, tr(self._lang, "dlg_dl_title"), msg)
            self.reject()

        def closeEvent(self, event: object) -> None:
            if self._worker.isRunning():
                self._worker.cancel()
                self._worker.wait(3000)
            super().closeEvent(event)  # type: ignore[arg-type]

    def prompt_and_download_entry(
        entry: CatalogEntry,
        lang: str,
        parent: Optional[QWidget] = None,
        extra_note: str = "",
    ) -> Optional[str]:
        """Prompt the user in Bengali/English to download a missing catalog model."""
        box = QMessageBox(parent)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(tr(lang, "err_model_missing_title"))
        body = tr(
            lang,
            "err_catalog_missing_body",
            name=entry.display_name(lang),
            size=int(entry.approx_size_mb or 0),
        )
        if extra_note:
            body = f"{body}\n\n{extra_note}"
        box.setText(body)
        btn_dl = box.addButton(tr(lang, "btn_download_now"), QMessageBox.ButtonRole.AcceptRole)
        box.addButton(tr(lang, "btn_later"), QMessageBox.ButtonRole.RejectRole)
        box.exec()

        if box.clickedButton() != btn_dl:
            return None

        dlg = ModelDownloadDialog(entry, language=lang, parent=parent)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            return dlg.downloaded_model_dir
        return None

    def prompt_and_download_model(cfg: AppConfig, parent: Optional[QWidget] = None) -> Optional[str]:
        """Compatibility wrapper for downloading the default Mode A sherpa model."""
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

        dlg = ModelDownloadDialog(cfg, language=lang, parent=parent)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            return dlg.downloaded_model_dir
        return None
