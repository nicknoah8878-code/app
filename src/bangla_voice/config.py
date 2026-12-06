"""Configuration, path resolution, logging, and Windows startup management."""

from __future__ import annotations

import json
import logging
import os
import sys
from dataclasses import asdict, dataclass
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, Optional

from bangla_voice import __app_name__

DEFAULT_MODEL_FOLDER = "sherpa-onnx-streaming-zipformer-bn-vosk-2026-02-09"
DEFAULT_MODEL_URL = (
    "https://github.com/k2-fsa/sherpa-onnx/releases/download/"
    f"asr-models/{DEFAULT_MODEL_FOLDER}.tar.bz2"
)

# Endpoint presets: (rule1_min_trailing_silence, rule2_min_trailing_silence, rule3_min_utterance_length)
ENDPOINT_PRESETS: dict[str, tuple[float, float, float]] = {
    "realtime": (0.9, 0.5, 10.0),
    "fast": (1.4, 0.7, 15.0),
    "normal": (2.2, 1.0, 20.0),
    "patient": (3.2, 1.6, 30.0),
}


def get_app_data_dir() -> Path:
    """Return %APPDATA%\\BanglaVoiceTyping (or home fallback) and ensure it exists."""
    appdata = os.environ.get("APPDATA")
    base = Path(appdata) if appdata else Path.home()
    target = base / __app_name__
    target.mkdir(parents=True, exist_ok=True)
    return target


def get_appdata_models_dir() -> Path:
    """Return %APPDATA%\\BanglaVoiceTyping\\models and ensure it exists."""
    target = get_app_data_dir() / "models"
    target.mkdir(parents=True, exist_ok=True)
    return target


def get_config_path() -> Path:
    """Return the path to config.json inside AppData."""
    return get_app_data_dir() / "config.json"


def get_log_path() -> Path:
    """Return the path to the rotating log file inside AppData."""
    return get_app_data_dir() / "bangla_voice.log"


def get_resource_roots() -> list[Path]:
    """Return candidate root directories for bundled/local assets and models."""
    roots: list[Path] = []
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        roots.append(exe_dir)
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            roots.append(Path(meipass))
    else:
        roots.append(Path(__file__).resolve().parents[2])
        roots.append(Path.cwd())
    roots.append(get_app_data_dir())

    unique: list[Path] = []
    for root in roots:
        if root not in unique:
            unique.append(root)
    return unique


def resolve_resource_path(relative_or_abs: str) -> Path:
    """Resolve a path relative to executable, PyInstaller bundle, repo root, or AppData."""
    candidate = Path(relative_or_abs)
    if candidate.is_absolute():
        return candidate
    for root in get_resource_roots():
        resolved = root / candidate
        if resolved.exists():
            return resolved
    return get_resource_roots()[0] / candidate


def default_num_threads() -> int:
    """Use min(4, CPU cores) as recommended for CPU inference."""
    cores = os.cpu_count() or 1
    return max(1, min(4, cores))


@dataclass
class AppConfig:
    """Persistent user configuration."""

    language: str = "bn"  # "bn" or "en"
    hotkey: str = "Ctrl+Alt+B"
    mic_device_index: Optional[int] = None
    mic_device_name: str = ""
    typing_method: str = "unicode"  # "unicode" or "clipboard"
    output_encoding: str = "unicode"  # "unicode" or "bijoy"
    live_word_typing: bool = True  # Type stable completed words live while speaking
    trailing_space: bool = True
    start_with_windows: bool = False

    # Floating bar position (None = centered near bottom)
    overlay_x: Optional[int] = None
    overlay_y: Optional[int] = None

    # Model configuration (swappable without code changes)
    model_dir: str = f"models/{DEFAULT_MODEL_FOLDER}"
    model_download_url: str = DEFAULT_MODEL_URL
    encoder_file: str = "encoder.onnx"
    decoder_file: str = "decoder.onnx"
    joiner_file: str = "joiner.onnx"
    tokens_file: str = "tokens.txt"
    model_type: str = "zipformer2"

    # Inference & endpoint detection
    num_threads: int = 0  # 0 means auto -> min(4, CPU cores)
    endpoint_sensitivity: str = "fast"  # "realtime", "fast", "normal", "patient"
    rule1_min_trailing_silence: float = 1.4
    rule2_min_trailing_silence: float = 0.7
    rule3_min_utterance_length: float = 15.0

    def effective_num_threads(self) -> int:
        if self.num_threads <= 0:
            return default_num_threads()
        return max(1, min(16, int(self.num_threads)))

    def apply_endpoint_preset(self, sensitivity: str) -> None:
        self.endpoint_sensitivity = sensitivity
        if sensitivity in ENDPOINT_PRESETS:
            r1, r2, r3 = ENDPOINT_PRESETS[sensitivity]
            self.rule1_min_trailing_silence = r1
            self.rule2_min_trailing_silence = r2
            self.rule3_min_utterance_length = r3

    def required_model_filenames(self) -> tuple[str, str, str, str]:
        return (
            self.encoder_file,
            self.decoder_file,
            self.joiner_file,
            self.tokens_file,
        )

    def resolved_model_dir(self) -> Path:
        candidate = Path(self.model_dir)
        if candidate.is_absolute():
            return candidate
        for root in get_resource_roots():
            mdir = root / candidate
            if all((mdir / name).is_file() for name in self.required_model_filenames()):
                return mdir
        return resolve_resource_path(self.model_dir)

    def missing_model_files(self) -> list[str]:
        """Return list of missing required model file paths."""
        mdir = self.resolved_model_dir()
        required = [mdir / name for name in self.required_model_filenames()]
        return [str(p) for p in required if not p.is_file()]


def load_config() -> AppConfig:
    """Load config.json from AppData, falling back safely to defaults."""
    cfg_path = get_config_path()
    defaults = AppConfig(num_threads=default_num_threads())
    if not cfg_path.is_file():
        return defaults
    try:
        raw: dict[str, Any] = json.loads(cfg_path.read_text(encoding="utf-8"))
        valid_fields = {f.name for f in defaults.__dataclass_fields__.values()}
        filtered = {k: v for k, v in raw.items() if k in valid_fields}
        cfg = AppConfig(**filtered)
        if cfg.num_threads <= 0:
            cfg.num_threads = default_num_threads()
        if not cfg.model_download_url:
            cfg.model_download_url = DEFAULT_MODEL_URL
        if cfg.output_encoding not in ("unicode", "bijoy"):
            cfg.output_encoding = "unicode"
        return cfg
    except Exception as exc:
        logging.getLogger(__name__).warning("Failed to load config.json (%s); using defaults.", exc)
        return defaults


def save_config(cfg: AppConfig) -> None:
    """Save configuration as formatted UTF-8 JSON to AppData."""
    cfg_path = get_config_path()
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(
        json.dumps(asdict(cfg), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def setup_logging() -> logging.Logger:
    """Configure rotating UTF-8 file logging in AppData."""
    logger = logging.getLogger("bangla_voice")
    if logger.handlers:
        return logger

    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")

    file_handler = RotatingFileHandler(
        get_log_path(),
        maxBytes=1_000_000,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(fmt)
    logger.addHandler(file_handler)

    if sys.stderr is not None:
        stream_handler = logging.StreamHandler(sys.stderr)
        stream_handler.setFormatter(fmt)
        logger.addHandler(stream_handler)

    return logger


def set_start_with_windows(enabled: bool) -> tuple[bool, str]:
    """Add or remove per-user Windows Run registry entry (no admin needed)."""
    if sys.platform != "win32":
        return False, "Windows only"
    try:
        import winreg

        run_key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, run_key_path, 0, winreg.KEY_SET_VALUE
        ) as key:
            if enabled:
                if getattr(sys, "frozen", False):
                    cmd = f'"{sys.executable}"'
                else:
                    python_exe = Path(sys.executable)
                    pythonw = python_exe.with_name("pythonw.exe")
                    runner = pythonw if pythonw.exists() else python_exe
                    cmd = f'"{runner}" -m bangla_voice'
                winreg.SetValueEx(key, __app_name__, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, __app_name__)
                except FileNotFoundError:
                    pass
        return True, ""
    except OSError as exc:
        return False, str(exc)
