"""Entry point for `python -m bangla_voice` and PyInstaller executables."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def _prepare_runtime_paths() -> None:
    """Ensure PyInstaller DLL paths and dev `src/` import path are configured."""
    if getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            os.environ["PATH"] = meipass + os.pathsep + os.environ.get("PATH", "")
            if hasattr(os, "add_dll_directory") and os.path.isdir(meipass):
                try:
                    os.add_dll_directory(meipass)
                except OSError:
                    pass
    else:
        src_dir = str(Path(__file__).resolve().parents[1])
        if src_dir not in sys.path:
            sys.path.insert(0, src_dir)


def _run_smoke_test_imports() -> int:
    """Verify all frozen runtime modules import cleanly inside the built PyInstaller EXE."""
    import bangla_voice.app  # noqa: F401
    import bangla_voice.engines.sherpa_engine  # noqa: F401
    import bangla_voice.engines.whisper_engine  # noqa: F401
    import ctranslate2  # noqa: F401
    import faster_whisper  # noqa: F401
    import onnxruntime  # noqa: F401
    import PySide6.QtWidgets  # noqa: F401
    import requests  # noqa: F401
    import sherpa_onnx  # noqa: F401
    import sounddevice  # noqa: F401

    for arg in sys.argv[1:]:
        if arg.startswith("--smoke-test-out="):
            out_path = Path(arg.split("=", 1)[1])
            out_path.write_text("OK\n", encoding="utf-8")
    return 0


_prepare_runtime_paths()

if "--smoke-test-imports" in sys.argv:
    raise SystemExit(_run_smoke_test_imports())

from bangla_voice.app import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
