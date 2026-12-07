"""Configuration, path resolution, RAM detection, logging, and Windows startup."""

from __future__ import annotations

import ctypes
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
DEFAULT_VAD_FOLDER = "silero-vad"
DEFAULT_WHISPER_ID = "whisper-bn-turbo-ct2-int8"
DEFAULT_WHISPER_FOLDER = "whisper-bn-ct2-int8"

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


def get_catalog_path() -> Path:
    """Return the editable user catalog path inside AppData."""
    return get_app_data_dir() / "models_catalog.json"


def get_corrections_path() -> Path:
    """Return the corrections dictionary path inside AppData."""
    return get_app_data_dir() / "corrections.json"


def get_dataset_dir() -> Path:
    """Return %APPDATA%\\BanglaVoiceTyping\\dataset and ensure it exists."""
    target = get_app_data_dir() / "dataset"
    target.mkdir(parents=True, exist_ok=True)
    return target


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


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_uint32),
        ("dwMemoryLoad", ctypes.c_uint32),
        ("ullTotalPhys", ctypes.c_uint64),
        ("ullAvailPhys", ctypes.c_uint64),
        ("ullTotalPageFile", ctypes.c_uint64),
        ("ullAvailPageFile", ctypes.c_uint64),
        ("ullTotalVirtual", ctypes.c_uint64),
        ("ullAvailVirtual", ctypes.c_uint64),
        ("sullAvailExtendedVirtual", ctypes.c_uint64),
    ]


def get_installed_ram_gb() -> float:
    """Detect installed physical RAM in gigabytes using GlobalMemoryStatusEx on Windows."""
    if sys.platform == "win32":
        try:
            stat = _MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                return round(stat.ullTotalPhys / (1024 ** 3), 2)
        except Exception:
            pass
    meminfo = Path("/proc/meminfo")
    if meminfo.is_file():
        try:
            for line in meminfo.read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.startswith("MemTotal:"):
                    kb = int(line.split()[1])
                    return round(kb / (1024 ** 2), 2)
        except Exception:
            pass
    return 0.0


@dataclass
class AppConfig:
    """Persistent user configuration."""

    language: str = "bn"  # "bn" or "en"
    recognition_mode: str = "fast"  # "fast" (sherpa-onnx streaming) or "accurate" (Whisper + VAD)
    hotkey: str = "Ctrl+Alt+B"
    mic_device_index: Optional[int] = None
    mic_device_name: str = ""
    typing_method: str = "unicode"  # "unicode" or "clipboard"
    output_encoding: str = "unicode"  # "unicode" or "bijoy"
    live_word_typing: bool = True  # Type stable completed words live while speaking (Mode A)
    trailing_space: bool = True
    start_with_windows: bool = False

    # Floating bar position (None = centered near bottom)
    overlay_x: Optional[int] = None
    overlay_y: Optional[int] = None

    # Mode A (sherpa-onnx streaming) model configuration
    model_dir: str = f"models/{DEFAULT_MODEL_FOLDER}"
    model_download_url: str = DEFAULT_MODEL_URL
    encoder_file: str = "encoder.onnx"
    decoder_file: str = "decoder.onnx"
    joiner_file: str = "joiner.onnx"
    tokens_file: str = "tokens.txt"
    model_type: str = "zipformer2"

    # Mode B (Whisper + Silero VAD) configuration
    whisper_model_id: str = DEFAULT_WHISPER_ID
    whisper_model_dir: str = f"models/{DEFAULT_WHISPER_FOLDER}"
    vad_model_dir: str = f"models/{DEFAULT_VAD_FOLDER}"
    vad_min_silence_sec: float = 0.6
    vad_min_speech_sec: float = 0.25
    vad_max_speech_sec: float = 28.0
    whisper_beam_size: int = 5
    whisper_initial_prompt: str = ""
    whisper_min_avg_logprob: float = -1.2
    whisper_max_no_speech_prob: float = 0.75

    # Part 3: Local-only opt-in training sample saving
    save_training_samples: bool = False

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
            if all((candidate / name).is_file() for name in self.required_model_filenames()):
                return candidate
            fallback_rel = Path(f"models/{DEFAULT_MODEL_FOLDER}")
            for root in get_resource_roots():
                mdir = root / fallback_rel
                if all((mdir / name).is_file() for name in self.required_model_filenames()):
                    return mdir
            return candidate
        for root in get_resource_roots():
            mdir = root / candidate
            if all((mdir / name).is_file() for name in self.required_model_filenames()):
                return mdir
        return resolve_resource_path(self.model_dir)

    def missing_model_files(self) -> list[str]:
        """Return list of missing required sherpa-onnx streaming model file paths."""
        mdir = self.resolved_model_dir()
        required = [mdir / name for name in self.required_model_filenames()]
        return [str(p) for p in required if not p.is_file()]

    def resolved_vad_model_dir(self) -> Path:
        candidate = Path(self.vad_model_dir)
        if candidate.is_absolute():
            if (candidate / "silero_vad.onnx").is_file():
                return candidate
            fallback_rel = Path(f"models/{DEFAULT_VAD_FOLDER}")
            for root in get_resource_roots():
                mdir = root / fallback_rel
                if (mdir / "silero_vad.onnx").is_file():
                    return mdir
            return candidate
        for root in get_resource_roots():
            mdir = root / candidate
            if (mdir / "silero_vad.onnx").is_file():
                return mdir
        return resolve_resource_path(self.vad_model_dir)

    def resolved_vad_file(self) -> Path:
        return self.resolved_vad_model_dir() / "silero_vad.onnx"

    def resolved_whisper_model_dir(self) -> Path:
        candidate = Path(self.whisper_model_dir)
        if candidate.is_absolute():
            if (candidate / "model.bin").is_file():
                return candidate
            fallback_rel = Path(f"models/{DEFAULT_WHISPER_FOLDER}")
            for root in get_resource_roots():
                mdir = root / fallback_rel
                if (mdir / "model.bin").is_file():
                    return mdir
            return candidate
        for root in get_resource_roots():
            mdir = root / candidate
            if (mdir / "model.bin").is_file():
                return mdir
        return resolve_resource_path(self.whisper_model_dir)

    def missing_whisper_mode_requirements(self) -> list[str]:
        """Return missing model IDs ('silero-vad', whisper_model_id) for Accurate Mode."""
        missing: list[str] = []
        if not self.resolved_vad_file().is_file():
            missing.append("silero-vad")
        wdir = self.resolved_whisper_model_dir()
        base_ok = all(
            (wdir / name).is_file()
            for name in ("model.bin", "config.json", "tokenizer.json", "preprocessor_config.json")
        )
        vocab_ok = (wdir / "vocabulary.json").is_file() or (wdir / "vocabulary.txt").is_file()
        if not (base_ok and vocab_ok):
            missing.append(self.whisper_model_id or DEFAULT_WHISPER_ID)
        return missing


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
        if cfg.recognition_mode not in ("fast", "accurate"):
            cfg.recognition_mode = "fast"
        cfg.vad_max_speech_sec = max(5.0, min(28.0, float(cfg.vad_max_speech_sec)))
        cfg.vad_min_silence_sec = max(0.2, min(5.0, float(cfg.vad_min_silence_sec)))
        cfg.vad_min_speech_sec = max(0.1, min(3.0, float(cfg.vad_min_speech_sec)))
        cfg.whisper_beam_size = max(1, min(10, int(cfg.whisper_beam_size)))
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
    """Configure rotating UTF-8 file logging in AppData (DEBUG to file for Bijoy/ASR diagnostics)."""
    logger = logging.getLogger("bangla_voice")
    if logger.handlers:
        return logger

    logger.setLevel(logging.DEBUG)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")

    file_handler = RotatingFileHandler(
        get_log_path(),
        maxBytes=1_000_000,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(fmt)
    logger.addHandler(file_handler)

    if sys.stderr is not None:
        stream_handler = logging.StreamHandler(sys.stderr)
        stream_handler.setLevel(logging.INFO)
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
