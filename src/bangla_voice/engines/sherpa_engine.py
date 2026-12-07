"""Mode A engine: sherpa-onnx streaming Zipformer2 (live typing while speaking)."""

from __future__ import annotations

import logging
import queue
import threading
import time
from typing import Optional

import numpy as np
import sherpa_onnx

from bangla_voice.audio import AudioCapture, AudioChunk, TARGET_SAMPLE_RATE, resample_to_16k
from bangla_voice.config import AppConfig
from bangla_voice.engines.base import SpeechEngineWorker
from bangla_voice.live_commit import LiveCommitTracker, post_process_final_text

logger = logging.getLogger(__name__)


def create_online_recognizer(cfg: AppConfig) -> sherpa_onnx.OnlineRecognizer:
    """Create a sherpa-onnx streaming transducer recognizer from configuration."""
    model_dir = cfg.resolved_model_dir()
    missing = cfg.missing_model_files(cfg.speech_language)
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


class SherpaEngine(SpeechEngineWorker):
    """Runs sherpa-onnx streaming Zipformer decoding off the UI thread."""

    def __init__(self, cfg: AppConfig, device_index: Optional[int]) -> None:
        super().__init__(cfg, device_index)
        self._stop_event = threading.Event()
        self._audio_queue: queue.Queue[Optional[AudioChunk]] = queue.Queue(maxsize=100)
        self._capture: Optional[AudioCapture] = None
        self._recognizer: Optional[sherpa_onnx.OnlineRecognizer] = None
        self._stream: Optional[object] = None
        self._utterance_audio_chunks: list[np.ndarray] = []

    def set_cached_recognizer(self, recognizer: Optional[sherpa_onnx.OnlineRecognizer]) -> None:
        """Reuse an already-loaded recognizer when model settings have not changed."""
        self._recognizer = recognizer

    @property
    def recognizer(self) -> Optional[sherpa_onnx.OnlineRecognizer]:
        return self._recognizer

    def request_stop(self) -> None:
        self._stop_event.set()
        if self._capture is not None:
            self._capture.stop()

    def accept_audio(self, samples_16k: np.ndarray) -> None:
        if self._recognizer is None or self._stream is None:
            return
        self._utterance_audio_chunks.append(samples_16k.astype(np.float32, copy=False))
        self._stream.accept_waveform(TARGET_SAMPLE_RATE, samples_16k)  # type: ignore[attr-defined]
        while self._recognizer.is_ready(self._stream):  # type: ignore[arg-type]
            self._recognizer.decode_stream(self._stream)  # type: ignore[arg-type]

    def _emit_utterance_audio_if_nonempty(self, full_phrase: str) -> None:
        cleaned = post_process_final_text(full_phrase)
        if cleaned and self._utterance_audio_chunks:
            try:
                joined = np.concatenate(self._utterance_audio_chunks).astype(np.float32, copy=False)
                self.utterance_audio_ready.emit(joined, cleaned)
            except Exception:
                logger.debug("Failed to concatenate utterance audio chunks", exc_info=True)
        self._utterance_audio_chunks.clear()

    def run(self) -> None:
        self.state_changed.emit("loading")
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
            logger.exception("Failed to initialize sherpa-onnx recognizer")
            self.error_occurred.emit("RECOGNIZER_INIT", str(exc))
            return

        stream = self._recognizer.create_stream()
        self._stream = stream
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

        self.state_changed.emit("listening")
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

                self.accept_audio(samples_16k)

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
                    self._emit_utterance_audio_if_nonempty(current_text)
                    self._recognizer.reset(stream)
                    last_partial = ""
                    self.partial_text.emit("")

            tail_silence = np.zeros(int(TARGET_SAMPLE_RATE * 0.35), dtype=np.float32)
            stream.accept_waveform(TARGET_SAMPLE_RATE, tail_silence)
            stream.input_finished()
            while self._recognizer.is_ready(stream):
                self._recognizer.decode_stream(stream)
            final_full = self._recognizer.get_result(stream)
            remaining = committer.flush_remainder(final_full)
            if remaining:
                self.final_text.emit(remaining)
            self._emit_utterance_audio_if_nonempty(final_full)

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
            self.state_changed.emit("idle")
