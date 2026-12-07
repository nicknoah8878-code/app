"""Abstract interface for speech recognition engine workers."""

from __future__ import annotations

from typing import Optional

import numpy as np
from PySide6.QtCore import QThread, Signal

from bangla_voice.config import AppConfig


class SpeechEngineWorker(QThread):
    """Base worker thread shared by Mode A (Sherpa streaming) and Mode B (Whisper + VAD)."""

    partial_text = Signal(str)
    final_text = Signal(str)
    utterance_audio_ready = Signal(object, str)  # (16 kHz float32 ndarray, raw unicode text)
    audio_level = Signal(float)
    state_changed = Signal(str)  # "loading" | "listening" | "processing" | "idle"
    model_loaded = Signal()
    error_occurred = Signal(str, str)

    def __init__(self, cfg: AppConfig, device_index: Optional[int]) -> None:
        super().__init__()
        self._cfg = cfg
        self._device_index = device_index

    def request_stop(self) -> None:
        """Request clean shutdown of audio capture and decoding."""
        raise NotImplementedError

    def accept_audio(self, samples_16k: np.ndarray) -> None:
        """Feed a 16 kHz mono float32 chunk into the recognition engine."""
        raise NotImplementedError
