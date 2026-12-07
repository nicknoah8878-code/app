"""Mode B engine: Silero VAD (via sherpa-onnx) + faster-whisper (CTranslate2 int8 CPU)."""

from __future__ import annotations

import logging
import queue
import threading
import time
from typing import TYPE_CHECKING, Optional

import numpy as np
import sherpa_onnx

from bangla_voice.audio import AudioCapture, AudioChunk, TARGET_SAMPLE_RATE, resample_to_16k
from bangla_voice.config import AppConfig
from bangla_voice.engines.base import SpeechEngineWorker
from bangla_voice.engines.whisper_pipeline import (
    HallucinationGuard,
    OrderedSegmentProcessor,
    SegmentTranscript,
)

if TYPE_CHECKING:
    from faster_whisper import WhisperModel

logger = logging.getLogger(__name__)

VAD_WINDOW_SIZE = 512


def create_whisper_model(cfg: AppConfig) -> "WhisperModel":
    """Load the CTranslate2 int8 Whisper model on CPU completely offline."""
    from faster_whisper import WhisperModel

    wdir = cfg.resolved_whisper_model_dir()
    if not (wdir / "model.bin").is_file():
        raise FileNotFoundError(f"Missing Whisper model.bin at: {wdir}")

    return WhisperModel(
        str(wdir),
        device="cpu",
        compute_type="int8",
        cpu_threads=cfg.effective_num_threads(),
        local_files_only=True,
    )


def create_silero_vad(cfg: AppConfig) -> sherpa_onnx.VoiceActivityDetector:
    """Create a 16 kHz Silero VoiceActivityDetector via sherpa-onnx."""
    vad_file = cfg.resolved_vad_file()
    if not vad_file.is_file():
        raise FileNotFoundError(f"Missing silero_vad.onnx at: {vad_file}")

    vad_cfg = sherpa_onnx.VadModelConfig()
    vad_cfg.silero_vad.model = str(vad_file)
    vad_cfg.silero_vad.threshold = 0.5
    vad_cfg.silero_vad.min_silence_duration = float(cfg.vad_min_silence_sec)
    vad_cfg.silero_vad.min_speech_duration = float(cfg.vad_min_speech_sec)
    vad_cfg.silero_vad.max_speech_duration = float(min(28.0, max(5.0, cfg.vad_max_speech_sec)))
    vad_cfg.silero_vad.window_size = VAD_WINDOW_SIZE
    vad_cfg.sample_rate = TARGET_SAMPLE_RATE
    vad_cfg.num_threads = 1
    vad_cfg.provider = "cpu"
    return sherpa_onnx.VoiceActivityDetector(vad_cfg, buffer_size_in_seconds=60)


def transcribe_whisper_segment(model: WhisperModel, cfg: AppConfig, samples_16k: np.ndarray) -> list[SegmentTranscript]:
    """Run offline multi-language transcription on a single VAD speech segment."""
    prompt = cfg.whisper_initial_prompt.strip() or None
    speech_lang = cfg.speech_language if cfg.speech_language in ("bn", "en", "ar", "ur") else "bn"
    segments_iter, _info = model.transcribe(
        samples_16k.astype(np.float32, copy=False),
        language=speech_lang,
        task="transcribe",
        beam_size=int(cfg.whisper_beam_size),
        vad_filter=False,
        condition_on_previous_text=False,
        temperature=[0.0, 0.2, 0.4, 0.6, 0.8, 1.0],
        word_timestamps=False,
        initial_prompt=prompt,
    )
    results: list[SegmentTranscript] = []
    for seg in segments_iter:
        results.append(
            SegmentTranscript(
                text=str(getattr(seg, "text", "") or ""),
                avg_logprob=getattr(seg, "avg_logprob", None),
                no_speech_prob=getattr(seg, "no_speech_prob", None),
            )
        )
    return results


class WhisperEngine(SpeechEngineWorker):
    """Runs Silero VAD segmentation + sequential faster-whisper CPU int8 worker."""

    def __init__(self, cfg: AppConfig, device_index: Optional[int]) -> None:
        super().__init__(cfg, device_index)
        self._stop_event = threading.Event()
        self._audio_queue: queue.Queue[Optional[AudioChunk]] = queue.Queue(maxsize=120)
        self._capture: Optional[AudioCapture] = None
        self._model: Optional[WhisperModel] = None
        self._vad: Optional[sherpa_onnx.VoiceActivityDetector] = None
        self._processor: Optional[OrderedSegmentProcessor] = None
        self._vad_buffer = np.zeros(0, dtype=np.float32)

    def set_cached_model(self, model: Optional[WhisperModel]) -> None:
        self._model = model

    @property
    def whisper_model(self) -> Optional[WhisperModel]:
        return self._model

    def request_stop(self) -> None:
        self._stop_event.set()
        if self._capture is not None:
            self._capture.stop()

    def accept_audio(self, samples_16k: np.ndarray) -> None:
        if self._vad is None or self._processor is None:
            return
        if samples_16k.size:
            self._vad_buffer = np.concatenate((self._vad_buffer, samples_16k.astype(np.float32, copy=False)))
        while self._vad_buffer.size >= VAD_WINDOW_SIZE:
            window = self._vad_buffer[:VAD_WINDOW_SIZE]
            self._vad_buffer = self._vad_buffer[VAD_WINDOW_SIZE:]
            self._vad.accept_waveform(window)
            self._drain_vad_segments()

    def _drain_vad_segments(self) -> None:
        if self._vad is None or self._processor is None:
            return
        while not self._vad.empty():
            seg = self._vad.front
            self._vad.pop()
            seg_samples = np.asarray(seg.samples, dtype=np.float32)
            duration_sec = float(seg_samples.size) / float(TARGET_SAMPLE_RATE)
            if seg_samples.size > 0:
                self._processor.enqueue(seg_samples, duration_sec)

    def run(self) -> None:
        self.state_changed.emit("loading")
        try:
            if self._cfg.missing_whisper_mode_requirements():
                raise FileNotFoundError("Missing Silero VAD or Whisper model files")
            if self._model is None:
                self._model = create_whisper_model(self._cfg)
            self._vad = create_silero_vad(self._cfg)
            self.model_loaded.emit()
        except FileNotFoundError as exc:
            logger.error("Mode B model missing: %s", exc)
            self.error_occurred.emit("WHISPER_MODEL_MISSING", str(exc))
            return
        except MemoryError as exc:
            logger.error("Out of memory loading Whisper model: %s", exc)
            self.error_occurred.emit("OUT_OF_MEMORY", str(exc))
            return
        except Exception as exc:
            logger.exception("Failed to initialize Whisper engine")
            self.error_occurred.emit("RECOGNIZER_INIT", str(exc))
            return

        guard = HallucinationGuard(
            min_speech_sec=self._cfg.vad_min_speech_sec,
            min_avg_logprob=self._cfg.whisper_min_avg_logprob,
            max_no_speech_prob=self._cfg.whisper_max_no_speech_prob,
        )

        def _do_transcribe(seg_samples: np.ndarray) -> list[SegmentTranscript]:
            assert self._model is not None
            return transcribe_whisper_segment(self._model, self._cfg, seg_samples)

        def _on_state(st: str) -> None:
            if not self._stop_event.is_set() or st == "processing":
                self.state_changed.emit(st)

        def _on_result(_seq_id: int, unicode_text: str, seg_samples: np.ndarray) -> None:
            self.partial_text.emit(unicode_text)
            self.final_text.emit(unicode_text)
            self.utterance_audio_ready.emit(seg_samples, unicode_text)

        def _on_worker_err(exc: Exception) -> None:
            self.error_occurred.emit("RECOGNITION_LOOP", str(exc))

        self._processor = OrderedSegmentProcessor(
            transcribe_fn=_do_transcribe,
            guard=guard,
            on_state=_on_state,
            on_result=_on_result,
            on_error=_on_worker_err,
        )
        self._processor.start()

        self._capture = AudioCapture(self._audio_queue, device_index=self._device_index)
        try:
            self._capture.start()
        except RuntimeError as exc:
            self._processor.stop_and_drain(timeout=2.0)
            if str(exc) == "NO_MICROPHONE":
                self.error_occurred.emit("NO_MICROPHONE", "")
            else:
                self.error_occurred.emit("AUDIO_START", str(exc))
            return
        except Exception as exc:
            self._processor.stop_and_drain(timeout=2.0)
            logger.exception("Failed to open microphone for Whisper engine")
            self.error_occurred.emit("AUDIO_START", str(exc))
            return

        self.state_changed.emit("listening")
        last_health_check = time.monotonic()

        try:
            while not self._stop_event.is_set():
                try:
                    chunk = self._audio_queue.get(timeout=0.15)
                except queue.Empty:
                    now = time.monotonic()
                    if now - last_health_check >= 1.0:
                        last_health_check = now
                        if not self._capture.is_healthy():
                            logger.warning("Microphone appears disconnected during Whisper capture.")
                            self.error_occurred.emit("MIC_DISCONNECTED", "")
                            break
                    continue

                if chunk is None:
                    break

                samples_16k = resample_to_16k(chunk.samples, chunk.sample_rate)
                rms = float(np.sqrt(np.mean(np.square(samples_16k)))) if samples_16k.size else 0.0
                self.audio_level.emit(min(1.0, rms * 6.0))
                self.accept_audio(samples_16k)

            # Flush remaining audio through VAD and wait for final Whisper segment(s)
            if self._vad is not None:
                if self._vad_buffer.size > 0:
                    pad = np.zeros(VAD_WINDOW_SIZE - self._vad_buffer.size, dtype=np.float32)
                    self._vad.accept_waveform(np.concatenate((self._vad_buffer, pad)))
                    self._vad_buffer = np.zeros(0, dtype=np.float32)
                self._vad.flush()
                self._drain_vad_segments()

            if self._processor is not None:
                self._processor.stop_and_drain(timeout=25.0)
        except MemoryError as exc:
            logger.error("Out of memory in Whisper loop: %s", exc)
            self.error_occurred.emit("OUT_OF_MEMORY", str(exc))
        except Exception as exc:
            logger.exception("Error during Whisper recognition loop")
            self.error_occurred.emit("RECOGNITION_LOOP", str(exc))
        finally:
            if self._capture is not None:
                self._capture.stop()
            self.audio_level.emit(0.0)
            self.partial_text.emit("")
            self.state_changed.emit("idle")
