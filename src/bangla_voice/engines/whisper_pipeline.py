"""Pure-Python Whisper segment ordering and hallucination filtering pipeline.

Kept free of Qt and faster-whisper imports so unit tests can verify ordering
and hallucination suppression deterministically using fake engines.
"""

from __future__ import annotations

import logging
import queue
import threading
import unicodedata
from dataclasses import dataclass
from typing import Any, Callable, Iterable, Optional

logger = logging.getLogger(__name__)


@dataclass
class SegmentTranscript:
    """Normalized Whisper segment metrics used by the hallucination guard."""

    text: str
    avg_logprob: Optional[float] = None
    no_speech_prob: Optional[float] = None


class HallucinationGuard:
    """Filters empty, low-confidence, no-speech, too-short, or looping Whisper outputs."""

    def __init__(
        self,
        min_speech_sec: float = 0.25,
        min_avg_logprob: float = -1.2,
        max_no_speech_prob: float = 0.75,
        max_consecutive_repeats: int = 3,
        short_phrase_max_words: int = 4,
    ) -> None:
        # Sensible defaults for Bengali Whisper-large-v3-turbo CPU int8:
        # - avg_logprob < -1.2 indicates low decoder confidence (often noise hallucinations)
        # - no_speech_prob > 0.75 indicates Silero/Whisper saw silence or background hum
        # - consecutive repeats > 3 of a short phrase indicates a Whisper decoding loop
        self.min_speech_sec = float(min_speech_sec)
        self.min_avg_logprob = float(min_avg_logprob)
        self.max_no_speech_prob = float(max_no_speech_prob)
        self.max_consecutive_repeats = int(max_consecutive_repeats)
        self.short_phrase_max_words = int(short_phrase_max_words)
        self._last_normalized: str = ""
        self._repeat_count: int = 0

    def reset(self) -> None:
        self._last_normalized = ""
        self._repeat_count = 0

    @staticmethod
    def _normalize_for_repeat(text: str) -> str:
        return " ".join(unicodedata.normalize("NFC", text).strip().split())

    def filter_segments(
        self,
        segments: Iterable[SegmentTranscript],
        duration_sec: float,
    ) -> str:
        """Return clean joined Unicode text or '' if the utterance fails checks."""
        if duration_sec < self.min_speech_sec:
            logger.debug("HallucinationGuard: dropped short segment (%.2fs < %.2fs)", duration_sec, self.min_speech_sec)
            return ""

        kept_parts: list[str] = []
        for seg in segments:
            text = unicodedata.normalize("NFC", seg.text or "").strip()
            if not text:
                continue
            if seg.no_speech_prob is not None and seg.no_speech_prob > self.max_no_speech_prob:
                logger.debug(
                    "HallucinationGuard: dropped high no_speech_prob segment (%.2f > %.2f): %r",
                    seg.no_speech_prob,
                    self.max_no_speech_prob,
                    text,
                )
                continue
            if seg.avg_logprob is not None and seg.avg_logprob < self.min_avg_logprob:
                logger.debug(
                    "HallucinationGuard: dropped low avg_logprob segment (%.2f < %.2f): %r",
                    seg.avg_logprob,
                    self.min_avg_logprob,
                    text,
                )
                continue
            kept_parts.append(text)

        joined = " ".join(kept_parts).strip()
        if not joined:
            return ""

        norm = self._normalize_for_repeat(joined)
        words = norm.split()
        if norm == self._last_normalized:
            self._repeat_count += 1
        else:
            self._last_normalized = norm
            self._repeat_count = 1

        if len(words) <= self.short_phrase_max_words and self._repeat_count > self.max_consecutive_repeats:
            logger.debug(
                "HallucinationGuard: dropped repeated short phrase (%d repeats): %r",
                self._repeat_count,
                joined,
            )
            return ""

        return joined


@dataclass
class QueuedSpeechSegment:
    """Audio segment waiting for sequential transcription."""

    seq_id: int
    samples_16k: Any
    duration_sec: float


class OrderedSegmentProcessor:
    """Processes speech segments on ONE dedicated worker thread so results stay in order."""

    def __init__(
        self,
        transcribe_fn: Callable[[Any], list[SegmentTranscript]],
        guard: Optional[HallucinationGuard] = None,
        on_state: Optional[Callable[[str], None]] = None,
        on_result: Optional[Callable[[int, str, Any], None]] = None,
        on_error: Optional[Callable[[Exception], None]] = None,
    ) -> None:
        self._transcribe_fn = transcribe_fn
        self._guard = guard or HallucinationGuard()
        self._on_state = on_state
        self._on_result = on_result
        self._on_error = on_error

        self._queue: queue.Queue[Optional[QueuedSpeechSegment]] = queue.Queue()
        self._next_seq = 0
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._worker_loop, name="WhisperSegmentWorker", daemon=True)
        self._thread.start()

    def enqueue(self, samples_16k: Any, duration_sec: float) -> int:
        seq_id = self._next_seq
        self._next_seq += 1
        self._queue.put(QueuedSpeechSegment(seq_id=seq_id, samples_16k=samples_16k, duration_sec=duration_sec))
        return seq_id

    def stop_and_drain(self, timeout: Optional[float] = 10.0) -> None:
        self._queue.put(None)
        if self._thread is not None:
            self._thread.join(timeout=timeout)
            self._thread = None

    def _emit_state(self, state: str) -> None:
        if self._on_state is not None:
            try:
                self._on_state(state)
            except Exception:
                pass

    def _worker_loop(self) -> None:
        while True:
            item = self._queue.get()
            if item is None:
                self._queue.task_done()
                break
            self._emit_state("processing")
            try:
                segments = self._transcribe_fn(item.samples_16k)
                cleaned = self._guard.filter_segments(segments, item.duration_sec)
                if cleaned and self._on_result is not None:
                    self._on_result(item.seq_id, cleaned, item.samples_16k)
            except Exception as exc:
                logger.exception("Whisper segment transcription failed for seq=%d", item.seq_id)
                if self._on_error is not None:
                    self._on_error(exc)
            finally:
                self._queue.task_done()
                if self._queue.empty():
                    self._emit_state("listening")
