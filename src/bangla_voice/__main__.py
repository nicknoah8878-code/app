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


_prepare_runtime_paths()

from bangla_voice.app import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
