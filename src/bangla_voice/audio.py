"""Non-blocking microphone capture using sounddevice (PortAudio)."""

from __future__ import annotations

import logging
import queue
import time
from dataclasses import dataclass
from typing import Callable, Optional

import numpy as np
import sounddevice as sd

logger = logging.getLogger(__name__)

TARGET_SAMPLE_RATE = 16000
CHUNK_DURATION_SEC = 0.1  # ~100 ms blocks


@dataclass
class AudioDeviceInfo:
    index: int
    name: str
    default_samplerate: int


@dataclass
class AudioChunk:
    samples: np.ndarray  # 1D float32
    sample_rate: int


def list_input_devices() -> list[AudioDeviceInfo]:
    """Return available audio input devices."""
    devices: list[AudioDeviceInfo] = []
    try:
        raw_devices = sd.query_devices()
        for idx, dev in enumerate(raw_devices):
            if int(dev.get("max_input_channels", 0)) > 0:
                devices.append(
                    AudioDeviceInfo(
                        index=idx,
                        name=str(dev.get("name", f"Microphone {idx}")),
                        default_samplerate=int(float(dev.get("default_samplerate", TARGET_SAMPLE_RATE))),
                    )
                )
    except Exception as exc:
        logger.error("Failed to query audio devices: %s", exc)
    return devices


def resolve_device_index(preferred_index: Optional[int], preferred_name: str) -> Optional[int]:
    """Resolve configured microphone by name or index, falling back to default (None)."""
    devices = list_input_devices()
    if not devices:
        return None
    if preferred_name:
        for dev in devices:
            if dev.name == preferred_name:
                return dev.index
    if preferred_index is not None:
        for dev in devices:
            if dev.index == preferred_index:
                return dev.index
    return None


def pick_sample_rate(device_index: Optional[int]) -> int:
    """Prefer 16 kHz if supported by the device, otherwise use device default."""
    try:
        sd.check_input_settings(
            device=device_index,
            samplerate=TARGET_SAMPLE_RATE,
            channels=1,
            dtype="float32",
        )
        return TARGET_SAMPLE_RATE
    except Exception:
        try:
            info = sd.query_devices(device_index, kind="input")
            sr = int(float(info.get("default_samplerate", 44100)))
            return sr if sr > 0 else 44100
        except Exception:
            return 44100


def resample_to_16k(samples: np.ndarray, src_rate: int) -> np.ndarray:
    """Fast linear resampling to 16 kHz float32 mono."""
    if src_rate == TARGET_SAMPLE_RATE or samples.size == 0:
        return samples.astype(np.float32, copy=False)
    dst_len = max(1, int(round(samples.size * (TARGET_SAMPLE_RATE / float(src_rate)))))
    x_old = np.linspace(0.0, 1.0, num=samples.size, endpoint=False)
    x_new = np.linspace(0.0, 1.0, num=dst_len, endpoint=False)
    return np.interp(x_new, x_old, samples).astype(np.float32)


def test_microphone(device_index: Optional[int], duration_sec: float = 1.2) -> tuple[bool, int, str]:
    """Record briefly to verify a microphone works and measure peak level (0-100)."""
    try:
        devices = list_input_devices()
        if not devices:
            return False, 0, "No input microphone found"
        sr = pick_sample_rate(device_index)
        frames = int(sr * duration_sec)
        recording = sd.rec(
            frames,
            samplerate=sr,
            channels=1,
            dtype="float32",
            device=device_index,
        )
        sd.wait()
        peak = float(np.max(np.abs(recording))) if recording.size else 0.0
        level_pct = min(100, int(round(peak * 150.0)))
        return True, level_pct, ""
    except Exception as exc:
        logger.warning("Microphone test failed: %s", exc)
        return False, 0, str(exc)


class AudioCapture:
    """Manages sounddevice.InputStream pushing AudioChunk items into a queue."""

    def __init__(
        self,
        audio_queue: queue.Queue[Optional[AudioChunk]],
        device_index: Optional[int] = None,
        on_disconnect: Optional[Callable[[str], None]] = None,
    ) -> None:
        self._queue = audio_queue
        self._device_index = device_index
        self._on_disconnect = on_disconnect
        self._stream: Optional[sd.InputStream] = None
        self._sample_rate = TARGET_SAMPLE_RATE
        self._last_callback_time = 0.0
        self._running = False

    @property
    def sample_rate(self) -> int:
        return self._sample_rate

    def is_healthy(self) -> bool:
        """Check whether the stream is still active and receiving callbacks."""
        if not self._running or self._stream is None:
            return False
        try:
            if not self._stream.active:
                return False
        except Exception:
            return False
        if self._last_callback_time > 0 and (time.monotonic() - self._last_callback_time) > 2.5:
            return False
        return True

    def start(self) -> None:
        """Open and start the PortAudio input stream."""
        devices = list_input_devices()
        if not devices:
            raise RuntimeError("NO_MICROPHONE")

        self._sample_rate = pick_sample_rate(self._device_index)
        blocksize = max(160, int(self._sample_rate * CHUNK_DURATION_SEC))

        def _callback(indata: np.ndarray, frames: int, time_info: object, status: sd.CallbackFlags) -> None:
            try:
                self._last_callback_time = time.monotonic()
                if status:
                    logger.debug("Audio callback status: %s", status)
                if indata.size == 0:
                    return
                mono = np.array(indata[:, 0], dtype=np.float32, copy=True)
                chunk = AudioChunk(samples=mono, sample_rate=self._sample_rate)
                try:
                    self._queue.put_nowait(chunk)
                except queue.Full:
                    try:
                        self._queue.get_nowait()
                        self._queue.put_nowait(chunk)
                    except queue.Empty:
                        pass
            except Exception:
                pass

        self._last_callback_time = time.monotonic()
        self._stream = sd.InputStream(
            device=self._device_index,
            samplerate=self._sample_rate,
            channels=1,
            dtype="float32",
            blocksize=blocksize,
            callback=_callback,
        )
        self._stream.start()
        self._running = True
        logger.info("Audio stream started (device=%s, rate=%d Hz, blocksize=%d)", self._device_index, self._sample_rate, blocksize)

    def stop(self) -> None:
        """Stop and close the audio stream cleanly."""
        self._running = False
        if self._stream is not None:
            try:
                self._stream.stop()
            except Exception:
                try:
                    self._stream.abort()
                except Exception:
                    pass
            try:
                self._stream.close()
            except Exception:
                pass
            self._stream = None
        try:
            self._queue.put_nowait(None)
        except queue.Full:
            pass
