"""Download and extract the Bengali sherpa-onnx streaming Zipformer2 model into models/."""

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


def model_is_complete(model_dir: Path) -> bool:
    return all((model_dir / name).is_file() for name in REQUIRED_FILES)


def download_and_extract(repo_root: Path) -> Path:
    models_dir = repo_root / "models"
    models_dir.mkdir(parents=True, exist_ok=True)
    target_dir = models_dir / MODEL_NAME

    if model_is_complete(target_dir):
        print(f"Model already present at {target_dir}")
        return target_dir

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
        with tarfile.open(archive_path, "r:bz2") as tar:
            tar.extractall(path=models_dir)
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
