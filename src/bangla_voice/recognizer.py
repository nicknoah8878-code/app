"""Streaming speech recognition worker using sherpa-onnx on CPU."""

from __future__ import annotations

import logging
import queue
import threading
import time
from typing import Optional

import numpy as np
import sherpa_onnx
from PySide6.QtCore import QThread, Signal

from bangla_voice.audio import AudioCapture, AudioChunk, TARGET_SAMPLE_RATE, resample_to_16k
from bangla_voice.config import AppConfig
from bangla_voice.live_commit import LiveCommitTracker, post_process_final_text

logger = logging.getLogger(__name__)


def create_online_recognizer(cfg: AppConfig) -> sherpa_onnx.OnlineRecognizer:
    """Create a sherpa-onnx streaming transducer recognizer from configuration."""
    model_dir = cfg.resolved_model_dir()
    missing = cfg.missing_model_files()
    if missing:
        raise FileNotFoundError(f"Missing model files: {', '.join(missing)}")

    return sherpa_onnx.OnlineRecognizer.from_transducer(
        tokens=str(model_dir / cfg.tokens_file),
        encoder=str(model_dir / cfg.encoder_file),
        decoder=str(model_dir / cfg.decoder_file),
        joiner=str(model_dir / cfg.joiner_file),
        num_threads=cfg.effective_num_threads(),
        sample_rate=TARGET_SAMPLE_RATE,
        feature_dim=80,
        decoding_method="greedy_search",
        model_type=cfg.model_type,
        provider="cpu",
        enable_endpoint_detection=True,
        rule1_min_trailing_silence=float(cfg.rule1_min_trailing_silence),
        rule2_min_trailing_silence=float(cfg.rule2_min_trailing_silence),
        rule3_min_utterance_length=float(cfg.rule3_min_utterance_length),
    )


class RecognizerWorker(QThread):
    """Runs sherpa-onnx streaming decoding off the UI thread."""

    partial_text = Signal(str)
    final_text = Signal(str)
    audio_level = Signal(float)
    model_loaded = Signal()
    error_occurred = Signal(str, str)

    def __init__(self, cfg: AppConfig, device_index: Optional[int]) -> None:
        super().__init__()
        self._cfg = cfg
        self._device_index = device_index
        self._stop_event = threading.Event()
        self._audio_queue: queue.Queue[Optional[AudioChunk]] = queue.Queue(maxsize=100)
        self._capture: Optional[AudioCapture] = None
        self._recognizer: Optional[sherpa_onnx.OnlineRecognizer] = None

    def set_cached_recognizer(self, recognizer: Optional[sherpa_onnx.OnlineRecognizer]) -> None:
        """Reuse an already-loaded recognizer when model settings have not changed."""
        self._recognizer = recognizer

    @property
    def recognizer(self) -> Optional[sherpa_onnx.OnlineRecognizer]:
        return self._recognizer

    def request_stop(self) -> None:
        """Signal the worker and audio stream to stop."""
        self._stop_event.set()
        if self._capture is not None:
            self._capture.stop()

    def run(self) -> None:
        try:
            if self._recognizer is None:
                self._recognizer = create_online_recognizer(self._cfg)
            self.model_loaded.emit()
        except FileNotFoundError as exc:
            logger.error("Model missing: %s", exc)
            self.error_occurred.emit("MODEL_MISSING", str(self._cfg.resolved_model_dir()))
            return
        except MemoryError as exc:
            logger.error("Out of memory loading model: %s", exc)
            self.error_occurred.emit("OUT_OF_MEMORY", str(exc))
            return
        except Exception as exc:
            logger.exception("Failed to initialize recognizer")
            self.error_occurred.emit("RECOGNIZER_INIT", str(exc))
            return

        stream = self._recognizer.create_stream()
        self._capture = AudioCapture(self._audio_queue, device_index=self._device_index)

        try:
            self._capture.start()
        except RuntimeError as exc:
            if str(exc) == "NO_MICROPHONE":
                self.error_occurred.emit("NO_MICROPHONE", "")
            else:
                self.error_occurred.emit("AUDIO_START", str(exc))
            return
        except Exception as exc:
            logger.exception("Failed to open microphone")
            self.error_occurred.emit("AUDIO_START", str(exc))
            return

        last_partial = ""
        last_health_check = time.monotonic()
        committer = LiveCommitTracker(enabled=self._cfg.live_word_typing, stability_hits=2)

        try:
            while not self._stop_event.is_set():
                try:
                    chunk = self._audio_queue.get(timeout=0.15)
                except queue.Empty:
                    now = time.monotonic()
                    if now - last_health_check >= 1.0:
                        last_health_check = now
                        if not self._capture.is_healthy():
                            logger.warning("Microphone appears disconnected during capture.")
                            self.error_occurred.emit("MIC_DISCONNECTED", "")
                            break
                    continue

                if chunk is None:
                    break

                samples_16k = resample_to_16k(chunk.samples, chunk.sample_rate)

                rms = float(np.sqrt(np.mean(np.square(samples_16k)))) if samples_16k.size else 0.0
                self.audio_level.emit(min(1.0, rms * 6.0))

                stream.accept_waveform(TARGET_SAMPLE_RATE, samples_16k)
                while self._recognizer.is_ready(stream):
                    self._recognizer.decode_stream(stream)

                current_text = self._recognizer.get_result(stream).strip()
                if current_text != last_partial:
                    last_partial = current_text
                    self.partial_text.emit(current_text)

                live_chunk = committer.step(current_text)
                if live_chunk:
                    self.final_text.emit(live_chunk)

                if self._recognizer.is_endpoint(stream):
                    finalized = committer.flush_remainder(current_text)
                    if finalized:
                        self.final_text.emit(finalized)
                    self._recognizer.reset(stream)
                    last_partial = ""
                    self.partial_text.emit("")

            tail_silence = np.zeros(int(TARGET_SAMPLE_RATE * 0.35), dtype=np.float32)
            stream.accept_waveform(TARGET_SAMPLE_RATE, tail_silence)
            stream.input_finished()
            while self._recognizer.is_ready(stream):
                self._recognizer.decode_stream(stream)
            remaining = committer.flush_remainder(self._recognizer.get_result(stream))
            if remaining:
                self.final_text.emit(remaining)

        except MemoryError as exc:
            logger.error("Out of memory during recognition: %s", exc)
            self.error_occurred.emit("OUT_OF_MEMORY", str(exc))
        except Exception as exc:
            logger.exception("Error during recognition loop")
            self.error_occurred.emit("RECOGNITION_LOOP", str(exc))
        finally:
            if self._capture is not None:
                self._capture.stop()
            self.audio_level.emit(0.0)
            self.partial_text.emit("")
