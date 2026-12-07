# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller ONEDIR specification for Bangla Voice Typing."""

from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_dynamic_libs

SPEC_DIR = Path(SPECPATH).resolve()
REPO_ROOT = SPEC_DIR.parent

datas = []
binaries = []
hiddenimports = []

# Collect sherpa-onnx native DLLs, python bindings, and data files
s_datas, s_binaries, s_hidden = collect_all("sherpa_onnx")
datas += s_datas
binaries += s_binaries
hiddenimports += s_hidden

# Collect sounddevice and its Windows PortAudio DLL package (_sounddevice_data)
sd_datas, sd_binaries, sd_hidden = collect_all("sounddevice")
datas += sd_datas
binaries += sd_binaries + collect_dynamic_libs("sounddevice")
hiddenimports += sd_hidden

try:
    datas += collect_data_files("_sounddevice_data")
    binaries += collect_dynamic_libs("_sounddevice_data")
except Exception:
    pass

# Collect bijoy2unicode package for Unicode -> Bijoy (SutonnyMJ) conversion
try:
    b_datas, b_binaries, b_hidden = collect_all("bijoy2unicode")
    datas += b_datas
    binaries += b_binaries
    hiddenimports += b_hidden
except Exception:
    pass

# Bundle downloaded Bengali model folder, icons, and fonts
model_src = REPO_ROOT / "models" / "sherpa-onnx-streaming-zipformer-bn-vosk-2026-02-09"
if model_src.is_dir():
    datas.append((str(model_src), "models/sherpa-onnx-streaming-zipformer-bn-vosk-2026-02-09"))

icons_src = REPO_ROOT / "assets" / "icons"
if icons_src.is_dir():
    datas.append((str(icons_src), "assets/icons"))

fonts_src = REPO_ROOT / "assets" / "fonts"
if fonts_src.is_dir():
    datas.append((str(fonts_src), "assets/fonts"))

icon_file = icons_src / "app.ico"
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
