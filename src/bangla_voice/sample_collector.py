"""Local-only opt-in training sample buffer and dataset writer (off by default).

Stores the last 50 recognized utterances (16 kHz mono audio + raw model text)
in memory when opted in. Saving verified/corrected pairs writes WAV + manifest.jsonl
on a dedicated background worker thread so audio/ASR threads never block.
"""

from __future__ import annotations

import json
import logging
import queue
import shutil
import struct
import threading
import uuid
import wave
import zipfile
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional, Sequence

from bangla_voice.config import get_dataset_dir

logger = logging.getLogger(__name__)

TARGET_SAMPLE_RATE = 16000
MAX_RECENT_PHRASES = 50


def _samples_to_pcm16_bytes(samples: Any) -> tuple[bytes, int]:
    """Convert float32 ndarray or sequence of [-1, 1] floats into PCM16 bytes."""
    try:
        import numpy as np  # type: ignore[import-not-found]

        arr = np.asarray(samples, dtype=np.float32).reshape(-1)
        clipped = np.clip(arr, -1.0, 1.0)
        pcm = (clipped * 32767.0).astype("<i2")
        return pcm.tobytes(), int(arr.size)
    except ImportError:
        seq: Sequence[float] = samples
        buf = bytearray()
        for v in seq:
            clamped = max(-1.0, min(1.0, float(v)))
            buf += struct.pack("<h", int(clamped * 32767.0))
        return bytes(buf), len(seq)


@dataclass
class BufferedSample:
    """In-memory phrase awaiting user review in the last-50 ring buffer."""

    phrase_id: str
    samples_16k: Any
    model_text: str
    duration_seconds: float
    timestamp: str
    saved: bool = False
    corrected_text: str = ""


class SampleCollector:
    """Thread-safe local dataset collector using a background writer thread."""

    def __init__(
        self,
        dataset_dir: Optional[Path] = None,
        enabled: bool = False,
        max_buffer: int = MAX_RECENT_PHRASES,
        on_saved: Optional[Callable[[str, dict[str, Any]], None]] = None,
        on_error: Optional[Callable[[str], None]] = None,
    ) -> None:
        self._dataset_dir = dataset_dir or get_dataset_dir()
        self._wavs_dir = self._dataset_dir / "wavs"
        self._manifest_path = self._dataset_dir / "manifest.jsonl"
        self._enabled = bool(enabled)
        self._on_saved = on_saved
        self._on_error = on_error

        self._lock = threading.Lock()
        self._buffer: deque[BufferedSample] = deque(maxlen=max_buffer)
        self._save_queue: queue.Queue[Optional[tuple[BufferedSample, str]]] = queue.Queue()
        self._worker: Optional[threading.Thread] = None

    @property
    def dataset_dir(self) -> Path:
        return self._dataset_dir

    @property
    def manifest_path(self) -> Path:
        return self._manifest_path

    @property
    def enabled(self) -> bool:
        return self._enabled

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)

    def _ensure_worker(self) -> None:
        if self._worker is None or not self._worker.is_alive():
            self._worker = threading.Thread(target=self._writer_loop, name="DatasetWriter", daemon=True)
            self._worker.start()

    def record_phrase(self, samples_16k: Any, model_text: str) -> Optional[BufferedSample]:
        """Store utterance in the 50-item rolling ring buffer if opt-in is ON."""
        if not self._enabled:
            return None
        clean_text = (model_text or "").strip()
        if not clean_text or samples_16k is None:
            return None

        n_samples = len(samples_16k)
        if n_samples <= 0:
            return None

        dur = round(float(n_samples) / float(TARGET_SAMPLE_RATE), 3)
        item = BufferedSample(
            phrase_id=uuid.uuid4().hex[:10],
            samples_16k=samples_16k,
            model_text=clean_text,
            duration_seconds=dur,
            timestamp=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            saved=False,
            corrected_text=clean_text,
        )
        with self._lock:
            self._buffer.append(item)
        return item

    def list_recent(self) -> list[BufferedSample]:
        """Return recent phrases newest-first."""
        with self._lock:
            return list(reversed(self._buffer))

    def queue_save(self, phrase_id: str, corrected_text: str) -> bool:
        """Enqueue a buffered phrase for non-blocking background WAV + JSONL save."""
        clean_corr = (corrected_text or "").strip()
        if not clean_corr:
            return False

        with self._lock:
            target = next((item for item in self._buffer if item.phrase_id == phrase_id), None)
            if target is None:
                return False
            target.corrected_text = clean_corr
            target.saved = True

        self._ensure_worker()
        self._save_queue.put((target, clean_corr))
        return True

    def flush(self, timeout: float = 5.0) -> None:
        """Wait for pending disk writes (used on clean shutdown and unit tests)."""
        if self._worker is not None and self._worker.is_alive():
            self._save_queue.put(None)
            self._worker.join(timeout=timeout)
            self._worker = None

    def _write_sample_to_disk(self, item: BufferedSample, corrected_text: str) -> dict[str, Any]:
        self._dataset_dir.mkdir(parents=True, exist_ok=True)
        self._wavs_dir.mkdir(parents=True, exist_ok=True)

        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        rel_wav = Path("wavs") / f"sample_{stamp}_{item.phrase_id}.wav"
        wav_path = self._dataset_dir / rel_wav

        pcm_bytes, n_samples = _samples_to_pcm16_bytes(item.samples_16k)
        with wave.open(str(wav_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(TARGET_SAMPLE_RATE)
            wf.writeframes(pcm_bytes)

        record = {
            "audio_path": rel_wav.as_posix(),
            "model_text": item.model_text,
            "corrected_text": corrected_text,
            "duration_seconds": round(float(n_samples) / float(TARGET_SAMPLE_RATE), 3),
            "timestamp": item.timestamp,
        }
        with open(self._manifest_path, "a", encoding="utf-8") as mf:
            mf.write(json.dumps(record, ensure_ascii=False) + "\n")
        return record

    def _writer_loop(self) -> None:
        while True:
            task = self._save_queue.get()
            if task is None:
                self._save_queue.task_done()
                break
            item, corrected_text = task
            try:
                record = self._write_sample_to_disk(item, corrected_text)
                if self._on_saved is not None:
                    self._on_saved(item.phrase_id, record)
            except Exception as exc:
                logger.exception("Failed to save training sample %s", item.phrase_id)
                if self._on_error is not None:
                    self._on_error(str(exc))
            finally:
                self._save_queue.task_done()

    def count_saved_samples(self) -> int:
        if not self._manifest_path.is_file():
            return 0
        try:
            with open(self._manifest_path, "r", encoding="utf-8") as f:
                return sum(1 for line in f if line.strip())
        except Exception:
            return 0

    def export_zip(self, dest_zip_path: Path) -> Path:
        """Package saved WAV files and manifest.jsonl into a local ZIP archive."""
        self.flush()
        dest_zip_path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(dest_zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            if self._manifest_path.is_file():
                zf.write(self._manifest_path, arcname="manifest.jsonl")
            if self._wavs_dir.is_dir():
                for wav_file in sorted(self._wavs_dir.glob("*.wav")):
                    zf.write(wav_file, arcname=f"wavs/{wav_file.name}")
        return dest_zip_path

    def delete_all_samples(self) -> None:
        """Delete all saved WAV files, manifest.jsonl, and clear recent ring buffer."""
        self.flush()
        with self._lock:
            self._buffer.clear()
        if self._wavs_dir.is_dir():
            shutil.rmtree(self._wavs_dir, ignore_errors=True)
        if self._manifest_path.is_file():
            self._manifest_path.unlink(missing_ok=True)
