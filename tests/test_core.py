"""Comprehensive unit tests for pure-Python logic across Parts 1, 2, and 3."""

from __future__ import annotations

import http.server
import io
import json
import os
import sys
import tarfile
import tempfile
import threading
import time
import unittest
import wave
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from bangla_voice.bijoy_converter import (  # noqa: E402
    apply_output_encoding,
    contains_c1_controls,
    format_codepoints_hex,
    unicode_to_bijoy,
)
from bangla_voice.config import AppConfig, ENDPOINT_PRESETS, load_config, save_config  # noqa: E402
from bangla_voice.corrections import CorrectionDictionary, CorrectionEntry  # noqa: E402
from bangla_voice.engines.whisper_pipeline import (  # noqa: E402
    HallucinationGuard,
    OrderedSegmentProcessor,
    SegmentTranscript,
)
from bangla_voice.live_commit import LiveCommitTracker  # noqa: E402
from bangla_voice.model_manager import (  # noqa: E402
    CatalogEntry,
    ModelDownloadError,
    _safe_extract_tar,
    compute_sha256,
    download_with_resume,
    ensure_appdata_catalog,
    format_download_error_message,
    install_catalog_entry,
    is_placeholder_url,
    load_catalog,
    safe_extract_zip,
)
from bangla_voice.sample_collector import SampleCollector  # noqa: E402
from bangla_voice.strings_bn import STRINGS, tr  # noqa: E402


class _RangeHTTPHandler(http.server.BaseHTTPRequestHandler):
    """Local mock HTTP server supporting Range resume & SHA-256 download tests."""

    payload: bytes = b""
    files_by_path: dict[str, bytes] = {}
    fail_first_full: bool = False
    request_count: int = 0

    def log_message(self, format: str, *args: object) -> None:
        return

    def do_GET(self) -> None:
        type(self).request_count += 1
        data = self.files_by_path.get(self.path, self.payload)
        range_hdr = self.headers.get("Range")
        if range_hdr and range_hdr.startswith("bytes="):
            start = int(range_hdr.split("=", 1)[1].split("-", 1)[0])
            part = data[start:]
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{len(data) - 1}/{len(data)}")
            self.send_header("Content-Length", str(len(part)))
            self.end_headers()
            self.wfile.write(part)
            return

        if type(self).fail_first_full and type(self).request_count == 1:
            half = len(data) // 2
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data[:half])
            return

        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class CoreTests(unittest.TestCase):
    def test_required_repo_files_exist(self) -> None:
        expected = [
            ".github/workflows/build-windows.yml",
            ".github/workflows/convert-whisper-model.yml",
            "models_catalog.json",
            "assets/test_wav/test_bn.wav",
            "src/bangla_voice/__init__.py",
            "src/bangla_voice/__main__.py",
            "src/bangla_voice/app.py",
            "src/bangla_voice/bijoy.py",
            "src/bangla_voice/bijoy_converter.py",
            "src/bangla_voice/corrections.py",
            "src/bangla_voice/sample_collector.py",
            "src/bangla_voice/engines/__init__.py",
            "src/bangla_voice/engines/base.py",
            "src/bangla_voice/engines/sherpa_engine.py",
            "src/bangla_voice/engines/whisper_engine.py",
            "src/bangla_voice/engines/whisper_pipeline.py",
            "src/bangla_voice/live_commit.py",
            "src/bangla_voice/recognizer.py",
            "src/bangla_voice/audio.py",
            "src/bangla_voice/typer.py",
            "src/bangla_voice/hotkey.py",
            "src/bangla_voice/config.py",
            "src/bangla_voice/model_manager.py",
            "src/bangla_voice/ui_main.py",
            "src/bangla_voice/ui_overlay.py",
            "src/bangla_voice/ui_review.py",
            "src/bangla_voice/ui_settings.py",
            "src/bangla_voice/strings_bn.py",
            "src/bangla_voice/cli_test.py",
            "scripts/download_model.py",
            "scripts/generate_icons.py",
            "scripts/package_zip.py",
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
            "assets/images/creator.jpg",
            "assets/fonts/README.txt",
            "assets/fonts/kalpurush.ttf",
        ]
        for rel in expected:
            self.assertTrue((ROOT / rel).exists(), f"Missing file: {rel}")

    def test_creator_copyright_and_settings_cleanup(self) -> None:
        import bangla_voice

        self.assertIn("Maulana Mahmudul Hasan Arman", bangla_voice.__copyright__)
        self.assertIn("মাওলানা মাহমুদুল হাসান আরমান", bangla_voice.__copyright__)
        self.assertIn("Maulana Mahmudul Hasan Arman", (ROOT / "LICENSE").read_text(encoding="utf-8"))
        self.assertIn("Maulana Mahmudul Hasan Arman", (ROOT / "installer" / "setup.iss").read_text(encoding="utf-8"))
        self.assertIn(
            "Maulana Mahmudul Hasan Arman",
            (ROOT / "packaging" / "version_info.txt").read_text(encoding="utf-8"),
        )
        ui_text = (ROOT / "src" / "bangla_voice" / "ui_main.py").read_text(encoding="utf-8")
        self.assertNotIn("edit_prompt", ui_text)
        self.assertNotIn("_CorrectionsDialog", ui_text)
        self.assertNotIn("QGroupBox", ui_text)
        self.assertIn("_build_welcome_page", ui_text)
        self.assertIn("creator.jpg", ui_text)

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

        spec_text = (ROOT / "packaging" / "bangla_voice.spec").read_text(encoding="utf-8")
        self.assertIn("sherpa-onnx-streaming-zipformer-bn-vosk-2026-02-09", spec_text)
        self.assertNotIn("whisper-bn-ct2-int8", spec_text)
        wf_text = (ROOT / ".github" / "workflows" / "build-windows.yml").read_text(encoding="utf-8")
        self.assertNotIn("prepare-whisper-model", wf_text)
        self.assertNotIn("whisper-bn-ct2-int8", wf_text)
        self.assertIn("scripts/package_zip.py", wf_text)
        self.assertIn("BanglaVoiceTyping-Setup-Windows-x64", wf_text)
        self.assertIn("compression-level: 0", wf_text)
        self.assertNotIn("Compress-Archive", wf_text)

    def test_package_zip_builder_crc_integrity(self) -> None:
        import importlib.util

        spec = importlib.util.spec_from_file_location("package_zip", ROOT / "scripts" / "package_zip.py")
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            src = tmp_path / "dist_app"
            (src / "sub").mkdir(parents=True)
            (src / "app.exe").write_bytes(b"MZ" * 1000)
            (src / "sub" / "creator.jpg").write_bytes(b"\xff\xd8\xff\xe0" * 200)
            out_zip = tmp_path / "out.zip"
            count = mod.build_verified_zip(src, out_zip)
            self.assertEqual(count, 2)
            with zipfile.ZipFile(out_zip, "r") as zf:
                self.assertIsNone(zf.testzip())
                self.assertEqual(sorted(zf.namelist()), ["app.exe", "sub/creator.jpg"])

    def test_strings_have_matching_keys(self) -> None:
        bn_keys = set(STRINGS["bn"].keys())
        en_keys = set(STRINGS["en"].keys())
        self.assertEqual(bn_keys, en_keys)
        self.assertIn("Ctrl+Alt+B", tr("bn", "tray_idle", hotkey="Ctrl+Alt+B"))

    # -------------------- Part 1: Bijoy Classic Converter Tests --------------------
    def test_bijoy_examples_and_zero_c1_controls(self) -> None:
        cases = [
            ("আমি", "Avwg"),
            ("বাংলা", "evsjv"),
            ("বাংলাদেশ", "evsjv\u2021`k"),
            ("আমার সোনার বাংলা", "Avgvi \u2020mvbvi evsjv"),
            ("থেকে", "\u2020_\u2021K"),
            ("হয়েছে", "n\u2021q\u2021Q"),
            ("পানি", "cvwb"),
            ("বৈশাখ", "\u02c6ekvL"),
            ("কূকেকৈকী", "K\u201a\u2021K\u2030KKx"),
            ("ভালো", "fv\u2021jv"),
            ("কৌশল", "\u2020K\u0160kj"),
            ("কৃষি", "K\u2026wl"),
            ("রবীন্দ্রনাথ", "iex\u203a`\u00aabv_"),
            ("বিজ্ঞান", "we\u00c1vb"),
            ("কর্ম", "Kg\u00a9"),
            ("স্বাধীনতা", "\u00af^vaxbZv"),
            ("সংস্কৃতি", "ms\u00af\u2039\u2026wZ"),
            ("বক্তৃতা", "e\u00b3\u2026Zv"),
            ("কিন্তু", "wK\u0161\u2018"),
            ("আগন্তুক", "AvM\u0161\u2018K"),
            ("র\u200d্যাব", "i\u00a8ve"),
            ("স্প্\u200cল", "\u00afc&j"),
            ("মন্ত্র", "g\u0161\u00bf"),
            ("ন্ত্র্য", "\u0161\u00bf\u00a8"),
            ("আক্কেল", "Av\u2021\u00b0j"),
            ("উজ্জ্বল", "D\u00be\u00a1j"),
            ("উচ্ছ্বাস", "D\u201dQ\u00a1vm"),
            ("ব্রাহ্মণ", "e\u00aav\u00feY"),
            ("মস্তিষ্ক", "gw\u00af\u2014\u00ae\u2039"),
        ]
        for uni, expected in cases:
            out = unicode_to_bijoy(uni)
            self.assertEqual(out, expected, f"Mismatch for {uni!r}: got {out!r}, expected {expected!r}")
            self.assertFalse(contains_c1_controls(out), f"C1 control leaked in {out!r}")

        # Verify nukta decomposed forms (য়/ড়/ঢ়) match precomposed
        self.assertEqual(unicode_to_bijoy("বাংল\u09be\u09af\u09bc"), "evsjvq")
        self.assertEqual(unicode_to_bijoy("বাংল\u09be\u09df"), "evsjvq")
        self.assertEqual(unicode_to_bijoy("\u09dc\u09dd"), "op")
        # Mixed English, Bengali digits, punctuation, and unicode bypass
        self.assertEqual(unicode_to_bijoy("Hello ১২৩।"), "Hello 123|")
        self.assertEqual(apply_output_encoding("আমি বাংলায়।", "unicode"), "আমি বাংলায়।")
        self.assertIn("U+2020", format_codepoints_hex("\u2020"))


    # -------------------- Part 2: Catalog, Safe Extraction, Resume, Whisper Pipeline --------------------
    def test_models_catalog_loads_validates_entries(self) -> None:
        entries = load_catalog(ROOT / "models_catalog.json")
        by_id = {e.id: e for e in entries}
        self.assertIn("sherpa-bn-streaming", by_id)
        self.assertIn("sherpa-en-streaming", by_id)
        self.assertIn("silero-vad", by_id)
        self.assertIn("whisper-multilingual-base", by_id)
        self.assertIn("whisper-multilingual-small", by_id)
        self.assertIn("whisper-bn-turbo-ct2-int8", by_id)
        self.assertEqual(by_id["silero-vad"].archive, "file")
        self.assertEqual(by_id["whisper-multilingual-base"].archive, "hf_files")
        self.assertIn("ar", by_id["whisper-multilingual-base"].languages)
        self.assertIn("ur", by_id["whisper-multilingual-base"].languages)
        self.assertEqual(by_id["whisper-bn-turbo-ct2-int8"].requires_ram_gb, 8)
        self.assertIn(["vocabulary.json", "vocabulary.txt"], by_id["whisper-bn-turbo-ct2-int8"].required_any_of)

    def test_safe_archive_extraction_rejects_traversal_and_symlinks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            # Zip-slip malicious archive
            bad_zip = tmp_path / "bad.zip"
            with zipfile.ZipFile(bad_zip, "w") as zf:
                zf.writestr("../../outside.txt", "pwned")
            with self.assertRaises(ModelDownloadError):
                safe_extract_zip(bad_zip, tmp_path / "out_zip")

            # Absolute path malicious tar
            bad_tar = tmp_path / "bad.tar.bz2"
            with tarfile.open(bad_tar, "w:bz2") as tar:
                info = tarfile.TarInfo("/etc/evil")
                payload = b"bad"
                info.size = len(payload)
                tar.addfile(info, io.BytesIO(payload))
            with self.assertRaises(ModelDownloadError):
                _safe_extract_tar(bad_tar, tmp_path / "out_tar")

            # Safe zip succeeds
            good_zip = tmp_path / "good.zip"
            with zipfile.ZipFile(good_zip, "w") as zf:
                zf.writestr("sub/model.bin", "ok")
            safe_extract_zip(good_zip, tmp_path / "out_good")
            self.assertEqual((tmp_path / "out_good" / "sub" / "model.bin").read_text(), "ok")

    def test_download_with_http_range_resume_and_install(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            # Build a small valid zip payload matching a Whisper-like catalog entry
            zip_bytes_io = io.BytesIO()
            with zipfile.ZipFile(zip_bytes_io, "w") as zf:
                zf.writestr("model.bin", b"BIN" * 2000)
                zf.writestr("config.json", b"{}")
                zf.writestr("tokenizer.json", b"{}")
                zf.writestr("preprocessor_config.json", b"{}")
                zf.writestr("vocabulary.txt", b"a\nb\n")
            full_payload = zip_bytes_io.getvalue()

            _RangeHTTPHandler.payload = full_payload
            _RangeHTTPHandler.fail_first_full = False
            _RangeHTTPHandler.request_count = 0
            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _RangeHTTPHandler)
            port = server.server_address[1]
            t = threading.Thread(target=server.serve_forever, daemon=True)
            t.start()
            try:
                # Simulate an interrupted .part download containing the first 500 bytes
                part_path = tmp_path / "test.zip.part"
                part_path.write_bytes(full_payload[:500])

                url = f"http://127.0.0.1:{port}/model.zip"
                download_with_resume(url, part_path)
                self.assertEqual(part_path.read_bytes(), full_payload)

                # Full catalog install with SHA-256 verification
                zip_on_disk = tmp_path / "expected.zip"
                zip_on_disk.write_bytes(full_payload)
                sha = compute_sha256(zip_on_disk)

                entry = CatalogEntry(
                    id="mini-whisper",
                    name_bn="Mini",
                    description_bn="",
                    engine="whisper",
                    url=url,
                    archive="zip",
                    folder_name="mini-whisper",
                    required_files=["model.bin", "config.json", "tokenizer.json", "preprocessor_config.json"],
                    required_any_of=[["vocabulary.json", "vocabulary.txt"]],
                    sha256=sha,
                )
                installed = install_catalog_entry(entry, models_root=tmp_path / "models")
                self.assertTrue((installed / "model.bin").is_file())
                self.assertTrue((installed / "vocabulary.txt").is_file())
            finally:
                server.shutdown()
                server.server_close()

    def test_whisper_pipeline_ordering_and_hallucination_guard(self) -> None:
        guard = HallucinationGuard(
            min_speech_sec=0.25,
            min_avg_logprob=-1.2,
            max_no_speech_prob=0.75,
            max_consecutive_repeats=3,
        )
        # Too short segment dropped
        self.assertEqual(guard.filter_segments([SegmentTranscript("হ্যালো", -0.2, 0.1)], 0.15), "")
        # High no_speech_prob dropped
        self.assertEqual(guard.filter_segments([SegmentTranscript("হ্যালো", -0.2, 0.9)], 1.0), "")
        # Low avg_logprob dropped
        self.assertEqual(guard.filter_segments([SegmentTranscript("হ্যালো", -2.5, 0.1)], 1.0), "")
        # 3 consecutive identical short phrases pass; 4th is dropped as loop hallucination
        for _ in range(3):
            self.assertEqual(guard.filter_segments([SegmentTranscript("ঠিক আছে", -0.3, 0.1)], 1.0), "ঠিক আছে")
        self.assertEqual(guard.filter_segments([SegmentTranscript("ঠিক আছে", -0.3, 0.1)], 1.0), "")

        # Ordered segment processor emits results strictly in enqueue sequence
        emitted: list[tuple[int, str]] = []

        def fake_transcribe(item: object) -> list[SegmentTranscript]:
            idx = int(item)  # type: ignore[arg-type]
            if idx == 0:
                time.sleep(0.03)
            return [SegmentTranscript(f"বাক্য {idx}", avg_logprob=-0.2, no_speech_prob=0.05)]

        proc = OrderedSegmentProcessor(
            transcribe_fn=fake_transcribe,
            guard=HallucinationGuard(),
            on_result=lambda seq, text, _samples: emitted.append((seq, text)),
        )
        proc.start()
        for idx in range(4):
            proc.enqueue(idx, 1.0)
        proc.stop_and_drain(timeout=5.0)
        self.assertEqual(emitted, [(0, "বাক্য 0"), (1, "বাক্য 1"), (2, "বাক্য 2"), (3, "বাক্য 3")])

    # -------------------- Part 3: Corrections Dictionary & Sample Collector --------------------
    def test_corrections_dictionary_boundaries_and_matching(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cpath = Path(tmp) / "corrections.json"
            # Initial file has disabled examples only -> text passes unchanged
            initial = CorrectionDictionary(path=cpath)
            self.assertTrue(all(not e.enabled for e in initial.entries))
            self.assertEqual(initial.apply("আমার সোনার বাংলা"), "আমার সোনার বাংলা")

            entries = [
                CorrectionEntry("সালাম", "আসসালাম", enabled=True),
                CorrectionEntry("ভুল সালাম আলাইকুম", "আসসালামু আলাইকুম", enabled=True),
                CorrectionEntry("অন্য", "ভিন্ন", enabled=True),
                CorrectionEntry("বাংলায়", "বাংলাদেশ", enabled=True),
            ]
            d = CorrectionDictionary(path=cpath, entries=entries)
            # Longest-match-first for multi-word phrase
            self.assertEqual(d.apply("সবাইকে ভুল সালাম আলাইকুম।"), "সবাইকে আসসালামু আলাইকুম।")
            # Word inside longer word MUST NOT change ('অন্যান্য' stays intact, 'অন্য' changes)
            self.assertEqual(d.apply("অন্য কথা ও অন্যান্য কথা।"), "ভিন্ন কথা ও অন্যান্য কথা।")
            # Bengali danda and ASCII punctuation boundaries
            self.assertEqual(d.apply("(সালাম), সালাম।"), "(আসসালাম), আসসালাম।")
            # Longer word containing 'বাংলায়' suffix/stem is untouched, standalone decomposed য় matches NFC rule
            self.assertEqual(d.apply("আমি বাঙ্গল\u09be\u09af\u09bc কথা বলি"), "আমি বাঙ্গল\u09be\u09df কথা বলি")
            self.assertEqual(d.apply("আমি বাঙ্গল\u09be বাংলা\u09af\u09bc বলি"), "আমি বাঙ্গল\u09be বাংলাদেশ বলি")

            # Export / Import CSV & JSON
            csv_path = Path(tmp) / "c.csv"
            d.export_file(csv_path)
            d2 = CorrectionDictionary(path=Path(tmp) / "c2.json", entries=[])
            count = d2.import_file(csv_path)
            self.assertEqual(count, 4)

    def test_sample_collector_opt_in_wav_manifest_and_zip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ds_dir = Path(tmp) / "dataset"
            # Disabled by default -> records nothing
            off_collector = SampleCollector(dataset_dir=ds_dir, enabled=False)
            self.assertIsNone(off_collector.record_phrase([0.0] * 1600, "হ্যালো"))

            # Enabled -> saves WAV + manifest.jsonl on background thread + exports ZIP
            col = SampleCollector(dataset_dir=ds_dir, enabled=True)
            item = col.record_phrase([0.05] * 8000, "আসসালাম")
            self.assertIsNotNone(item)
            assert item is not None
            self.assertTrue(col.queue_save(item.phrase_id, "আসসালামু আলাইকুম"))
            col.flush(timeout=5.0)

            manifest_lines = col.manifest_path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(manifest_lines), 1)
            row = json.loads(manifest_lines[0])
            for key in ("audio_path", "model_text", "corrected_text", "duration_seconds", "timestamp"):
                self.assertIn(key, row)
            self.assertEqual(row["corrected_text"], "আসসালামু আলাইকুম")
            wav_file = ds_dir / row["audio_path"]
            self.assertTrue(wav_file.is_file())
            with wave.open(str(wav_file), "rb") as wf:
                self.assertEqual(wf.getframerate(), 16000)
                self.assertEqual(wf.getnchannels(), 1)
                self.assertEqual(wf.getnframes(), 8000)

            out_zip = col.export_zip(Path(tmp) / "export.zip")
            with zipfile.ZipFile(out_zip, "r") as zf:
                names = zf.namelist()
                self.assertIn("manifest.jsonl", names)
                self.assertTrue(any(n.startswith("wavs/") and n.endswith(".wav") for n in names))

            col.delete_all_samples()
            self.assertFalse(col.manifest_path.exists())
            self.assertEqual(col.list_recent(), [])

    def test_live_commit_and_config_roundtrip(self) -> None:
        tracker = LiveCommitTracker(enabled=True, stability_hits=2)
        self.assertEqual(tracker.step("আমি"), "")
        self.assertEqual(tracker.step("আমি বাং"), "")
        self.assertEqual(tracker.step("আমি বাংলায়"), "আমি")
        self.assertEqual(tracker.flush_remainder("আমি বাংলায় গান গাই"), "বাংলায় গান গাই")

        cfg = AppConfig()
        self.assertFalse(cfg.show_main_on_startup)
        self.assertFalse(cfg.welcome_seen)
        cfg.apply_endpoint_preset("fast")
        self.assertEqual(
            (cfg.rule1_min_trailing_silence, cfg.rule2_min_trailing_silence, cfg.rule3_min_utterance_length),
            ENDPOINT_PRESETS["fast"],
        )

        with tempfile.TemporaryDirectory() as tmp:
            old_appdata = os.environ.get("APPDATA")
            os.environ["APPDATA"] = tmp
            try:
                cfg.recognition_mode = "accurate"
                cfg.whisper_initial_prompt = "আসসালামু আলাইকুম"
                cfg.save_training_samples = True
                cfg.output_encoding = "bijoy"
                cfg.welcome_seen = True
                save_config(cfg)
                loaded = load_config()
                self.assertEqual(loaded.recognition_mode, "accurate")
                self.assertEqual(loaded.whisper_initial_prompt, "আসসালামু আলাইকুম")
                self.assertTrue(loaded.save_training_samples)
                self.assertEqual(loaded.output_encoding, "bijoy")
                self.assertTrue(loaded.welcome_seen)
            finally:
                if old_appdata is None:
                    os.environ.pop("APPDATA", None)
                else:
                    os.environ["APPDATA"] = old_appdata

    def test_placeholder_url_detection_and_catalog_sync(self) -> None:
        placeholder_url = (
            "https://github.com/YOUR_GITHUB_USERNAME/YOUR_REPO_NAME/releases/download/models/whisper-bn-ct2-int8.zip"
        )
        real_url = "https://github.com/myuser/bangla-voice/releases/download/models/whisper-bn-ct2-int8.zip"
        self.assertTrue(is_placeholder_url(placeholder_url))
        self.assertFalse(is_placeholder_url(real_url))

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            with self.assertRaises(ModelDownloadError) as ctx:
                download_with_resume(placeholder_url, tmp_path / "m.zip.part")
            self.assertEqual(ctx.exception.category, "placeholder_url")
            self.assertIn("Language Manager", format_download_error_message("en", "placeholder_url", placeholder_url))
            self.assertIn("ভাষা ম্যানেজার", format_download_error_message("bn", "placeholder_url", placeholder_url))

            # Existing AppData catalog with placeholder URL gets upgraded from bundled real URL,
            # custom user URLs stay untouched, and newly introduced bundled entries get appended.
            appdata_cat = tmp_path / "appdata_catalog.json"
            bundled_cat = tmp_path / "bundled_catalog.json"
            appdata_cat.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "models": [
                            {"id": "whisper-bn-turbo-ct2-int8", "url": placeholder_url},
                            {"id": "sherpa-bn-streaming", "url": "https://custom.example/sherpa.tar.bz2"},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            bundled_cat.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "models": [
                            {"id": "whisper-bn-turbo-ct2-int8", "url": real_url},
                            {"id": "sherpa-bn-streaming", "url": "https://github.com/k2-fsa/sherpa-onnx/releases/x.tar.bz2"},
                            {"id": "sherpa-en-streaming", "url": "https://github.com/k2-fsa/sherpa-onnx/releases/en.tar.bz2"},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            ensure_appdata_catalog(target_path=appdata_cat, bundled_path=bundled_cat)
            synced = json.loads(appdata_cat.read_text(encoding="utf-8"))
            by_id = {m["id"]: m["url"] for m in synced["models"]}
            self.assertEqual(by_id["whisper-bn-turbo-ct2-int8"], real_url)
            self.assertEqual(by_id["sherpa-bn-streaming"], "https://custom.example/sherpa.tar.bz2")
            self.assertEqual(by_id["sherpa-en-streaming"], "https://github.com/k2-fsa/sherpa-onnx/releases/en.tar.bz2")

    def test_multilanguage_config_resolution_and_hf_files_download(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            old_appdata = os.environ.get("APPDATA")
            os.environ["APPDATA"] = tmp
            try:
                cfg = AppConfig()
                self.assertEqual(cfg.effective_engine_for_speech("bn"), "sherpa")
                self.assertEqual(cfg.effective_engine_for_speech("en"), "sherpa")
                self.assertEqual(cfg.effective_engine_for_speech("ar"), "whisper")
                self.assertEqual(cfg.effective_engine_for_speech("ur"), "whisper")

                # Without models installed, ar/ur require silero-vad + whisper-multilingual-base
                missing_ar = cfg.missing_requirements_for_speech("ar")
                self.assertEqual(missing_ar, ["silero-vad", "whisper-multilingual-base"])
                self.assertFalse(cfg.is_speech_language_ready("ar"))
                self.assertEqual(cfg.missing_requirements_for_speech("en"), ["sherpa-en-streaming"])

                # Populate English sherpa folder inside AppData -> English becomes ready
                en_dir = tmp_path / "BanglaVoiceTyping" / "models" / "sherpa-onnx-streaming-zipformer-en-kroko-2025-08-06"
                en_dir.mkdir(parents=True, exist_ok=True)
                for fname in ("encoder.onnx", "decoder.onnx", "joiner.onnx", "tokens.txt"):
                    (en_dir / fname).write_bytes(b"ok")
                self.assertTrue(cfg.is_speech_language_ready("en"))
                self.assertEqual(cfg.resolved_model_dir_for_language("en"), en_dir)

                # Test hf_files multi-file download + install
                vad_dir = tmp_path / "BanglaVoiceTyping" / "models" / "silero-vad"
                vad_dir.mkdir(parents=True, exist_ok=True)
                (vad_dir / "silero_vad.onnx").write_bytes(b"vad")

                _RangeHTTPHandler.files_by_path = {
                    "/hf/config.json": b'{"model_type":"whisper"}',
                    "/hf/model.bin": b"CT2BIN" * 200,
                    "/hf/tokenizer.json": b"{}",
                    "/hf/vocabulary.txt": b"a\nb\n",
                }
                server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _RangeHTTPHandler)
                port = server.server_address[1]
                t = threading.Thread(target=server.serve_forever, daemon=True)
                t.start()
                try:
                    entry = CatalogEntry(
                        id="whisper-multilingual-base",
                        name_bn="Multilingual",
                        description_bn="",
                        engine="whisper",
                        languages=["ar", "ur", "en", "bn"],
                        url=f"http://127.0.0.1:{port}/hf",
                        archive="hf_files",
                        folder_name="whisper-multilingual-base",
                        required_files=["config.json", "model.bin", "tokenizer.json", "vocabulary.txt"],
                    )
                    installed = install_catalog_entry(entry, models_root=tmp_path / "BanglaVoiceTyping" / "models")
                    self.assertTrue((installed / "model.bin").is_file())
                    self.assertTrue(cfg.is_speech_language_ready("ar"))
                    self.assertTrue(cfg.is_speech_language_ready("ur"))
                finally:
                    _RangeHTTPHandler.files_by_path = {}
                    server.shutdown()
                    server.server_close()
            finally:
                if old_appdata is None:
                    os.environ.pop("APPDATA", None)
                else:
                    os.environ["APPDATA"] = old_appdata


if __name__ == "__main__":
    unittest.main()
