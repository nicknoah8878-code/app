"""Command-line WAV transcription smoke test using the configured sherpa-onnx model.

Usage:
    python -m bangla_voice.cli_test path/to/file.wav
"""

from __future__ import annotations

import argparse
import sys
import wave
from pathlib import Path

import numpy as np

from bangla_voice.audio import TARGET_SAMPLE_RATE, resample_to_16k
from bangla_voice.config import AppConfig, default_num_threads
from bangla_voice.recognizer import create_online_recognizer, post_process_final_text


def read_wav_mono_16k(wav_path: Path) -> np.ndarray:
    """Read a PCM WAV file via stdlib wave and convert to 16 kHz mono float32."""
    with wave.open(str(wav_path), "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        framerate = wf.getframerate()
        nframes = wf.getnframes()
        raw = wf.readframes(nframes)

    if sampwidth == 2:
        audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif sampwidth == 4:
        audio = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    elif sampwidth == 1:
        audio = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    else:
        raise ValueError(f"Unsupported WAV sample width: {sampwidth} bytes")

    if channels > 1:
        audio = audio.reshape(-1, channels).mean(axis=1)

    return resample_to_16k(audio, framerate)


def transcribe_file(wav_path: Path, model_dir: str | None = None) -> str:
    """Load recognizer and transcribe the given WAV file."""
    cfg = AppConfig(num_threads=default_num_threads())
    if model_dir:
        cfg.model_dir = model_dir

    recognizer = create_online_recognizer(cfg)
    stream = recognizer.create_stream()

    samples = read_wav_mono_16k(wav_path)
    chunk_size = int(TARGET_SAMPLE_RATE * 0.1)
    collected: list[str] = []

    for start in range(0, samples.size, chunk_size):
        chunk = samples[start : start + chunk_size]
        stream.accept_waveform(TARGET_SAMPLE_RATE, chunk)
        while recognizer.is_ready(stream):
            recognizer.decode_stream(stream)
        if recognizer.is_endpoint(stream):
            seg = post_process_final_text(recognizer.get_result(stream))
            if seg:
                collected.append(seg)
            recognizer.reset(stream)

    tail = np.zeros(int(TARGET_SAMPLE_RATE * 0.5), dtype=np.float32)
    stream.accept_waveform(TARGET_SAMPLE_RATE, tail)
    stream.input_finished()
    while recognizer.is_ready(stream):
        recognizer.decode_stream(stream)
    rem = post_process_final_text(recognizer.get_result(stream))
    if rem:
        collected.append(rem)

    return " ".join(collected).strip()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Smoke-test Bengali sherpa-onnx transcription on a WAV file.")
    parser.add_argument("wav_file", type=Path, help="Path to input .wav file")
    parser.add_argument("--model-dir", type=str, default=None, help="Optional override model directory")
    args = parser.parse_args()

    if not args.wav_file.is_file():
        print(f"Error: WAV file not found: {args.wav_file}", file=sys.stderr)
        return 1

    text = transcribe_file(args.wav_file, model_dir=args.model_dir)
    if not text:
        print("Error: Recognition returned empty text.", file=sys.stderr)
        return 1

    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
