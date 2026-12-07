"""Speech recognition engines package (Mode A streaming Sherpa, Mode B Whisper+VAD)."""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any, Optional

from bangla_voice.config import AppConfig, resolve_resource_path

if TYPE_CHECKING:
    from bangla_voice.engines.base import SpeechEngineWorker

logger = logging.getLogger(__name__)


def __getattr__(name: str) -> Any:
    if name == "SpeechEngineWorker":
        from bangla_voice.engines.base import SpeechEngineWorker

        return SpeechEngineWorker
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def resolve_speed_test_wav(cfg: AppConfig) -> Optional[Path]:
    """Find a bundled WAV file for Speed Test (prefers sherpa test_wavs/0.wav, then assets/test_wav/test_bn.wav)."""
    candidates = [
        cfg.resolved_model_dir() / "test_wavs" / "0.wav",
        resolve_resource_path("assets/test_wav/test_bn.wav"),
    ]
    for path in candidates:
        if path.is_file():
            return path
    return None


def run_speed_test(
    cfg: AppConfig,
    cached_sherpa: Optional[object] = None,
    cached_whisper: Optional[object] = None,
) -> tuple[bool, float, float, str, str]:
    """Benchmark selected recognition mode on the bundled test WAV.

    Returns: (ok, elapsed_sec, audio_duration_sec, recognized_text, error_msg)
    """
    from bangla_voice.audio import TARGET_SAMPLE_RATE
    from bangla_voice.cli_test import read_wav_mono_16k

    wav_path = resolve_speed_test_wav(cfg)
    if wav_path is None:
        return False, 0.0, 0.0, "", "No test WAV file found"

    samples = read_wav_mono_16k(wav_path)
    audio_dur = max(0.1, float(samples.size) / float(TARGET_SAMPLE_RATE))

    t0 = time.perf_counter()
    try:
        if cfg.effective_engine_for_speech() == "whisper":
            from bangla_voice.engines.whisper_engine import (
                create_whisper_model,
                transcribe_whisper_segment,
            )

            model = cached_whisper or create_whisper_model(cfg)
            segs = transcribe_whisper_segment(model, cfg, samples)  # type: ignore[arg-type]
            text = " ".join(s.text.strip() for s in segs if s.text.strip()).strip()
        else:
            from bangla_voice.engines.sherpa_engine import create_online_recognizer
            import numpy as np

            recognizer = cached_sherpa or create_online_recognizer(cfg)
            stream = recognizer.create_stream()  # type: ignore[attr-defined]
            chunk_size = int(TARGET_SAMPLE_RATE * 0.1)
            parts: list[str] = []
            for start in range(0, samples.size, chunk_size):
                chunk = samples[start : start + chunk_size]
                stream.accept_waveform(TARGET_SAMPLE_RATE, chunk)
                while recognizer.is_ready(stream):  # type: ignore[attr-defined]
                    recognizer.decode_stream(stream)  # type: ignore[attr-defined]
                if recognizer.is_endpoint(stream):  # type: ignore[attr-defined]
                    seg = recognizer.get_result(stream).strip()  # type: ignore[attr-defined]
                    if seg:
                        parts.append(seg)
                    recognizer.reset(stream)  # type: ignore[attr-defined]
            tail = np.zeros(int(TARGET_SAMPLE_RATE * 0.4), dtype=np.float32)
            stream.accept_waveform(TARGET_SAMPLE_RATE, tail)
            stream.input_finished()
            while recognizer.is_ready(stream):  # type: ignore[attr-defined]
                recognizer.decode_stream(stream)  # type: ignore[attr-defined]
            rem = recognizer.get_result(stream).strip()  # type: ignore[attr-defined]
            if rem:
                parts.append(rem)
            text = " ".join(parts).strip()

        elapsed = max(0.01, time.perf_counter() - t0)
        return True, elapsed, audio_dur, text, ""
    except Exception as exc:
        logger.exception("Speed test failed")
        return False, 0.0, audio_dur, "", str(exc)


__all__ = ["SpeechEngineWorker", "resolve_speed_test_wav", "run_speed_test"]
