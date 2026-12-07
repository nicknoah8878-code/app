# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller ONEDIR specification for Bangla Voice Typing."""

from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_dynamic_libs

SPEC_DIR = Path(SPECPATH).resolve()
REPO_ROOT = SPEC_DIR.parent

datas = []
binaries = []
hiddenimports = []

# Collect sherpa-onnx, faster-whisper (+ requests/huggingface_hub/av), ctranslate2, tokenizers, and onnxruntime
for pkg in (
    "sherpa_onnx",
    "faster_whisper",
    "ctranslate2",
    "tokenizers",
    "onnxruntime",
    "sounddevice",
    "requests",
    "urllib3",
    "certifi",
    "charset_normalizer",
    "idna",
    "huggingface_hub",
    "av",
    "yaml",
    "tqdm",
    "filelock",
    "packaging",
):
    try:
        p_datas, p_binaries, p_hidden = collect_all(pkg)
        datas += p_datas
        binaries += p_binaries + collect_dynamic_libs(pkg)
        hiddenimports += p_hidden
    except Exception:
        pass

for extra_pkg in ("_sounddevice_data", "ctranslate2", "faster_whisper", "onnxruntime"):
    try:
        datas += collect_data_files(extra_pkg)
        binaries += collect_dynamic_libs(extra_pkg)
    except Exception:
        pass

# Bundle models_catalog.json and all pre-prepared offline models
catalog_src = REPO_ROOT / "models_catalog.json"
if catalog_src.is_file():
    datas.append((str(catalog_src), "."))

# Bundle downloaded Bengali streaming model, Silero VAD, and converted Whisper model
model_src = REPO_ROOT / "models" / "sherpa-onnx-streaming-zipformer-bn-vosk-2026-02-09"
if model_src.is_dir():
    datas.append((str(model_src), "models/sherpa-onnx-streaming-zipformer-bn-vosk-2026-02-09"))

vad_src = REPO_ROOT / "models" / "silero-vad"
if vad_src.is_dir():
    datas.append((str(vad_src), "models/silero-vad"))

whisper_src = REPO_ROOT / "models" / "whisper-bn-ct2-int8"
if whisper_src.is_dir():
    datas.append((str(whisper_src), "models/whisper-bn-ct2-int8"))

for asset_dir in ("icons", "fonts", "test_wav"):
    src_dir = REPO_ROOT / "assets" / asset_dir
    if src_dir.is_dir():
        datas.append((str(src_dir), f"assets/{asset_dir}"))

icon_file = REPO_ROOT / "assets" / "icons" / "app.ico"
version_file = SPEC_DIR / "version_info.txt"

a = Analysis(
    [str(REPO_ROOT / "src" / "bangla_voice" / "__main__.py")],
    pathex=[str(REPO_ROOT / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="BanglaVoiceTyping",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(icon_file) if icon_file.is_file() else None,
    version=str(version_file) if version_file.is_file() else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="BanglaVoiceTyping",
)
