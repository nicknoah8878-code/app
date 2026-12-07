"""Download and verify bundled offline models (Mode A sherpa Zipformer2 + Silero VAD)."""

from __future__ import annotations

import shutil
import sys
import tarfile
import urllib.request
from pathlib import Path

MODEL_NAME = "sherpa-onnx-streaming-zipformer-bn-vosk-2026-02-09"
MODEL_URL = (
    "https://github.com/k2-fsa/sherpa-onnx/releases/download/"
    f"asr-models/{MODEL_NAME}.tar.bz2"
)
REQUIRED_FILES = ("encoder.onnx", "decoder.onnx", "joiner.onnx", "tokens.txt")

VAD_FOLDER = "silero-vad"
VAD_FILENAME = "silero_vad.onnx"
VAD_URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx"


def model_is_complete(model_dir: Path) -> bool:
    return all((model_dir / name).is_file() for name in REQUIRED_FILES)


def vad_is_complete(vad_dir: Path) -> bool:
    vad_file = vad_dir / VAD_FILENAME
    return vad_file.is_file() and vad_file.stat().st_size > 0


def _safe_extract_tar(archive_path: Path, dest_dir: Path) -> None:
    dest_resolved = dest_dir.resolve()
    with tarfile.open(archive_path, "r:bz2") as tar:
        members = tar.getmembers()
        for member in members:
            if member.issym() or member.islnk():
                raise RuntimeError(f"Unsafe symlink in archive: {member.name}")
            target = (dest_resolved / member.name).resolve()
            if target != dest_resolved and dest_resolved not in target.parents:
                raise RuntimeError(f"Unsafe path in archive: {member.name}")
        for member in members:
            target = (dest_resolved / member.name).resolve()
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            elif member.isfile():
                target.parent.mkdir(parents=True, exist_ok=True)
                src_f = tar.extractfile(member)
                if src_f is None:
                    continue
                with src_f, open(target, "wb") as dst_f:
                    shutil.copyfileobj(src_f, dst_f)


def download_and_extract(repo_root: Path) -> Path:
    models_dir = repo_root / "models"
    models_dir.mkdir(parents=True, exist_ok=True)
    target_dir = models_dir / MODEL_NAME

    if model_is_complete(target_dir):
        print(f"Model already present at {target_dir}")
    else:
        archive_path = models_dir / f"{MODEL_NAME}.tar.bz2"
        print(f"Downloading {MODEL_URL} ...")
        try:
            urllib.request.urlretrieve(MODEL_URL, archive_path)
        except Exception as exc:
            if archive_path.exists():
                archive_path.unlink()
            raise RuntimeError(f"Failed to download model from {MODEL_URL}: {exc}") from exc

        print(f"Extracting {archive_path.name} ...")
        try:
            _safe_extract_tar(archive_path, models_dir)
        except Exception as exc:
            if target_dir.exists():
                shutil.rmtree(target_dir, ignore_errors=True)
            raise RuntimeError(f"Failed to extract {archive_path}: {exc}") from exc
        finally:
            if archive_path.exists():
                archive_path.unlink()

        if not model_is_complete(target_dir):
            raise RuntimeError(f"Extracted model at {target_dir} is missing required files.")
        print(f"Model ready at {target_dir}")

    # Download silero_vad.onnx so Accurate Mode (Whisper + VAD) has VAD ready offline
    vad_dir = models_dir / VAD_FOLDER
    vad_dir.mkdir(parents=True, exist_ok=True)
    vad_file = vad_dir / VAD_FILENAME
    if vad_is_complete(vad_dir):
        print(f"Silero VAD already present at {vad_file}")
    else:
        print(f"Downloading {VAD_URL} ...")
        try:
            urllib.request.urlretrieve(VAD_URL, vad_file)
        except Exception as exc:
            if vad_file.exists():
                vad_file.unlink()
            raise RuntimeError(f"Failed to download Silero VAD from {VAD_URL}: {exc}") from exc
        if not vad_is_complete(vad_dir):
            raise RuntimeError(f"Downloaded Silero VAD file is invalid: {vad_file}")
        print(f"Silero VAD ready at {vad_file}")

    # Copy real Bengali test WAV into assets/test_wav/test_bn.wav if present
    sherpa_wav = target_dir / "test_wavs" / "0.wav"
    dest_wav = repo_root / "assets" / "test_wav" / "test_bn.wav"
    if sherpa_wav.is_file():
        dest_wav.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(sherpa_wav, dest_wav)
        print(f"Copied test WAV to {dest_wav}")

    return target_dir


def main() -> int:
    repo_root = Path(__file__).resolve().parents[1]
    try:
        download_and_extract(repo_root)
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
