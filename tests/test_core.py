"""Unit tests for pure Python logic (no GUI or Windows hardware required)."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from bangla_voice.config import AppConfig, DEFAULT_MODEL_URL, ENDPOINT_PRESETS, load_config, save_config  # noqa: E402
from bangla_voice.strings_bn import STRINGS, tr  # noqa: E402


class CoreTests(unittest.TestCase):
    def test_required_repo_files_exist(self) -> None:
        expected = [
            ".github/workflows/build-windows.yml",
            "src/bangla_voice/__init__.py",
            "src/bangla_voice/__main__.py",
            "src/bangla_voice/app.py",
            "src/bangla_voice/recognizer.py",
            "src/bangla_voice/audio.py",
            "src/bangla_voice/typer.py",
            "src/bangla_voice/hotkey.py",
            "src/bangla_voice/config.py",
            "src/bangla_voice/model_manager.py",
            "src/bangla_voice/ui_overlay.py",
            "src/bangla_voice/ui_settings.py",
            "src/bangla_voice/strings_bn.py",
            "src/bangla_voice/cli_test.py",
            "scripts/download_model.py",
            "scripts/generate_icons.py",
            "packaging/bangla_voice.spec",
            "installer/setup.iss",
            "requirements.txt",
            "LICENSE",
            "README.md",
            ".gitignore",
            "assets/icons/app.ico",
            "assets/icons/tray_idle.png",
            "assets/icons/tray_listening.png",
            "assets/fonts/README.txt",
        ]
        for rel in expected:
            self.assertTrue((ROOT / rel).exists(), f"Missing file: {rel}")

    def test_strings_have_matching_keys(self) -> None:
        bn_keys = set(STRINGS["bn"].keys())
        en_keys = set(STRINGS["en"].keys())
        self.assertEqual(bn_keys, en_keys)
        self.assertIn("Ctrl+Alt+B", tr("bn", "tray_idle", hotkey="Ctrl+Alt+B"))

    def test_endpoint_presets_and_threads(self) -> None:
        cfg = AppConfig()
        cfg.apply_endpoint_preset("fast")
        self.assertEqual(
            (cfg.rule1_min_trailing_silence, cfg.rule2_min_trailing_silence, cfg.rule3_min_utterance_length),
            ENDPOINT_PRESETS["fast"],
        )
        self.assertGreaterEqual(cfg.effective_num_threads(), 1)
        self.assertLessEqual(cfg.effective_num_threads(), 4)
        self.assertEqual(cfg.model_download_url, DEFAULT_MODEL_URL)

    def test_config_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            old_appdata = os.environ.get("APPDATA")
            os.environ["APPDATA"] = tmp
            try:
                cfg = AppConfig(
                    hotkey="Ctrl+Shift+V",
                    typing_method="clipboard",
                    trailing_space=False,
                    model_download_url="https://example.com/custom-model.tar.bz2",
                )
                save_config(cfg)
                loaded = load_config()
                self.assertEqual(loaded.hotkey, "Ctrl+Shift+V")
                self.assertEqual(loaded.typing_method, "clipboard")
                self.assertFalse(loaded.trailing_space)
                self.assertEqual(loaded.model_download_url, "https://example.com/custom-model.tar.bz2")
            finally:
                if old_appdata is None:
                    os.environ.pop("APPDATA", None)
                else:
                    os.environ["APPDATA"] = old_appdata


if __name__ == "__main__":
    unittest.main()
