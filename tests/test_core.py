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

from bangla_voice.bijoy import apply_output_encoding, build_sutonny_rtf, convert_unicode_to_bijoy  # noqa: E402
from bangla_voice.config import AppConfig, DEFAULT_MODEL_URL, ENDPOINT_PRESETS, load_config, save_config  # noqa: E402
from bangla_voice.live_commit import LiveCommitTracker  # noqa: E402
from bangla_voice.strings_bn import STRINGS, tr  # noqa: E402


class CoreTests(unittest.TestCase):
    def test_required_repo_files_exist(self) -> None:
        expected = [
            ".github/workflows/build-windows.yml",
            "src/bangla_voice/__init__.py",
            "src/bangla_voice/__main__.py",
            "src/bangla_voice/app.py",
            "src/bangla_voice/bijoy.py",
            "src/bangla_voice/live_commit.py",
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
            "packaging/version_info.txt",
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

    def test_clean_uninstall_script_rules(self) -> None:
        iss_text = (ROOT / "installer" / "setup.iss").read_text(encoding="utf-8")
        for token in (
            "[UninstallDelete]",
            r"{userappdata}\BanglaVoiceTyping",
            r"{localappdata}\BanglaVoiceTyping",
            "{app}",
            "taskkill.exe",
            "CurUninstallStepChanged",
            "RegDeleteValue",
            "DelTree",
        ):
            self.assertIn(token, iss_text, f"Missing clean uninstall rule: {token}")

    def test_strings_have_matching_keys(self) -> None:
        bn_keys = set(STRINGS["bn"].keys())
        en_keys = set(STRINGS["en"].keys())
        self.assertEqual(bn_keys, en_keys)
        self.assertIn("Ctrl+Alt+B", tr("bn", "tray_idle", hotkey="Ctrl+Alt+B"))

    def test_endpoint_presets_and_threads(self) -> None:
        cfg = AppConfig()
        self.assertIn("realtime", ENDPOINT_PRESETS)
        cfg.apply_endpoint_preset("fast")
        self.assertEqual(
            (cfg.rule1_min_trailing_silence, cfg.rule2_min_trailing_silence, cfg.rule3_min_utterance_length),
            ENDPOINT_PRESETS["fast"],
        )
        self.assertGreaterEqual(cfg.effective_num_threads(), 1)
        self.assertLessEqual(cfg.effective_num_threads(), 4)
        self.assertEqual(cfg.model_download_url, DEFAULT_MODEL_URL)

    def test_bijoy_conversion_and_rtf(self) -> None:
        self.assertEqual(apply_output_encoding("আমি বাংলায়।", "unicode"), "আমি বাংলায়।")
        converted = apply_output_encoding("আমি।", "bijoy")
        self.assertIn("Avwg", converted)
        self.assertIn("|", converted)
        self.assertEqual(convert_unicode_to_bijoy("কর্ম"), "Kg\u00a9")
        # Both precomposed (U+09DF) and decomposed (য + ়) should convert cleanly to 'q' (য়)
        self.assertEqual(convert_unicode_to_bijoy("বাংল\u09be\u09af\u09bc"), "evsjvq")
        self.assertEqual(convert_unicode_to_bijoy("বাংল\u09be\u09df"), "evsjvq")
        self.assertEqual(convert_unicode_to_bijoy("\u09dc\u09dd"), "op")
        self.assertEqual(convert_unicode_to_bijoy(""), "")

        rtf = build_sutonny_rtf("Avwg \u2020Kv_vq|").decode("ascii")
        self.assertIn(r"\ansicpg1252", rtf)
        self.assertIn(r"\fcharset0 SutonnyMJ;", rtf)
        self.assertIn(r"Avwg \'86Kv_vq|", rtf)

    def test_live_commit_tracker_zero_backspace(self) -> None:
        tracker = LiveCommitTracker(enabled=True, stability_hits=2)
        self.assertEqual(tracker.step("আমি"), "")
        self.assertEqual(tracker.step("আমি বাং"), "")
        self.assertEqual(tracker.step("আমি বাংলায়"), "আমি")
        self.assertEqual(tracker.step("আমি বাংলায় গা"), "")
        self.assertEqual(tracker.step("আমি বাংলায় গান"), "বাংলায়")
        self.assertEqual(tracker.flush_remainder("আমি বাংলায় গান গাই"), "গান গাই")

        disabled = LiveCommitTracker(enabled=False, stability_hits=2)
        self.assertEqual(disabled.step("আমি বাংলায়"), "")
        self.assertEqual(disabled.step("আমি বাংলায় গান"), "")
        self.assertEqual(disabled.flush_remainder("আমি বাংলায় গান"), "আমি বাংলায় গান")

    def test_config_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            old_appdata = os.environ.get("APPDATA")
            os.environ["APPDATA"] = tmp
            try:
                cfg = AppConfig(
                    hotkey="Ctrl+Shift+V",
                    typing_method="clipboard",
                    output_encoding="bijoy",
                    live_word_typing=False,
                    trailing_space=False,
                    overlay_x=180,
                    overlay_y=420,
                    model_download_url="https://example.com/custom-model.tar.bz2",
                )
                save_config(cfg)
                loaded = load_config()
                self.assertEqual(loaded.hotkey, "Ctrl+Shift+V")
                self.assertEqual(loaded.typing_method, "clipboard")
                self.assertEqual(loaded.output_encoding, "bijoy")
                self.assertFalse(loaded.live_word_typing)
                self.assertFalse(loaded.trailing_space)
                self.assertEqual(loaded.overlay_x, 180)
                self.assertEqual(loaded.overlay_y, 420)
                self.assertEqual(loaded.model_download_url, "https://example.com/custom-model.tar.bz2")
            finally:
                if old_appdata is None:
                    os.environ.pop("APPDATA", None)
                else:
                    os.environ["APPDATA"] = old_appdata


if __name__ == "__main__":
    unittest.main()
